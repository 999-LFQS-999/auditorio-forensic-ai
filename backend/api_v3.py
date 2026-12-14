"""Router API v3 con RBAC JWT, Cadena de Custodia SHA-256, Verificador Público y Cola Persistente."""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from backend.custody_store import CustodyStore
from backend.model_bootstrap import prepare_and_bootstrap, verify_models_and_environment
from backend.security_v3 import ROLE_LABELS, create_access_token, make_auth_dependencies


class LoginRequest(BaseModel):
    email: str
    password: str


class CreateSessionV3Request(BaseModel):
    session_id: Optional[str] = None
    title: Optional[str] = None
    case_code: str = ""
    glosario_contextual: Optional[str] = "audiencia, expediente, dictamen, objeción, acuerdo, resolución"
    fast_test_mode: Optional[bool] = False


class RenameSpeakerV3Request(BaseModel):
    old_name: str
    new_name: str


class EditWordV3Request(BaseModel):
    segment_index: int
    word_index: int
    new_text: str


class ReopenSessionRequest(BaseModel):
    reason: str = Field(min_length=5)


class RagQuestionRequest(BaseModel):
    question: str = Field(min_length=2)


class EnqueueJobRequest(BaseModel):
    session_id: str = "system"
    job_type: str
    priority: int = 5
    payload: Dict[str, Any] = Field(default_factory=dict)


class CreateUserRequest(BaseModel):
    email: str
    full_name: str
    role: str
    password: str = Field(min_length=6)


class UpdateUserRequest(BaseModel):
    role: Optional[str] = None
    is_active: Optional[bool] = None


class VerifyPayloadRequest(BaseModel):
    seal_code_or_hash: str
    transcript_json: Optional[Any] = None
    dossier_sha256: Optional[str] = None


class BootstrapRequest(BaseModel):
    auto_install: bool = False


