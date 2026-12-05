import os
import wave
from pathlib import Path
from typing import Dict, List, Optional
import numpy as np
from backend.config import (
    CUDA_AVAILABLE,
    WHISPER_MODEL_NAME,
    WHISPER_COMPUTE_TYPE,
    WHISPER_TINY_DEVICE,
    CONFIDENCE_WARNING_THRESHOLD,
    WHISPER_NO_SPEECH_THRESHOLD,
    WHISPER_LOG_PROB_THRESHOLD,
    WHISPER_COMPRESSION_RATIO_THRESHOLD
)

class TranscriptionEngine:
    """
    Motor de Transcripción Forense Multi-Pasada con Faster-Whisper:
    - Inyección dinámica de contexto (Nombres de locutores registrados + Glosario técnico).
    - Context Carryover entre bloques de 10 minutos para continuidad semántica.
    - Escudo Anti-Alucinaciones (no_speech_threshold, compression_ratio_threshold, vad_filter).
    - Generación de sugerencias contextuales para palabras dudosas (< 0.60).
    """
    def __init__(self):
        self.heavy_model = None
        self.tiny_stream_model = None
        self.last_block_tail_context = ""
        self._init_models()

    def _init_models(self):
        try:
            from faster_whisper import WhisperModel
        except Exception as e:
            print(f"[TranscriptionEngine] No se pudo importar faster_whisper: {e}")
            self.heavy_model = None
            self.tiny_stream_model = None
            return

        cpu_threads = min(8, os.cpu_count() or 4)

        # Carga de modelo principal con fallback escalonado CUDA -> float16 -> CPU
        self.heavy_model = None
        if CUDA_AVAILABLE:
            attempts = [
                ("cuda", WHISPER_COMPUTE_TYPE),
                ("cuda", "float16"),
                ("cpu", "int8"),
            ]
        else:
            attempts = [("cpu", "int8")]

        for dev, ctype in attempts:
            try:
                self.heavy_model = WhisperModel(
                    WHISPER_MODEL_NAME,
                    device=dev,
                    compute_type=ctype,
                    cpu_threads=cpu_threads
                )
                print(f"[TranscriptionEngine] Modelo '{WHISPER_MODEL_NAME}' cargado en {dev} ({ctype}).")
                break
            except Exception as e:
                print(f"[TranscriptionEngine] Falló carga de '{WHISPER_MODEL_NAME}' en {dev} ({ctype}): {e}")

        # Carga independiente del modelo tiny para subtítulos en vivo (0 MB VRAM por defecto en CPU)
        tiny_compute = "int8_float16" if WHISPER_TINY_DEVICE == "cuda" else "int8"
        try:
            self.tiny_stream_model = WhisperModel(
                "tiny",
                device=WHISPER_TINY_DEVICE,
                compute_type=tiny_compute,
                cpu_threads=min(4, cpu_threads)
            )
        except Exception as e:
            print(f"[TranscriptionEngine] Aviso cargando stream 'tiny' en {WHISPER_TINY_DEVICE}: {e}")
            self.tiny_stream_model = None

    def build_dynamic_prompt(self, speaker_names: Optional[List[str]] = None, custom_glossary: str = "") -> str:
        """
        Construye el initial_prompt inyectando los nombres propios de los participantes
        y las últimas palabras del bloque anterior (Context Carryover).
        """
        parts = ["Sesión formal en español. Transcripción literal precisa con puntuación correcta."]
        if speaker_names:
            parts.append(f"Intervinientes: {', '.join(speaker_names)}.")
        if custom_glossary:
            parts.append(f"Términos clave: {custom_glossary}.")
        if self.last_block_tail_context:
            parts.append(f"Contexto previo: {self.last_block_tail_context}")
        return " ".join(parts)

    def transcribe_live_stream(self, pcm_bytes: bytes, speaker_names: Optional[List[str]] = None) -> str:
        """Transcripción rápida de baja latencia sobre ventana deslizante con escudo anti-ruido."""
        if not pcm_bytes or len(pcm_bytes) < 16000 * 2:
            return ""

        if self.tiny_stream_model is not None:
            try:
                audio_np = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
                if float(np.sqrt(np.mean(audio_np ** 2))) < 0.008:
                    return ""

                prompt = self.build_dynamic_prompt(speaker_names=speaker_names)
                segments, _ = self.tiny_stream_model.transcribe(
                    audio_np,
                    language="es",
                    task="transcribe",
                    beam_size=1,
                    initial_prompt=prompt,
                    no_speech_threshold=WHISPER_NO_SPEECH_THRESHOLD,
                    vad_filter=True
                )
                text = " ".join([seg.text.strip() for seg in segments]).strip()
                return text
            except Exception:
                pass

        return ""

    def transcribe_block(
        self,
        wav_path: Path,
        speaker_names: Optional[List[str]] = None,
        custom_glossary: str = ""
    ) -> List[dict]:
        """
        Transcribe el bloque consolidado con word_timestamps=True, anti-alucinación y
        sugerencias automáticas para palabras con confianza < 0.60.
        """
        words_list = []

        if self.heavy_model is not None:
            try:
                initial_prompt = self.build_dynamic_prompt(speaker_names, custom_glossary)
                segments, _ = self.heavy_model.transcribe(
                    str(wav_path),
                    language="es",
                    task="transcribe",
                    word_timestamps=True,
                    beam_size=5,
                    initial_prompt=initial_prompt,
                    condition_on_previous_text=True,
                    no_speech_threshold=WHISPER_NO_SPEECH_THRESHOLD,
                    log_prob_threshold=WHISPER_LOG_PROB_THRESHOLD,
                    compression_ratio_threshold=WHISPER_COMPRESSION_RATIO_THRESHOLD,
                    vad_filter=True,
                    vad_parameters=dict(min_silence_duration_ms=250, speech_pad_ms=150)
                )

                for segment in segments:
                    if hasattr(segment, "words") and segment.words:
                        for w in segment.words:
                            word_str = w.word.strip()
                            if not word_str:
                                continue
                            conf = round(float(w.probability), 2)
                            is_dubious = conf < CONFIDENCE_WARNING_THRESHOLD
                            words_list.append({
                                "palabra": word_str,
                                "inicio": round(float(w.start), 2),
                                "fin": round(float(w.end), 2),
                                "confianza": conf,
                                "dudosa": is_dubious,
                                "sugerencias": self._generate_phonetic_suggestions(word_str) if is_dubious else []
                            })
                    else:
                        seg_words = segment.text.strip().split()
                        n = len(seg_words)
                        if n > 0:
                            dur = (segment.end - segment.start) / n
                            for i, sw in enumerate(seg_words):
                                words_list.append({
                                    "palabra": sw,
                                    "inicio": round(segment.start + i * dur, 2),
                                    "fin": round(segment.start + (i + 1) * dur, 2),
                                    "confianza": 0.85,
                                    "dudosa": False,
                                    "sugerencias": []
                                })

                # Actualizar Context Carryover con las últimas 25 palabras para el próximo bloque
                if words_list:
                    tail_words = [w["palabra"] for w in words_list[-25:]]
                    self.last_block_tail_context = " ".join(tail_words)

                return words_list
            except Exception:
                words_list = []

        return words_list

    @staticmethod
    def _generate_phonetic_suggestions(word: str) -> List[str]:
        """Genera variantes ortográficas/fonéticas limpias para asistir la corrección forense."""
        clean = word.strip(".,;!?¿¡")
        if not clean:
            return []
        suggestions = [clean.capitalize(), clean.lower()]
        # Correcciones fonéticas frecuentes en español
        replacements = [("s", "c"), ("c", "s"), ("z", "s"), ("b", "v"), ("v", "b"), ("ci", "si")]
        for old, new in replacements:
            if old in clean.lower():
                cand = clean.lower().replace(old, new, 1)
                if cand not in suggestions:
                    suggestions.append(cand)
            if len(suggestions) >= 4:
                break
        return suggestions[:4]
