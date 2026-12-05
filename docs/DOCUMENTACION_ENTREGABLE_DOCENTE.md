# DOCUMENTACIÓN TÉCNICA DEL PROYECTO

## DIARIZACIÓN ACÚSTICA Y ANÁLISIS SEMÁNTICO MEDIANTE WHISPER Y PYANNOTE
### Sistema "AUDITORIO" (Versión 2.5 ULTRA)

---

* **Estudiante / Autor:** Luis Fernando Quispe Sullca
* **Área:** Inteligencia Artificial, Procesamiento Digital de Señales (DSP) y Procesamiento del Lenguaje Natural (NLP)
* **Sistema Desarrollado:** Diarización Acústica y Análisis Semántico mediante Whisper y PyAnnote 
* **Fecha:** Noviembre de 2026

---

## 1. Resumen Ejecutivo

El presente documento detalla el diseño, arquitectura, stack tecnológico, implementación algorítmica y validación del sistema **AUDITORIO**, una solución integral de Inteligencia Artificial orientada a **detectar, separar, identificar y transcribir a múltiples locutores en grabaciones y transmisiones de reuniones en español**.

La plataforma aborda los cuatro escenarios críticos que degradan a los sistemas convencionales de transcripción automática:
1. **Solapamientos acústicos (*Audio Bleed* y habla simultánea).**
2. **Interrupciones rápidas** (intervenciones breves menores a 1 segundo).
3. **Ruido ambiental estacionario y variaciones de distancia al micrófono.**
4. **Hablantes no registrados (*Open-Set Speaker Recognition*).**

Para lograr una alta precisión sin requerir el reentrenamiento completo de modelos fundacionales desde cero, el sistema integra una arquitectura híbrida en **Python (FastAPI)** que combina **Procesamiento Digital de Señales (DSP)**, diarización neuronal multi-etiqueta (**PyAnnote 3.1**), verificación biométrica neuronal (**WeSpeaker ResNet34-LM**), transcripción contextual con marcas de tiempo por palabra (**Faster-Whisper**), alineación sub-palabra (**IoU**) y análisis semántico asistido por **Modelos de Lenguaje Locales (Ollama + RAG Forense)**.

---

## 2. Planteamiento del Problema y Alcance Funcional

En audiencias, mesas técnicas y reuniones corporativas, las grabaciones de audio presentan condiciones acústicas adversas: múltiples participantes intervienen de forma no estructurada, se producen cruces de voz simultáneos, existen ruidos de fondo constantes y con frecuencia participan invitados cuya voz no fue registrada previamente.

Las herramientas aisladas resultan insuficientes: un motor de reconocimiento de voz (ASR) estándar produce un texto plano sin atribución de hablantes ni detección de solapamientos, mientras que un diarizador acústico estándar solo genera marcas temporales anónimas (`SPEAKER_00`, `SPEAKER_01`) sin contenido léxico ni comprensión semántica.

### Alcance Funcional Definido
El sistema cubre el ciclo completo de auditoría acústica y semántica:
* Captura en tiempo real (micrófono local y nodos móviles remotos vía WebSockets a `16,000 Hz, Mono, 16-bit PCM`) y carga de archivos de audio en cualquier formato.
* Limpieza acústica previa mediante DSP (filtrado pasa-banda, reducción espectral de ruido y control automático de ganancia).
* Segmentación dinámica de bloques basada en Detección de Actividad Vocal (VAD) únicamente sobre pausas naturales (`> 1.2s`).
* Enrolamiento biométrico auditable (con reproducción previa y control de calidad SNR) e identificación de conjunto abierto (*Open-Set*) con persistencia de identidad para invitados.
* Transcripción palabra por palabra con detección de baja confianza (`< 0.60`), reparación asistida por IA y visualización de interferencias en columnas paralelas.
* Análisis semántico estructurado: actas formales, consolidación de capítulos temáticos globales, extractos personalizados por rango de tiempo e interrogatorio forense RAG con citas temporales exactas.

---

## 3. Objetivos

