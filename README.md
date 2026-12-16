<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:0F172A,50:1E3A8A,100:0284C7&height=200&section=header&text=Auditorio%20Forensic%20AI&fontSize=44&fontColor=F8FAFC&desc=Diarizaci%C3%B3n%20On-Premise%2C%20Custodia%20SHA-256%20%2B%20RAG%20Forense%20v3.0&descSize=16&descColor=BAE6FD" width="100%" />

# 🎙️ Auditorio Forensic AI v3.0 — Plataforma Forense On-Premise & Cadena de Custodia

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Render%20Online-00E5FF?logo=render&logoColor=black&style=for-the-badge)](https://auditorio-forensic-showcase.onrender.com) [![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white&style=for-the-badge)](https://www.python.org/) [![FastAPI](https://img.shields.io/badge/Backend-FastAPI%20%2B%20SQLite%20WAL-009688?logo=fastapi&logoColor=white&style=for-the-badge)](https://fastapi.tiangolo.com/) [![React](https://img.shields.io/badge/Frontend-React%2018%20%2B%20Vite-2563EB?logo=react&logoColor=white&style=for-the-badge)](https://react.dev/) [![Faster-Whisper](https://img.shields.io/badge/ASR-Faster--Whisper-6366F1?style=for-the-badge)](https://github.com/SYSTRAN/faster-whisper) [![PyAnnote](https://img.shields.io/badge/Biometr%C3%ADa-PyAnnote%203.1%20%2B%20H%C3%BAngaro-EC4899?style=for-the-badge)](https://github.com/pyannote/pyannote-audio) [![Custody](https://img.shields.io/badge/Custodia-SHA--256%20Inmutable-10B981?style=for-the-badge)](backend/custody_store.py)

</div>

---

### 🌟 Propuesta Comercial & Problema que Resuelve

🌐 **Demo Interactiva en Vivo:** [https://auditorio-forensic-showcase.onrender.com](https://auditorio-forensic-showcase.onrender.com)

Estudios jurídicos, concejos municipales, universidades, fiscalías y comités médicos **no pueden subir grabaciones confidenciales a APIs en la nube**; sin embargo, los transcriptores locales tradicionales colapsan frente a **ruido ambiental**, **solapamiento entre micrófonos (*Audio Bleed*)**, **alteraciones post-cierre** y **saturas de VRAM**.

**Auditorio Forensic AI v3.0** entrega una solución comercial **100% On-Premise** con **arquitectura Dual-Mode**:

1. **Interactive Showcase (Render Static Site):** Vitrina demostrativa sin GPU (`VITE_APP_MODE=showcase`) con cambio de rol en 1 clic, editor *Human-in-the-Loop*, simulador RAG con citas `[MM:SS]`, preflight hardware y verificador criptográfico público `/verificar`.
2. **Núcleo Productivo On-Premise (FastAPI + Worker GPU + Ollama):** Backend RBAC con JWT HS256, Cadena de Custodia `SHA-256`, cola persistente SQLite WAL con recuperación ante caídas, aprovisionamiento automático *Verify-First* acorde al hardware y malla acústica multi-dispositivo `/mobile`.

---

## 🔐 Arquitectura Desacoplada por Rol (RBAC) & Verificador Público

| Ruta SPA | Rol Autorizado | Responsabilidades Clave | Restricciones de Seguridad (HTTP 401/403/409) |
| :--- | :--- | :--- | :--- |
| `/` · `/arquitectura` | **Público** | Vitrina comercial, arquitectura dual y acceso por rol en Showcase | No expone expedientes reales |
| `/verificar` | **Público (Sin login)** | Verificador de integridad por código `AUD-...` o hash `SHA-256` + prueba de alteración | Nunca expone audio ni transcripción |
| `/sala` | **`operador`**, `admin` | Malla WebSocket `/mobile` (SNR/RMS/GCC-PHAT), sesiones y cola SQLite de jobs | No edita palabras ni sella ni reabre actas |
| `/actas` | **`secretario`**, `admin` | Edición *Human-in-the-Loop* (`<0.60`), renombre retroactivo, **Sellado SHA-256** y exportación HTML/MD | Bloqueo `409 Conflict` tras sellado; no reabre expedientes |
| `/auditoria` | **`auditor`**, `secretario`, `admin` | Consulta solo lectura e **Interrogatorio Forense RAG** con citas clicables `[MM:SS]` | Estrictamente solo lectura (`403` en mutaciones) |
| `/admin` | **`admin` (Director)** | Preflight & Bootstrap *Verify-First*, usuarios RBAC, reapertura auditada y bitácora SHA-256 | Trazabilidad total en `audit_logs` encadenados |

---

## 🏛️ Arquitectura del Sistema (Cola Persistente & Dual-Mode)

```mermaid
flowchart TD
    subgraph Client["CAPA DE PRESENTACION - REACT 18 LAZY RBAC"]
        Pub["Publico: Vitrina + /verificar SHA-256"]
        Roles["Consolas Lazy: /sala · /actas · /auditoria · /admin"]
        Mob["Malla Movil WebSocket (/mobile · PCM 16 kHz)"]
    end

    subgraph API["GATEWAY FASTAPI + SEGURIDAD V3"]
        Auth["RBAC JWT HS256 + Cadena de Custodia"]
        Cust["SQLite WAL: session_custody + audit_logs encadenados"]
        Queue["Cola Persistente: processing_jobs"]
    end

    subgraph Worker["WORKER GPU / CPU SECUENCIAL + VRAM FLUSH"]
        Boot["model_bootstrap.py (Verify-First 4 Perfiles HW)"]
        DSP["DSP Butterworth/Wiener/AGC + GCC-PHAT"]
        AI["PyAnnote 3.1 + Biometria 512D (Cache QR) + Faster-Whisper"]
        RAG["Ollama Local (Probe 0.6s) + Fallback Determinista"]
    end

    Mob -->|"/stream_audio"| DSP
    Pub --> Auth
    Roles -->|Bearer JWT| Auth
    Auth --> Cust
    Auth --> Queue
    Queue --> Worker
    Boot --> AI
    DSP --> AI
    AI --> RAG
```

---

## ⚡ Auditoría & Optimización de Modelos IA (`perf/models`)

Durante la auditoría técnica de latencia y estabilidad en GPU/CPU se implementaron mejoras medibles sobre el motor original:

1. **Carga Perezosa & VRAM Flush (`backend/config.py`, `transcription.py`, `diarization.py`, `audio_manager.py`):** Los modelos pesados ya no bloquean el arranque (`AUDITORIO_LAZY_MODELS=1`) ni saturan la GPU de forma simultánea; se ejecutan bajo lock thread-safe con liberación explícita de VRAM entre diarización, Whisper y Ollama, además de recuperación automática `CUDA OOM -> CPU int8`.
2. **Ingesta WebSocket No Bloqueante & VAD O(1) (`backend/audio_manager.py`, `backend/vad.py`):** La transcripción en vivo corre coalescida en segundo plano sin frenar tramas PCM, y `evaluate_cut_fast()` evita copiar buffers de 15 MB por cada chunk.
3. **Caché Ortogonal Biométrica 512D (`backend/biometrics.py`):** La descomposición `np.linalg.qr`, la base DCT y los bancos Mel por `sample_rate` se precalculan en `__init__` en lugar de recomputarse en cada segmento.
4. **Sondeo Rápido Ollama & RAG Normalizado (`backend/llm_ollama.py`):** Cliente `httpx` persistente con probe de `0.6s` (caché 15s) que evita esperas de `120s` cuando Ollama está apagado, sumado a normalización de tildes en español (`"objecion"` encuentra `"objeción"`).

---

## 🖥️ Aprovisionamiento Automático *Verify-First* Hardware-Aware

El módulo [`backend/model_bootstrap.py`](backend/model_bootstrap.py) y el CLI [`scripts/bootstrap_models.py`](scripts/bootstrap_models.py) siguen una política estricta **Verify-First**:

- **Si los modelos compatibles ya existen y pasan verificación**, informa `[OK]` y **no descarga nada**.
- **Si falta algún modelo**, selecciona el perfil óptimo según GPU/VRAM/RAM y descarga únicamente lo necesario:

| Perfil | Condición Hardware | Faster-Whisper | Beam / Compute | LLM Local Ollama |
| :--- | :--- | :--- | :--- | :--- |
| `gpu_high` | CUDA + VRAM >= 7.5 GB | `large-v3-turbo` | `cuda / float16` (beam 5) | `qwen2.5:7b-instruct` |
| `gpu_mid` | CUDA + VRAM 3.5–7.4 GB | `medium` | `cuda / int8_float16` (beam 3) | `qwen2.5:3b` |
| `cpu_high` | CPU + RAM >= 14 GB | `small` | `cpu / int8` (beam 2) | `llama3.2:3b` |
| `cpu_lite` | CPU + RAM < 14 GB | `base` | `cpu / int8` (beam 1) | `qwen2.5:1.5b` |

```powershell
# 1. Solo verificar estado del hardware y modelos locales (no descarga nada)
python scripts/bootstrap_models.py --check

# 2. Verificar e instalar únicamente los modelos faltantes acordes a tu máquina
python scripts/bootstrap_models.py --auto-install
```

---

## 🚀 Guía de Ejecución (Dual-Mode)

### 1. Render.com Showcase (Gratis, Sin GPU)
El archivo [`render.yaml`](render.yaml) publica `web/` como **Static Site** con `VITE_APP_MODE=showcase` y reescritura SPA (`/* -> /index.html`).

### 2. Producción On-Premise (Docker Compose con Worker Desacoplado)
```powershell
docker compose up --build -d
# Incluye servicio opcional con Ollama local:
# docker compose --profile ollama up --build -d
```

### 3. Desarrollo Local & Suite de Pruebas
```powershell
# Pruebas Backend (DSP/Húngaro + RBAC/Custodia SHA-256/Cola SQLite/Bootstrap)
$env:AUDITORIO_SKIP_CUDA_PROBE="1"; $env:AUDITORIO_LAZY_MODELS="1"
python tests/test_hungarian_and_dsp.py
python tests/test_v3_forensic_rbac_custody.py

# Pruebas, Lint y Build Frontend SPA
npm --prefix web install
npm --prefix web test
npm --prefix web run lint
npm --prefix web run build
```

---

<div align="center">
  <img src="https://capsule-render.vercel.app/api?type=waving&color=0:0284C7,50:1E3A8A,100:0F172A&height=110&section=footer&text=Auditorio%20Forensic%20AI%20v3.0%20%C2%B7%20Custodia%20On-Premise&fontSize=18&fontColor=F8FAFC" width="100%" />
</div>
