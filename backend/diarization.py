import threading
import wave
from pathlib import Path
from typing import Dict, List, Optional
import numpy as np
import torch
from backend.config import (
    AUDITORIO_LAZY_MODELS,
    CUDA_AVAILABLE,
    HF_TOKEN,
    PYANNOTE_MODEL,
    SIMILARITY_THRESHOLD,
    MICRO_INTERRUPTION_MIN_SECONDS
)
from backend.biometrics import BiometricsEngine
from backend.vad import DynamicVADCutEngine
from backend.dsp_enhancer import DSPEnhancerEngine

class DiarizationEngine:
    """
    Motor de Diarización Acústica Neuronal (PyAnnote 3.1 + WeSpeaker ResNet34 Cluster Matching).
    1. Pasa el tensor de audio directamente en memoria a PyAnnote 3.1 (sin depender de torchcodec/FFmpeg).
    2. Agrupa todos los segmentos por cluster neuronal (SPEAKER_00, SPEAKER_01, ...) y concatena
       la voz limpia de cada cluster para compararla contra los perfiles biométricos enrolados.
       Así incluso las interrupciones rápidas de 0.3s heredan la identidad exacta de su cluster
       sin generar falsos 'Invitado 1..18'.
    """
    def __init__(
        self,
        biometrics: Optional[BiometricsEngine] = None,
        vad: Optional[DynamicVADCutEngine] = None,
        dsp: Optional[DSPEnhancerEngine] = None
    ):
        self.biometrics = biometrics or BiometricsEngine()
        self.vad = vad or DynamicVADCutEngine()
        self.dsp = dsp or DSPEnhancerEngine()
        self.pipeline = None
        self._pipeline_checked = False
        self._pipeline_lock = threading.Lock()
        if not AUDITORIO_LAZY_MODELS:
            self.ensure_pipeline_loaded()

    def ensure_pipeline_loaded(self):
        if self._pipeline_checked:
            return self.pipeline
        with self._pipeline_lock:
            if self._pipeline_checked:
                return self.pipeline
            self._pipeline_checked = True
            self._init_pyannote()
            return self.pipeline

    def release_vram(self):
        try:
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass

    def _init_pyannote(self):
        if not HF_TOKEN:
            return
        try:
            from pyannote.audio import Pipeline
            try:
                self.pipeline = Pipeline.from_pretrained(PYANNOTE_MODEL, token=HF_TOKEN)
            except TypeError:
                self.pipeline = Pipeline.from_pretrained(PYANNOTE_MODEL, use_auth_token=HF_TOKEN)
            if CUDA_AVAILABLE and self.pipeline is not None:
                self.pipeline.to(torch.device("cuda"))
        except Exception as e:
            print(f"[DiarizationEngine] Aviso cargando PyAnnote: {e}")
            self.pipeline = None

    def diarize(
        self,
        wav_path: Path,
        enrolled_profiles: Dict[str, List[float]],
        similarity_threshold: float = SIMILARITY_THRESHOLD,
        session_id: str = "default"
    ) -> List[dict]:
        with wave.open(str(wav_path), "rb") as wf:
            sample_rate = wf.getframerate()
            n_frames = wf.getnframes()
            audio_bytes = wf.readframes(n_frames)
            audio_np = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32)
            total_duration = n_frames / float(sample_rate)

        raw_segments = []
        used_pyannote = False

        # 1. Pipeline neuronal PyAnnote 3.1 pasando tensor en memoria (evita fallo torchcodec/FFmpeg)
        if HF_TOKEN and not self._pipeline_checked:
            self.ensure_pipeline_loaded()

        if self.pipeline is not None and total_duration >= 0.5:
            try:
                waveform_tensor = torch.from_numpy(audio_np / 32768.0).unsqueeze(0)
                with self._pipeline_lock:
                    diarization_output = self.pipeline({
                        "waveform": waveform_tensor,
                        "sample_rate": sample_rate
                    })
                annotation = getattr(diarization_output, "speaker_diarization", diarization_output)
                for turn, _, speaker_label in annotation.itertracks(yield_label=True):
                    if (turn.end - turn.start) >= MICRO_INTERRUPTION_MIN_SECONDS:
                        raw_segments.append({
                            "inicio": round(float(turn.start), 2),
                            "fin": round(float(turn.end), 2),
                            "cluster_id": str(speaker_label),
                            "es_interrupcion_rapida": (turn.end - turn.start) < 1.1
                        })
                if raw_segments:
                    used_pyannote = True
            except Exception as e:
                print(f"[DiarizationEngine] Error ejecutando PyAnnote 3.1: {e}")
                raw_segments = []

        # 2. Respaldo acústico si PyAnnote no devolvió segmentos
        if not raw_segments:
            raw_segments = self._multiscale_acoustic_diarization(audio_np, sample_rate, total_duration)

        # 3. IDENTIFICACIÓN BIOMÉTRICA A NIVEL DE CLUSTER (No por micro-fragmento aislado)
        # Para cada cluster (SPEAKER_00, SPEAKER_01...), concatenamos hasta 20s de su voz limpia
        # para que WeSpeaker ResNet34 tenga máxima precisión y no cree Invitados fantasma.
        cluster_identities: Dict[str, dict] = {}
        guest_counter = 1

        if used_pyannote:
            # Detectar intervalos solapados para excluirlos al calcular la huella pura de cada cluster
            overlap_intervals = []
            for i in range(len(raw_segments)):
                for j in range(i + 1, len(raw_segments)):
                    if raw_segments[i]["cluster_id"] != raw_segments[j]["cluster_id"]:
                        ov_s = max(raw_segments[i]["inicio"], raw_segments[j]["inicio"])
                        ov_e = min(raw_segments[i]["fin"], raw_segments[j]["fin"])
                        if ov_e - ov_s >= 0.15:
                            overlap_intervals.append((ov_s, ov_e))

            cluster_audio_map: Dict[str, List[np.ndarray]] = {}
            cluster_fallback_map: Dict[str, List[np.ndarray]] = {}
            for seg in raw_segments:
                cid = seg["cluster_id"]
                s0 = max(0, int(seg["inicio"] * sample_rate))
                s1 = min(len(audio_np), int(seg["fin"] * sample_rate))
                if s1 - s0 < int(sample_rate * 0.25):
                    continue
                cluster_fallback_map.setdefault(cid, []).append(audio_np[s0:s1])
                # Verificar si este turno está libre de solapamiento (voz pura)
                is_overlapped = any(
                    max(seg["inicio"], ov_s) < min(seg["fin"], ov_e)
                    for ov_s, ov_e in overlap_intervals
                )
                if not is_overlapped:
                    cluster_audio_map.setdefault(cid, []).append(audio_np[s0:s1])

            # Si algún cluster solo habló en solapamiento, usar sus segmentos de respaldo
            for cid, chunks in cluster_fallback_map.items():
                if cid not in cluster_audio_map:
                    cluster_audio_map[cid] = chunks

            # Umbral calibrado para WeSpeaker ResNet34 en sala real (0.38 - 0.45 con DSP unificado)
            ws_threshold = 0.40 if self.biometrics.pyannote_model is not None else similarity_threshold

            # Ordenar clusters de mayor a menor volumen de audio para prioridad en Open-Set
            sorted_clusters = sorted(
                cluster_audio_map.items(),
                key=lambda kv: sum(len(a) for a in kv[1]),
                reverse=True
            )

            cluster_embeddings: Dict[str, np.ndarray] = {}
            for cid, chunks in sorted_clusters:
                concat_audio = np.concatenate(chunks)
                cluster_embeddings[cid] = self.biometrics.extract_multiwindow_embedding(
                    concat_audio,
                    sample_rate=sample_rate,
                    max_windows=5,
                    window_sec=4.0
                )

            # Asignación Óptima Global mediante Algoritmo Húngaro (evita secuestro voraz de perfiles)
            cluster_identities = self.biometrics.match_clusters_hungarian(
                cluster_embeddings=cluster_embeddings,
                enrolled_profiles=enrolled_profiles,
                threshold=ws_threshold,
                guest_counter=guest_counter,
                session_id=session_id
            )

        # 4. Construir segmentos finales con identidad consistente y métricas acústicas
        final_segments = []
        for seg in raw_segments:
            s0 = max(0, int(seg["inicio"] * sample_rate))
            s1 = min(len(audio_np), int(seg["fin"] * sample_rate))
            seg_audio = audio_np[s0:s1]
            if len(seg_audio) < int(sample_rate * 0.20):
                continue

            cid = seg["cluster_id"]
            if used_pyannote and cid in cluster_identities:
                ident = cluster_identities[cid]
                name = ident["locutor"]
                score = ident["similitud"]
                is_enrolled = ident["es_implicado"]
                candidatos = ident.get("candidatos_similitud", {})
            else:
                emb = self.biometrics.extract_embedding(seg_audio, sample_rate)
                candidatos = {
                    pname: round(float(self.biometrics.cosine_similarity(emb, np.array(pvec, dtype=np.float32))), 4)
                    for pname, pvec in enrolled_profiles.items()
                }
                name, score, is_enrolled = self.biometrics.match_speaker(
                    emb,
                    enrolled_profiles,
                    threshold=similarity_threshold,
                    guest_counter=guest_counter,
                    session_id=session_id
                )
                if not is_enrolled and name.startswith("Invitado"):
                    try:
                        guest_counter = max(guest_counter, int(name.split()[-1]) + 1)
                    except Exception:
                        guest_counter += 1

            acoustics = self.dsp.compute_acoustics(seg_audio / 32768.0)
            dur = round(seg["fin"] - seg["inicio"], 2)
            final_segments.append({
                "locutor": name,
                "inicio": seg["inicio"],
                "fin": seg["fin"],
                "duracion": dur,
                "similitud": score,
                "es_implicado": is_enrolled,
                "candidatos_similitud": candidatos,
                "es_interrupcion_rapida": seg.get("es_interrupcion_rapida", dur < 1.1),
                "acustica": {
                    "snr_db": acoustics["snr_db"],
                    "pitch_f0_hz": acoustics["pitch_f0_hz"],
                    "rms_dbfs": acoustics["rms_dbfs"]
                }
            })

        return final_segments

    def _multiscale_acoustic_diarization(
        self,
        audio_np: np.ndarray,
        sample_rate: int,
        total_duration: float
    ) -> List[dict]:
        if total_duration <= 0.1:
            return []

        speech_regions = self.vad.detect_speech_regions(
            audio_np / 32768.0,
            min_speech_sec=MICRO_INTERRUPTION_MIN_SECONDS,
            min_silence_gap_sec=0.18
        )

        if not speech_regions:
            return [{
                "inicio": 0.0,
                "fin": round(total_duration, 2),
                "cluster_id": "SPEAKER_00",
                "es_interrupcion_rapida": total_duration < 1.1
            }]

        refined_segments = []
        win_sec = 1.0
        hop_sec = 0.35

        for reg in speech_regions:
            r_start, r_end = reg["inicio"], reg["fin"]
            r_dur = r_end - r_start
            if r_dur <= 1.6:
                refined_segments.append({
                    "inicio": r_start,
                    "fin": r_end,
                    "cluster_id": "AUTO",
                    "es_interrupcion_rapida": r_dur < 1.1
                })
                continue

            sub_start = r_start
            prev_emb = None
            t_cursor = r_start
            while t_cursor + win_sec <= r_end:
                s0 = int(t_cursor * sample_rate)
                s1 = int((t_cursor + win_sec) * sample_rate)
                curr_emb = self.biometrics.extract_embedding(audio_np[s0:s1], sample_rate)
                if prev_emb is not None:
                    sim = self.biometrics.cosine_similarity(prev_emb, curr_emb)
                    if sim < 0.48 and (t_cursor - sub_start) >= 0.75:
                        refined_segments.append({
                            "inicio": round(sub_start, 2),
                            "fin": round(t_cursor, 2),
                            "cluster_id": "AUTO",
                            "es_interrupcion_rapida": (t_cursor - sub_start) < 1.1
                        })
                        sub_start = max(r_start, round(t_cursor - 0.35, 2))
                prev_emb = curr_emb
                t_cursor += hop_sec

            if r_end - sub_start >= MICRO_INTERRUPTION_MIN_SECONDS:
                refined_segments.append({
                    "inicio": round(sub_start, 2),
                    "fin": round(r_end, 2),
                    "cluster_id": "AUTO",
                    "es_interrupcion_rapida": (r_end - sub_start) < 1.1
                })

        return refined_segments
