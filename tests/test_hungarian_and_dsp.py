"""Pruebas unitarias rápidas para Algoritmo Húngaro y Motor DSP."""
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import numpy as np
from backend.acoustics import DSPEnhancerEngine, AudioBleedSeparatorEngine
from backend.intelligence import BiometricsEngine


def test_dsp_and_bleed():
    dsp = DSPEnhancerEngine(16000)
    t = np.linspace(0, 2, 32000)
    sig = (0.3 * np.sin(2 * np.pi * 160 * t) + 0.05 * np.random.randn(len(t))).astype(np.float32)
    clean_b, metrics = dsp.process_pcm_bytes((sig * 32767).astype(np.int16).tobytes())
    assert len(clean_b) > 0
    assert metrics["snr_db"] >= 0.0

    sep = AudioBleedSeparatorEngine(16000)
    sa, sb, info = sep.separate_overlapped_segment(sig)
    assert len(sa) == len(sig)
    assert info["separated_streams"] == 2


def test_hungarian_assignment():
    bio = BiometricsEngine()
    dim = 256 if bio.pyannote_model is not None else 512
    a = np.zeros(dim, dtype=np.float32); a[0] = 1.0
    b = np.zeros(dim, dtype=np.float32); b[1] = 1.0
    c0 = np.zeros(dim, dtype=np.float32); c0[0] = 0.70; c0[1] = 0.714; c0 /= np.linalg.norm(c0)
    c1 = np.zeros(dim, dtype=np.float32); c1[0] = 0.02; c1[1] = 0.999; c1 /= np.linalg.norm(c1)

    res = bio.match_clusters_hungarian(
        {"C0": c0, "C1": c1},
        {"A": a.tolist(), "B": b.tolist()},
        threshold=0.45,
        session_id="unit_test"
    )
    assert res["C0"]["locutor"] == "A"
    assert res["C1"]["locutor"] == "B"


if __name__ == "__main__":
    test_dsp_and_bleed()
    test_hungarian_assignment()
    print("Unit tests OK!")
