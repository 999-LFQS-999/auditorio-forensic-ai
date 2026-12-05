# Auditorio Forensic AI — Diarización Acústica, DSP Multi-Canal y RAG Semántico (V2.5 ULTRA)

Plataforma de análisis acústico forense y actas inteligentes diseñada para detectar, separar y transcribir múltiples locutores en reuniones o audiencias con solapamientos (*Audio Bleed*), interrupciones rápidas, ruido ambiental y hablantes no registrados.

## Arquitectura del Pipeline

```text
  [Micrófono Local / Malla WebSocket Móvil (/mobile)]
                         │ PCM 16 kHz WebSockets (/stream_audio)
                         ▼
  ┌──────────────────────────────────────────────────────────────┐
  │ 1. DSP Pre-Processing (backend/dsp_enhancer.py)              │
  │    Butterworth Bandpass 85-7600 Hz + Wiener Denoise + AGC    │
  ├──────────────────────────────────────────────────────────────┤
  │ 2. Anti-Bleed & Separación (backend/bleed_separator.py)      │
  │    Alineación GCC-PHAT entre nodos + Máscaras TF (SoftMask)  │
  ├──────────────────────────────────────────────────────────────┤
  │ 3. Diarización + Biometría Open-Set (diarization/biometrics) │
  │    Silero/Micro-VAD (0.30s) + PyAnnote 3.1 + Algoritmo Húngaro│
  ├──────────────────────────────────────────────────────────────┤
  │ 4. ASR + LLM Forense (transcription.py + llm_ollama.py)      │
  │    Faster-Whisper multi-pasada + Actas + RAG con citas [MM:SS]│
  └──────────────────────────────────────────────────────────────┘
                         │ FastAPI REST + WebSocket Telemetry (:8000)
                         ▼
         [Laboratorio Forense 3 Paneles + Espectrograma FFT]
```

## Características Técnicas Principales

* **Motor DSP Acústico (`backend/dsp_enhancer.py`):** Filtro pasabanda Butterworth de 4.º orden (`85–7600 Hz`), reducción espectral adaptativa Wiener y control automático de ganancia (AGC) con métrica SNR en dB.
* **Cancelación de *Audio Bleed* (`backend/bleed_separator.py`):** Detección y mitigación de cruce entre micrófonos por correlación de fase (**GCC-PHAT**) y separación monocanal mediante máscaras tiempo-frecuencia (`TF-Harmonic-SoftMask`).
* **Diarización Multi-Escala e Interrupciones Rápidas (`backend/diarization.py`):** Ventanas macro (`2.4 s`) + Micro-VAD capaz de capturar intervenciones breves desde `0.30 s`.
* **Biometría Vocal Open-Set y Asignación Húngara (`backend/biometrics.py`):** Centroides adaptativos EMA para mantener identidades consistentes de hablantes no registrados (`Invitado N`) y emparejamiento óptimo de clusters.
* **Transcripción Contextual & RAG Forense (`backend/transcription.py`, `backend/llm_ollama.py`):** Inyección de glosario en `Faster-Whisper`, marcado de palabras con confianza `<0.60` + reparación asistida por IA y consultas RAG sobre la sesión vía **Ollama** (`qwen2.5:7b-instruct` / `llama3.2:3b-instruct`).
* **Malla Acústica Multi-Dispositivo (`backend/node_mesh.py`):** Clientes móviles mediante `/mobile` conectados en tiempo real por WebSocket (`/stream_audio`).

## Estructura del Repositorio

```text
auditorio-forensic-ai/
├── backend/
│   ├── main.py              # FastAPI REST + WebSockets + validación segura de sesiones
│   ├── config.py            # Parámetros acústicos, CUDA DLL loader y variables .env
│   ├── audio_manager.py     # Orquestador de ingesta y pipeline en tiempo real
│   ├── dsp_enhancer.py      # Filtrado Butterworth, Wiener y AGC
│   ├── bleed_separator.py   # GCC-PHAT y separación tiempo-frecuencia
│   ├── diarization.py       # Micro-VAD y diarización multi-escala
│   ├── biometrics.py        # Embeddings PyAnnote/Open-Set + Algoritmo Húngaro
│   ├── transcription.py     # Faster-Whisper multi-pasada con Context Carryover
│   ├── llm_ollama.py        # Generación de actas y asistente RAG [MM:SS]
│   └── session_manager.py   # Gestión validada de sesiones, perfiles y bloques
├── frontend/                # Dashboard forense (3 paneles + vista /mobile)
├── docs/                    # Documentación técnica y guías de arquitectura
├── scripts/                 # Auditoría de salud y recalibración de sesiones
├── tests/                   # Pruebas unitarias (DSP + Asignación Húngara)
└── demo_defensa_v2.py       # Modo demostración técnica en consola
```

## Instalación y Puesta en Marcha

1. **Configura tus variables de entorno:**
   ```bash
   cp .env.example .env
   ```
   Agrega tu token de HuggingFace (`HF_TOKEN`) en `.env` para habilitar `pyannote/speaker-diarization-3.1`.
   Opcionalmente define `CORS_ORIGINS=http://localhost:8000` para restringir orígenes permitidos.

2. **Instala dependencias (CPU o CUDA 12):**
   ```bash
   pip install -r requirements.txt
   # Para entornos con GPU NVIDIA CUDA 12:
   # pip install -r requirements_cuda12.txt
   ```

3. **Ejecuta el servidor o las pruebas unitarias:**
   ```bash
   # Pruebas unitarias (DSP + Húngaro)
   python tests/test_hungarian_and_dsp.py

   # Servidor FastAPI (interfaz web en http://localhost:8000 y /mobile)
   iniciar_sistema.bat
   ```

## Documentación Complementaria
* [Documentación Maestra del Sistema](docs/DOCUMENTACION_MAESTRA_AUDITORIO.md)
* [Arquitectura IA](docs/README_ARQUITECTURA_IA.md)
* [Arquitectura en Segundo Plano y Malla Móvil](docs/ARQUITECTURA_SEGUNDO_PLANO_Y_DISPOSITIVOS.md)
