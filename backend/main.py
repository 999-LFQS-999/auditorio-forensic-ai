import asyncio
from contextlib import asynccontextmanager
import io
import os
import wave
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, UploadFile, File, Form, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.config import DATA_DIR, BASE_DIR, SERVER_HOST, SERVER_PORT, SAMPLE_RATE, BYTES_PER_SECOND
from backend.telemetry import get_system_telemetry
from backend.session_manager import SessionManager
from backend.audio_manager import AudioManager
from backend.custody_store import CustodyStore
from backend.job_worker import PersistentJobWorker
from backend.api_v3 import create_v3_router

session_manager = SessionManager(base_dir=DATA_DIR)
audio_manager = AudioManager(session_manager=session_manager)
custody_store = CustodyStore()
job_worker = PersistentJobWorker(store=custody_store, session_manager=session_manager, audio_manager=audio_manager)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    custody_store.recover_interrupted_jobs()
    if os.getenv("AUDITORIO_EMBED_WORKER", "1") == "1":
        job_worker.start_background()
    try:
        yield
    finally:
        await job_worker.stop_background()


app = FastAPI(
    title="Auditorio Forensic AI v3.0 - Plataforma On-Premise de Diarización Acústica y Cadena de Custodia",
    version="3.0.0",
    lifespan=lifespan,
)

CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=(CORS_ORIGINS != ["*"]),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


app.include_router(create_v3_router(store=custody_store, session_manager=session_manager, audio_manager=audio_manager))

FRONTEND_DIR = BASE_DIR / "frontend"

# --- Request Models ---

class CreateSessionRequest(BaseModel):
    session_id: Optional[str] = None
    filtrar_implicados: Optional[bool] = False
    diarizacion_activa: Optional[bool] = True
    resumen_ollama_activo: Optional[bool] = True
    corte_dinamico_vad: Optional[bool] = True
    dsp_bandpass_activo: Optional[bool] = True
    dsp_denoise_activo: Optional[bool] = True
    dsp_agc_activo: Optional[bool] = True
    bleed_suppression_activo: Optional[bool] = True
    glosario_contextual: Optional[str] = "audiencia, expediente, dictamen, objeción, acuerdo, resolución"
    fast_test_mode: Optional[bool] = False

class UpdateConfigRequest(BaseModel):
    filtrar_implicados: Optional[bool] = None
    diarizacion_activa: Optional[bool] = None
    resumen_ollama_activo: Optional[bool] = None
    corte_dinamico_vad: Optional[bool] = None
    dsp_bandpass_activo: Optional[bool] = None
    dsp_denoise_activo: Optional[bool] = None
    dsp_agc_activo: Optional[bool] = None
    bleed_suppression_activo: Optional[bool] = None
    glosario_contextual: Optional[str] = None
    fast_test_mode: Optional[bool] = None
    origen_audio: Optional[str] = None

class EditWordRequest(BaseModel):
    segment_index: int
    word_index: int
    new_text: str

class SuggestWordRequest(BaseModel):
    sentence: str
    dubious_word: str

class RenameSpeakerRequest(BaseModel):
    old_name: str
    new_name: str

class CustomExtractRequest(BaseModel):
    start_time: float
    end_time: float

class ForensicQuestionRequest(BaseModel):
    question: str

# --- Telemetry & Multi-Node Mesh Endpoints ---

@app.get("/api/telemetry")
async def get_telemetry():
    telemetry = get_system_telemetry()
    telemetry["session_state"] = {
        "active_session_id": audio_manager.active_session_id,
        "is_recording": audio_manager.is_recording,
        "current_block_num": audio_manager.current_block_num,
        "live_text": audio_manager.live_stream_text,
        "pipeline_stage": audio_manager.pipeline_stage,
        "pipeline_progress": audio_manager.pipeline_progress,
        "live_acoustics": audio_manager.live_acoustics,
        "active_nodes": audio_manager.node_mesh.list_active_nodes()
    }
    return telemetry