### 3.1 Objetivo General
Desarrollar e implementar un sistema inteligente de diarización acústica, biometría vocal y análisis semántico basado en **Whisper** y **PyAnnote**, capaz de separar, identificar y transcribir intervenciones de múltiples locutores bajo condiciones reales de solapamiento, interrupciones rápidas, ruido ambiental y hablantes no registrados.

### 3.2 Objetivos Específicos
1. Implementar una etapa de acondicionamiento acústico (DSP) que incremente la relación señal/ruido (SNR) y mitigue la fuga acústica (*Audio Bleed*) antes de la inferencia neuronal.
2. Integrar un motor de diarización multi-etiqueta (`pyannote/speaker-diarization-3.1`) acoplado a embeddings neuronales (`WeSpeaker ResNet34-LM`) para resolver la identificación de locutores registrados e invitados no registrados (*Open-Set*).
3. Implementar la transcripción en español con `Faster-Whisper` incorporando inyección dinámica de contexto, *Context Carryover* entre bloques, escudo anti-alucinación y marcas temporales por palabra.
4. Diseñar un algoritmo de alineación temporal sub-palabra (IoU) que segmente el diálogo en oraciones cortas, cuantifique métricas conversacionales (WPM, dominancia, interrupciones) y represente visualmente los solapamientos.
5. Incorporar una capa semántica con LLM local (Ollama) para la generación automática de actas, capítulos temáticos, extractos por intervalo y consultas RAG con trazabilidad temporal.

---

## 4. Stack Tecnológico

El sistema fue construido sobre un stack modular, abierto y ejecutable completamente en entorno local (garantizando privacidad de los datos):

| Capa del Sistema | Tecnología / Librería | Rol y Justificación Técnica |
| :--- | :--- | :--- |
| **Lenguaje Core** | Python 3.11+ | Estándar de la industria en IA, DSP y computación científica. |
| **Diarización Neuronal** | `pyannote.audio 4.1.0` (`speaker-diarization-3.1`, `segmentation-3.0`, `speaker-diarization-community-1`) | Segmentación multi-etiqueta (PyanNet SincNet+BiLSTM) para detección de solapamientos y clustering probabilístico PLDA. |
| **Biometría Vocal** | `pyannote/wespeaker-voxceleb-resnet34-LM` | Red ResNet34 preentrenada para extracción de embeddings neuronales de 256 dimensiones en esfera unitaria $L_2$. |
| **Reconocimiento de Voz (ASR)** | `faster-whisper 1.2.1` + `ctranslate2 4.9.0` (`tiny`, `base`, `medium`/`large-v3`) | Inferencia optimizada de Whisper con `word_timestamps=True`, cuantización `INT8`/`FP16` y filtro VAD ONNX integrado. |
| **Procesamiento Digital de Señales (DSP)** | `SciPy`, `NumPy`, `PyAV (av)`, `SoundFile`, `SoundDevice` | Filtros Butterworth pasa-banda, STFT/ISTFT, sustracción espectral Wiener, AGC, GCC-PHAT y decodificación universal de audio. |
| **Análisis Semántico (LLM)** | Ollama (`qwen2.5:7b-instruct` / `llama3.2:3b-instruct`) + `httpx` | Generación local de actas estructuradas, índice de capítulos, extractos personalizados y consultas RAG sin depender de APIs en la nube. |
| **Backend & Streaming** | `FastAPI`, `Uvicorn`, `WebSockets`, `Pydantic`, `python-dotenv` | API REST asíncrona y canales WebSocket binarios de baja latencia para captura multi-dispositivo y telemetría en vivo. |
| **Monitoreo de Recursos** | `psutil`, `nvidia-ml-py (NVML)` | Telemetría en tiempo real de CPU, RAM y GPU/VRAM durante el procesamiento de modelos neuronales. |
| **Frontend Forense (SPA)** | HTML5, Tailwind CSS, JavaScript ES6, `Wavesurfer.js 7`, `Marked.js`, Canvas 2D | Interfaz de 3 paneles con osciloscopio + espectrograma FFT en vivo, reproductor interactivo de onda, micro-editor de palabras y cliente móvil (`/mobile`). |
| **Persistencia de Datos** | Sistema de Archivos Estructurado (`.wav`, `.json`, `.md`) | Almacenamiento inmutable, auditable y portable sin dependencia de motores de bases de datos externos. |

