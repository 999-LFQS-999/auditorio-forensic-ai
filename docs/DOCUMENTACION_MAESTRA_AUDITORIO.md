# DOCUMENTACIÓN MAESTRA DE INGENIERÍA: SISTEMA "AUDITORIO" (V2.5 ULTRA)

**Título del Proyecto:** Diarización Acústica y Análisis Semántico mediante Whisper y PyAnnote  
**Autor:** Luis Fernando Quispe Sullca  
**Alcance Funcional:** Detectar, separar y transcribir a múltiples locutores en grabaciones de reuniones en tiempo real y por lotes asíncronos, resolviendo **solapamientos acústicos (*Audio Bleed*)**, **interrupciones rápidas**, **ruido ambiental** y **hablantes no registrados (*Open-Set*)**.  
**Versión Documentada:** `V2.5 ULTRA FORENSE` (con respaldo de línea base en `v1_auditorio_base/`).

---

## 1. Resumen Ejecutivo y Estructura de Versiones

El proyecto se encuentra organizado en `E:\IA 2\audios\` en dos versiones independientes más la documentación de arquitectura:

| Ruta | Contenido | Propósito |
| :--- | :--- | :--- |
| **`E:\IA 2\audios\` (Raíz)** | **AUDITORIO V2.5 ULTRA** (ejecutable directamente) | Versión máxima en producción: PyAnnote 3.1 neuronal, WeSpeaker ResNet34, Faster-Whisper, DSP Wiener/Butterworth, GCC-PHAT Bleed, Chat RAG y auditoría de perfiles. |
| [`v1_auditorio_base/`](file:///e:/IA%202/audios/v1_auditorio_base) | **Versión 1.0 Base** | Respaldo íntegro del blueprint inicial (FastAPI + VAD + Whisper + Ollama + Dashboard 3 paneles). |
| [`v2_auditorio_ultra/`](file:///e:/IA%202/audios/v2_auditorio_ultra) | **Copia empaquetada de V2.5 ULTRA** | Carpeta de versión autocontenida lista para portabilidad por USB. |
| [`ARQUITECTURA_SEGUNDO_PLANO_Y_DISPOSITIVOS.md`](file:///e:/IA%202/audios/ARQUITECTURA_SEGUNDO_PLANO_Y_DISPOSITIVOS.md) | **Arquitectura Daemon y Malla Móvil** | Especificación de ejecución como servicio en segundo plano (Windows Service / NSSM / afinidad P-Core/E-Core) y array distribuido de smartphones. |
| **`DOCUMENTACION_MAESTRA_AUDITORIO.md`** | **Este documento** | Referencia completa de arquitectura, modelos descargados, algoritmos, hallazgos forenses y defensa técnica. |

---

## 2. Arquitectura General del Sistema

El sistema opera bajo una **arquitectura híbrida asíncrona de doble velocidad**:
1. **Ruta Caliente (Tiempo Real / Baja Latencia):** Captura audio a `16,000 Hz, Mono, 16-bit PCM` desde el micrófono local o múltiples smartphones vía WebSocket, visualiza Osciloscopio + Espectrograma FFT en vivo, mide SNR/Pitch $F_0$ instantáneo y produce transcripción volátil con `faster-whisper-tiny`.
2. **Ruta Fría (Procesamiento Forense Pesado por Lotes Inmutables):** Cuando el motor **VAD dinámico** detecta una pausa natural (`silencio > 1.2s`) dentro de la ventana de **540s a 660s** (o `15s–35s` en Modo Rápido Demo), vuelca el buffer de RAM a un archivo físico inmutable `audio.wav` y ejecuta el pipeline neuronal completo en segundo plano sin interrumpir la grabación del bloque siguiente.

```mermaid
flowchart TB
    subgraph Ingesta["1. Ingesta Multi-Dispositivo (16kHz PCM16 Mono)"]
        MIC["Micrófono Local Laptop\n(AudioContext PCM16 sin AEC)"]
        MOB["Smartphones en WiFi (/mobile)\nWebSocket Binario + WakeLock"]
        FILE["Carga Directa de Archivos\n(.wav/.mp3/.webm vía PyAV)"]
    end

    subgraph TiempoReal["2. Ruta Caliente (RAM & Tiempo Real)"]
        MESH["DeviceNodeMeshManager\n(Latencia, RMS, Referencia Multi-Nodo)"]
        BLEED["AudioBleedSeparator (GCC-PHAT)\nCancelación Cruzada de Fuga Acústica"]
        BUF["Buffer Circular en RAM (asyncio.Lock)"]
        TINY["Faster-Whisper Tiny (INT8)\nFeedback Visual Volátil (Ventana 5s)"]
        VAD["DynamicVADCutEngine\nMacro-Corte 540-660s (Silencio > 1.2s)"]
    end

    subgraph Forense["3. Ruta Fría (Pipeline Forense Inmutable por Bloque)"]
        DSP["DSPEnhancerEngine\nButterworth 85-7600Hz + Wiener Denoise + AGC -20dBFS"]
        PYA["PyAnnote Speaker Diarization 3.1\n(Tensor en Memoria -> PyanNet + PLDA)\nDetecta Turnos, Interrupciones y Solapamientos"]
        BIO["WeSpeaker ResNet34 (256D)\nMatching por Cluster Puro (Sin Solapamientos)\nRegistrados vs Open-Set Invitados Persistentes"]
        WHISP["Faster-Whisper (Base / Medium / Large-v3)\nPrompt Dinámico + Context Carryover + Anti-Alucinación\nword_timestamps=True + Confianza por Palabra"]
        ALIGN["TimestampAligner (IoU Sub-Palabra)\nOraciones Cortas + Tarjetas de Solapamiento\nAnalítica: WPM, Dominancia %, SNR, Tono"]
    end

    subgraph Inteligencia["4. Capa Semántica, Auditoría y Persistencia"]
        OLLAMA["Ollama LLM (Qwen2.5-7B / Llama-3.2)\nActa 4 Secciones + Capítulos Globales\nMega-Bloques + Chat Forense RAG"]
        DISK["Sistema de Archivos (/data_reuniones/[ID]/)\naudio.wav | datos.json | resumen.md | capitulos.json"]
        UI["Dashboard Forense SPA (3 Paneles)\nWavesurfer.js + Palabras Rojas <0.60 + Audio Perfiles"]
    end

    MIC & MOB & FILE --> MESH --> BLEED --> BUF
    BUF --> TINY
    BUF --> VAD
    VAD -->|Corte Natural| DSP
    DSP --> PYA & WHISP
    PYA --> BIO
    BIO & WHISP --> ALIGN
    ALIGN --> OLLAMA --> DISK --> UI
