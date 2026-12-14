from pathlib import Path
import numpy as np
import torch
from typing import List, Tuple
from backend.config import AUDITORIO_LAZY_MODELS


class DynamicVADCutEngine:
    """
    Motor Dual de Detección de Actividad de Voz (Silero-VAD + Energía RMS/ZCR Adaptativa):
    1. Macro-Corte Dinámico (540s - 660s) activado solo ante pausas naturales (> 1.2s).
    2. Micro-VAD de Alta Resolución (frames de 20ms) para capturar interrupciones rápidas (< 0.5s).
    """
    def __init__(self, sample_rate: int = 16000):
        self.sample_rate = sample_rate
        self.silero_model = None
        self._silero_checked = False
        if not AUDITORIO_LAZY_MODELS:
            self._init_silero()

    def _init_silero(self):
        if self._silero_checked:
            return
        self._silero_checked = True
        try:
            hub_dir = Path(torch.hub.get_dir())
            silero_cache = hub_dir / "snakers4_silero-vad_master"
            if silero_cache.exists():
                model, _ = torch.hub.load(
                    repo_or_dir=str(silero_cache),
                    model="silero_vad",
                    source="local",
                    trust_repo=True
                )
                self.silero_model = model
                self.silero_model.eval()
        except Exception:
            self.silero_model = None

    def calculate_trailing_silence_duration(self, audio_chunk_bytes: bytes, window_seconds: float = 4.0) -> float:
        if not audio_chunk_bytes:
            return 0.0

        pcm_data = np.frombuffer(audio_chunk_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        max_samples = int(window_seconds * self.sample_rate)
        if len(pcm_data) > max_samples:
            pcm_data = pcm_data[-max_samples:]

        if len(pcm_data) == 0:
            return 0.0

        if not self._silero_checked and not AUDITORIO_LAZY_MODELS:
            self._init_silero()

        if self.silero_model is not None:
            try:
                tensor_audio = torch.from_numpy(pcm_data)
                window_size_samples = 512
                speech_probs = []
                for i in range(0, len(tensor_audio) - window_size_samples + 1, window_size_samples):
                    chunk = tensor_audio[i:i + window_size_samples]
                    prob = self.silero_model(chunk, self.sample_rate).item()
                    speech_probs.append(prob)

                if speech_probs:
                    consecutive_silence_frames = 0
                    for prob in reversed(speech_probs):
                        if prob < 0.40:
                            consecutive_silence_frames += 1
                        else:
                            break
                    return float((consecutive_silence_frames * window_size_samples) / self.sample_rate)
            except Exception:
                pass

        # VAD Estadístico Adaptativo por Energía RMS y ZCR
        frame_size = 320  # 20ms a 16kHz
        num_frames = len(pcm_data) // frame_size
        if num_frames == 0:
            return 0.0

        frames = pcm_data[:num_frames * frame_size].reshape(num_frames, frame_size)
        rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)
        noise_floor = float(np.percentile(rms, 20)) if num_frames > 10 else 0.008
        silence_threshold = max(0.010, min(0.035, noise_floor * 1.8))

        is_silence = rms < silence_threshold
        consecutive_silence_frames = 0
        for silent in reversed(is_silence):
            if silent:
                consecutive_silence_frames += 1
            else:
                break

        return float((consecutive_silence_frames * frame_size) / self.sample_rate)

    def detect_speech_regions(
        self,
        audio_float: np.ndarray,
        min_speech_sec: float = 0.25,
        min_silence_gap_sec: float = 0.18
    ) -> List[dict]:
        """
        Detecta regiones activas de voz con resolución de 20ms, capturando tanto
        intervenciones largas como interrupciones rápidas (0.25s - 1.0s).
        """
        if len(audio_float) < 320:
            return []

        if np.max(np.abs(audio_float)) > 1.5:
            audio_float = audio_float / 32768.0

        frame_size = 320  # 20ms
        frame_sec = frame_size / float(self.sample_rate)
        num_frames = len(audio_float) // frame_size
        frames = audio_float[:num_frames * frame_size].reshape(num_frames, frame_size)

        rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)
        p20 = float(np.percentile(rms, 20))
        p85 = float(np.percentile(rms, 85))
        thresh = max(0.011, p20 + 0.18 * (p85 - p20))

        active = rms >= thresh

        # Rellenar micro-pausas menores a min_silence_gap_sec
        max_gap_frames = max(1, int(min_silence_gap_sec / frame_sec))
        regions = []
        in_speech = False
        start_f = 0
        silence_run = 0

        for i, is_act in enumerate(active):
            if is_act:
                if not in_speech:
                    in_speech = True
                    start_f = i
                silence_run = 0
            else:
                if in_speech:
                    silence_run += 1
                    if silence_run >= max_gap_frames:
                        end_f = i - silence_run + 1
                        dur = (end_f - start_f) * frame_sec
                        if dur >= min_speech_sec:
                            regions.append({
                                "inicio": round(start_f * frame_sec, 2),
                                "fin": round(end_f * frame_sec, 2),
                                "duracion": round(dur, 2),
                                "es_interrupcion_rapida": dur < 1.1
                            })
                        in_speech = False
                        silence_run = 0

        if in_speech:
            end_f = num_frames
            dur = (end_f - start_f) * frame_sec
            if dur >= min_speech_sec:
                regions.append({
                    "inicio": round(start_f * frame_sec, 2),
                    "fin": round(end_f * frame_sec, 2),
                    "duracion": round(dur, 2),
                    "es_interrupcion_rapida": dur < 1.1
                })

        return regions

    def evaluate_cut_fast(
        self,
        total_bytes_len: int,
        tail_bytes: bytes,
        min_seconds: float = 540.0,
        max_seconds: float = 660.0,
        silence_trigger_seconds: float = 1.2
    ) -> Tuple[bool, str]:
        """Evalúa corte dinámico VAD usando solo la longitud total y la cola de 4s (evita copiar el buffer entero)."""
        total_samples = total_bytes_len // 2
        current_duration = total_samples / self.sample_rate

        if current_duration < min_seconds:
            return False, f"Acumulando ({current_duration:.1f}s / {min_seconds:.0f}s mín)"

        trailing_silence = self.calculate_trailing_silence_duration(tail_bytes, window_seconds=4.0)

        if min_seconds <= current_duration <= max_seconds:
            if trailing_silence >= silence_trigger_seconds:
                return True, f"Corte VAD dinámico activado ({current_duration:.1f}s, silencio={trailing_silence:.2f}s >= {silence_trigger_seconds}s)"
            return False, f"Ventana de corte ({current_duration:.1f}s), esperando pausa natural (silencio={trailing_silence:.2f}s < {silence_trigger_seconds}s)"

        return True, f"Corte por límite superior de bloque ({current_duration:.1f}s >= {max_seconds:.0f}s)"

    def evaluate_cut(
        self,
        current_audio_bytes: bytes,
        min_seconds: float = 540.0,
        max_seconds: float = 660.0,
        silence_trigger_seconds: float = 1.2
    ) -> Tuple[bool, str]:
        tail_bytes = current_audio_bytes[-int(4.0 * self.sample_rate * 2):]
        return self.evaluate_cut_fast(
            total_bytes_len=len(current_audio_bytes),
            tail_bytes=tail_bytes,
            min_seconds=min_seconds,
            max_seconds=max_seconds,
            silence_trigger_seconds=silence_trigger_seconds
        )