def create_v3_router(store: CustodyStore, session_manager, audio_manager) -> APIRouter:
    router = APIRouter(prefix="/api/v3", tags=["Auditorio Forensic v3"])
    get_current_user, require_roles = make_auth_dependencies(store.get_user_by_email)

    def _ensure_mutable(session_id: str):
        custody = store.get_session_custody(session_id)
        if custody["status"] == "SELLADA":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Expediente SELLADO: inmutable por Cadena de Custodia SHA-256. Solo el Director puede reabrirlo bajo auditoría.",
            )
        return custody

    # --- Públicos ---

    @router.get("/health")
    async def health_v3():
        return {
            "status": "ok",
            "service": "Auditorio Forensic AI v3.0",
            "custody_db": str(store.db_path),
            "audit_chain": store.verify_audit_chain(),
        }

    @router.post("/auth/login")
    async def login_v3(req: LoginRequest):
        user = store.authenticate_user(req.email, req.password)
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Credenciales inválidas")
        token = create_access_token(
            subject=user["email"],
            role=user["role"],
            user_id=user["id"],
            full_name=user["full_name"],
        )
        store.append_audit(
            actor_email=user["email"],
            actor_role=user["role"],
            action="USER_LOGIN",
            target_type="user",
            target_id=user["email"],
        )
        return {"access_token": token, "token_type": "bearer", "user": user}

    @router.get("/verify/{code_or_hash}")
    async def verify_public(code_or_hash: str):
        return store.verify_public_seal(code_or_hash)

    @router.post("/verify/payload")
    async def verify_payload(req: VerifyPayloadRequest):
        record = store.verify_public_seal(req.seal_code_or_hash)
        if not record.get("verified"):
            return record
        tampered = False
        reasons = []
        if req.dossier_sha256 and req.dossier_sha256.strip().lower() != str(record.get("dossier_sha256", "")).lower():
            tampered = True
            reasons.append("dossier_sha256 no coincide con el sello oficial registrado")
        return {
            **record,
            "integrity_match": not tampered,
            "tamper_reasons": reasons,
        }

    # --- Sesiones y Captura ---

    @router.get("/auth/me")
    async def me_v3(current_user: Dict[str, Any] = Depends(get_current_user)):
        return current_user

    @router.get("/sessions")
    async def list_sessions_v3(current_user: Dict[str, Any] = Depends(get_current_user)):
        disk_sessions = session_manager.list_sessions()
        enriched = []
        for s in disk_sessions:
            custody = store.ensure_session_custody(s["session_id"], title=s["session_id"])
            enriched.append({**s, "custody": custody})
        return {"sessions": enriched, "role": current_user["role"]}

    @router.get("/sessions/{session_id}")
    async def get_session_v3(session_id: str, current_user: Dict[str, Any] = Depends(get_current_user)):
        cfg = session_manager.get_config(session_id)
        blocks = session_manager.list_blocks(session_id)
        full_blocks = []
        for b in blocks:
            b_data = session_manager.get_block_data(session_id, b["dir_name"])
            full_blocks.append({**b, "data": b_data})
        custody = store.ensure_session_custody(session_id, title=session_id)
        return {
            "session_id": session_id,
            "config": cfg,
            "custody": custody,
            "blocks": full_blocks,
            "profiles": session_manager.get_enrolled_profiles_metadata(session_id),
            "capitulos": session_manager.get_capitulos(session_id),
            "viewer_role": current_user["role"],
        }

    @router.post("/sessions")
    async def create_session_v3(
        req: CreateSessionV3Request,
        current_user: Dict[str, Any] = Depends(require_roles("admin", "operador")),
    ):
        cfg = session_manager.create_session(
            session_id=req.session_id,
            config={
                "glosario_contextual": req.glosario_contextual,
                "fast_test_mode": req.fast_test_mode,
            },
        )
        custody = store.ensure_session_custody(
            cfg["session_id"],
            title=req.title or cfg["session_id"],
            case_code=req.case_code,
        )
        store.append_audit(
            actor_email=current_user["email"],
            actor_role=current_user["role"],
            action="SESSION_CREATED",
            target_type="session",
            target_id=cfg["session_id"],
            details={"case_code": req.case_code},
        )
        return {"config": cfg, "custody": custody}

    @router.post("/sessions/{session_id}/capture/start")
    async def start_capture_v3(
        session_id: str,
        current_user: Dict[str, Any] = Depends(require_roles("admin", "operador")),
    ):
        _ensure_mutable(session_id)
        audio_manager.start_recording(session_id)
        store.set_session_status(session_id, "ABIERTA")
        store.append_audit(
            actor_email=current_user["email"],
            actor_role=current_user["role"],
            action="CAPTURE_STARTED",
            target_type="session",
            target_id=session_id,
        )
        return {"status": "recording_started", "session_id": session_id, "block_num": audio_manager.current_block_num}

    @router.post("/sessions/{session_id}/capture/stop")
    async def stop_capture_v3(
        session_id: str,
        current_user: Dict[str, Any] = Depends(require_roles("admin", "operador")),
    ):
        res = audio_manager.stop_recording()
        store.set_session_status(session_id, "EN_REVISION")
        store.append_audit(
            actor_email=current_user["email"],
            actor_role=current_user["role"],
            action="CAPTURE_STOPPED",
            target_type="session",
            target_id=session_id,
        )
        return {"status": "recording_stopped", "session_id": session_id, "last_block": res}

    # --- Edición Human-in-the-Loop y Sellado SHA-256 ---

    @router.post("/sessions/{session_id}/speakers/rename")
    async def rename_speaker_v3(
        session_id: str,
        req: RenameSpeakerV3Request,
        current_user: Dict[str, Any] = Depends(require_roles("admin", "secretario")),
    ):
        _ensure_mutable(session_id)
        store.set_session_status(session_id, "EN_REVISION")
        res = session_manager.rename_speaker_retroactively(session_id, req.old_name, req.new_name)
        store.append_audit(
            actor_email=current_user["email"],
            actor_role=current_user["role"],
            action="SPEAKER_RENAMED",
            target_type="session",
            target_id=session_id,
            details={"old_name": req.old_name, "new_name": req.new_name},
        )
        return res

    @router.post("/sessions/{session_id}/blocks/{block_dir_name}/edit-word")
    async def edit_word_v3(
        session_id: str,
        block_dir_name: str,
        req: EditWordV3Request,
        current_user: Dict[str, Any] = Depends(require_roles("admin", "secretario")),
    ):
        _ensure_mutable(session_id)
        store.set_session_status(session_id, "EN_REVISION")
        try:
            res = session_manager.edit_word_text(
                session_id=session_id,
                block_dir_name=block_dir_name,
                segment_index=req.segment_index,
                word_index=req.word_index,
                new_text=req.new_text,
            )
        except Exception as err:
            raise HTTPException(status_code=400, detail=str(err)) from err

        store.append_audit(
            actor_email=current_user["email"],
            actor_role=current_user["role"],
            action="WORD_EDITED",
            target_type="block",
            target_id=f"{session_id}/{block_dir_name}",
            details={"segment_index": req.segment_index, "word_index": req.word_index, "new_text": req.new_text},
        )
        return res

    @router.post("/sessions/{session_id}/seal")
    async def seal_session_v3(
        session_id: str,
        current_user: Dict[str, Any] = Depends(require_roles("admin", "secretario")),
    ):
        s_dir = session_manager.get_session_dir(session_id)
        return store.seal_session(
            session_id=session_id,
            session_dir=s_dir,
            actor_email=current_user["email"],
            actor_role=current_user["role"],
        )

    @router.post("/sessions/{session_id}/reopen")
    async def reopen_session_v3(
        session_id: str,
        req: ReopenSessionRequest,
        current_user: Dict[str, Any] = Depends(require_roles("admin")),
    ):
        try:
            return store.reopen_session(
                session_id=session_id,
                reason=req.reason,
                actor_email=current_user["email"],
                actor_role=current_user["role"],
            )
        except ValueError as err:
            raise HTTPException(status_code=400, detail=str(err)) from err

    # --- RAG Forense ---

    @router.post("/sessions/{session_id}/rag")
    async def rag_v3(
        session_id: str,
        req: RagQuestionRequest,
        current_user: Dict[str, Any] = Depends(require_roles("admin", "secretario", "auditor")),
    ):
        all_segs = session_manager.get_all_session_segments(session_id)
        result = audio_manager.llm.ask_forensic_rag(session_id, req.question, all_segs)
        store.append_audit(
            actor_email=current_user["email"],
            actor_role=current_user["role"],
            action="RAG_QUERY",
            target_type="session",
            target_id=session_id,
            details={"question": req.question[:120], "provider": result.get("provider")},
        )
        return result

    # --- Cola Persistente de Trabajos ---

    @router.get("/jobs")
    async def list_jobs_v3(
        session_id: Optional[str] = Query(default=None),
        current_user: Dict[str, Any] = Depends(get_current_user),
    ):
        return {"jobs": store.list_jobs(session_id=session_id), "requested_by": current_user["email"]}

    @router.post("/jobs")
    async def enqueue_job_v3(
        req: EnqueueJobRequest,
        current_user: Dict[str, Any] = Depends(require_roles("admin", "operador", "secretario")),
    ):
        try:
            job = store.enqueue_job(
                session_id=req.session_id,
                job_type=req.job_type,
                payload=req.payload,
                created_by=current_user["email"],
                priority=req.priority,
            )
        except ValueError as err:
            raise HTTPException(status_code=400, detail=str(err)) from err

        store.append_audit(
            actor_email=current_user["email"],
            actor_role=current_user["role"],
            action="JOB_ENQUEUED",
            target_type="job",
            target_id=job["id"],
            details={"job_type": req.job_type, "session_id": req.session_id},
        )
        return job

    @router.post("/jobs/{job_id}/cancel")
    async def cancel_job_v3(
        job_id: str,
        current_user: Dict[str, Any] = Depends(require_roles("admin", "operador")),
    ):
        try:
            job = store.cancel_job(job_id)
        except KeyError as err:
            raise HTTPException(status_code=404, detail=str(err)) from err
        except ValueError as err:
            raise HTTPException(status_code=400, detail=str(err)) from err

        store.append_audit(
            actor_email=current_user["email"],
            actor_role=current_user["role"],
            action="JOB_CANCELLED",
            target_type="job",
            target_id=job_id,
        )
        return job

    # --- Preflight Hardware & Bootstrap ---

    @router.get("/system/preflight")
    async def system_preflight_v3(
        current_user: Dict[str, Any] = Depends(require_roles("admin", "operador")),
    ):
        report = verify_models_and_environment()
        report["requested_by"] = current_user["email"]
        return report

    @router.post("/system/bootstrap")
    async def system_bootstrap_v3(
        req: BootstrapRequest,
        current_user: Dict[str, Any] = Depends(require_roles("admin")),
    ):
        res = prepare_and_bootstrap(auto_install=req.auto_install)
        store.append_audit(
            actor_email=current_user["email"],
            actor_role=current_user["role"],
            action="MODEL_BOOTSTRAP",
            target_type="system",
            target_id="local_node",
            details={"auto_install": req.auto_install, "action": res.get("action")},
        )
        return res

    # --- Administración RBAC y Bitácora Inmutable ---

    @router.get("/admin/users")
    async def list_users_v3(_: Dict[str, Any] = Depends(require_roles("admin"))):
        return {"users": store.list_users(), "roles": ROLE_LABELS}

    @router.post("/admin/users")
    async def create_user_v3(
        req: CreateUserRequest,
        current_user: Dict[str, Any] = Depends(require_roles("admin")),
    ):
        try:
            created = store.create_user(req.email, req.full_name, req.role, req.password)
        except ValueError as err:
            raise HTTPException(status_code=400, detail=str(err)) from err
        store.append_audit(
            actor_email=current_user["email"],
            actor_role=current_user["role"],
            action="USER_CREATED",
            target_type="user",
            target_id=created["email"],
            details={"role": created["role"]},
        )
        return created

    @router.patch("/admin/users/{user_id}")
    async def update_user_v3(
        user_id: int,
        req: UpdateUserRequest,
        current_user: Dict[str, Any] = Depends(require_roles("admin")),
    ):
        try:
            updated = store.update_user(user_id, role=req.role, is_active=req.is_active)
        except KeyError as err:
            raise HTTPException(status_code=404, detail=str(err)) from err
        except ValueError as err:
            raise HTTPException(status_code=400, detail=str(err)) from err
        store.append_audit(
            actor_email=current_user["email"],
            actor_role=current_user["role"],
            action="USER_UPDATED",
            target_type="user",
            target_id=str(user_id),
            details={"role": updated["role"], "is_active": updated["is_active"]},
        )
        return updated

    @router.get("/admin/audit-logs")
    async def audit_logs_v3(
        limit: int = Query(default=100, ge=1, le=500),
        _: Dict[str, Any] = Depends(require_roles("admin")),
    ):
        return {
            "chain": store.verify_audit_chain(),
            "entries": store.list_audit_logs(limit=limit),
        }

    return router