```

---

## 3. Catálogo Detallado de Modelos Neuronales Descargados y su Función

Todos los modelos neuronales descargados se almacenan localmente en la caché de HuggingFace (`C:\Users\luisf\.cache\huggingface\hub\`), permitiendo operación **100% offline y privada (Air-Gapped)** una vez cacheados.

### 3.1 Modelos de Diarización y Biometría Vocal (PyAnnote / WeSpeaker)

| Modelo Descargado | Arquitectura Interna | Función Exacta en AUDITORIO | Por qué es clave para el proyecto |
| :--- | :--- | :--- | :--- |
| **`pyannote/speaker-diarization-3.1`** | Pipeline End-to-End (Segmentación + Embeddings + Clustering) | Orquesta la diarización completa sobre el tensor de audio en memoria, devolviendo turnos `[inicio, fin, SPEAKER_XX]`. | Detecta múltiples hablantes, micro-interrupciones (`>= 0.30s`) y colisiones simultáneas (*Audio Bleed*). |
| **`pyannote/segmentation-3.0`** | Red Neuronal **PyanNet** (SincNet + BiLSTM + Powerset Multi-Label) | Clasifica frame a frame qué combinación de locutores está activa al mismo tiempo (hasta 3 voces simultáneas). | Es el motor responsable de detectar **solapamientos acústicos reales al centisegundo** (ej. `51.57s–52.16s`). |
| **`pyannote/speaker-diarization-community-1`** | Módulo **PLDA** (*Probabilistic Linear Discriminant Analysis*) | Transformación estadística `xvec_transform.npz` usada por PyAnnote 4.1 para agrupar segmentos del mismo hablante con mínima tasa de error (DER). | Evita fragmentar a un mismo locutor en decenas de clusters cuando cambia el tono o la distancia al micrófono. |
| **`pyannote/wespeaker-voxceleb-resnet34-LM`** | **ResNet34** con *Large Margin Fine-Tuning* entrenado en VoxCeleb | Extrae un **vector embedding neuronal de 256 dimensiones** normalizado en esfera unitaria ($\|u\|_2 = 1$) para cada perfil enrolado y cada cluster detectado. | Permite verificación biométrica real (Similitud Coseno) para distinguir voces registradas (`Luis`, `Marta`, `Nancy`) frente a hablantes no registrados (*Open-Set*). |

### 3.2 Modelos de Reconocimiento Automático del Habla (ASR - Faster-Whisper)

| Modelo | Motor / Cuantización | Dónde se usa | Función Exacta |
| :--- | :--- | :--- | :--- |
| **`Systran/faster-whisper-tiny`** (~75 MB) | CTranslate2 (`INT8`) | Streaming en vivo (Dell y Legion) | Transcripción volátil de baja latencia sobre ventana deslizante de 5 segundos para feedback visual inmediato. |
| **`Systran/faster-whisper-base`** (~145 MB) | CTranslate2 (`INT8` en CPU Dell) | Consolidación de bloques en Dell | Transcripción real en español (`language="es"`) con `word_timestamps=True`, probabilidad de confianza por palabra y filtro VAD interno ONNX. |
| **`medium` / `large-v3`** (Automático con CUDA) | CTranslate2 (`float16` en GPU RTX 5050) | Producción en Lenovo Legion 5 | Máxima precisión en español ante ruido, acentos y solapamientos. Se selecciona automáticamente en [`backend/config.py`](file:///e:/IA%202/audios/backend/config.py) al detectar `torch.cuda.is_available() == True`. |

### 3.3 Modelos de Lenguaje Locales (LLM Semántico vía Ollama)

| Modelo Objetivo (Ollama) | Cuantización | Función en AUDITORIO |
| :--- | :--- | :--- |
| **`qwen2.5:7b-instruct`** (Principal) / **`llama3.2:3b-instruct`** (Respaldo) | `Q4_K_M` (~4.5 GB / ~2.0 GB VRAM) | Genera el **Acta Formal en 4 secciones**, el **Índice Temático Global (`capitulos.json`)**, los **Mega-Bloques por rango**, las **sugerencias contextuales de palabras rojas (`< 0.60`)** y el **Chat Forense RAG (`/preguntar`)**. Si Ollama está apagado en desarrollo, el sistema activa un sintetizador analítico determinista para nunca fallar. |

---

## 4. Desglose Técnico de Módulos del Backend (`backend/`)

| Archivo | Responsabilidad y Algoritmos Implementados |
| :--- | :--- |
| [`backend/config.py`](file:///e:/IA%202/audios/backend/config.py) | Auto-detección de hardware (`CUDA` vs `CPU`), carga automática de `.env` (`HF_TOKEN`), parámetros de DSP, umbrales VAD (`540s–660s`, `1.2s`), umbrales biométricos y configuración anti-alucinación de Whisper. |
| [`backend/dsp_enhancer.py`](file:///e:/IA%202/audios/backend/dsp_enhancer.py) | **Filtro Pasa-Banda Butterworth de 4º orden (85–7600 Hz)**, **Sustracción Espectral Adaptativa Wiener** (estima piso de ruido en el 15% de frames más silenciosos), **AGC dinámico a `-20 dBFS`** con limitador `tanh`, y cálculo de **SNR (dB)**, **Pitch $F_0$ (Hz)**, **RMS (dBFS)** y **ZCR**. |
| [`backend/bleed_separator.py`](file:///e:/IA%202/audios/backend/bleed_separator.py) | **GCC-PHAT** (*Generalized Cross-Correlation with Phase Transform*) para estimar el retardo $\Delta\tau$ y cancelar fuga acústica entre múltiples micrófonos; más separación monocanal por **Máscaras Tiempo-Frecuencia (`TF-Harmonic-SoftMask`)**. |
| [`backend/vad.py`](file:///e:/IA%202/audios/backend/vad.py) | Motor dual: **Macro-VAD** para disparar cortes inmutables únicamente en pausas $> 1.2\text{s}$ y **Micro-VAD (frames de 20ms)** para detectar interrupciones rápidas desde `0.25s`. |
| [`backend/biometrics.py`](file:///e:/IA%202/audios/backend/biometrics.py) | Extractor neuronal **WeSpeaker ResNet34 (256D)** + respaldo acústico discriminativo sin `mfcc[0]` (MFCC[1..24] + Formantes + Pitch $F_0$). Implementa **Open-Set Persistent Guest Clustering** con actualización de centroides por media móvil exponencial (EMA). |
| [`backend/diarization.py`](file:///e:/IA%202/audios/backend/diarization.py) | Ejecuta **PyAnnote 3.1** pasando el tensor directamente en memoria (`{"waveform": tensor, "sample_rate": 16000}`). Agrupa por cluster (`SPEAKER_00`, `SPEAKER_01`...), **excluye los segundos solapados** para extraer la huella pura de cada cluster y asigna identidad consistente incluso a interrupciones de `0.3s`. |
| [`backend/transcription.py`](file:///e:/IA%202/audios/backend/transcription.py) | **Faster-Whisper** con inyección dinámica de `initial_prompt` (nombres de participantes + glosario), **Context Carryover** (últimas 25 palabras del bloque previo), escudo anti-alucinación (`no_speech_threshold=0.60`, `vad_filter=True`) y sugerencias fonéticas para palabras con confianza `< 0.60`. |
| [`backend/aligner.py`](file:///e:/IA%202/audios/backend/aligner.py) | Alineación sub-palabra por intersección temporal (**IoU + Punto Medio**). Divide en **oraciones cortas con timestamp exacto** ante pausas (`>= 0.85s`), signos de puntuación o fronteras de solapamiento. Calcula **WPM**, **% de dominancia**, **tono acústico** y **matriz de interrupciones**. |
| [`backend/llm_ollama.py`](file:///e:/IA%202/audios/backend/llm_ollama.py) | Cliente Ollama para Actas en 4 secciones, Consolidación Global (`capitulos.json`), Mega-Bloques personalizados, reparación contextual de palabras dudosas y **Asistente Forense RAG** con citas `[MM:SS]`. |
| [`backend/node_mesh.py`](file:///e:/IA%202/audios/backend/node_mesh.py) | Registro en tiempo real de nodos móviles conectados por WebSocket, monitoreo de IP/latencia/RMS y selección del canal dominante de referencia para cancelación de Audio Bleed. |
| [`backend/session_manager.py`](file:///e:/IA%202/audios/backend/session_manager.py) | Persistencia sin base de datos en `/data_reuniones/[ID]/`, micro-editor de palabras en `datos.json`, **renombrado retroactivo de invitados** en todos los bloques y gestión/eliminación de muestras biométricas. |
| [`backend/telemetry.py`](file:///e:/IA%202/audios/backend/telemetry.py) | Monitoreo de bajo nivel de CPU, RAM y GPU NVIDIA (**NVML `pynvml`**): modelo de GPU, VRAM usada/total, carga % y temperatura. |
| [`backend/main.py`](file:///e:/IA%202/audios/backend/main.py) | Servidor FastAPI + Uvicorn con API REST completa, WebSockets (`/stream_audio`, `/ws/telemetry`), decodificador universal **PyAV**, DSP unificado en enrolamiento y streaming de audio para perfiles y bloques. |

---

## 5. Librerías e Infraestructura Instalada

* **IA y Audio:** `pyannote.audio 4.1.0`, `faster-whisper 1.2.1`, `ctranslate2 4.9.0`, `torch 2.15.0`, `torchaudio 2.11.1`, `onnxruntime 1.32.0`, `av 18.1.0` (PyAV), `sounddevice 0.5.6`, `soundfile 0.14.0`, `optuna 5.1.0`, `pytorch-metric-learning 2.9.0`, `scikit-learn 1.9.1`.
* **Procesamiento Matemático y Datos:** `numpy 2.4.6`, `scipy 1.17.1`, `pandas 2.2.3`.
* **Servidor y Telemetría:** `fastapi 0.143.0`, `uvicorn 0.54.0`, `websockets 17.2`, `httpx`, `psutil 7.2.2`, `nvidia-ml-py`, `python-dotenv 1.2.4`.
* **Frontend (SPA sin compilación):** HTML5 + Tailwind CSS + **Wavesurfer.js 7** + Lucide Icons + Marked.js + Canvas 2D (Osciloscopio y Espectrograma FFT).

---

## 6. Bitácora de Ingeniería: Problemas Reales Detectados y Resueltos

Durante las pruebas reales con múltiples hablantes (Luis, Leidy, Marta, Nancy) se identificaron y resolvieron **6 hallazgos técnicos críticos**:

1. **Corrupción de muestras de enrolamiento en el navegador (`WebM/Opus` de 36 KB vs `WAV PCM` de 160 KB):**
   * *Causa:* `MediaRecorder` de Chrome graba en WebM/Opus comprimido aunque se etiquete como `audio/wav`; al fallar `wave.open()`, el backend leía bytes comprimidos como ruido blanco `int16`.
   * *Solución:* Se implementó un codificador **WAV PCM16 nativo en JavaScript (`encodePCM16ToWAV`)** sobre `AudioContext` (8 segundos) y un decodificador universal **PyAV** en `backend/main.py`.
2. **Cancelación de audio de parlantes por WebRTC AEC del navegador:**
   * *Causa:* `echoCancellation: true` bloqueaba audio reproducido en la sala o desde YouTube.
   * *Solución:* Desactivado (`echoCancellation: false`, `noiseSuppression: false`, `autoGainControl: false`) para delegar el filtrado al motor DSP forense del backend.
3. **Sesgo matemático de `mfcc[0]` en el extractor acústico de respaldo:**
   * *Causa:* El coeficiente DC `mfcc[0]` (`~-600`) dominaba el producto punto de la Similitud Coseno, haciendo que voz masculina y femenina dieran `0.96` de similitud.
   * *Solución:* Se descartó `mfcc[0]`, se filtraron frames de silencio y se normalizaron `MFCC[1..24]`, formantes y Pitch $F_0$ en media cero, reduciendo la similitud hombre/mujer a `0.26` y manteniendo mismo hablante en `> 0.71`.
4. **Bloqueo de Windows Smart App Control sobre `pandas 3.1.1`:**
   * *Causa:* `pyannote.database` fallaba al importar `pandas._libs.parsers` en `pandas 3.1.1`.
   * *Solución:* Se instaló `pandas==2.2.3`, desbloqueando inmediatamente la carga completa de `pyannote.audio 4.1.0`.
5. **Fallo silencioso de `torchcodec` / FFmpeg en PyAnnote 4.1.0 al pasar rutas de archivo:**
   * *Causa:* `self.pipeline(str(wav_path))` invocaba `torchcodec` y lanzaba `RuntimeError` en Windows sin DLLs de FFmpeg.
   * *Solución:* Se inyecta directamente el tensor en memoria `{"waveform": waveform_tensor, "sample_rate": 16000}`, logrando que PyAnnote 3.1 corra al 100% y detecte solapamientos reales (`51.57s–52.16s`, `137.09s–138.79s`, `183.83s–187.44s`).
6. **18 Invitados fantasma + desfase DSP en enrolamiento + bloques de texto gigantes:**
   * *Causa:* Evaluar WeSpeaker en micro-turnos de 0.7s, no aplicar el mismo DSP a las muestras enroladas y concatenar minutos enteros del mismo hablante sin cortar por oraciones ni mostrar interferencias inline.
   * *Solución:* Matching por **Cluster Neuronal Puro** (excluyendo segundos solapados), **DSP unificado en enrolamiento**, botones **`▶ Escuchar`**, **`✕`** y medidor de calidad **`SNR/Óptima`** por perfil, segmentación en **oraciones cortas con timestamp** y **tarjetas paralelas en 2 columnas** dentro del guion para cada interferencia.

---

## 7. Rendimiento por Hardware y Migración USB a Lenovo Legion 5

| Característica | Desarrollo Actual (Dell Inspiron 3511) | Producción Objetivo (Lenovo Legion 5 15IRX10) |
| :--- | :--- | :--- |
| **CPU / RAM** | Intel Core i7 11ª Gen / 16 GB RAM | Intel Core i7-14700HX (20C/28T) / 16 GB RAM |
| **GPU / Aceleración** | MX350 2GB (Inferencia en **CPU `int8`**) | **NVIDIA RTX 5050 Laptop GPU 8GB GDDR6 (CUDA 12 `float16`)** |
| **Tiempo por 1 min de audio (PyAnnote 3.1 + Whisper)** | ~60 a 90 segundos (CPU) | **~1 a 2 segundos (GPU CUDA — ~50x más rápido)** |
| **Modelo Whisper Automático** | `base` (`int8`) | `medium` / `large-v3` (`float16`) |
| **LLM Local Ollama** | Fallback analítico determinista | `qwen2.5:7b-instruct` en VRAM |

### Pasos para Migrar por USB a la Lenovo Legion 5
1. Copiar la carpeta completa `E:\IA 2\audios` (asegurando incluir tu archivo `.env` con `HF_TOKEN`).
2. Ejecutar [`instalar_dependencias_legion.bat`](file:///e:/IA%202/audios/instalar_dependencias_legion.bat) como Administrador (instala PyTorch CUDA 12, PyAnnote, Faster-Whisper y dependencias).
3. Instalar Ollama y ejecutar `ollama run qwen2.5:7b-instruct`.
4. Iniciar con [`iniciar_sistema.bat`](file:///e:/IA%202/audios/iniciar_sistema.bat) o registrar como servicio en segundo plano según [`ARQUITECTURA_SEGUNDO_PLANO_Y_DISPOSITIVOS.md`](file:///e:/IA%202/audios/ARQUITECTURA_SEGUNDO_PLANO_Y_DISPOSITIVOS.md).

---

## 8. Referencia Rápida de Endpoints API y WebSockets

* **Telemetría y Nodos:** `GET /api/telemetry`, `WS /ws/telemetry`, `GET /api/nodos`, `WS /stream_audio?node_id=...&label=...&role=...`
* **Sesiones y Configuración:** `POST /api/sesiones`, `GET /api/sesiones`, `GET /api/sesiones/{id}`, `POST /api/sesiones/{id}/config`
* **Biometría y Auditoría de Perfiles:** `POST /api/sesiones/{id}/enrolar`, `GET /api/sesiones/{id}/perfiles`, `GET /api/sesiones/{id}/perfiles/audio/{filename}`, `DELETE /api/sesiones/{id}/perfiles/{nombre}`, `POST /api/sesiones/{id}/renombrar-locutor`
* **Captura y Bloques:** `POST /api/sesiones/{id}/iniciar-captura`, `POST /api/sesiones/{id}/detener-captura`, `POST /api/sesiones/{id}/cargar-audio-prueba`, `GET /api/sesiones/{id}/bloques/{bloque}`, `GET /api/sesiones/{id}/bloques/{bloque}/audio`
* **Forense e Inteligencia Semántica:** `POST /api/sesiones/{id}/bloques/{bloque}/editar-palabra`, `POST /api/sesiones/{id}/sugerir-palabra`, `POST /api/sesiones/{id}/consolidar`, `POST /api/sesiones/{id}/extracto-personalizado`, `POST /api/sesiones/{id}/preguntar`
* **Interfaces Web:** `/` (Dashboard Forense V2.5 ULTRA) y `/mobile` (Nodo Móvil Distribuido).
