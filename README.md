<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:0F172A,50:1E3A8A,100:0284C7&height=200&section=header&text=Auditorio%20Forensic%20AI&fontSize=44&fontColor=F8FAFC&desc=Diarizaci%C3%B3n%20Ac%C3%BAstica%20Multi-Canal%2C%20DSP%20%2B%20RAG%20Forense%20V2.5%20ULTRA&descSize=16&descColor=BAE6FD" width="100%" />

# 🎙️ Auditorio Forensic AI — Diarización Acústica, DSP & Análisis Semántico

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white&style=for-the-badge)](https://www.python.org/) [![FastAPI](https://img.shields.io/badge/Backend-FastAPI%20%2B%20WebSockets-009688?logo=fastapi&logoColor=white&style=for-the-badge)](https://fastapi.tiangolo.com/) [![Faster-Whisper](https://img.shields.io/badge/ASR-Faster--Whisper-6366F1?style=for-the-badge)](https://github.com/SYSTRAN/faster-whisper) [![PyAnnote](https://img.shields.io/badge/Biometr%C3%ADa-PyAnnote%203.1%20%2B%20H%C3%BAngaro-EC4899?style=for-the-badge)](https://github.com/pyannote/pyannote-audio) [![Ollama](https://img.shields.io/badge/LLM%20Local-Ollama%20RAG-10B981?style=for-the-badge)](https://ollama.com/) [![SciPy](https://img.shields.io/badge/DSP-Butterworth%20%2B%20GCC--PHAT-F59E0B?style=for-the-badge)](https://scipy.org/)

</div>

---

### 🌟 Resumen Ejecutivo & Problema que Resuelve

En audiencias, mesas técnicas y reuniones con múltiples micrófonos, los sistemas de transcripción convencionales colapsan ante cuatro problemas físicos críticos: **ruido ambiental estacionario**, **solapamiento acústico entre micrófonos (*Audio Bleed*)**, **interrupciones rápidas de < 0.5 s** y **participantes no registrados previamente**.

**Auditorio Forensic AI (V2.5 ULTRA)** resuelve este escenario mediante una arquitectura híbrida en tiempo real que combina una **malla acústica multi-dispositivo sobre WebSockets (`/mobile`)**, un **motor DSP + cancelación de fase GCC-PHAT**, **diarización multi-escala con Micro-VAD (0.30 s)**, **biometría vocal Open-Set 512D + Asignación Húngara**, **Faster-Whisper contextual** y un **Asistente Forense RAG local (Ollama)** capaz de responder preguntas citando el instante exacto `[MM:SS]`.

---

## 🏛️ Arquitectura del Sistema (Pipeline Acústico-Semántico)

```mermaid
flowchart TD
    subgraph Captura["CAPTURA DISTRIBUIDA - PCM 16 kHz"]
        A["Micrófono Local Master"]
        B["Smartphones en Malla WebSocket (/mobile)"]
    end

    subgraph DSP["ETAPA 1 Y 2: ACOUSTICS ENGINE"]
        C["DSPEnhancerEngine (Butterworth 85-7600 Hz + Wiener + AGC)"]
        D["AudioBleedSeparatorEngine (GCC-PHAT + TF-Harmonic-SoftMask)"]
    end

    subgraph IA["ETAPA 3 Y 4: INTELLIGENCE ENGINE"]
        E["Diarization (Macro 2.4s + Micro-VAD 0.30s)"]
        F["Biometrics Open-Set 512D + Algoritmo Húngaro"]
        G["Faster-Whisper Multi-Pasada (Context Carryover)"]
        H["Ollama RAG (qwen2.5:7b-instruct / llama3.2:3b)"]
    end

    subgraph UI["INTERFAZ FORENSE Y PERSISTENCIA"]
        I["SessionManager (Validado contra Path Traversal)"]
        J["Dashboard 3 Paneles + Espectrograma FFT (:8000)"]
    end

    A -->|PCM Bytes| C
    B -->|WebSocket /stream_audio| C
    C -->|Señal Normalizada SNR dB| D
    D -->|Streams Limpios| E
    E -->|Turnos y Colisiones| F
    F -->|Identidad + Invitado N| G
    G -->|Transcripción + Confianza < 0.60| H
    H -->|Acta 4 Secciones + Citas MM:SS| J
    G --> I
    I <--> J

    classDef cap fill:#1E293B,stroke:#38BDF8,stroke-width:2px,color:#F1F5F9;
    classDef dsp fill:#311042,stroke:#EC4899,stroke-width:2px,color:#F1F5F9;
    classDef ia fill:#064E3B,stroke:#10B981,stroke-width:2px,color:#F1F5F9;
    classDef ui fill:#0F172A,stroke:#6366F1,stroke-width:2px,color:#F1F5F9;

    class A,B cap;
    class C,D dsp;
    class E,F,G,H ia;
    class I,J ui;
```

---

## 🔀 Flujo de Ejecución Forense en Tiempo Real

```mermaid
sequenceDiagram
    autonumber
    actor Nodos as Micrófonos / Móviles (/mobile)
    participant API as FastAPI + AudioManager
    participant DSP as DSP + Anti-Bleed GCC-PHAT
    participant BIO as PyAnnote + Biometrics (Húngaro)
    participant ASR as Faster-Whisper + Ollama RAG
    participant Web as Laboratorio Forense Web

    Nodos->>API: Stream PCM 16 kHz vía WebSocket (/stream_audio)
    API->>DSP: Filtrado Butterworth + Wiener + AGC + GCC-PHAT
    DSP-->>API: Audio limpio + métrica SNR (dB) + colisiones
    API->>BIO: Micro-VAD (0.30 s) + Embeddings 512D (CMVN + EMA)
    BIO-->>API: Asignación óptima Húngara (Enrolados + Invitado N)
    API->>ASR: Transcripción con initial_prompt y Context Carryover
    ASR-->>Web: Palabras con confianza < 0.60 marcadas + Acta 4 secciones
    Web->>API: Consulta RAG (/api/sesiones/{id}/preguntar)
    API-->>Web: Respuesta fundamentada con citas exactas [MM:SS]
```

---

## ⚙️ Módulos de Ingeniería y Decisiones Clave

| Dimensión Técnica | Implementación en `backend/` | Detalle Clave |
| :--- | :--- | :--- |
| **Acondicionamiento Acústico** | `backend/dsp_enhancer.py` | Pasa-banda Butterworth 4.º orden (`85–7600 Hz`), reducción espectral adaptativa Wiener y AGC (`-20.0 dBFS`). |
| **Anti-Bleed y Solapamientos** | `backend/bleed_separator.py` | Detección de fuga entre canales por correlación de fase **GCC-PHAT** + separación monocanal `TF-Harmonic-SoftMask`. |
| **Diarización Multi-Escala** | `backend/diarization.py` | Ventanas macro (`2.4 s`) + Micro-VAD capaz de capturar interrupciones rápidas desde **`0.30 s`**. |
| **Biometría Open-Set** | `backend/biometrics.py` | Centroides adaptativos EMA para persistencia de `Invitado N`, renombrado retroactivo en 1 clic y asignación Húngara. |
| **Transcripción Contextual** | `backend/transcription.py` | Faster-Whisper multi-pasada con inyección de glosario, filtro anti-alucinación y sugerencia IA para palabras `< 0.60`. |
| **Seguridad & Sesiones** | `backend/session_manager.py` · `backend/main.py` | `_validate_session_id()` bloquea path traversal (`..`, `/`, `\`), CORS configurable (`CORS_ORIGINS`) y HTTP `400` ante IDs inválidos. |

---

## 📂 Estructura del Repositorio

```text
auditorio-forensic-ai/
├── backend/
│   ├── main.py              # FastAPI REST + WebSockets + validación de sesiones
│   ├── config.py            # Parámetros acústicos, loader DLL CUDA 12 y variables .env
│   ├── audio_manager.py     # Orquestación en vivo de malla, bloques y pipeline IA
│   ├── dsp_enhancer.py      # Butterworth 4.º orden + Wiener + AGC
│   ├── bleed_separator.py   # Cancelación de Audio Bleed (GCC-PHAT) y máscaras TF
│   ├── diarization.py       # Micro-VAD y diarización multi-escala
│   ├── biometrics.py        # Embeddings Open-Set + Algoritmo Húngaro
│   ├── transcription.py     # Faster-Whisper contextual con detección de confianza
│   ├── llm_ollama.py        # Actas forenses 4 secciones + RAG con citas [MM:SS]
│   ├── node_mesh.py         # Gestión de nodos móviles remotos WebSocket
│   ├── session_manager.py   # Persistencia segura de sesiones, bloques y perfiles
│   └── telemetry.py         # Monitoreo en vivo CPU / RAM / GPU VRAM
├── frontend/                # Interfaz 3 paneles + Espectrograma FFT + /mobile
├── docs/                    # Documentación maestra y arquitectura distribuida
├── scripts/                 # Auditoría de salud y recalibración de sesiones
├── tests/
│   └── test_hungarian_and_dsp.py  # Pruebas unitarias de DSP, Anti-Bleed y Húngaro
├── demo_defensa_v2.py       # Modo consola para demostración técnica paso a paso
├── .env.example             # Plantilla limpia de configuración (HF_TOKEN / Ollama)
└── requirements.txt / requirements_cuda12.txt
```

---

## 🚀 Instalación, Ejecución y Pruebas

### 1. Configurar entorno y variables
```bash
cp .env.example .env
# Agrega HF_TOKEN=... en .env para habilitar pyannote/speaker-diarization-3.1
# Opcional: CORS_ORIGINS=http://localhost:8000

pip install -r requirements.txt
# Para GPU NVIDIA CUDA 12:
# pip install -r requirements_cuda12.txt
```

### 2. Verificación unitaria (DSP + Anti-Bleed + Asignación Húngara)
```bash
python tests/test_hungarian_and_dsp.py
```

### 3. Iniciar plataforma web o modo consola
```bash
# Servidor FastAPI (:8000) + Malla móvil en http://<IP_LOCAL>:8000/mobile
iniciar_sistema.bat

# O demostración técnica directa en consola
python demo_defensa_v2.py
```

---

## 📚 Documentación Complementaria
* [Documentación Maestra del Sistema](docs/DOCUMENTACION_MAESTRA_AUDITORIO.md)
* [Arquitectura IA y Biometría](docs/README_ARQUITECTURA_IA.md)
* [Arquitectura en Segundo Plano y Malla de Dispositivos](docs/ARQUITECTURA_SEGUNDO_PLANO_Y_DISPOSITIVOS.md)
