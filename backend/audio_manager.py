import asyncio
import json
import time
import wave
from pathlib import Path
from typing import Dict, List, Optional
import numpy as np

from backend.config import (
    AUDITORIO_VRAM_FLUSH,
    SAMPLE_RATE,
    CHANNELS,
    SAMPLE_WIDTH,
    BYTES_PER_SECOND,
    MIN_CHUNK_SECONDS,
    MAX_CHUNK_SECONDS,
    VAD_SILENCE_TRIGGER_SECONDS,
    FAST_TEST_MODE_MIN_SECONDS,
    FAST_TEST_MODE_MAX_SECONDS,
    FAST_TEST_MODE_SILENCE_TRIGGER
)
from backend.dsp_enhancer import DSPEnhancerEngine
from backend.bleed_separator import AudioBleedSeparatorEngine
from backend.node_mesh import DeviceNodeMeshManager
from backend.vad import DynamicVADCutEngine
from backend.biometrics import BiometricsEngine
from backend.diarization import DiarizationEngine
from backend.transcription import TranscriptionEngine
from backend.aligner import TimestampAligner
from backend.llm_ollama import OllamaEngine
from backend.session_manager import SessionManager

class AudioManager:
    def __init__(self, session_manager: SessionManager):
        self.session_manager = session_manager
        self.dsp = DSPEnhancerEngine(sample_rate=SAMPLE_RATE)
        self.bleed_separator = AudioBleedSeparatorEngine(sample_rate=SAMPLE_RATE)
        self.node_mesh = DeviceNodeMeshManager()
        self.vad_engine = DynamicVADCutEngine(sample_rate=SAMPLE_RATE)
        self.biometrics = BiometricsEngine()
        self.diarization = DiarizationEngine(biometrics=self.biometrics, vad=self.vad_engine, dsp=self.dsp)
        self.transcription = TranscriptionEngine()
        self.aligner = TimestampAligner()
        self.llm = OllamaEngine()

        self.active_session_id: Optional[str] = None
        self.is_recording = False
        self.current_block_num = 1
        self.block_start_epoch = 0.0
        self.cumulative_session_seconds = 0.0

        self._ram_buffer = bytearray()
        self._lock = asyncio.Lock()
        self._live_task: Optional[asyncio.Task] = None

        self.live_stream_text = ""
        self.last_live_eval_time = 0.0
        self.pipeline_stage = "Listo"
        self.pipeline_progress = 0
        self.live_acoustics = {
            "snr_db": 0.0,
            "rms_dbfs": -60.0,
            "pitch_f0_hz": 0.0,
            "bleed_events": 0
        }

    def start_recording(self, session_id: str):
        self.active_session_id = session_id
        self.is_recording = True
        self._ram_buffer.clear()
        self.block_start_epoch = time.time()
        self.live_stream_text = ""
        self.pipeline_stage = "Capturando audio en vivo"
        self.pipeline_progress = 0
        blocks = self.session_manager.list_blocks(session_id)
        self.current_block_num = len(blocks) + 1
        self.cumulative_session_seconds = sum([b.get("duracion_seg", 0) for b in blocks])

    def stop_recording(self) -> Optional[dict]:
        if not self.is_recording:
            return None

        self.is_recording = False
        if len(self._ram_buffer) > BYTES_PER_SECOND * 1:  # Al menos 1 segundo de audio
            audio_bytes = bytes(self._ram_buffer)
            self._ram_buffer.clear()
            b_num = self.current_block_num
            s_id = self.active_session_id
            start_s = self.cumulative_session_seconds
            dur_s = len(audio_bytes) / BYTES_PER_SECOND
            end_s = start_s + dur_s

            res = self.process_block_pipeline(s_id, b_num, start_s, end_s, audio_bytes)
            self.current_block_num += 1
            return res

        self._ram_buffer.clear()
        self.pipeline_stage = "Listo"
        self.pipeline_progress = 0
        return None

    async def ingest_audio_chunk(self, chunk_bytes: bytes, node_id: str = "local_master") -> dict:
        if not self.is_recording or not self.active_session_id:
            return {"status": "ignored", "reason": "recording_not_active"}

        cfg = self.session_manager.get_config(self.active_session_id)
        pcm_np = np.frombuffer(chunk_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        ac = self.dsp.compute_acoustics(pcm_np)

        bleed_suppressed = False
        if cfg.get("bleed_suppression_activo", True):
            ref_buf = self.node_mesh.get_dominant_reference_buffer(exclude_node_id=node_id)
            if ref_buf is not None:
                clean_np, bleed_info = self.bleed_separator.suppress_cross_channel_bleed(pcm_np, ref_buf)
                if bleed_info.get("bleed_detected"):
                    bleed_suppressed = True
                    self.live_acoustics["bleed_events"] += 1
                    chunk_bytes = np.clip(clean_np * 32767.0, -32768, 32767).astype(np.int16).tobytes()

        self.node_mesh.update_node_activity(node_id, chunk_bytes, ac["rms_dbfs"], bleed_suppressed)
        self.live_acoustics.update({
            "snr_db": ac["snr_db"],
            "rms_dbfs": ac["rms_dbfs"],
            "pitch_f0_hz": ac["pitch_f0_hz"]
        })

        async with self._lock:
            self._ram_buffer.extend(chunk_bytes)
            current_bytes_len = len(self._ram_buffer)
            tail_bytes = bytes(self._ram_buffer[-BYTES_PER_SECOND * 4:])
            sliding_window_bytes = bytes(self._ram_buffer[-BYTES_PER_SECOND * 5:])

        current_duration = current_bytes_len / BYTES_PER_SECOND
        now = time.time()

        # Transcripción Rápida en Vivo coalesced sin bloquear la ingesta WebSocket
        if now - self.last_live_eval_time >= 2.0 and (self._live_task is None or self._live_task.done()):
            self.last_live_eval_time = now
            enrolled_names = list(self.session_manager.get_enrolled_profiles(self.active_session_id).keys())
            self._live_task = asyncio.create_task(
                self._run_live_transcribe_bg(sliding_window_bytes, enrolled_names)
            )

        # Evaluación de Corte Dinámico con VAD sobre longitud + cola (O(1) memoria)
        is_fast_mode = cfg.get("fast_test_mode", False)
        min_sec = FAST_TEST_MODE_MIN_SECONDS if is_fast_mode else MIN_CHUNK_SECONDS
        max_sec = FAST_TEST_MODE_MAX_SECONDS if is_fast_mode else MAX_CHUNK_SECONDS
        silence_trigger = FAST_TEST_MODE_SILENCE_TRIGGER if is_fast_mode else VAD_SILENCE_TRIGGER_SECONDS

        should_cut, reason = self.vad_engine.evaluate_cut_fast(
            total_bytes_len=current_bytes_len,
            tail_bytes=tail_bytes,
            min_seconds=min_sec,
            max_seconds=max_sec,
            silence_trigger_seconds=silence_trigger
        )

        if should_cut:
            async with self._lock:
                audio_to_process = bytes(self._ram_buffer)
                self._ram_buffer.clear()

            block_to_process = self.current_block_num
            session_to_process = self.active_session_id
            start_sec = self.cumulative_session_seconds
            end_sec = start_sec + current_duration

            self.cumulative_session_seconds = end_sec
            self.current_block_num += 1

            asyncio.create_task(
                self._async_pipeline_task(
                    session_to_process, block_to_process, start_sec, end_sec, audio_to_process
                )
            )

            return {
                "status": "block_consolidated",
                "block_num": block_to_process,
                "reason": reason,
                "duration_seconds": round(current_duration, 2),
                "acoustics": self.live_acoustics
            }

        return {
            "status": "accumulating",
            "current_seconds": round(current_duration, 2),
            "reason": reason,
            "live_text": self.live_stream_text,
            "acoustics": self.live_acoustics
        }

    async def _run_live_transcribe_bg(self, sliding_window_bytes: bytes, enrolled_names: List[str]):
        try:
            live_txt = await asyncio.to_thread(
                self.transcription.transcribe_live_stream,
                sliding_window_bytes,
                enrolled_names
            )
            if live_txt:
                self.live_stream_text = live_txt
        except Exception as e:
            print(f"[AudioManager] Aviso transcripción en vivo: {e}")

    def release_gpu_memory(self):
        if not AUDITORIO_VRAM_FLUSH:
            return
        self.diarization.release_vram()
        self.transcription.release_vram()

    async def _async_pipeline_task(
        self,
        session_id: str,
        block_num: int,
        start_sec: float,
        end_sec: float,
        audio_bytes: bytes
    ):
        await asyncio.to_thread(
            self.process_block_pipeline,
            session_id,
            block_num,
            start_sec,
            end_sec,
            audio_bytes
        )

    def _enrich_overlaps_with_bleed_separation(self, overlaps: List[dict], clean_pcm_np: np.ndarray) -> List[dict]:
        """Ejecuta AudioBleedSeparatorEngine sobre cada intervalo con colisión vocal real."""
        for ov in overlaps:
            dur = ov["fin"] - ov["inicio"]
            if dur >= 0.35:
                s0 = max(0, int(ov["inicio"] * SAMPLE_RATE))
                s1 = min(len(clean_pcm_np), int(ov["fin"] * SAMPLE_RATE))
                if s1 - s0 >= 512:
                    stream_a, stream_b, sep_info = self.bleed_separator.separate_overlapped_segment(
                        clean_pcm_np[s0:s1]
                    )
                    rms_a = float(np.sqrt(np.mean(stream_a ** 2) + 1e-12))
                    rms_b = float(np.sqrt(np.mean(stream_b ** 2) + 1e-12))
                    rel_db = round(20.0 * float(np.log10((max(rms_a, rms_b) + 1e-9) / (min(rms_a, rms_b) + 1e-9))), 2)
                    ov["metodo_separacion"] = sep_info.get("method", "TF-Harmonic-SoftMask")
                    ov["energia_relativa_db"] = rel_db
        return overlaps

    def _run_analysis_and_persist(
        self,
        session_id: str,
        block_num: int,
        start_sec: float,
        end_sec: float,
        wav_path: Path,
        block_dir: Path,
        clean_pcm_np: np.ndarray,
        dsp_metrics: dict
    ) -> dict:
        """Ejecuta Diarización + Asignación Húngara + Whisper + Alineación + Separación Bleed + LLM."""
        t_total_0 = time.perf_counter()
        cfg = self.session_manager.get_config(session_id)
        filtrar_implicados = cfg.get("filtrar_implicados", False)
        diarizacion_activa = cfg.get("diarizacion_activa", True)
        resumen_ollama_activo = cfg.get("resumen_ollama_activo", True)
        custom_glossary = cfg.get("glosario_contextual", "")

        enrolled_profiles = self.session_manager.get_enrolled_profiles(session_id)
        enrolled_names = list(enrolled_profiles.keys())

        # Reiniciar centroides volátiles de invitados por bloque si es reprocesamiento limpio
        self.pipeline_stage = f"Bloque {block_num}: Diarizando con PyAnnote 3.1 + WeSpeaker (Húngaro)"
        self.pipeline_progress = 40
        t_diar_0 = time.perf_counter()
        if diarizacion_activa:
            speaker_segments = self.diarization.diarize(
                wav_path,
                enrolled_profiles,
                session_id=session_id
            )
        else:
            speaker_segments = [{
                "locutor": enrolled_names[0] if enrolled_names else "Locutor General",
                "inicio": 0.0,
                "fin": round(end_sec - start_sec, 2),
                "duracion": round(end_sec - start_sec, 2),
                "similitud": 1.0,
                "es_implicado": True,
                "candidatos_similitud": {},
                "es_interrupcion_rapida": False,
                "acustica": {
                    "snr_db": dsp_metrics["snr_db"],
                    "pitch_f0_hz": dsp_metrics["pitch_f0_hz"],
                    "rms_dbfs": dsp_metrics["rms_dbfs"]
                }
            }]
        diar_ms = round((time.perf_counter() - t_diar_0) * 1000, 1)
        self.release_gpu_memory()

        self.pipeline_stage = f"Bloque {block_num}: Transcribiendo con Faster-Whisper (ES)"
        self.pipeline_progress = 70
        t_trans_0 = time.perf_counter()
        words = self.transcription.transcribe_block(
            wav_path,
            speaker_names=enrolled_names,
            custom_glossary=custom_glossary
        )
        trans_ms = round((time.perf_counter() - t_trans_0) * 1000, 1)
        self.release_gpu_memory()

        self.pipeline_stage = f"Bloque {block_num}: Alineación IoU y Separación TF-SoftMask"
        self.pipeline_progress = 85
        t_align_0 = time.perf_counter()
        structured_dialogue = self.aligner.align(
            words,
            speaker_segments,
            filtrar_implicados=filtrar_implicados
        )
        overlaps = self.aligner.detect_overlaps(speaker_segments)
        overlaps = self._enrich_overlaps_with_bleed_separation(overlaps, clean_pcm_np)
        analytics = self.aligner.compute_speaker_analytics(structured_dialogue, overlaps)
        align_ms = round((time.perf_counter() - t_align_0) * 1000, 1)

        datos_json = {
            "bloque": block_num,
            "inicio_ms": int(start_sec * 1000),
            "fin_ms": int(end_sec * 1000),
            "dsp_metrics": dsp_metrics,
            "analitica": analytics,
            "transcripcion": structured_dialogue,
            "solapamientos": overlaps
        }

        self.pipeline_stage = f"Bloque {block_num}: Generando Acta Forense Semántica"
        self.pipeline_progress = 95
        t_llm_0 = time.perf_counter()
        if resumen_ollama_activo:
            resumen_md = self.llm.generate_block_minutes(
                structured_dialogue,
                block_num,
                start_sec,
                end_sec,
                analytics=analytics
            )
        else:
            resumen_md = f"# Acta - Bloque {block_num}\nResumen desactivado en la configuración de la sesión."
        llm_ms = round((time.perf_counter() - t_llm_0) * 1000, 1)
        total_ms = round((time.perf_counter() - t_total_0) * 1000, 1)

        stage_timings = {
            "dsp_ms": dsp_metrics.get("dsp_elapsed_ms", 0.0),
            "diarization_ms": diar_ms,
            "transcription_ms": trans_ms,
            "alignment_ms": align_ms,
            "llm_ms": llm_ms,
            "total_ms": total_ms,
        }
        datos_json["stage_timings_ms"] = stage_timings

        with open(block_dir / "datos.json", "w", encoding="utf-8") as f:
            json.dump(datos_json, f, indent=2, ensure_ascii=False)

        with open(block_dir / "resumen.md", "w", encoding="utf-8") as f:
            f.write(resumen_md)

        return {
            "bloque": block_num,
            "dir_name": block_dir.name,
            "duracion_seg": round(end_sec - start_sec, 2),
            "segmentos": len(structured_dialogue),
            "solapamientos": len(overlaps),
            "snr_db": dsp_metrics.get("snr_db", 0.0),
            "snr_improvement_db": dsp_metrics.get("snr_improvement_db", 0.0),
            "stage_timings_ms": stage_timings,
        }

    def process_block_pipeline(
        self,
        session_id: str,
        block_num: int,
        start_sec: float,
        end_sec: float,
        audio_bytes: bytes
    ) -> dict:
        """Pipeline Forense Completo para un bloque nuevo de audio."""
        try:
            cfg = self.session_manager.get_config(session_id)
            self.pipeline_stage = f"Bloque {block_num}: Pre-procesamiento DSP (Butterworth + Wiener)"
            self.pipeline_progress = 15

            clean_bytes, dsp_metrics = self.dsp.process_pcm_bytes(
                audio_bytes,
                enable_bandpass=cfg.get("dsp_bandpass_activo", True),
                enable_denoise=cfg.get("dsp_denoise_activo", True),
                enable_agc=cfg.get("dsp_agc_activo", True)
            )

            start_min = int(start_sec // 60)
            end_min = int(end_sec // 60)
            block_dir_name = f"bloque_{block_num:02d}_{start_min:02d}m_{end_min:02d}m"
            s_dir = self.session_manager.get_session_dir(session_id)
            block_dir = s_dir / block_dir_name
            block_dir.mkdir(parents=True, exist_ok=True)

            wav_path = block_dir / "audio.wav"
            with wave.open(str(wav_path), "wb") as wf:
                wf.setnchannels(CHANNELS)
                wf.setsampwidth(SAMPLE_WIDTH)
                wf.setframerate(SAMPLE_RATE)
                wf.writeframes(clean_bytes)

            clean_pcm_np = np.frombuffer(clean_bytes, dtype=np.int16).astype(np.float32) / 32768.0
            return self._run_analysis_and_persist(
                session_id, block_num, start_sec, end_sec, wav_path, block_dir, clean_pcm_np, dsp_metrics
            )
        finally:
            self.pipeline_stage = "Listo"
            self.pipeline_progress = 100

    def reprocess_existing_block(self, session_id: str, block_dir_name: str) -> dict:
        """
        Reprocesa un bloque ya guardado sin volver a filtrar con DSP el .wav existente,
        aplicando los perfiles biométricos actuales y el emparejamiento Húngaro mejorado.
        """
        try:
            s_dir = self.session_manager.get_session_dir(session_id)
            block_dir = s_dir / block_dir_name
            wav_path = block_dir / "audio.wav"
            if not wav_path.exists():
                raise FileNotFoundError(f"No existe audio.wav en {block_dir_name}")

            with wave.open(str(wav_path), "rb") as wf:
                sr = wf.getframerate()
                n_frames = wf.getnframes()
                pcm_bytes = wf.readframes(n_frames)
            clean_pcm_np = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
            dur_sec = n_frames / float(sr)

            block_num = 1
            start_sec = 0.0
            end_sec = dur_sec
            dsp_metrics = self.dsp.compute_acoustics(clean_pcm_np)
            dsp_metrics["snr_improvement_db"] = 0.0
            dsp_metrics["raw_snr_db"] = dsp_metrics["snr_db"]

            datos_file = block_dir / "datos.json"
            if datos_file.exists():
                with open(datos_file, "r", encoding="utf-8") as f:
                    old_d = json.load(f)
                    block_num = old_d.get("bloque", 1)
                    start_sec = old_d.get("inicio_ms", 0) / 1000.0
                    end_sec = old_d.get("fin_ms", int(dur_sec * 1000)) / 1000.0
                    if old_d.get("dsp_metrics"):
                        dsp_metrics = old_d["dsp_metrics"]

            # Limpiar centroides volátiles previos de invitados para recalcular limpio
            if session_id in self.biometrics.guest_centroids:
                self.biometrics.guest_centroids[session_id].clear()

            return self._run_analysis_and_persist(
                session_id, block_num, start_sec, end_sec, wav_path, block_dir, clean_pcm_np, dsp_metrics
            )
        finally:
            self.pipeline_stage = "Listo"
            self.pipeline_progress = 100

    def recalibrate_session_profiles(self, session_id: str) -> dict:
        """
        Recalibra todas las huellas biométricas desde perfiles_voz_muestras/*.wav
        aplicando extracción multi-ventana WeSpeaker ResNet34 y actualización de SNR/Calidad.
        """
        s_dir = self.session_manager.get_session_dir(session_id)
        perfiles_file = s_dir / "perfiles.json"
        if not perfiles_file.exists():
            return {"status": "empty", "recalibrated": 0, "profiles": []}

        with open(perfiles_file, "r", encoding="utf-8") as f:
            perfiles = json.load(f)

        updated_names = []
        for name, item in list(perfiles.items()):
            wav_name = item.get("muestra_wav", "")
            wav_path = s_dir / "perfiles_voz_muestras" / wav_name
            if not wav_name or not wav_path.exists():
                continue

            with wave.open(str(wav_path), "rb") as wf:
                sr = wf.getframerate()
                pcm_bytes = wf.readframes(wf.getnframes())
            pcm_np = np.frombuffer(pcm_bytes, dtype=np.int16)

            # Si el perfil era antiguo (sin campo 'calidad'), limpiar primero con DSP
            if "calidad" not in item:
                clean_bytes, dsp_metrics = self.dsp.process_pcm_bytes(
                    pcm_bytes, enable_bandpass=True, enable_denoise=True, enable_agc=True
                )
                pcm_np = np.frombuffer(clean_bytes, dtype=np.int16)
                with wave.open(str(wav_path), "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(sr)
                    wf.writeframes(clean_bytes)
            else:
                dsp_metrics = self.dsp.compute_acoustics(pcm_np.astype(np.float32) / 32768.0)

            dur_seg = round(len(pcm_np) / float(sr), 2)
            snr_db = dsp_metrics.get("snr_db", 0.0)
            calidad = "Óptima" if (dur_seg >= 4.0 and snr_db >= 14.0) else ("Aceptable" if (dur_seg >= 2.5 and snr_db >= 8.0) else "Baja - Regrabar")

            emb = self.biometrics.extract_multiwindow_embedding(pcm_np, sample_rate=sr, max_windows=3, window_sec=3.0)
            perfiles[name].update({
                "dimensiones": len(emb),
                "snr_db": snr_db,
                "duracion_seg": dur_seg,
                "calidad": calidad,
                "vector": emb.tolist()
            })
            updated_names.append(name)

        with open(perfiles_file, "w", encoding="utf-8") as f:
            json.dump(perfiles, f, indent=2, ensure_ascii=False)

        return {"status": "recalibrated", "recalibrated": len(updated_names), "profiles": updated_names}