---

## 5. Arquitectura del Sistema

La plataforma implementa una arquitectura desacoplada de **doble ruta** (tiempo real + procesamiento asíncrono por lotes inmutables):

```mermaid
flowchart LR
    subgraph Entrada["Ingesta de Audio"]
        A1["Micrófono Local\n(PCM16 16kHz)"]
        A2["Nodos Móviles WiFi\n(WebSocket /mobile)"]
        A3["Archivos Externos\n(PyAV Decoder)"]
    end

    subgraph Streaming["Ruta Caliente (RAM)"]
        B1["Malla Multi-Nodo\n+ GCC-PHAT Bleed"]
        B2["Buffer Circular RAM\n+ Whisper Tiny Vivo"]
        B3["VAD Dinámico\n(540-660s | Pausa >1.2s)"]
    end

    subgraph Pipeline["Ruta Fría (Procesamiento Forense)"]
        C1["Motor DSP\nButterworth + Wiener + AGC"]
        C2["PyAnnote 3.1\n+ WeSpeaker ResNet34"]
        C3["Faster-Whisper (ES)\nPrompt + Carryover"]
        C4["Alineador IoU\nOraciones + Solapamientos"]
        C5["Motor LLM Ollama\nActas + Capítulos + RAG"]
    end

    subgraph Salida["Persistencia y Dashboard"]
        D1["/data_reuniones/[ID]/\nwav | datos.json | resumen.md"]
        D2["Dashboard Forense SPA\nWavesurfer + Chat RAG"]
    end

    A1 & A2 & A3 --> B1 --> B2 --> B3
    B3 -->|Bloque Inmutable| C1
    C1 --> C2 & C3
    C2 & C3 --> C4 --> C5 --> D1 --> D2
```

---

## 6. Diseño e Implementación de los Módulos Principales

### 6.1 Acondicionamiento Acústico DSP (`backend/dsp_enhancer.py` y `backend/bleed_separator.py`)
* **Filtrado Pasa-Banda Butterworth (4º orden, `85–7600 Hz`):** Aísla la banda vocal eliminando interferencias eléctricas y ruido subsónico.
* **Sustracción Espectral Adaptativa (Wiener):** Estima el perfil de ruido estacionario en el 15% de tramas más silenciosas y atenúa el fondo mediante una máscara tiempo-frecuencia suavizada.
* **AGC Dinámico (`-20 dBFS`):** Iguala niveles entre hablantes cercanos y distantes aplicando limitación suave hiperbólica (`tanh`).
* **Cancelación de *Audio Bleed* (GCC-PHAT):** Calcula la correlación cruzada generalizada con transformada de fase entre nodos de captura para suprimir fugas acústicas de micrófonos adyacentes, complementada por separación monocanal con máscaras suaves tiempo-frecuencia (`TF-Harmonic-SoftMask`).

### 6.2 Corte Dinámico con VAD (`backend/vad.py`)
Reemplaza el corte estático de 600 segundos por una ventana dinámica (`540s–660s`) que consolida cada bloque **únicamente** cuando detecta silencio terminal superior a `1.2s`, preservando la integridad de las oraciones. Adicionalmente, un Micro-VAD de `20 ms` preserva interrupciones rápidas desde `0.25s`.

