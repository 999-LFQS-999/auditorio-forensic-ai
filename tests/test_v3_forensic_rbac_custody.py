"""Pruebas integrales v3.0: RBAC JWT, Cadena de Custodia SHA-256, Cola Persistente, Bootstrap Hardware y RAG."""

import contextlib
import json
import os
import sqlite3
import sys
import tempfile
import wave
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("AUDITORIO_SKIP_CUDA_PROBE", "1")
os.environ.setdefault("AUDITORIO_LAZY_MODELS", "1")
os.environ.setdefault("AUDITORIO_EMBED_WORKER", "0")

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api_v3 import create_v3_router
from backend.custody_store import CustodyStore
from backend.job_worker import PersistentJobWorker
from backend.llm_ollama import OllamaEngine
from backend.model_bootstrap import (
    prepare_and_bootstrap,
    select_recommended_stack,
    verify_models_and_environment,
)
from backend.session_manager import SessionManager


class _DummyAudioManager:
    def __init__(self, session_manager: SessionManager):
        self.session_manager = session_manager
        self.current_block_num = 1
        self.is_recording = False
        self.active_session_id = None
        self.llm = OllamaEngine(host="http://127.0.0.1:59999")
        self.vram_flushed = False

    def start_recording(self, session_id: str):
        self.active_session_id = session_id
        self.is_recording = True

    def stop_recording(self):
        self.is_recording = False
        return None

    def release_gpu_memory(self):
        self.vram_flushed = True


