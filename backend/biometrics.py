import wave
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import numpy as np
from scipy import signal
from scipy.optimize import linear_sum_assignment
from backend.config import (
    AUDITORIO_LAZY_MODELS,
    CUDA_AVAILABLE,
    SIMILARITY_THRESHOLD,
    GUEST_CLUSTER_THRESHOLD,
    HF_TOKEN,
)

class BiometricsEngine:
    """
    Motor Biométrico de Voz Open-Set (Conjunto Abierto) en 512 Dimensiones.
    - Si PyAnnote neuronal está instalado y configurado con HF_TOKEN, usa embeddings neuronales.
    - Extractor Acústico Discriminativo (sin sesgo DC mfcc[0]):
      Combina MFCC[1..24] normalizados (tracto vocal), distribución de Pitch F0 por frames,
      y perfil relativo de formantes (F1/F2/F3) centrados en media cero para máxima separación
      entre distintos locutores (ej. voz masculina vs femenina o timbres distintos).
    """
    def __init__(self, embedding_dim: int = 512):
        self.embedding_dim = embedding_dim
        self.pyannote_model = None
        self._pyannote_checked = False
        self.guest_centroids: Dict[str, Dict[str, np.ndarray]] = {}
        self._mel_filters_cache: Dict[int, np.ndarray] = {}

        # Precalcular matriz DCT-II (40x40) y proyeccion ortogonal QR (512x104) una sola vez
        n_mels = 40
        self._dct_basis = np.cos(
            np.pi * np.arange(n_mels)[:, None] * (np.arange(n_mels) + 0.5) / n_mels
        ).astype(np.float32)
        rng = np.random.RandomState(42)
        proj_matrix = rng.randn(104, self.embedding_dim).astype(np.float32)
        q, _ = np.linalg.qr(proj_matrix.T)
        self._proj_q = q.astype(np.float32)

        if not AUDITORIO_LAZY_MODELS:
            self.ensure_pyannote_loaded()

    def ensure_pyannote_loaded(self):
        if self._pyannote_checked:
            return
        self._pyannote_checked = True
        self._init_pyannote()

    def _get_mel_filters(self, sample_rate: int, n_fft: int = 512, n_mels: int = 40) -> np.ndarray:
        cached = self._mel_filters_cache.get(sample_rate)
        if cached is not None:
            return cached
        n_bins = n_fft // 2 + 1
        mel_filters = np.zeros((n_mels, n_bins), dtype=np.float32)
        low_mel = 2595.0 * np.log10(1.0 + 80.0 / 700.0)
        high_mel = 2595.0 * np.log10(1.0 + 7600.0 / 700.0)
        mel_pts = np.linspace(low_mel, high_mel, n_mels + 2)
        hz_pts = 700.0 * (10.0 ** (mel_pts / 2595.0) - 1.0)
        bin_pts = np.floor((n_fft + 1) * hz_pts / sample_rate).astype(int)
        for m in range(1, n_mels + 1):
            f_m_minus, f_m, f_m_plus = bin_pts[m - 1], bin_pts[m], bin_pts[m + 1]
            for k in range(max(0, f_m_minus), min(n_bins, f_m)):
                if f_m > f_m_minus:
                    mel_filters[m - 1, k] = (k - f_m_minus) / (f_m - f_m_minus)
            for k in range(max(0, f_m), min(n_bins, f_m_plus)):
                if f_m_plus > f_m:
                    mel_filters[m - 1, k] = (f_m_plus - k) / (f_m_plus - f_m)
        self._mel_filters_cache[sample_rate] = mel_filters
        return mel_filters

    def _init_pyannote(self):
        if not HF_TOKEN:
            return
        try:
            from pyannote.audio import Model, Inference
            # Usar wespeaker-voxceleb-resnet34-LM (modelo neuronal de última generación incluido con PyAnnote 3.1)
            for model_id in ["pyannote/wespeaker-voxceleb-resnet34-LM", "pyannote/embedding"]:
                try:
                    try:
                        model = Model.from_pretrained(model_id, token=HF_TOKEN)
                    except TypeError:
                        model = Model.from_pretrained(model_id, use_auth_token=HF_TOKEN)
                    if CUDA_AVAILABLE:
                        try:
                            import torch
                            self.pyannote_model = Inference(model, window="whole", device=torch.device("cuda"))
                        except Exception:
                            self.pyannote_model = Inference(model, window="whole")
                    else:
                        self.pyannote_model = Inference(model, window="whole")
                    break
                except Exception:
                    continue
        except Exception:
            self.pyannote_model = None

    def extract_embedding(self, audio_data: np.ndarray, sample_rate: int = 16000) -> np.ndarray:
        if len(audio_data) < 400:
            vec = np.zeros(self.embedding_dim, dtype=np.float32)
            vec[0] = 1.0
            return vec

        if not self._pyannote_checked and HF_TOKEN:
            self.ensure_pyannote_loaded()

        if self.pyannote_model is not None:
            try:
                import torch
                audio_f = audio_data.astype(np.float32)
                if np.max(np.abs(audio_f)) > 1.5:
                    audio_f = audio_f / 32768.0
                tensor_audio = torch.from_numpy(audio_f).unsqueeze(0)
                embedding = self.pyannote_model({"waveform": tensor_audio, "sample_rate": sample_rate})
                emb_arr = np.array(embedding).flatten().astype(np.float32)
                if len(emb_arr) > 0:
                    norm = np.linalg.norm(emb_arr)
                    return (emb_arr / (norm + 1e-12)).astype(np.float32)
            except Exception:
                pass

        # 1. Normalización y eliminación de silencios (solo frames con voz activa)
        audio = audio_data.astype(np.float32)
        audio = audio - np.mean(audio)
        max_val = np.max(np.abs(audio))
        if max_val < 1e-5:
            vec = np.zeros(self.embedding_dim, dtype=np.float32)
            vec[0] = 1.0
            return vec
        audio = audio / max_val

        # Quedarse únicamente con frames activos de voz (descartar silencios que homogenizan vectores)
        frame_len = 320  # 20ms
        n_frames = len(audio) // frame_len
        if n_frames > 4:
            frames = audio[:n_frames * frame_len].reshape(n_frames, frame_len)
            f_rms = np.sqrt(np.mean(frames ** 2, axis=1))
            active_mask = f_rms > max(0.02, float(np.percentile(f_rms, 35)))
            if np.sum(active_mask) >= 3:
                audio = frames[active_mask].flatten()

        # Pre-énfasis
        audio = np.append(audio[0], audio[1:] - 0.97 * audio[:-1])

        # 2. Espectrograma STFT
        n_fft = 512
        freqs, _, Zxx = signal.stft(audio, fs=sample_rate, nperseg=400, noverlap=240, nfft=n_fft)
        mag_spec = np.abs(Zxx)  # [257, T]
        if mag_spec.shape[1] == 0:
            vec = np.zeros(self.embedding_dim, dtype=np.float32)
            vec[0] = 1.0
            return vec

        # 3. Bancos de filtros Mel cacheados (40 filtros entre 80 Hz y 7600 Hz)
        mel_filters = self._get_mel_filters(sample_rate, n_fft=n_fft, n_mels=40)

        mel_energies = np.dot(mel_filters, mag_spec)
        log_mel = np.log(mel_energies + 1e-6)  # [40, T]

        # Normalizar cada frame respecto a su propia media espectral (invariante a volumen)
        log_mel_norm = log_mel - np.mean(log_mel, axis=0, keepdims=True)

        # 4. DCT precalculada para obtener MFCC y DESCARTAR estrictamente mfcc[0] (DC de energía)
        mfcc_all = np.dot(self._dct_basis, log_mel_norm)
        mfcc = mfcc_all[1:25, :]  # 24 coeficientes puros de timbre/tracto vocal (SIN mfcc[0])

        # Z-Score interno sobre la forma espectral del locutor
        m_mean = np.mean(mfcc, axis=1)
        m_mean = (m_mean - np.mean(m_mean)) / (np.std(m_mean) + 1e-6)

        m_std = np.std(mfcc, axis=1)
        m_std = (m_std - np.mean(m_std)) / (np.std(m_std) + 1e-6)

        # Perfil relativo de energía por sub-bandas de formantes (32 bandas normalizadas a media 0)
        mel_profile = np.mean(log_mel_norm, axis=1)[:32]
        mel_profile = (mel_profile - np.mean(mel_profile)) / (np.std(mel_profile) + 1e-6)

        # 5. Estimación robusta de Pitch F0 por múltiples ventanas (muy discriminativo entre voces)
        pitch_values = self._extract_frame_pitches(audio, sample_rate)
        if pitch_values:
            f0_med = float(np.median(pitch_values))
            f0_p25 = float(np.percentile(pitch_values, 25))
            f0_p75 = float(np.percentile(pitch_values, 75))
        else:
            f0_med, f0_p25, f0_p75 = 160.0, 140.0, 180.0

        # Codificación angular/radial de Pitch F0 centrada en 170 Hz (separa claramente graves vs agudos)
        f0_centered = (f0_med - 170.0) / 55.0
        f0_low_c = (f0_p25 - 155.0) / 55.0
        f0_high_c = (f0_p75 - 185.0) / 55.0

        # Centroide espectral centrado en 1600 Hz
        spec_sum = np.sum(mag_spec, axis=0) + 1e-6
        centroids = np.sum(freqs[:, None] * mag_spec, axis=0) / spec_sum
        sc_centered = (float(np.median(centroids)) - 1600.0) / 700.0

        # Dar peso balanceado al Pitch + Formantes + MFCC[1..24]
        pitch_block = np.array([f0_centered, f0_low_c, f0_high_c, sc_centered] * 6, dtype=np.float32) * 1.4

        raw_vec = np.concatenate([
            m_mean * 1.2,      # 24 dims (tracto vocal puro)
            m_std * 0.6,       # 24 dims (variabilidad vocal)
            mel_profile * 1.2, # 32 dims (perfil relativo de formantes)
            pitch_block        # 24 dims (altura tonal F0 y brillo espectral)
        ])  # Total: 104 dimensiones balanceadas de media ~0

        # Proyección ortogonal determinista precalculada a 512 dimensiones
        embedding_512 = np.dot(self._proj_q, raw_vec)

        norm = np.linalg.norm(embedding_512)
        if norm > 0:
            embedding_512 = embedding_512 / norm

        return embedding_512.astype(np.float32)

    @staticmethod
    def _extract_frame_pitches(audio: np.ndarray, sample_rate: int) -> List[float]:
        """Calcula F0 (80 Hz - 360 Hz) sobre múltiples ventanas de 40ms para estabilidad."""
        win = int(0.040 * sample_rate)  # 640 muestras
        hop = int(0.030 * sample_rate)
        min_lag = int(sample_rate / 360.0)  # 44
        max_lag = int(sample_rate / 80.0)   # 200
        pitches = []

        for start in range(0, min(len(audio) - win, sample_rate * 8), hop):
            seg = audio[start:start + win]
            if np.sqrt(np.mean(seg ** 2)) < 0.025:
                continue
            seg = seg - np.mean(seg)
            corr = np.correlate(seg, seg, mode="full")
            corr = corr[len(corr) // 2:]
            if len(corr) <= max_lag or corr[0] <= 1e-6:
                continue
            target = corr[min_lag:max_lag]
            best_lag = int(np.argmax(target)) + min_lag
            if (corr[best_lag] / corr[0]) > 0.25:
                pitches.append(float(sample_rate / best_lag))
        return pitches

    def extract_embedding_from_wav(self, wav_path: Path) -> np.ndarray:
        with wave.open(str(wav_path), "rb") as wf:
            n_channels = wf.getnchannels()
            sample_rate = wf.getframerate()
            frames = wf.readframes(wf.getnframes())
            data = np.frombuffer(frames, dtype=np.int16)
            if n_channels > 1:
                data = data[::n_channels]
        return self.extract_embedding(data, sample_rate)

    @staticmethod
    def cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
        if len(vec_a) != len(vec_b):
            return 0.0
        dot_product = float(np.dot(vec_a, vec_b))
        norm_a = float(np.linalg.norm(vec_a))
        norm_b = float(np.linalg.norm(vec_b))
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot_product / (norm_a * norm_b)

    def match_speaker(
        self,
        segment_embedding: np.ndarray,
        enrolled_profiles: Dict[str, List[float]],
        threshold: float = 0.55,
        guest_counter: int = 1,
        session_id: str = "default"
    ) -> Tuple[str, float, bool]:
        """
        Compara contra perfiles registrados (umbral calibrado a 0.55 para embeddings centrados de media 0)
        y contra centroides dinámicos de Invitados (Open-Set Persistent Clustering).
        """
        best_score = -1.0
        best_speaker = None

        for name, emb_list in enrolled_profiles.items():
            profile_vec = np.array(emb_list, dtype=np.float32)
            sim = self.cosine_similarity(segment_embedding, profile_vec)
            if sim > best_score:
                best_score = sim
                best_speaker = name

        if best_speaker is not None and best_score >= threshold:
            return best_speaker, round(float(best_score), 4), True

        if session_id not in self.guest_centroids:
            self.guest_centroids[session_id] = {}

        session_guests = self.guest_centroids[session_id]
        best_guest_score = -1.0
        best_guest_name = None

        for g_name, g_vec in session_guests.items():
            sim_g = self.cosine_similarity(segment_embedding, g_vec)
            if sim_g > best_guest_score:
                best_guest_score = sim_g
                best_guest_name = g_name

        if best_guest_name is not None and best_guest_score >= 0.50:
            updated = 0.80 * session_guests[best_guest_name] + 0.20 * segment_embedding
            norm_u = np.linalg.norm(updated)
            if norm_u > 0:
                session_guests[best_guest_name] = (updated / norm_u).astype(np.float32)
            return best_guest_name, round(float(best_guest_score), 4), False

        new_guest_idx = max(guest_counter, len(session_guests) + 1)
        new_guest_name = f"Invitado {new_guest_idx}"
        while new_guest_name in session_guests:
            new_guest_idx += 1
            new_guest_name = f"Invitado {new_guest_idx}"

        session_guests[new_guest_name] = segment_embedding.copy()
        return new_guest_name, round(float(max(0.0, best_score)), 4), False

    def extract_multiwindow_embedding(
        self,
        audio_data: np.ndarray,
        sample_rate: int = 16000,
        max_windows: int = 5,
        window_sec: float = 4.0
    ) -> np.ndarray:
        """
        Extrae un centroide biométrico robusto evaluando múltiples ventanas de máxima energía
        vocal a lo largo de la pista del locutor, reduciendo el impacto de ruidos puntuales.
        """
        win_samples = int(window_sec * sample_rate)
        if len(audio_data) <= int(win_samples * 1.25):
            return self.extract_embedding(audio_data, sample_rate)

        audio_f = audio_data.astype(np.float32)
        if np.max(np.abs(audio_f)) > 1.5:
            audio_f = audio_f / 32768.0

        windows = []
        for start in range(0, len(audio_f) - win_samples + 1, win_samples):
            chunk = audio_f[start:start + win_samples]
            rms = float(np.sqrt(np.mean(chunk ** 2) + 1e-12))
            windows.append((rms, audio_data[start:start + win_samples]))

        if not windows:
            return self.extract_embedding(audio_data, sample_rate)

        max_rms = max(w[0] for w in windows)
        active_windows = [w for w in windows if w[0] >= max(0.008, max_rms * 0.20)]
        if not active_windows:
            active_windows = windows

        active_windows.sort(key=lambda x: x[0], reverse=True)
        selected = active_windows[:max_windows]

        embeddings = []
        for _, chunk_raw in selected:
            emb = self.extract_embedding(chunk_raw, sample_rate)
            if not embeddings or len(emb) == len(embeddings[0]):
                embeddings.append(emb)

        if not embeddings:
            return self.extract_embedding(audio_data, sample_rate)

        centroid = np.mean(np.stack(embeddings, axis=0), axis=0).astype(np.float32)
        norm = np.linalg.norm(centroid)
        if norm > 0:
            centroid = centroid / norm
        return centroid

    def match_clusters_hungarian(
        self,
        cluster_embeddings: Dict[str, np.ndarray],
        enrolled_profiles: Dict[str, List[float]],
        threshold: float = SIMILARITY_THRESHOLD,
        guest_counter: int = 1,
        session_id: str = "default"
    ) -> Dict[str, dict]:
        """
        Resuelve la asignación óptima global entre todos los clusters detectados y todos los
        perfiles registrados usando el Algoritmo Húngaro (linear_sum_assignment), evitando
        colisiones voraces donde un cluster largo secuestre el perfil de otro locutor.
        """
        results: Dict[str, dict] = {}
        cluster_ids = list(cluster_embeddings.keys())
        profile_names = list(enrolled_profiles.keys())

        if not cluster_ids:
            return results

        # Calcular matriz de similitud completa C x P y guardar candidatos por cluster
        candidates_map: Dict[str, Dict[str, float]] = {}
        sim_matrix = np.zeros((len(cluster_ids), len(profile_names)), dtype=np.float32)

        for i, cid in enumerate(cluster_ids):
            c_emb = cluster_embeddings[cid]
            cand_scores = {}
            for j, pname in enumerate(profile_names):
                p_vec = np.array(enrolled_profiles[pname], dtype=np.float32)
                sim = self.cosine_similarity(c_emb, p_vec)
                sim_matrix[i, j] = sim
                cand_scores[pname] = round(float(sim), 4)
            # Ordenar de mayor a menor similitud para transparencia forense
            candidates_map[cid] = dict(sorted(cand_scores.items(), key=lambda kv: kv[1], reverse=True))

        assigned_clusters = set()
        if profile_names:
            row_ind, col_ind = linear_sum_assignment(-sim_matrix)
            for r, c in zip(row_ind, col_ind):
                score = float(sim_matrix[r, c])
                if score >= threshold:
                    cid = cluster_ids[r]
                    pname = profile_names[c]
                    assigned_clusters.add(cid)
                    results[cid] = {
                        "locutor": pname,
                        "similitud": round(score, 4),
                        "es_implicado": True,
                        "candidatos_similitud": candidates_map[cid]
                    }

        # Los clusters no asignados a perfiles registrados pasan al conjunto abierto (Open-Set)
        curr_guest_counter = guest_counter
        for cid in cluster_ids:
            if cid in assigned_clusters:
                continue
            c_emb = cluster_embeddings[cid]
            guest_name, guest_score, _ = self.match_speaker(
                c_emb,
                enrolled_profiles={},
                threshold=threshold,
                guest_counter=curr_guest_counter,
                session_id=session_id
            )
            if guest_name.startswith("Invitado"):
                try:
                    curr_guest_counter = max(curr_guest_counter, int(guest_name.split()[-1]) + 1)
                except Exception:
                    curr_guest_counter += 1

            best_enrolled = max(candidates_map[cid].values()) if candidates_map[cid] else 0.0
            results[cid] = {
                "locutor": guest_name,
                "similitud": round(float(guest_score if guest_score > 0 else best_enrolled), 4),
                "es_implicado": False,
                "candidatos_similitud": candidates_map[cid]
            }

        return results
