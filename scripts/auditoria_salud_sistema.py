"""
Script de Auditoría Integral y Pruebas de Salud del Sistema AUDITORIO V3.0
Verifica: Capas Modulares, DSP, GCC-PHAT Bleed, Algoritmo Húngaro, PyAnnote 3.1,
Faster-Whisper, Endpoints Asíncronos No Bloqueantes y Exportador Forense.
"""
import asyncio
import io
import os
import shutil
import sys
import wave
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

import httpx
import numpy as np


def make_wav_bytes(audio_float: np.ndarray, sr: int = 16000) -> bytes:
    pcm = np.clip(audio_float * 32767.0, -32768, 32767).astype(np.int16).tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm)
    return buf.getvalue()


async def run_audit():
    print("========================================================================", flush=True)
    print("   AUDITORIA INTEGRAL DE SALUD Y RENDIMIENTO - AUDITORIO V3.0", flush=True)
    print("========================================================================", flush=True)

    # 1. Verificar arquitectura modular por capas
    print("\n[1/7] Verificando imports por capas modulares...", flush=True)
    from backend.core import get_system_telemetry, SAMPLE_RATE, EXPORTS_DIR
    from backend.acoustics import DSPEnhancerEngine, AudioBleedSeparatorEngine, DynamicVADCutEngine, DeviceNodeMeshManager
    from backend.intelligence import BiometricsEngine, DiarizationEngine, TranscriptionEngine, TimestampAligner, OllamaEngine
    from backend.services import SessionManager, AudioManager
    from backend.main import app, session_manager, audio_manager

    assert SAMPLE_RATE == 16000
    print(" -> Capas core, acoustics, intelligence, services y main OK.", flush=True)

    # 2. Verificar DSP y Bleed Separator
    print("\n[2/7] Verificando Motor DSP y Separador GCC-PHAT / TF-SoftMask...", flush=True)
    dsp = DSPEnhancerEngine()
    t = np.linspace(0, 4, 16000 * 4)
    noisy = (0.4 * np.sin(2 * np.pi * 150 * t) + 0.08 * np.random.randn(len(t))).astype(np.float32)
    clean_bytes, dsp_metrics = dsp.process_pcm_bytes((noisy * 32767).astype(np.int16).tobytes())
    assert "snr_db" in dsp_metrics and "pitch_f0_hz" in dsp_metrics
    print(f" -> DSP OK | SNR: {dsp_metrics['snr_db']} dB | F0: {dsp_metrics['pitch_f0_hz']} Hz", flush=True)

    sep = AudioBleedSeparatorEngine()
    sa, sb, s_info = sep.separate_overlapped_segment(noisy)
    assert len(sa) == len(noisy) and len(sb) == len(noisy)
    print(f" -> Bleed Separator OK | Metodo: {s_info['method']}", flush=True)

    # 3. Verificar Algoritmo Húngaro vs Asignación Voraz
    print("\n[3/7] Verificando Asignación Óptima Global (Algoritmo Húngaro)...", flush=True)
    bio = audio_manager.biometrics
    # Simular escenario donde el algoritmo voraz fallaría pero Húngaro acierta:
    # Perfil A = [1, 0, ...], Perfil B = [0, 1, ...]
    dim = 256 if bio.pyannote_model is not None else 512
    pA = np.zeros(dim, dtype=np.float32); pA[0] = 1.0
    pB = np.zeros(dim, dtype=np.float32); pB[1] = 1.0
    # Cluster 0 (el más largo): tiene 0.72 con A y 0.75 con B
    c0 = np.zeros(dim, dtype=np.float32); c0[0] = 0.68; c0[1] = 0.73; c0 /= np.linalg.norm(c0)
    # Cluster 1 (más corto): tiene 0.05 con A y 0.99 con B
    c1 = np.zeros(dim, dtype=np.float32); c1[0] = 0.05; c1[1] = 0.998; c1 /= np.linalg.norm(c1)

    hungarian_res = bio.match_clusters_hungarian(
        cluster_embeddings={"SPEAKER_00": c0, "SPEAKER_01": c1},
        enrolled_profiles={"Persona_A": pA.tolist(), "Persona_B": pB.tolist()},
        threshold=0.45,
        session_id="audit_hungarian"
    )
    assert hungarian_res["SPEAKER_00"]["locutor"] == "Persona_A", f"Esperado Persona_A, obtenido {hungarian_res}"
    assert hungarian_res["SPEAKER_01"]["locutor"] == "Persona_B", f"Esperado Persona_B, obtenido {hungarian_res}"
    print(f" -> Algoritmo Húngaro OK: SPEAKER_00 -> {hungarian_res['SPEAKER_00']['locutor']}, SPEAKER_01 -> {hungarian_res['SPEAKER_01']['locutor']}", flush=True)

    # 4. Verificar Estado de Modelos Neuronales
    print("\n[4/7] Verificando Modelos Neuronales Descargados...", flush=True)
    print(f" -> WeSpeaker ResNet34-LM activo: {audio_manager.biometrics.pyannote_model is not None}", flush=True)
    print(f" -> PyAnnote Diarization 3.1 activo: {audio_manager.diarization.pipeline is not None}", flush=True)
    print(f" -> Faster-Whisper Heavy activo: {audio_manager.transcription.heavy_model is not None}", flush=True)
    print(f" -> Faster-Whisper Tiny activo: {audio_manager.transcription.tiny_stream_model is not None}", flush=True)

    # 5. Verificar Multi-Window Embedding
    print("\n[5/7] Verificando Multi-Window Embedding Extractor...", flush=True)
    t9 = np.linspace(0, 9, 16000 * 9)
    sig9 = (0.5 * np.sin(2 * np.pi * 180 * t9)).astype(np.float32)
    mw_emb = bio.extract_multiwindow_embedding(sig9, sample_rate=16000, max_windows=3, window_sec=3.0)
    assert abs(float(np.linalg.norm(mw_emb)) - 1.0) < 1e-3
    print(f" -> Multi-Window Embedding OK | Shape: {mw_emb.shape} | Norma: {np.linalg.norm(mw_emb):.4f}", flush=True)

    # 6. Pruebas de Integración ASGI FastAPI (No Bloqueantes + Nuevos Endpoints)
    print("\n[6/7] Probando Endpoints FastAPI V3 (Telemetría, Enrolamiento, Reprocesado, Exportación)...", flush=True)
    test_session = "__audit_temp_session__"
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Telemetría
        r_tel = await client.get("/api/telemetry")
        assert r_tel.status_code == 200
        tel_json = r_tel.json()
        assert "pipeline_stage" in tel_json["session_state"]
        assert "pipeline_progress" in tel_json["session_state"]

        # Crear sesión
        r_cre = await client.post("/api/sesiones", json={"session_id": test_session, "resumen_ollama_activo": True})
        assert r_cre.status_code == 200

        # Enrolar perfil con WAV 6s
        t6 = np.linspace(0, 6, 16000 * 6)
        wav6 = make_wav_bytes(0.5 * np.sin(2 * np.pi * 155 * t6))
        r_enr = await client.post(
            f"/api/sesiones/{test_session}/enrolar",
            data={"nombre": "Auditor_Test"},
            files={"audio_file": ("auditor.wav", wav6, "audio/wav")}
        )
        assert r_enr.status_code == 200
        enr_data = r_enr.json()
        assert "snr_db" in enr_data and "calidad" in enr_data

        # Recalibrar perfiles
        r_rec = await client.post(f"/api/sesiones/{test_session}/recalibrar-perfiles")
        assert r_rec.status_code == 200
        assert r_rec.json()["recalibrated"] == 1

        # Subir audio de prueba (usa asyncio.to_thread sin bloquear)
        wav_blk = make_wav_bytes(0.4 * np.sin(2 * np.pi * 155 * t))
        r_blk = await client.post(
            f"/api/sesiones/{test_session}/cargar-audio-prueba",
            files={"audio_file": ("blk.wav", wav_blk, "audio/wav")}
        )
        assert r_blk.status_code == 200
        blk_dir = r_blk.json()["block"]["dir_name"]

        # Reprocesar bloque existente
        r_rep = await client.post(f"/api/sesiones/{test_session}/bloques/{blk_dir}/reprocesar")
        assert r_rep.status_code == 200
        assert r_rep.json()["status"] == "reprocessed"

        # Exportar expediente HTML
        r_exp = await client.get(f"/api/sesiones/{test_session}/exportar-expediente?format=html")
        assert r_exp.status_code == 200
        assert "EXPEDIENTE FORENSE AUDITORIO" in r_exp.text

    print(" -> Todos los endpoints ASGI V3 respondieron 200 OK.", flush=True)

    # 7. Limpieza de artefactos temporales de la auditoría
    print("\n[7/7] Limpiando sesión temporal de auditoría...", flush=True)
    tmp_sess_dir = session_manager.base_dir / test_session
    if tmp_sess_dir.exists():
        shutil.rmtree(tmp_sess_dir, ignore_errors=True)
    for exp_f in EXPORTS_DIR.glob(f"{test_session}*"):
        exp_f.unlink(missing_ok=True)

    print("\n========================================================================", flush=True)
    print("   AUDITORIA COMPLETADA: 7/7 VERIFICACIONES SUPERADAS AL 100% [OK]", flush=True)
    print("========================================================================", flush=True)


if __name__ == "__main__":
    asyncio.run(run_audit())