def _seed_block(session_dir: Path, block_dir_name: str = "bloque_01_00m_01m"):
    b_dir = session_dir / block_dir_name
    b_dir.mkdir(parents=True, exist_ok=True)
    with wave.open(str(b_dir / "audio.wav"), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x01\x00" * 1600)
    datos = {
        "bloque": 1,
        "inicio_ms": 0,
        "fin_ms": 12000,
        "transcripcion": [
            {
                "locutor": "Invitado 1",
                "inicio": 4.0,
                "fin": 9.5,
                "texto_segmento": "Se presenta objeción formal al dictamen pericial.",
                "palabras": [
                    {"palabra": "Se", "confianza": 0.96, "dudosa": False},
                    {"palabra": "presenta", "confianza": 0.94, "dudosa": False},
                    {"palabra": "objeción", "confianza": 0.51, "dudosa": True},
                    {"palabra": "formal", "confianza": 0.92, "dudosa": False},
                    {"palabra": "al", "confianza": 0.97, "dudosa": False},
                    {"palabra": "dictamen", "confianza": 0.89, "dudosa": False},
                    {"palabra": "pericial.", "confianza": 0.91, "dudosa": False},
                ],
            }
        ],
    }
    with open(b_dir / "datos.json", "w", encoding="utf-8") as f:
        json.dump(datos, f, indent=2, ensure_ascii=False)
    (b_dir / "resumen.md").write_text("# Acta Bloque 1\nObjeción registrada.", encoding="utf-8")


def _make_env(tmp_root: Path):
    data_dir = tmp_root / "sessions"
    db_path = tmp_root / "custody.db"
    sm = SessionManager(base_dir=data_dir)
    am = _DummyAudioManager(sm)
    store = CustodyStore(db_path=db_path)
    test_app = FastAPI()
    test_app.include_router(create_v3_router(store=store, session_manager=sm, audio_manager=am))
    client = TestClient(test_app)
    worker = PersistentJobWorker(store=store, session_manager=sm, audio_manager=am)
    return client, store, sm, am, worker


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v3/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_rbac_custody_seal_verify_and_audit_chain():
    with tempfile.TemporaryDirectory() as tmp:
        client, store, sm, _am, _worker = _make_env(Path(tmp))

        # 401 sin token
        assert client.get("/api/v3/sessions").status_code == 401

        tok_admin = _login(client, "director@auditorio.local", "Director2026!")
        tok_operador = _login(client, "operador@auditorio.local", "Operador2026!")
        tok_secretario = _login(client, "secretario@auditorio.local", "Secretario2026!")
        tok_auditor = _login(client, "auditor@auditorio.local", "Auditor2026!")

        h_admin = {"Authorization": f"Bearer {tok_admin}"}
        h_op = {"Authorization": f"Bearer {tok_operador}"}
        h_sec = {"Authorization": f"Bearer {tok_secretario}"}
        h_aud = {"Authorization": f"Bearer {tok_auditor}"}

        # Operador crea sesión; Auditor y Secretario NO pueden crear sesiones (403)
        assert client.post("/api/v3/sessions", json={"session_id": "Aud_Denied"}, headers=h_aud).status_code == 403
        assert client.post("/api/v3/sessions", json={"session_id": "Aud_Denied"}, headers=h_sec).status_code == 403

        r_create = client.post(
            "/api/v3/sessions",
            json={"session_id": "Exp_2026_001", "title": "Audiencia Preliminar", "case_code": "CASE-001"},
            headers=h_op,
        )
        assert r_create.status_code == 200
        _seed_block(sm.get_session_dir("Exp_2026_001"))

        # Operador NO puede editar palabra ni sellar expediente (403)
        assert (
            client.post(
                "/api/v3/sessions/Exp_2026_001/blocks/bloque_01_00m_01m/edit-word",
                json={"segment_index": 0, "word_index": 2, "new_text": "objeción"},
                headers=h_op,
            ).status_code
            == 403
        )
        assert client.post("/api/v3/sessions/Exp_2026_001/seal", headers=h_op).status_code == 403

        # Secretario SÍ corrige palabra dudosa, renombra hablante y sella el acta
        r_edit = client.post(
            "/api/v3/sessions/Exp_2026_001/blocks/bloque_01_00m_01m/edit-word",
            json={"segment_index": 0, "word_index": 2, "new_text": "objeción"},
            headers=h_sec,
        )
        assert r_edit.status_code == 200
        r_ren = client.post(
            "/api/v3/sessions/Exp_2026_001/speakers/rename",
            json={"old_name": "Invitado 1", "new_name": "Dra. Elena Paredes"},
            headers=h_sec,
        )
        assert r_ren.status_code == 200

        r_seal = client.post("/api/v3/sessions/Exp_2026_001/seal", headers=h_sec)
        assert r_seal.status_code == 200
        seal_data = r_seal.json()
        assert seal_data["status"] == "SELLADA"
        assert seal_data["seal_code"].startswith("AUD-")
        assert len(seal_data["dossier_sha256"]) == 64

        # Inmutabilidad post-sellado: editar o renombrar devuelve 409 Conflict
        assert (
            client.post(
                "/api/v3/sessions/Exp_2026_001/blocks/bloque_01_00m_01m/edit-word",
                json={"segment_index": 0, "word_index": 2, "new_text": "manipulado"},
                headers=h_sec,
            ).status_code
            == 409
        )

        # Verificador público (SIN token) confirma código y oculta transcripción privada
        r_pub = client.get(f"/api/v3/verify/{seal_data['seal_code']}")
        assert r_pub.status_code == 200
        pub_json = r_pub.json()
        assert pub_json["verified"] is True
        assert pub_json["dossier_sha256"] == seal_data["dossier_sha256"]
        assert "transcripcion" not in json.dumps(pub_json)

        # Verificación de integridad de payload (detecta hash alterado)
        r_tamper = client.post(
            "/api/v3/verify/payload",
            json={"seal_code_or_hash": seal_data["seal_code"], "dossier_sha256": "0" * 64},
        )
        assert r_tamper.status_code == 200
        assert r_tamper.json()["integrity_match"] is False

        # Auditor consulta RAG con tildes normalizadas ("objecion" -> "objeción") y es solo lectura
        r_rag = client.post(
            "/api/v3/sessions/Exp_2026_001/rag",
            json={"question": "Que objecion presento Paredes?"},
            headers=h_aud,
        )
        assert r_rag.status_code == 200
        rag_json = r_rag.json()
        assert rag_json["provider"] == "deterministic_fallback"
        assert len(rag_json["citations"]) >= 1
        assert rag_json["citations"][0]["locutor"] == "Dra. Elena Paredes"

        # Secretario NO puede reabrir expediente sellado; solo Director (admin)
        assert client.post("/api/v3/sessions/Exp_2026_001/reopen", json={"reason": "Corrección menor"}, headers=h_sec).status_code == 403
        r_reopen = client.post(
            "/api/v3/sessions/Exp_2026_001/reopen",
            json={"reason": "Anexo de fe de erratas aprobada en acta"},
            headers=h_admin,
        )
        assert r_reopen.status_code == 200
        assert r_reopen.json()["status"] == "EN_REVISION"

        # Solo admin consulta audit-logs y su cadena criptográfica debe estar íntegra
        assert client.get("/api/v3/admin/audit-logs", headers=h_aud).status_code == 403
        r_logs = client.get("/api/v3/admin/audit-logs", headers=h_admin)
        assert r_logs.status_code == 200
        assert r_logs.json()["chain"]["chain_valid"] is True

        # Simular alteración directa en SQLite -> verify_audit_chain() detecta ruptura
        with contextlib.closing(sqlite3.connect(store.db_path)) as conn:
            conn.execute("UPDATE audit_logs SET action = 'TAMPERED' WHERE id = 1")
            conn.commit()
        assert store.verify_audit_chain()["chain_valid"] is False


def test_persistent_job_queue_recovery_and_worker():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        client, store, sm, am, worker = _make_env(tmp_path)
        sm.create_session("Ses_Cola")
        _seed_block(sm.get_session_dir("Ses_Cola"))

        tok_op = _login(client, "operador@auditorio.local", "Operador2026!")
        r_job = client.post(
            "/api/v3/jobs",
            json={"session_id": "Ses_Cola", "job_type": "CONSOLIDATE", "priority": 8},
            headers={"Authorization": f"Bearer {tok_op}"},
        )
        assert r_job.status_code == 200
        job_id = r_job.json()["id"]

        # Simular job que quedó RUNNING justo antes de un apagado abrupto
        claimed = store.claim_next_job()
        assert claimed["id"] == job_id
        assert claimed["status"] == "RUNNING"

        # Nuevo worker / reinicio del servidor recupera el job RUNNING -> QUEUED
        requeued = store.recover_interrupted_jobs()
        assert requeued == 1
        assert store.get_job(job_id)["status"] == "QUEUED"

        # Worker procesa el job de consolidación y libera VRAM
        done = worker.process_one()
        assert done["status"] == "COMPLETED"
        assert am.vram_flushed is True
        assert sm.get_capitulos("Ses_Cola") is not None


def test_hardware_bootstrap_4_tiers_and_verify_first():
    s1 = select_recommended_stack({"gpu": {"cuda_ready": True, "vram_total_mb": 8192}, "ram_total_gb": 16})
    assert s1["tier"] == "gpu_high" and s1["whisper_model"] == "large-v3-turbo"

    s2 = select_recommended_stack({"gpu": {"cuda_ready": True, "vram_total_mb": 4096}, "ram_total_gb": 16})
    assert s2["tier"] == "gpu_mid" and s2["whisper_model"] == "medium"

    s3 = select_recommended_stack({"gpu": {"cuda_ready": False, "vram_total_mb": 0}, "ram_total_gb": 16})
    assert s3["tier"] == "cpu_high" and s3["whisper_model"] == "small"

    s4 = select_recommended_stack({"gpu": {"cuda_ready": False, "vram_total_mb": 0}, "ram_total_gb": 8})
    assert s4["tier"] == "cpu_lite" and s4["whisper_model"] == "base"

    # Verify-First: si caché ya existe y Silero/Ollama están listos, NO descarga nada
    with tempfile.TemporaryDirectory() as tmp:
        hub = Path(tmp) / "hub"
        for repo in (
            "models--Systran--faster-whisper-small",
            "models--Systran--faster-whisper-tiny",
            "models--pyannote--speaker-diarization-3.1",
        ):
            (hub / repo / "snapshots" / "main").mkdir(parents=True, exist_ok=True)

        fake_hw = {
            "cpu_logical": 8,
            "cpu_physical": 4,
            "ram_total_gb": 16.0,
            "ram_available_gb": 10.0,
            "disk_free_gb": 100.0,
            "gpu": {"available": False, "cuda_ready": False, "name": "CPU", "vram_total_mb": 0, "vram_free_mb": 0},
            "ollama": {"reachable": True, "host": "http://localhost:11434", "models": ["llama3.2:3b"]},
        }
        ver = verify_models_and_environment(hw=fake_hw, hub_dir=hub)
        assert ver["required_ready"] is True

        # Cuando faltan modelos y auto_install=False solo reporta missing sin descargar
        empty_hub = Path(tmp) / "empty_hub"
        empty_hub.mkdir()
        prep = prepare_and_bootstrap(auto_install=False, hw=fake_hw, hub_dir=empty_hub)
        assert prep["action"] == "verification_only"
        assert "whisper_heavy" in prep["missing"]
        assert prep["downloaded"] == []


if __name__ == "__main__":
    test_rbac_custody_seal_verify_and_audit_chain()
    test_persistent_job_queue_recovery_and_worker()
    test_hardware_bootstrap_4_tiers_and_verify_first()
    print("V3 RBAC, Custody, Worker & Bootstrap tests OK!")