### 6.3 Diarización Neuronal y Biometría Open-Set (`backend/diarization.py` y `backend/biometrics.py`)
1. **Inyección de Tensor en Memoria:** El audio PCM se convierte a tensor PyTorch (`waveform`) y se entrega directamente a `pyannote/speaker-diarization-3.1`, evitando dependencias externas de códecs del sistema operativo.
2. **Matching Biométrico por Cluster Puro:** En lugar de evaluar micro-fragmentos ruidosos, el sistema agrupa los segmentos por cluster neuronal (`SPEAKER_00`, `SPEAKER_01`, ...), **descarta los segundos con solapamiento vocal**, concatena la voz limpia de cada cluster y calcula su embedding neuronal con **WeSpeaker ResNet34-LM**.
3. **Verificación Open-Set y Clustering Persistente:** Compara el vector contra los perfiles registrados mediante Similitud Coseno:
   $$\cos(\theta) = \frac{u \cdot v}{\|u\|_2 \|v\|_2}$$
   Si supera el umbral, asigna el nombre verificado a todos los turnos del cluster (incluyendo interrupciones breves). Si corresponde a un hablante no registrado, lo asigna a un centroide dinámico persistente (`Invitado N`) actualizado por media móvil exponencial (EMA), permitiendo además su **renombrado retroactivo** en todos los bloques desde la interfaz.
4. **Auditoría de Calidad de Enrolamiento:** Las muestras de registro (8 segundos en WAV PCM16 real) atraviesan el mismo pipeline DSP que la reunión, muestran su relación señal/ruido (`SNR dB`) y clasificación de calidad (`Óptima` / `Aceptable` / `Baja`), y pueden reproducirse (`▶ Escuchar`) o regrabarse antes de iniciar la sesión.

### 6.4 Transcripción Contextual y Alineación Sub-Palabra (`backend/transcription.py` y `backend/aligner.py`)
* **Faster-Whisper Contextual:** Inyecta los nombres de participantes y el glosario de la sesión en `initial_prompt`, transfiere las últimas 25 palabras del bloque previo (*Context Carryover*) y aplica umbrales anti-alucinación (`no_speech_threshold`, `compression_ratio_threshold`, `vad_filter`).
* **Alineación Sub-Palabra (IoU) y Oraciones Cortas:** Cruza cada palabra con los intervalos diarizados mediante intersección temporal, divide el guion en oraciones cortas con timestamp exacto y marca en rojo brillante toda palabra con confianza `< 0.60` (ofreciendo un micro-editor interactivo con sugerencias de IA que actualiza `datos.json` sin alterar el audio).
* **Analítica Conversacional y Solapamientos Inline:** Calcula palabras por minuto (WPM), porcentaje de dominancia temporal, tono acústico y renderiza los solapamientos dentro del guion mediante **tarjetas paralelas en dos columnas** sincronizadas con Wavesurfer.js.

### 6.5 Capa Semántica LLM y Módulos Avanzados (`backend/llm_ollama.py`)
* **Actas Formales en 4 Secciones:** Acuerdos importantes, puntos clave de discusión, tareas asignadas y dinámica acústica por locutor (`resumen.md`).
* **Índice Temático Global (`POST /api/sesiones/{id}/consolidar`):** Integra todos los bloques al finalizar la sesión generando `capitulos.json` con rangos temporales navegables.
* **Mega-Bloques Personalizados (`POST /api/sesiones/{id}/extracto-personalizado`):** Extrae y resume cualquier intervalo absoluto `[start_time, end_time]` solicitado por el usuario.
* **Interrogatorio Forense RAG (`POST /api/sesiones/{id}/preguntar`):** Permite formular preguntas en lenguaje natural sobre la sesión, respondiendo con citas exactas `[MM:SS]` y salto directo en el reproductor de audio.

---

## 7. Validación Experimental y Mejoras Aplicadas en Pruebas Reales

Durante la fase de validación con grabaciones reales de múltiples hablantes (voces masculinas y femeninas con intercambio rápido y solapamientos simultáneos), se ejecutó un ciclo iterativo de depuración e ingeniería que permitió corregir cuellos de botella críticos:

