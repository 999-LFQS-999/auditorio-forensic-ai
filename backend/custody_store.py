"""Almacén SQLite persistente para RBAC, Cadena de Custodia SHA-256, Cola de Jobs y Audit Logs encadenados."""

import hashlib
import json
import os
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.config import CUSTODY_DB_PATH
from backend.security_v3 import ROLES, ROLE_LABELS, hash_password, verify_password

SESSION_STATUSES = ("ABIERTA", "EN_REVISION", "SELLADA")
JOB_TYPES = ("PROCESS_BLOCK", "REPROCESS_BLOCK", "CONSOLIDATE", "BOOTSTRAP_MODELS")
JOB_STATUSES = ("QUEUED", "RUNNING", "COMPLETED", "FAILED", "CANCELLED")


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


class CustodyStore:
    """Persistencia transaccional SQLite (WAL) para seguridad, custodia criptográfica y cola de procesamiento."""

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = Path(db_path or CUSTODY_DB_PATH)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._write_lock = threading.Lock()
        self._init_schema()
        self._seed_default_users()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(str(self.db_path), timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self):
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT NOT NULL UNIQUE,
                    full_name TEXT NOT NULL,
                    role TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS session_custody (
                    session_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    case_code TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'ABIERTA',
                    seal_code TEXT DEFAULT NULL,
                    audio_sha256 TEXT DEFAULT NULL,
                    transcript_sha256 TEXT DEFAULT NULL,
                    dossier_sha256 TEXT DEFAULT NULL,
                    sealed_by TEXT DEFAULT NULL,
                    sealed_at TEXT DEFAULT NULL,
                    reopen_reason TEXT DEFAULT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS processing_jobs (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    job_type TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'QUEUED',
                    priority INTEGER NOT NULL DEFAULT 5,
                    payload_json TEXT NOT NULL DEFAULT '{}',
                    result_json TEXT DEFAULT NULL,
                    error_msg TEXT DEFAULT NULL,
                    progress_pct INTEGER NOT NULL DEFAULT 0,
                    stage TEXT NOT NULL DEFAULT 'En cola',
                    attempts INTEGER NOT NULL DEFAULT 0,
                    max_attempts INTEGER NOT NULL DEFAULT 3,
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    started_at TEXT DEFAULT NULL,
                    finished_at TEXT DEFAULT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_jobs_status_priority
                    ON processing_jobs(status, priority DESC, created_at ASC);

                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    actor_email TEXT NOT NULL,
                    actor_role TEXT NOT NULL,
                    action TEXT NOT NULL,
                    target_type TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    details_json TEXT NOT NULL DEFAULT '{}',
                    prev_hash TEXT NOT NULL,
                    entry_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def _seed_default_users(self):
        defaults = [
            (
                os.getenv("AUDITORIO_ADMIN_EMAIL", "director@auditorio.local"),
                "Dr. Director Forense",
                "admin",
                os.getenv("AUDITORIO_ADMIN_PASSWORD", "Director2026!"),
            ),
            (
                os.getenv("AUDITORIO_OPERADOR_EMAIL", "operador@auditorio.local"),
                "Tec. Operador de Sala",
                "operador",
                os.getenv("AUDITORIO_OPERADOR_PASSWORD", "Operador2026!"),
            ),
            (
                os.getenv("AUDITORIO_SECRETARIO_EMAIL", "secretario@auditorio.local"),
                "Lic. Secretario de Actas",
                "secretario",
                os.getenv("AUDITORIO_SECRETARIO_PASSWORD", "Secretario2026!"),
            ),
            (
                os.getenv("AUDITORIO_AUDITOR_EMAIL", "auditor@auditorio.local"),
                "Abg. Auditor Fiscal",
                "auditor",
                os.getenv("AUDITORIO_AUDITOR_PASSWORD", "Auditor2026!"),
            ),
        ]
        now = _utc_now()
        with self._write_lock, self._connect() as conn:
            for email, full_name, role, raw_pwd in defaults:
                existing = conn.execute("SELECT id FROM users WHERE email = ?", (email.lower(),)).fetchone()
                if existing is None:
                    conn.execute(
                        "INSERT INTO users (email, full_name, role, password_hash, is_active, created_at) VALUES (?, ?, ?, ?, 1, ?)",
                        (email.lower(), full_name, role, hash_password(raw_pwd), now),
                    )

    # --- Users & Auth ---

    def authenticate_user(self, email: str, password: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, email, full_name, role, password_hash, is_active, created_at FROM users WHERE email = ?",
                (email.strip().lower(),),
            ).fetchone()
        if not row or not row["is_active"]:
            return None
        if not verify_password(password, row["password_hash"]):
            return None
        return {
            "id": row["id"],
            "email": row["email"],
            "full_name": row["full_name"],
            "role": row["role"],
            "role_label": ROLE_LABELS.get(row["role"], row["role"]),
            "is_active": bool(row["is_active"]),
        }

    def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, email, full_name, role, is_active, created_at FROM users WHERE email = ?",
                (email.strip().lower(),),
            ).fetchone()
        if not row:
            return None
        return {
            "id": row["id"],
            "email": row["email"],
            "full_name": row["full_name"],
            "role": row["role"],
            "role_label": ROLE_LABELS.get(row["role"], row["role"]),
            "is_active": bool(row["is_active"]),
            "created_at": row["created_at"],
        }

    def list_users(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, email, full_name, role, is_active, created_at FROM users ORDER BY id ASC"
            ).fetchall()
        return [
            {
                "id": r["id"],
                "email": r["email"],
                "full_name": r["full_name"],
                "role": r["role"],
                "role_label": ROLE_LABELS.get(r["role"], r["role"]),
                "is_active": bool(r["is_active"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def create_user(self, email: str, full_name: str, role: str, password: str) -> Dict[str, Any]:
        clean_role = role.strip().lower()
        if clean_role not in ROLES:
            raise ValueError(f"Rol inválido: {role}")
        clean_email = email.strip().lower()
        if "@" not in clean_email or len(password) < 6:
            raise ValueError("Email válido y contraseña de al menos 6 caracteres son obligatorios.")
        now = _utc_now()
        with self._write_lock, self._connect() as conn:
            existing = conn.execute("SELECT id FROM users WHERE email = ?", (clean_email,)).fetchone()
            if existing:
                raise ValueError(f"El usuario '{clean_email}' ya existe.")
            cur = conn.execute(
                "INSERT INTO users (email, full_name, role, password_hash, is_active, created_at) VALUES (?, ?, ?, ?, 1, ?)",
                (clean_email, full_name.strip(), clean_role, hash_password(password), now),
            )
            uid = cur.lastrowid
        return {
            "id": uid,
            "email": clean_email,
            "full_name": full_name.strip(),
            "role": clean_role,
            "role_label": ROLE_LABELS.get(clean_role, clean_role),
            "is_active": True,
            "created_at": now,
        }

    def update_user(
        self,
        user_id: int,
        role: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> Dict[str, Any]:
        with self._write_lock, self._connect() as conn:
            row = conn.execute("SELECT id, email, full_name, role, is_active, created_at FROM users WHERE id = ?", (user_id,)).fetchone()
            if not row:
                raise KeyError("Usuario no encontrado")
            new_role = row["role"]
            if role is not None:
                clean_role = role.strip().lower()
                if clean_role not in ROLES:
                    raise ValueError(f"Rol inválido: {role}")
                new_role = clean_role
            new_active = int(is_active) if is_active is not None else row["is_active"]
            conn.execute("UPDATE users SET role = ?, is_active = ? WHERE id = ?", (new_role, new_active, user_id))
        return {
            "id": user_id,
            "email": row["email"],
            "full_name": row["full_name"],
            "role": new_role,
            "role_label": ROLE_LABELS.get(new_role, new_role),
            "is_active": bool(new_active),
            "created_at": row["created_at"],
        }

    # --- Hash-Chained Immutable Audit Log ---

    def _compute_audit_hash(
        self,
        prev_hash: str,
        created_at: str,
        actor_email: str,
        actor_role: str,
        action: str,
        target_type: str,
        target_id: str,
        details_json: str,
    ) -> str:
        canonical = json.dumps(
            {
                "prev_hash": prev_hash,
                "created_at": created_at,
                "actor_email": actor_email,
                "actor_role": actor_role,
                "action": action,
                "target_type": target_type,
                "target_id": target_id,
                "details": json.loads(details_json),
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        return _sha256_bytes(canonical.encode("utf-8"))

    def append_audit(
        self,
        actor_email: str,
        actor_role: str,
        action: str,
        target_type: str,
        target_id: str,
        details: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        now = _utc_now()
        details_json = json.dumps(details or {}, sort_keys=True, ensure_ascii=False)
        with self._write_lock, self._connect() as conn:
            last = conn.execute("SELECT entry_hash FROM audit_logs ORDER BY id DESC LIMIT 1").fetchone()
            prev_hash = last["entry_hash"] if last else "GENESIS"
            entry_hash = self._compute_audit_hash(
                prev_hash, now, actor_email, actor_role, action, target_type, target_id, details_json
            )
            cur = conn.execute(
                """
                INSERT INTO audit_logs
                    (actor_email, actor_role, action, target_type, target_id, details_json, prev_hash, entry_hash, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (actor_email, actor_role, action, target_type, target_id, details_json, prev_hash, entry_hash, now),
            )
            row_id = cur.lastrowid
        return {
            "id": row_id,
            "actor_email": actor_email,
            "actor_role": actor_role,
            "action": action,
            "target_type": target_type,
            "target_id": target_id,
            "details": details or {},
            "prev_hash": prev_hash,
            "entry_hash": entry_hash,
            "created_at": now,
        }

    def list_audit_logs(self, limit: int = 100) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?",
                (max(1, min(500, limit)),),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "actor_email": r["actor_email"],
                "actor_role": r["actor_role"],
                "action": r["action"],
                "target_type": r["target_type"],
                "target_id": r["target_id"],
                "details": json.loads(r["details_json"] or "{}"),
                "prev_hash": r["prev_hash"],
                "entry_hash": r["entry_hash"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def verify_audit_chain(self) -> Dict[str, Any]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM audit_logs ORDER BY id ASC").fetchall()
        expected_prev = "GENESIS"
        for r in rows:
            if r["prev_hash"] != expected_prev:
                return {"chain_valid": False, "entries": len(rows), "broken_at_id": r["id"]}
            recomputed = self._compute_audit_hash(
                r["prev_hash"],
                r["created_at"],
                r["actor_email"],
                r["actor_role"],
                r["action"],
                r["target_type"],
                r["target_id"],
                r["details_json"],
            )
            if recomputed != r["entry_hash"]:
                return {"chain_valid": False, "entries": len(rows), "broken_at_id": r["id"]}
            expected_prev = r["entry_hash"]
        return {"chain_valid": True, "entries": len(rows), "head_hash": expected_prev}

    # --- Chain of Custody SHA-256 ---

    def ensure_session_custody(
        self,
        session_id: str,
        title: Optional[str] = None,
        case_code: str = "",
    ) -> Dict[str, Any]:
        now = _utc_now()
        with self._write_lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM session_custody WHERE session_id = ?", (session_id,)).fetchone()
            if row is None:
                conn.execute(
                    """
                    INSERT INTO session_custody (session_id, title, case_code, status, updated_at)
                    VALUES (?, ?, ?, 'ABIERTA', ?)
                    """,
                    (session_id, title or session_id, case_code, now),
                )
                row = conn.execute("SELECT * FROM session_custody WHERE session_id = ?", (session_id,)).fetchone()
        return dict(row)

    def get_session_custody(self, session_id: str) -> Dict[str, Any]:
        return self.ensure_session_custody(session_id)

    def set_session_status(self, session_id: str, new_status: str) -> Dict[str, Any]:
        if new_status not in SESSION_STATUSES:
            raise ValueError(f"Estado de custodia inválido: {new_status}")
        now = _utc_now()
        self.ensure_session_custody(session_id)
        with self._write_lock, self._connect() as conn:
            conn.execute(
                "UPDATE session_custody SET status = ?, updated_at = ? WHERE session_id = ?",
                (new_status, now, session_id),
            )
            row = conn.execute("SELECT * FROM session_custody WHERE session_id = ?", (session_id,)).fetchone()
        return dict(row)

    @staticmethod
    def compute_session_hashes(session_dir: Path) -> Dict[str, Any]:
        """Calcula hashes SHA-256 deterministas sobre audio.wav y datos.json ordenados por bloque."""
        audio_entries = []
        transcript_segments = []
        block_dirs = sorted(
            [p for p in session_dir.iterdir() if p.is_dir() and p.name.startswith("bloque_")],
            key=lambda p: p.name,
        )

        for b_dir in block_dirs:
            wav_file = b_dir / "audio.wav"
            if wav_file.exists():
                audio_entries.append({"block": b_dir.name, "sha256": _sha256_file(wav_file)})
            datos_file = b_dir / "datos.json"
            if datos_file.exists():
                with open(datos_file, "r", encoding="utf-8") as f:
                    d = json.load(f)
                transcript_segments.append(
                    {
                        "block": b_dir.name,
                        "bloque": d.get("bloque"),
                        "transcripcion": d.get("transcripcion", []),
                    }
                )

        audio_sha256 = _sha256_bytes(json.dumps(audio_entries, sort_keys=True, ensure_ascii=False).encode("utf-8"))
        transcript_sha256 = _sha256_bytes(
            json.dumps(transcript_segments, sort_keys=True, ensure_ascii=False).encode("utf-8")
        )
        dossier_sha256 = _sha256_bytes(f"{audio_sha256}:{transcript_sha256}".encode("utf-8"))

        return {
            "blocks_hashed": len(block_dirs),
            "audio_sha256": audio_sha256,
            "transcript_sha256": transcript_sha256,
            "dossier_sha256": dossier_sha256,
        }

    def seal_session(self, session_id: str, session_dir: Path, actor_email: str, actor_role: str) -> Dict[str, Any]:
        custody = self.ensure_session_custody(session_id)
        if custody["status"] == "SELLADA":
            return custody
        hashes = self.compute_session_hashes(session_dir)
        year = datetime.now(timezone.utc).year
        seal_code = f"AUD-{year}-{hashes['dossier_sha256'][:6].upper()}"
        now = _utc_now()
        with self._write_lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE session_custody
                SET status = 'SELLADA',
                    seal_code = ?,
                    audio_sha256 = ?,
                    transcript_sha256 = ?,
                    dossier_sha256 = ?,
                    sealed_by = ?,
                    sealed_at = ?,
                    reopen_reason = NULL,
                    updated_at = ?
                WHERE session_id = ?
                """,
                (
                    seal_code,
                    hashes["audio_sha256"],
                    hashes["transcript_sha256"],
                    hashes["dossier_sha256"],
                    actor_email,
                    now,
                    now,
                    session_id,
                ),
            )
            row = conn.execute("SELECT * FROM session_custody WHERE session_id = ?", (session_id,)).fetchone()
        self.append_audit(
            actor_email=actor_email,
            actor_role=actor_role,
            action="SESSION_SEALED",
            target_type="session",
            target_id=session_id,
            details={"seal_code": seal_code, "dossier_sha256": hashes["dossier_sha256"]},
        )
        return dict(row)

    def reopen_session(self, session_id: str, reason: str, actor_email: str, actor_role: str) -> Dict[str, Any]:
        clean_reason = reason.strip()
        if len(clean_reason) < 5:
            raise ValueError("Motivo de reapertura obligatorio (mínimo 5 caracteres).")
        custody = self.ensure_session_custody(session_id)
        prev_seal = custody.get("seal_code")
        now = _utc_now()
        with self._write_lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE session_custody
                SET status = 'EN_REVISION',
                    reopen_reason = ?,
                    updated_at = ?
                WHERE session_id = ?
                """,
                (clean_reason, now, session_id),
            )
            row = conn.execute("SELECT * FROM session_custody WHERE session_id = ?", (session_id,)).fetchone()
        self.append_audit(
            actor_email=actor_email,
            actor_role=actor_role,
            action="SESSION_REOPENED",
            target_type="session",
            target_id=session_id,
            details={"previous_seal_code": prev_seal, "reason": clean_reason},
        )
        return dict(row)

    def verify_public_seal(self, code_or_hash: str) -> Dict[str, Any]:
        """Verifica código AUD-... o hash SHA-256 sin exponer audio ni transcripción privada."""
        token = code_or_hash.strip()
        if not token:
            return {"verified": False, "reason": "Código o hash vacío"}
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT session_id, title, case_code, status, seal_code,
                       audio_sha256, transcript_sha256, dossier_sha256, sealed_by, sealed_at
                FROM session_custody
                WHERE UPPER(COALESCE(seal_code, '')) = UPPER(?)
                   OR LOWER(COALESCE(dossier_sha256, '')) = LOWER(?)
                   OR LOWER(COALESCE(transcript_sha256, '')) = LOWER(?)
                   OR LOWER(COALESCE(audio_sha256, '')) = LOWER(?)
                LIMIT 1
                """,
                (token, token, token, token),
            ).fetchone()
        if not row:
            return {"verified": False, "query": token, "reason": "No existe ningún expediente sellado con ese código o hash."}
        return {
            "verified": row["status"] == "SELLADA",
            "status": row["status"],
            "session_id": row["session_id"],
            "title": row["title"],
            "case_code": row["case_code"],
            "seal_code": row["seal_code"],
            "dossier_sha256": row["dossier_sha256"],
            "transcript_sha256": row["transcript_sha256"],
            "audio_sha256": row["audio_sha256"],
            "sealed_by": row["sealed_by"],
            "sealed_at": row["sealed_at"],
        }

    # --- Persistent Job Queue ---

    @staticmethod
    def _row_to_job(row: sqlite3.Row) -> Dict[str, Any]:
        return {
            "id": row["id"],
            "session_id": row["session_id"],
            "job_type": row["job_type"],
            "status": row["status"],
            "priority": row["priority"],
            "payload": json.loads(row["payload_json"] or "{}"),
            "result": json.loads(row["result_json"]) if row["result_json"] else None,
            "error_msg": row["error_msg"],
            "progress_pct": row["progress_pct"],
            "stage": row["stage"],
            "attempts": row["attempts"],
            "max_attempts": row["max_attempts"],
            "created_by": row["created_by"],
            "created_at": row["created_at"],
            "started_at": row["started_at"],
            "finished_at": row["finished_at"],
        }

    def enqueue_job(
        self,
        session_id: str,
        job_type: str,
        payload: Optional[Dict[str, Any]],
        created_by: str,
        priority: int = 5,
        max_attempts: int = 3,
    ) -> Dict[str, Any]:
        if job_type not in JOB_TYPES:
            raise ValueError(f"Tipo de job inválido: {job_type}")
        job_id = f"job_{uuid.uuid4().hex[:12]}"
        now = _utc_now()
        with self._write_lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO processing_jobs
                    (id, session_id, job_type, status, priority, payload_json, progress_pct, stage, attempts, max_attempts, created_by, created_at)
                VALUES (?, ?, ?, 'QUEUED', ?, ?, 0, 'En cola persistente', 0, ?, ?, ?)
                """,
                (job_id, session_id, job_type, priority, json.dumps(payload or {}, ensure_ascii=False), max_attempts, created_by, now),
            )
            row = conn.execute("SELECT * FROM processing_jobs WHERE id = ?", (job_id,)).fetchone()
        return self._row_to_job(row)

    def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM processing_jobs WHERE id = ?", (job_id,)).fetchone()
        return self._row_to_job(row) if row else None

    def list_jobs(self, session_id: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            if session_id:
                rows = conn.execute(
                    "SELECT * FROM processing_jobs WHERE session_id = ? ORDER BY created_at DESC LIMIT ?",
                    (session_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM processing_jobs ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [self._row_to_job(r) for r in rows]

    def recover_interrupted_jobs(self) -> int:
        """Reencola trabajos que quedaron RUNNING tras un apagado abrupto (recuperación ante fallos)."""
        now = _utc_now()
        with self._write_lock, self._connect() as conn:
            requeued = conn.execute(
                """
                UPDATE processing_jobs
                SET status = 'QUEUED',
                    stage = 'Recuperado tras reinicio',
                    error_msg = 'Reencolado automáticamente al iniciar worker'
                WHERE status = 'RUNNING' AND attempts < max_attempts
                """
            ).rowcount
            conn.execute(
                """
                UPDATE processing_jobs
                SET status = 'FAILED',
                    stage = 'Máximo de reintentos excedido',
                    error_msg = 'Interrumpido tras alcanzar max_attempts',
                    finished_at = ?
                WHERE status = 'RUNNING' AND attempts >= max_attempts
                """,
                (now,),
            )
        return requeued

    def claim_next_job(self) -> Optional[Dict[str, Any]]:
        now = _utc_now()
        with self._write_lock, self._connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM processing_jobs
                WHERE status = 'QUEUED'
                ORDER BY priority DESC, created_at ASC
                LIMIT 1
                """
            ).fetchone()
            if row is None:
                return None
            conn.execute(
                """
                UPDATE processing_jobs
                SET status = 'RUNNING',
                    attempts = attempts + 1,
                    started_at = COALESCE(started_at, ?),
                    stage = 'Procesando',
                    progress_pct = 10
                WHERE id = ? AND status = 'QUEUED'
                """,
                (now, row["id"]),
            )
            updated = conn.execute("SELECT * FROM processing_jobs WHERE id = ?", (row["id"],)).fetchone()
        return self._row_to_job(updated)

    def update_job_progress(self, job_id: str, progress_pct: int, stage: str):
        with self._write_lock, self._connect() as conn:
            conn.execute(
                "UPDATE processing_jobs SET progress_pct = ?, stage = ? WHERE id = ?",
                (max(0, min(100, progress_pct)), stage, job_id),
            )

    def complete_job(self, job_id: str, result: Dict[str, Any]):
        now = _utc_now()
        with self._write_lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE processing_jobs
                SET status = 'COMPLETED',
                    result_json = ?,
                    progress_pct = 100,
                    stage = 'Completado',
                    finished_at = ?
                WHERE id = ?
                """,
                (json.dumps(result, ensure_ascii=False), now, job_id),
            )

    def fail_job(self, job_id: str, error_msg: str):
        now = _utc_now()
        with self._write_lock, self._connect() as conn:
            row = conn.execute("SELECT attempts, max_attempts FROM processing_jobs WHERE id = ?", (job_id,)).fetchone()
            if row and row["attempts"] < row["max_attempts"]:
                conn.execute(
                    "UPDATE processing_jobs SET status = 'QUEUED', error_msg = ?, stage = 'Reencolado tras error' WHERE id = ?",
                    (error_msg[:500], job_id),
                )
            else:
                conn.execute(
                    "UPDATE processing_jobs SET status = 'FAILED', error_msg = ?, stage = 'Error', finished_at = ? WHERE id = ?",
                    (error_msg[:500], now, job_id),
                )

    def cancel_job(self, job_id: str) -> Dict[str, Any]:
        now = _utc_now()
        with self._write_lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM processing_jobs WHERE id = ?", (job_id,)).fetchone()
            if not row:
                raise KeyError("Job no encontrado")
            if row["status"] not in ("QUEUED", "RUNNING"):
                raise ValueError(f"No se puede cancelar un job en estado {row['status']}")
            conn.execute(
                "UPDATE processing_jobs SET status = 'CANCELLED', stage = 'Cancelado por operador', finished_at = ? WHERE id = ?",
                (now, job_id),
            )
            updated = conn.execute("SELECT * FROM processing_jobs WHERE id = ?", (job_id,)).fetchone()
        return self._row_to_job(updated)
