import numpy as np
from scipy import signal
from typing import Dict, List, Tuple
from backend.config import SAMPLE_RATE

class AudioBleedSeparatorEngine:
    """
    Motor de Mitigación de Audio Bleed (Fuga Acústica Multi-Micrófono) y
    Separación de Habla Solapada (Overlapping Speech Source Separation).
    """
    def __init__(self, sample_rate: int = SAMPLE_RATE):
        self.sample_rate = sample_rate
        self.sepformer_model = None
        self._init_sepformer()

    def _init_sepformer(self):
        """Intenta cargar SpeechBrain SepFormer solo si está en caché local."""
        try:
            # Solo se activa si speechbrain ya está instalado y configurado explícitamente
            import os
            if os.getenv("ENABLE_SEPFORMER", "0") == "1":
                from speechbrain.inference.separation import SepformerSeparation
                self.sepformer_model = SepformerSeparation.from_hparams(
                    source="speechbrain/sepformer-wsj02mix"
                )
        except Exception:
            self.sepformer_model = None

    def gcc_phat(self, sig_a: np.ndarray, sig_b: np.ndarray, max_tau_sec: float = 0.05) -> Tuple[float, float]:
        """
        Generalized Cross-Correlation with Phase Transform (GCC-PHAT).
        Calcula el retardo acústico (delay en segundos) y el coeficiente de fuga (bleed score)
        entre dos micrófonos en la misma sala.
        """
        n = len(sig_a) + len(sig_b)
        if n == 0:
            return 0.0, 0.0

        SIG_A = np.fft.rfft(sig_a, n=n)
        SIG_B = np.fft.rfft(sig_b, n=n)
        R = SIG_A * np.conj(SIG_B)
        cc = np.fft.irfft(R / (np.abs(R) + 1e-10), n=n)

        max_shift = min(int(self.sample_rate * max_tau_sec), n // 2)
        cc = np.concatenate((cc[-max_shift:], cc[:max_shift + 1]))
        shift = int(np.argmax(np.abs(cc))) - max_shift
        tau = shift / float(self.sample_rate)
        peak_corr = float(np.max(np.abs(cc)))

        return round(tau, 5), round(peak_corr, 4)

    def suppress_cross_channel_bleed(
        self,
        primary_audio: np.ndarray,
        reference_audio: np.ndarray,
        suppression_factor: float = 0.75
    ) -> Tuple[np.ndarray, dict]:
        """
        Cancela el Audio Bleed (fuga acústica) cuando dos dispositivos capturan simultáneamente.
        Si el micrófono de referencia tiene mayor energía instantánea y alta correlación GCC-PHAT,
        atenúa espectralmente la voz parásita en el canal primario.
        """
        min_len = min(len(primary_audio), len(reference_audio))
        if min_len < 512:
            return primary_audio, {"bleed_detected": False, "tau_delay_ms": 0.0, "attenuation_db": 0.0}

        prim = primary_audio[:min_len].astype(np.float32)
        ref = reference_audio[:min_len].astype(np.float32)

        tau, corr = self.gcc_phat(prim, ref)
        rms_prim = float(np.sqrt(np.mean(prim ** 2) + 1e-12))
        rms_ref = float(np.sqrt(np.mean(ref ** 2) + 1e-12))

        # Si el canal de referencia domina en energía y hay correlación de fase (fuga acústica)
        bleed_detected = (rms_ref > rms_prim * 1.25) and (corr > 0.12)

        if not bleed_detected:
            return primary_audio, {
                "bleed_detected": False,
                "tau_delay_ms": round(tau * 1000.0, 2),
                "correlation": corr,
                "attenuation_db": 0.0
            }

        # Sustracción espectral cruzada (Cross-Spectral Bleed Cancellation)
        nperseg = 512
        noverlap = 384
        _, _, Z_prim = signal.stft(prim, fs=self.sample_rate, nperseg=nperseg, noverlap=noverlap)
        _, _, Z_ref = signal.stft(ref, fs=self.sample_rate, nperseg=nperseg, noverlap=noverlap)

        mag_prim = np.abs(Z_prim)
        phase_prim = np.angle(Z_prim)
        mag_ref = np.abs(Z_ref)

        # Estimación del factor de transferencia acústica alpha(f)
        alpha = np.mean(mag_prim * mag_ref, axis=1, keepdims=True) / (np.mean(mag_ref ** 2, axis=1, keepdims=True) + 1e-8)
        alpha = np.clip(alpha, 0.0, 0.85)

        mag_clean = np.maximum(0.05 * mag_prim, mag_prim - suppression_factor * alpha * mag_ref)
        Z_clean = mag_clean * np.exp(1j * phase_prim)
        _, clean_sig = signal.istft(Z_clean, fs=self.sample_rate, nperseg=nperseg, noverlap=noverlap)

        clean_sig = clean_sig[:min_len]
        rms_after = float(np.sqrt(np.mean(clean_sig ** 2) + 1e-12))
        atten_db = round(float(20.0 * np.log10((rms_prim + 1e-9) / (rms_after + 1e-9))), 2)

        return clean_sig.astype(np.float32), {
            "bleed_detected": True,
            "tau_delay_ms": round(tau * 1000.0, 2),
            "correlation": corr,
            "attenuation_db": max(0.0, atten_db)
        }

    def separate_overlapped_segment(self, mixed_audio: np.ndarray) -> Tuple[np.ndarray, np.ndarray, dict]:
        """
        Separa un fragmento monocanal con dos locutores hablando simultáneamente (Overlap)
        en dos pistas independientes (Stream A y Stream B) usando Máscaras Tiempo-Frecuencia
        basadas en estructura armónica y bandas de formantes.
        """
        if len(mixed_audio) < 512:
            return mixed_audio, mixed_audio, {"method": "passthrough", "sir_improvement_db": 0.0}

        audio_f = mixed_audio.astype(np.float32)
        if np.max(np.abs(audio_f)) > 1.5:
            audio_f = audio_f / 32768.0

        nperseg = 512
        noverlap = 384
        freqs, _, Zxx = signal.stft(audio_f, fs=self.sample_rate, nperseg=nperseg, noverlap=noverlap)
        mag = np.abs(Zxx)
        phase = np.angle(Zxx)

        # Construcción de máscaras suaves Tiempo-Frecuencia (TF-Soft Masks)
        # Separación por dominancia de formantes graves/medios vs medios/agudos y envolvente temporal
        median_time = signal.medfilt2d(mag, kernel_size=(1, min(7, mag.shape[1] | 1)))
        median_freq = signal.medfilt2d(mag, kernel_size=(min(7, mag.shape[0] | 1), 1))

        # Pesos de distribución frecuencial para desacoplar timbres
        freq_weights_a = np.exp(-((freqs - 450.0) ** 2) / (2.0 * (650.0 ** 2)))[:, None]
        freq_weights_b = np.exp(-((freqs - 1450.0) ** 2) / (2.0 * (1200.0 ** 2)))[:, None]

        score_a = (median_time * freq_weights_a) + 1e-8
        score_b = (median_freq * freq_weights_b) + 1e-8

        mask_a = score_a / (score_a + score_b)
        mask_b = score_b / (score_a + score_b)

        _, stream_a = signal.istft((mag * mask_a) * np.exp(1j * phase), fs=self.sample_rate, nperseg=nperseg, noverlap=noverlap)
        _, stream_b = signal.istft((mag * mask_b) * np.exp(1j * phase), fs=self.sample_rate, nperseg=nperseg, noverlap=noverlap)

        stream_a = stream_a[:len(audio_f)]
        stream_b = stream_b[:len(audio_f)]

        return stream_a.astype(np.float32), stream_b.astype(np.float32), {
            "method": "TF-Harmonic-SoftMask",
            "separated_streams": 2,
            "duration_sec": round(len(audio_f) / self.sample_rate, 2)
        }