1. **Estandarización de Enrolamiento PCM16 WAV:** Se reemplazó la captura comprimida WebM/Opus del navegador por un codificador WAV PCM16 nativo de 16 kHz y un decodificador universal `PyAV` en el servidor, eliminando la corrupción de muestras biométricas.
2. **Alineación del Dominio Acústico (DSP Unificado):** Al aplicar exactamente los mismos filtros DSP a las muestras de enrolamiento y a los bloques de reunión, se eliminó la divergencia de canal en los embeddings neuronales.
3. **Eliminación de Invitados Fantasma mediante Cluster Matching Puro:** Evaluar la biometría por cluster neuronal libre de solapamientos redujo los falsos positivos de 18 etiquetas fragmentadas a los locutores reales exactos, manteniendo la detección de solapamientos reales al centisegundo (ej. colisiones de `0.55s`, `1.70s` y `3.61s`).
4. **Legibilidad Forense del Guion:** Se implementó la partición automática en oraciones cortas con timestamps y tarjetas de interferencia en 2 columnas para auditar con exactitud dónde ocurrió cada interrupción.

---

## 8. Estructura del Sistema de Archivos y Organización del Proyecto

```text
E:\IA 2\audios\
├── backend/
│   ├── config.py              # Parámetros globales, DSP, VAD, Whisper y Biometría
│   ├── dsp_enhancer.py        # Filtros Butterworth, Wiener Denoise, AGC y SNR/Pitch
│   ├── bleed_separator.py     # Cancelación GCC-PHAT y separación TF-SoftMask
│   ├── vad.py                 # VAD dual (corte dinámico 540-660s + Micro-VAD 20ms)
│   ├── biometrics.py          # WeSpeaker ResNet34 (256D) + Open-Set Persistent Clustering
│   ├── diarization.py         # PyAnnote 3.1 en memoria + Matching por cluster puro
│   ├── transcription.py       # Faster-Whisper contextual + Anti-alucinación
│   ├── aligner.py             # Alineador IoU + Oraciones cortas + Analítica WPM
│   ├── llm_ollama.py          # Actas, Capítulos globales, Mega-Bloques y Chat RAG
│   ├── node_mesh.py           # Gestor de malla multi-dispositivo
│   ├── session_manager.py     # Persistencia inmutable y micro-editor de datos.json
│   ├── telemetry.py           # Monitoreo de recursos de cómputo
│   ├── audio_manager.py       # Orquestador del buffer RAM y pipeline asíncrono
│   └── main.py                # Servidor FastAPI, API REST y WebSockets
├── frontend/
│   ├── index.html             # Dashboard Forense SPA (3 paneles)
│   ├── mobile.html            # Cliente móvil de micrófono distribuido (/mobile)
│   ├── css/style.css          # Estilos forenses y resaltado de palabras dudosas
│   └── js/app.js              # Controlador SPA, Wavesurfer.js, FFT y WAV Encoder
├── data_reuniones/            # Expedientes inmutables por sesión y bloque
├── demo_defensa_v2.py         # Demostrador científico interactivo en consola
├── v1_auditorio_base/         # Respaldo de Versión 1.0 (Línea Base)
├── v2_auditorio_ultra/        # Paquete autocontenido de Versión 2.5 ULTRA
├── README_ARQUITECTURA_IA.md  # Guía técnica centrada en la arquitectura de IA
└── ARQUITECTURA_SEGUNDO_PLANO_Y_DISPOSITIVOS.md # Arquitectura de servicio y malla móvil
```

---

## 9. Conclusiones

1. La orquestación de modelos preentrenados de estado del arte (**PyAnnote 3.1**, **WeSpeaker ResNet34-LM**, **Faster-Whisper** y **Ollama**) junto con una ingeniería rigurosa de **DSP**, **matching biométrico por cluster puro** y **alineación temporal IoU** permite resolver de forma efectiva y completamente local los escenarios más complejos de reuniones reales.
2. El pre-procesamiento unificado (Butterworth + Wiener + AGC) y la auditoría previa de calidad de las muestras de enrolamiento demostraron ser determinantes para estabilizar la verificación biométrica en conjunto abierto (*Open-Set*).
3. La arquitectura modular basada en bloques inmutables y archivos estructurados (`.wav`, `datos.json`, `resumen.md`, `capitulos.json`) garantiza trazabilidad forense completa, alta mantenibilidad y facilidad de despliegue en entornos sin conexión a internet.
