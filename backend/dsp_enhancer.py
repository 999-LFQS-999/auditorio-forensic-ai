import numpy as np
from scipy import signal
from typing import Dict, Tuple
from backend.config import (
    SAMPLE_RATE,
    DSP_BANDPASS_LOW_HZ,
    DSP_BANDPASS_HIGH_HZ,
    DSP_NOISE_REDUCTION_STRENGTH,
    DSP_TARGET_RMS_DBFS
)

class DSPEnhancerEngine:
    """
    Motor de Pre-procesamiento Acústico Forense (DSP).
    Mitiga ruido ambiental estacionario, elimina interferencias fuera de banda vocal,
    aplica control automático de ganancia (AGC) y calcula métricas acústicas forenses (SNR, Pitch F0, RMS).
    """
    def __init__(self, sample_rate: int = SAMPLE_RATE):
        self.sample_rate = sample_rate
        self._init_filters()

    def _init_filters(self):
        nyq = 0.5 * self.sample_rate
        low = max(20.0, DSP_BANDPASS_LOW_HZ) / nyq
        high = min(nyq - 100.0, DSP_BANDPASS_HIGH_HZ) / nyq
        self.sos_bandpass = signal.butter(4, [low, high], btype="bandpass", output="sos")

    def apply_bandpass(self, audio_float: np.ndarray) -> np.ndarray:
        """Aplica filtro Butterworth Pasa-Banda de 4º orden (85Hz - 7600Hz)."""
        if len(audio_float) < 64:
            return audio_float
        return signal.sosfiltfilt(self.sos_bandpass, audio_float).astype(np.float32)

    def apply_spectral_denoising(self, audio_float: np.ndarray, strength: float = DSP_NOISE_REDUCTION_STRENGTH) -> np.ndarray:
        """
        Sustracción Espectral Adaptativa con máscara suave tipo Wiener.
        Estima el piso de ruido ambiental a partir de los frames de menor energía
        y atenúa el ruido estacionario preservando los formantes vocales.
        """
        if len(audio_float) < 1024 or strength <= 0.0:
            return audio_float

        nperseg = 512
        noverlap = 384
        f, t, Zxx = signal.stft(audio_float, fs=self.sample_rate, nperseg=nperseg, noverlap=noverlap)
        mag = np.abs(Zxx)
        phase = np.angle(Zxx)

        if mag.shape[1] < 4:
            return audio_float

        #Energía por frame para identificar el 15% de frames más silenciosos (piso de ruido)
        frame_energy = np.mean(mag ** 2, axis=0)
        num_noise_frames = max(1, int(0.15 * mag.shape[1]))
        quietest_indices = np.argsort(frame_energy)[:num_noise_frames]
        noise_profile = np.mean(mag[:, quietest_indices], axis=1, keepdims=True)

        # Máscara de ganancia espectral suave (Wiener-like) con piso espectral de 0.08
        snr_inst = mag / (noise_profile + 1e-8)
        gain_mask = np.clip(1.0 - strength * (1.0 / (snr_inst + 1e-6)), 0.08, 1.0)

        # Suavizado temporal de la máscara para evitar 'musical noise'
        if gain_mask.shape[1] >= 3:
            kernel = np.array([[0.2, 0.6, 0.2]], dtype=np.float32)
            gain_mask = signal.convolve2d(gain_mask, kernel, mode="same", boundary="symm")

        Zxx_clean = (mag * gain_mask) * np.exp(1j * phase)
        _, clean_audio = signal.istft(Zxx_clean, fs=self.sample_rate, nperseg=nperseg, noverlap=noverlap)

        # Ajustar longitud exacta al original
        if len(clean_audio) > len(audio_float):
            clean_audio = clean_audio[:len(audio_float)]
        elif len(clean_audio) < len(audio_float):
            clean_audio = np.pad(clean_audio, (0, len(audio_float) - len(clean_audio)))

        return clean_audio.astype(np.float32)

    def apply_dynamic_agc(self, audio_float: np.ndarray, target_dbfs: float = DSP_TARGET_RMS_DBFS) -> np.ndarray:
        """
        Control Automático de Ganancia (AGC) con limitador suave hiperbólico.
        Iguala hablantes lejanos sin amplificar el silencio de fondo.
        """
        if len(audio_float) == 0:
            return audio_float

        rms = np.sqrt(np.mean(audio_float ** 2) + 1e-12)
        current_dbfs = 20.0 * np.log10(rms + 1e-12)

        # No amplificar si es puro silencio (< -55 dBFS)
        if current_dbfs < -55.0:
            return audio_float

        gain_db = np.clip(target_dbfs - current_dbfs, -12.0, 18.0)
        linear_gain = 10.0 ** (gain_db / 20.0)
        amplified = audio_float * linear_gain

        # Soft-knee limiter con tanh para prevenir clipping digital
        return np.tanh(amplified).astype(np.float32)

    def process_pcm_bytes(
        self,
        pcm_bytes: bytes,
        enable_bandpass: bool = True,
        enable_denoise: bool = True,
        enable_agc: bool = True
    ) -> Tuple[bytes, dict]:
        """
        Procesa un bloque de bytes PCM16 y devuelve (clean_pcm_bytes, metrics_dict).
        """
        if not pcm_bytes or len(pcm_bytes) < 64:
            return pcm_bytes, self.compute_acoustics(np.zeros(10, dtype=np.float32))

        raw_pcm = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        metrics_before = self.compute_acoustics(raw_pcm)

        processed = raw_pcm
        if enable_bandpass:
            processed = self.apply_bandpass(processed)
        if enable_denoise:
            processed = self.apply_spectral_denoising(processed)
        if enable_agc:
            processed = self.apply_dynamic_agc(processed)

        metrics_after = self.compute_acoustics(processed)
        metrics_after["snr_improvement_db"] = round(
            max(0.0, metrics_after["snr_db"] - metrics_before["snr_db"]), 2
        )
        metrics_after["raw_snr_db"] = metrics_before["snr_db"]

        clean_int16 = np.clip(processed * 32767.0, -32768, 32767).astype(np.int16)
        return clean_int16.tobytes(), metrics_after

    def compute_acoustics(self, audio_float: np.ndarray) -> Dict[str, float]:
        """
        Calcula métricas acústicas forenses:
        - SNR (Signal-to-Noise Ratio en dB)
        - RMS (dBFS)
        - Frecuencia Fundamental F0 (Pitch promedio en Hz)
        - Centroide Espectral (Hz)
        - Tasa de Cruce por Cero (ZCR)
        """
        if len(audio_float) < 320:
            return {
                "snr_db": 0.0,
                "rms_dbfs": -60.0,
                "pitch_f0_hz": 0.0,
                "spectral_centroid_hz": 0.0,
                "zcr": 0.0
            }

        # 1. RMS global en dBFS
        rms_global = float(np.sqrt(np.mean(audio_float ** 2) + 1e-12))
        rms_dbfs = round(float(20.0 * np.log10(rms_global + 1e-12)), 2)

        # 2. Estimación de SNR por distribución de energía en frames de 20ms (320 muestras)
        frame_len = 320
        n_frames = len(audio_float) // frame_len
        if n_frames >= 4:
            frames = audio_float[:n_frames * frame_len].reshape(n_frames, frame_len)
            frame_rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)
            signal_p90 = float(np.percentile(frame_rms, 90))
            noise_p15 = float(np.percentile(frame_rms, 15))
            snr_db = round(float(20.0 * np.log10((signal_p90 + 1e-9) / (noise_p15 + 1e-9))), 2)
            snr_db = float(np.clip(snr_db, 0.0, 48.0))
        else:
            snr_db = 15.0

        # 3. Tasa de Cruce por Cero (ZCR)
        zcr = round(float(np.mean(np.abs(np.diff(np.sign(audio_float)))) / 2.0), 4)

        # 4. Pitch F0 estimado por autocorrelación en ventana activa
        pitch_f0_hz = self._estimate_pitch_f0(audio_float)

        # 5. Centroide espectral
        mag_fft = np.abs(np.fft.rfft(audio_float[:min(len(audio_float), 8000)]))
        freqs = np.fft.rfftfreq(min(len(audio_float), 8000), d=1.0 / self.sample_rate)
        centroid = float(np.sum(freqs * mag_fft) / (np.sum(mag_fft) + 1e-9))

        return {
            "snr_db": snr_db,
            "rms_dbfs": rms_dbfs,
            "pitch_f0_hz": round(pitch_f0_hz, 1),
            "spectral_centroid_hz": round(centroid, 1),
            "zcr": zcr
        }

    def _estimate_pitch_f0(self, audio_float: np.ndarray) -> float:
        """Estima la frecuencia fundamental F0 (80 Hz - 380 Hz) de la voz."""
        slice_len = min(len(audio_float), 4800)
        segment = audio_float[:slice_len]
        if np.max(np.abs(segment)) < 0.01:
            return 0.0

        segment = segment - np.mean(segment)
        corr = np.correlate(segment, segment, mode="full")
        corr = corr[len(corr) // 2:]

        min_lag = int(self.sample_rate / 380.0)  # ~42 muestras
        max_lag = int(self.sample_rate / 80.0)   # ~200 muestras
        if len(corr) <= max_lag:
            return 0.0

        target_corr = corr[min_lag:max_lag]
        if len(target_corr) == 0:
            return 0.0

        best_lag = int(np.argmax(target_corr)) + min_lag
        if corr[0] > 0 and (corr[best_lag] / corr[0]) > 0.15:
            return float(self.sample_rate / best_lag)
        return 0.0
