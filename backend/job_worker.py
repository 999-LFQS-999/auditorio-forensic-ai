"""Worker persistente de cola única para procesar bloques, consolidación RAG y bootstrap de modelos."""

import asyncio
import os
import time
from pathlib import Path
from typing import Any, Dict, Optional

from backend.config import DATA_DIR
from backend.custody_store import CustodyStore
from backend.model_bootstrap import prepare_and_bootstrap


class PersistentJobWorker:
    """Ejecuta trabajos persistentes en SQLite de forma secuencial para proteger VRAM/GPU."""

    def __init__(self, store: CustodyStore, session_manager, audio_manager, poll_interval: float = 1.0):
        self.store = store
        self.session_manager = session_manager
        self.audio_manager = audio_manager
        self.poll_interval = poll_interval
        self._stop_event: Optional[asyncio.Event] = None
        self._task: Optional[asyncio.Task] = None

    def process_one(self) -> Optional[Dict[str, Any]]:
        job = self.store.claim_next_job()
        if job is None:
            return None

        job_id = job["id"]
        session_id = job["session_id"]
        job_type = job["job_type"]
        payload = job.get("payload") or {}

        try:
            if job_type == "BOOTSTRAP_MODELS":
                self.store.update_job_progress(job_id, 25, "Verificando hardware y caché local")
                result = prepare_and_bootstrap(auto_install=bool(payload.get("auto_install", False)))
                self.store.complete_job(job_id, result)
            elif job_type == "REPROCESS_BLOCK":
                block_dir_name = payload["block_dir_name"]
                self.store.update_job_progress(job_id, 30, f"Reprocesando {block_dir_name}")
                result = self.audio_manager.reprocess_existing_block(session_id, block_dir_name)
                self.store.complete_job(job_id, result)
            elif job_type == "PROCESS_BLOCK":
                audio_path = Path(payload["audio_path"])
                block_num = int(payload.get("block_num", 1))
                start_sec = float(payload.get("start_sec", 0.0))
                end_sec = float(payload.get("end_sec", 0.0))
                self.store.update_job_progress(job_id, 30, f"Ejecutando pipeline Bloque #{block_num}")
                pcm_bytes = audio_path.read_bytes()
                result = self.audio_manager.process_block_pipeline(
                    session_id, block_num, start_sec, end_sec, pcm_bytes
                )
                self.store.complete_job(job_id, result)
            elif job_type == "CONSOLIDATE":
                self.store.update_job_progress(job_id, 40, "Consolidando índice temático global")
                blocks = self.session_manager.list_blocks(session_id)
                blocks_summary = []
                for b in blocks:
                    data = self.session_manager.get_block_data(session_id, b["dir_name"])
                    start_min = int(b.get("inicio_ms", 0) / 60000)
                    end_min = int(b.get("fin_ms", 0) / 60000)
                    blocks_summary.append(
                        {
                            "bloque": b.get("bloque", 1),
                            "tiempo_str": f"{start_min:02d}:00 - {end_min:02d}:00",
                            "inicio_sec": b.get("inicio_ms", 0) / 1000.0,
                            "fin_sec": b.get("fin_ms", 0) / 1000.0,
                            "locutores": b.get("locutores", []),
                            "resumen_md": data.get("resumen_md", ""),
                        }
                    )
                capitulos = self.audio_manager.llm.generate_global_index(session_id, blocks_summary)
                self.session_manager.save_capitulos(session_id, capitulos)
                self.store.complete_job(job_id, {"status": "consolidated", "capitulos": capitulos})
            else:
                raise ValueError(f"Tipo de trabajo no soportado: {job_type}")

            self.store.append_audit(
                actor_email=job.get("created_by", "worker@auditorio.local"),
                actor_role="system",
                action=f"JOB_{job_type}_COMPLETED",
                target_type="job",
                target_id=job_id,
                details={"session_id": session_id},
            )
        except Exception as exc:
            self.store.fail_job(job_id, str(exc))
            self.store.append_audit(
                actor_email="worker@auditorio.local",
                actor_role="system",
                action=f"JOB_{job_type}_FAILED",
                target_type="job",
                target_id=job_id,
                details={"session_id": session_id, "error": str(exc)[:250]},
            )
        finally:
            if hasattr(self.audio_manager, "release_gpu_memory"):
                self.audio_manager.release_gpu_memory()

        return self.store.get_job(job_id)

    async def _run_loop(self):
        self.store.recover_interrupted_jobs()
        while self._stop_event is not None and not self._stop_event.is_set():
            processed = await asyncio.to_thread(self.process_one)
            if processed is None:
                try:
                    await asyncio.wait_for(self._stop_event.wait(), timeout=self.poll_interval)
                except asyncio.TimeoutError:
                    continue

    def start_background(self):
        if self._task is not None and not self._task.done():
            return
        self._stop_event = asyncio.Event()
        self._task = asyncio.create_task(self._run_loop())

    async def stop_background(self):
        if self._stop_event is not None:
            self._stop_event.set()
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=3.0)
            except Exception:
                self._task.cancel()


def run_standalone_worker():
    from backend.session_manager import SessionManager
    from backend.audio_manager import AudioManager

    sm = SessionManager(base_dir=DATA_DIR)
    am = AudioManager(session_manager=sm)
    store = CustodyStore()
    recovered = store.recover_interrupted_jobs()
    if recovered:
        print(f"[JobWorker] Recuperados {recovered} trabajos interrumpidos.")
    worker = PersistentJobWorker(store=store, session_manager=sm, audio_manager=am)
    print("[JobWorker] Worker persistente escuchando cola SQLite...")
    while True:
        job = worker.process_one()
        if job is None:
            time.sleep(float(os.getenv("AUDITORIO_WORKER_POLL_SEC", "1.5")))


if __name__ == "__main__":
    run_standalone_worker()