@app.get("/api/nodos")
async def get_nodes():
    return audio_manager.node_mesh.list_active_nodes()

@app.websocket("/ws/telemetry")
async def websocket_telemetry(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            t = get_system_telemetry()
            t["session_state"] = {
                "active_session_id": audio_manager.active_session_id,
                "is_recording": audio_manager.is_recording,
                "current_block_num": audio_manager.current_block_num,
                "live_text": audio_manager.live_stream_text,
                "pipeline_stage": audio_manager.pipeline_stage,
                "pipeline_progress": audio_manager.pipeline_progress,
                "live_acoustics": audio_manager.live_acoustics,
                "active_nodes": audio_manager.node_mesh.list_active_nodes()
            }
            await websocket.send_json(t)
            await asyncio.sleep(1.0)
    except WebSocketDisconnect:
        pass
    except Exception:
        pass

# --- WebSocket Multi-Device Audio Streaming ---

@app.websocket("/stream_audio")
async def websocket_stream_audio(
    websocket: WebSocket,
    node_id: str = Query(default="local_master"),
    label: str = Query(default="Micrófono Principal"),
    role: str = Query(default="General")
):
    await websocket.accept()
    client_ip = websocket.client.host if websocket.client else "127.0.0.1"
    audio_manager.node_mesh.register_node(node_id=node_id, label=label, role=role, ip=client_ip)
    try:
        while True:
            data = await websocket.receive_bytes()
            if data:
                res = await audio_manager.ingest_audio_chunk(data, node_id=node_id)
                await websocket.send_json(res)
    except WebSocketDisconnect:
        audio_manager.node_mesh.disconnect_node(node_id)
    except Exception as e:
        audio_manager.node_mesh.disconnect_node(node_id)
        try:
            await websocket.send_json({"error": str(e)})
        except Exception:
            pass

# --- Sessions Endpoints ---

@app.post("/api/sesiones")
async def create_session(req: CreateSessionRequest):
    cfg = session_manager.create_session(
        session_id=req.session_id,
        config=req.model_dump(exclude_none=True) if hasattr(req, "model_dump") else req.dict(exclude_none=True)
    )
    return cfg

@app.get("/api/sesiones")
async def list_sessions():
    return session_manager.list_sessions()

@app.get("/api/sesiones/{session_id}")
async def get_session(session_id: str):
    cfg = session_manager.get_config(session_id)
    blocks = session_manager.list_blocks(session_id)
    profiles = session_manager.get_enrolled_profiles_metadata(session_id)
    capitulos = session_manager.get_capitulos(session_id)
    return {
        "session_id": session_id,
        "config": cfg,
        "blocks": blocks,
        "profiles": profiles,
        "capitulos": capitulos,
        "active_nodes": audio_manager.node_mesh.list_active_nodes(),
        "is_active_recording": (audio_manager.active_session_id == session_id and audio_manager.is_recording)
    }

@app.post("/api/sesiones/{session_id}/config")
async def update_session_config(session_id: str, req: UpdateConfigRequest):
    dump = req.model_dump(exclude_none=True) if hasattr(req, "model_dump") else req.dict(exclude_none=True)
    return session_manager.update_config(session_id, dump)

# --- Biometrics Enrollment & Retroactive Speaker Renaming ---

def _decode_any_audio_to_pcm16(file_bytes: bytes) -> tuple:
    """
    Decodifica cualquier formato de audio (.wav, .webm, .opus, .mp3, .ogg, .m4a)
    a PCM16 16000Hz Mono usando wave estándar o PyAV (av).
    """
    import numpy as np
    # 1. Intentar como WAV estándar primero
    try:
        with wave.open(io.BytesIO(file_bytes), "rb") as wf:
            channels = wf.getnchannels()
            sr = wf.getframerate()
            frames = wf.readframes(wf.getnframes())
            pcm_data = np.frombuffer(frames, dtype=np.int16)
            if channels > 1:
                pcm_data = pcm_data[::channels]
            return pcm_data, sr
    except Exception:
        pass

    # 2. Decodificar formatos comprimidos (WebM/Opus del navegador, MP3, M4A) con PyAV
    try:
        import av
        container = av.open(io.BytesIO(file_bytes))
        resampler = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
        chunks = []
        for frame in container.decode(audio=0):
            for resampled in resampler.resample(frame):
                chunks.append(resampled.to_ndarray().flatten())
        if chunks:
            return np.concatenate(chunks).astype(np.int16), SAMPLE_RATE
    except Exception:
        pass

    # 3. Último recurso: PCM16 crudo
    return np.frombuffer(file_bytes[: (len(file_bytes) // 2) * 2], dtype=np.int16), SAMPLE_RATE

@app.post("/api/sesiones/{session_id}/enrolar")
async def enroll_voice(
    session_id: str,
    nombre: str = Form(...),
    audio_file: UploadFile = File(...)
):
    import numpy as np
    file_bytes = await audio_file.read()
    pcm_data, sr = _decode_any_audio_to_pcm16(file_bytes)

    # Aplicar el MISMO pipeline DSP que a los bloques de reunión para consistencia acústica total
    clean_bytes, dsp_metrics = audio_manager.dsp.process_pcm_bytes(
        pcm_data.tobytes(),
        enable_bandpass=True,
        enable_denoise=True,
        enable_agc=True
    )
    clean_pcm = np.frombuffer(clean_bytes, dtype=np.int16)
    dur_seg = round(len(clean_pcm) / float(sr), 2)
    snr_db = dsp_metrics.get("snr_db", 0.0)

    if dur_seg >= 4.0 and snr_db >= 14.0:
        calidad = "Óptima"
    elif dur_seg >= 2.5 and snr_db >= 8.0:
        calidad = "Aceptable"
    else:
        calidad = "Baja - Regrabar"

    embedding = await asyncio.to_thread(
        audio_manager.biometrics.extract_multiwindow_embedding,
        clean_pcm,
        sr,
        3,
        3.0
    )

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(clean_bytes)

    saved_profile = session_manager.enroll_speaker(
        session_id=session_id,
        speaker_name=nombre,
        embedding=embedding.tolist(),
        wav_bytes=buf.getvalue(),
        quality_meta={
            "snr_db": snr_db,
            "duracion_seg": dur_seg,
            "calidad": calidad
        }
    )

    return {
        "status": "enrolled",
        "nombre": nombre,
        "embedding_dims": len(embedding),
        "duracion_muestra_seg": dur_seg,
        "snr_db": snr_db,
        "calidad": calidad,
        "muestra": saved_profile["muestra_wav"]
    }

@app.get("/api/sesiones/{session_id}/perfiles")
async def get_profiles(session_id: str):
    return session_manager.get_enrolled_profiles_metadata(session_id)

@app.get("/api/sesiones/{session_id}/perfiles/audio/{filename}")
async def get_profile_audio(session_id: str, filename: str):
    """Permite escuchar directamente la muestra .wav enrolada para auditar ruido/calidad."""
    wav_path = session_manager.get_session_dir(session_id) / "perfiles_voz_muestras" / filename
    if not wav_path.exists():
        raise HTTPException(status_code=404, detail="Muestra de voz no encontrada")
    return FileResponse(path=str(wav_path), media_type="audio/wav", filename=filename)

@app.delete("/api/sesiones/{session_id}/perfiles/{speaker_name}")
async def delete_profile(session_id: str, speaker_name: str):
    return session_manager.delete_speaker_profile(session_id, speaker_name)

@app.post("/api/sesiones/{session_id}/renombrar-locutor")
async def rename_speaker(session_id: str, req: RenameSpeakerRequest):
    """
    Permite renombrar retroactivamente a un 'Invitado X' en todos los bloques de la reunión
    y promover su huella vocal a perfiles.json.
    """
    guest_emb = None
    session_guests = audio_manager.biometrics.guest_centroids.get(session_id, {})
    if req.old_name in session_guests:
        guest_emb = session_guests[req.old_name].tolist()

    return session_manager.rename_speaker_retroactively(
        session_id=session_id,
        old_name=req.old_name,
        new_name=req.new_name,
        guest_embedding=guest_emb
    )

# --- Capture & Upload Control ---

@app.post("/api/sesiones/{session_id}/iniciar-captura")
async def start_capture(session_id: str):
    audio_manager.start_recording(session_id)
    return {
        "status": "recording_started",
        "session_id": session_id,
        "block_num": audio_manager.current_block_num
    }

@app.post("/api/sesiones/{session_id}/detener-captura")
async def stop_capture(session_id: str):
    res = await asyncio.to_thread(audio_manager.stop_recording)
    return {
        "status": "recording_stopped",
        "session_id": session_id,
        "last_block_consolidated": res
    }

@app.post("/api/sesiones/{session_id}/cargar-audio-prueba")
async def upload_test_audio(session_id: str, audio_file: UploadFile = File(...)):
    raw_bytes = await audio_file.read()
    pcm_data, sr = await asyncio.to_thread(_decode_any_audio_to_pcm16, raw_bytes)
    pcm_bytes = pcm_data.tobytes()

    blocks = session_manager.list_blocks(session_id)
    block_num = len(blocks) + 1
    start_sec = sum([b.get("duracion_seg", 0) for b in blocks])
    dur_sec = len(pcm_bytes) / BYTES_PER_SECOND
    end_sec = start_sec + dur_sec

    res = await asyncio.to_thread(
        audio_manager.process_block_pipeline,
        session_id,
        block_num,
        start_sec,
        end_sec,
        pcm_bytes
    )
    return {"status": "test_audio_processed", "block": res}

@app.post("/api/sesiones/{session_id}/bloques/{block_dir_name}/reprocesar")
async def reprocess_block(session_id: str, block_dir_name: str):
    """Reprocesa un bloque existente con los perfiles actuales y asignación Húngara."""
    try:
        res = await asyncio.to_thread(
            audio_manager.reprocess_existing_block,
            session_id,
            block_dir_name
        )
        return {"status": "reprocessed", "block": res}
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/sesiones/{session_id}/recalibrar-perfiles")
async def recalibrate_profiles(session_id: str):
    """Recalibra las huellas biométricas desde sus .wav usando extracción multi-ventana WeSpeaker."""
    return await asyncio.to_thread(audio_manager.recalibrate_session_profiles, session_id)

@app.get("/api/sesiones/{session_id}/exportar-expediente")
async def export_dossier(session_id: str, format: str = Query(default="html")):
    """Exporta el expediente forense completo de la sesión en HTML imprimible o Markdown."""
    info = await asyncio.to_thread(session_manager.export_forensic_dossier, session_id)
    if format == "md":
        return FileResponse(path=info["md_path"], media_type="text/markdown", filename=Path(info["md_path"]).name)
    return FileResponse(path=info["html_path"], media_type="text/html", filename=info["html_filename"])

# --- Blocks & Forensics ---

@app.get("/api/sesiones/{session_id}/bloques/{block_dir_name}")
async def get_block(session_id: str, block_dir_name: str):
    data = session_manager.get_block_data(session_id, block_dir_name)
    if not data:
        raise HTTPException(status_code=404, detail="Bloque no encontrado")
    return data

@app.get("/api/sesiones/{session_id}/bloques/{block_dir_name}/audio")
async def get_block_audio(session_id: str, block_dir_name: str):
    wav_path = session_manager.get_session_dir(session_id) / block_dir_name / "audio.wav"
    if not wav_path.exists():
        raise HTTPException(status_code=404, detail="Audio del bloque no encontrado")
    return FileResponse(path=str(wav_path), media_type="audio/wav", filename="audio.wav")

@app.post("/api/sesiones/{session_id}/bloques/{block_dir_name}/editar-palabra")
async def edit_word(session_id: str, block_dir_name: str, req: EditWordRequest):
    try:
        return session_manager.edit_word_text(
            session_id=session_id,
            block_dir_name=block_dir_name,
            segment_index=req.segment_index,
            word_index=req.word_index,
            new_text=req.new_text
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/sesiones/{session_id}/sugerir-palabra")
async def suggest_word_repair(session_id: str, req: SuggestWordRequest):
    suggestions = audio_manager.llm.suggest_contextual_word_repair(req.sentence, req.dubious_word)
    return {"dubious_word": req.dubious_word, "suggestions": suggestions}

# --- Global Index, Custom Mega-Blocks & Forensic RAG Chat ---

@app.post("/api/sesiones/{session_id}/consolidar")
async def consolidate_session(session_id: str):
    blocks = session_manager.list_blocks(session_id)
    if not blocks:
        raise HTTPException(status_code=400, detail="La sesión no contiene bloques para consolidar.")

    blocks_summary_data = []
    for b in blocks:
        b_name = b["dir_name"]
        data = session_manager.get_block_data(session_id, b_name)
        start_min = int(b.get("inicio_ms", 0) / 60000)
        end_min = int(b.get("fin_ms", 0) / 60000)
        blocks_summary_data.append({
            "bloque": b.get("bloque", 1),
            "tiempo_str": f"{start_min:02d}:00 - {end_min:02d}:00",
            "inicio_sec": b.get("inicio_ms", 0) / 1000.0,
            "fin_sec": b.get("fin_ms", 0) / 1000.0,
            "locutores": b.get("locutores", []),
            "resumen_md": data.get("resumen_md", "")
        })

    capitulos_data = await asyncio.to_thread(audio_manager.llm.generate_global_index, session_id, blocks_summary_data)
    session_manager.save_capitulos(session_id, capitulos_data)
    return {"status": "consolidated", "capitulos": capitulos_data}

@app.get("/api/sesiones/{session_id}/capitulos")
async def get_capitulos(session_id: str):
    caps = session_manager.get_capitulos(session_id)
    if not caps:
        raise HTTPException(status_code=404, detail="La sesión aún no ha sido consolidada.")
    return caps

@app.post("/api/sesiones/{session_id}/extracto-personalizado")
async def custom_extract(session_id: str, req: CustomExtractRequest):
    if req.end_time <= req.start_time:
        raise HTTPException(status_code=400, detail="end_time debe ser mayor a start_time")

    dialogue_slice = session_manager.get_dialogue_slice(session_id, req.start_time, req.end_time)
    if not dialogue_slice:
        raise HTTPException(status_code=404, detail="No se encontraron intervenciones en el rango especificado.")

    return await asyncio.to_thread(
        audio_manager.llm.generate_custom_extract,
        session_id,
        req.start_time,
        req.end_time,
        dialogue_slice
    )

@app.post("/api/sesiones/{session_id}/preguntar")
async def ask_session_rag(session_id: str, req: ForensicQuestionRequest):
    """Asistente Forense RAG: Responde preguntas sobre la sesión con citas exactas [MM:SS]."""
    all_segs = session_manager.get_all_session_segments(session_id)
    return await asyncio.to_thread(audio_manager.llm.ask_forensic_rag, session_id, req.question, all_segs)

# --- Static Frontend Serving ---

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

@app.get("/")
async def serve_index():
    index_file = FRONTEND_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {"message": "AUDITORIO V2 ULTRA Backend activo."}

@app.get("/mobile")
async def serve_mobile():
    mobile_file = FRONTEND_DIR / "mobile.html"
    if mobile_file.exists():
        return FileResponse(mobile_file)
    return {"message": "Cliente móvil no encontrado."}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host=SERVER_HOST, port=SERVER_PORT, reload=False)
