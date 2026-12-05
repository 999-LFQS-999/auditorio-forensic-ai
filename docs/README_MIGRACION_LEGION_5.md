# Guía de Migración y Puesta en Marcha — Lenovo Legion 5 15IRX10 (AUDITORIO V3.0 ULTRA)

Esta guía prepara la instalación y ejecución acelerada por GPU de **AUDITORIO V3.0 ULTRA** después de descomprimir `AUDITORIO_MIGRACION_LEGION_5.zip` en tu **Lenovo Legion 5 15IRX10**.

---

## 1. Perfil de Hardware Destino y Presupuesto de Memoria

| Componente | Especificación Destino | Rol en AUDITORIO V3.0 ULTRA |
| :--- | :--- | :--- |
| **CPU** | Intel Core i7-14700HX (20 núcleos / 28 hilos) | DSP (Butterworth + Wiener + AGC), GCC-PHAT, Algoritmo Húngaro y `Faster-Whisper tiny` en streaming (`0 MB VRAM`, `<80 ms`). |
| **GPU** | NVIDIA GeForce RTX 5050 Laptop (8 GB GDDR7, **Blackwell `sm_120`**) | Aceleración CUDA 12.8 (`cu128`) para PyAnnote 3.1, WeSpeaker ResNet34-LM, Faster-Whisper (`medium`/`large-v3-turbo`) y Ollama LLM. |
| **RAM** | 16 GB DDR5 | Buffer PCM multi-nodo, tensores en memoria, FastAPI + Vite/WebSockets sin *swapping*. |
| **SO** | Windows 11 (64-bit) | Entorno virtual `.venv` con Python 3.11 x64 y `pandas==2.2.3` compatible con Smart App Control. |

### Presupuesto de VRAM (Límite: 8 GB GDDR7 en RTX 5050)

| Módulo / Modelo | Precisión | VRAM Estimada | Ubicación Recomendada |
| :--- | :--- | :--- | :--- |
| `pyannote/speaker-diarization-3.1` + `wespeaker-voxceleb-resnet34-LM` | FP32 / AMP | ~0.9 – 1.1 GB | GPU (`cuda`) |
| `Faster-Whisper medium` (predeterminado en GPU) | `int8_float16` | ~1.1 GB | GPU (`cuda`) |
| *(Alternativa máxima precisión)* `Faster-Whisper large-v3-turbo` | `int8_float16` | ~1.6 GB | GPU (`cuda`) |
| `Faster-Whisper tiny` (subtítulos en vivo) | `int8` | 0.0 GB | CPU (`i7-14700HX`) |
| `Ollama qwen2.5:7b-instruct` (Q4_K_M) | 4-bit | ~4.7 GB | GPU (`cuda`) bajo demanda |
| **Total simultáneo (`medium` + PyAnnote + `qwen2.5:7b`)** | — | **~6.7 – 6.9 GB** | **Seguro dentro de 8 GB** |

> [!TIP]
> En equipos de 16 GB de RAM / 8 GB de VRAM, si notas presión de memoria al tener navegador + IDE + LLM activos, puedes usar `qwen2.5:3b-instruct` o `llama3.2:3b-instruct` (~2.0 GB VRAM) o definir `OLLAMA_KEEP_ALIVE=2m` en Windows para que Ollama libere la VRAM automáticamente tras 2 minutos de inactividad.

---

## 2. PROMPT DETALLADO PARA COPIAR Y PEGAR EN LA LENOVO LEGION 5

Descomprime `AUDITORIO_MIGRACION_LEGION_5.zip`, abre la carpeta `AUDITORIO_V3_LEGION\` en tu asistente IA favorito (**Antigravity, Cursor, Codex, Claude Code**, etc.) y pégale exactamente el siguiente prompt:

````markdown
Eres un ingeniero experto en MLOps, PyTorch CUDA en Windows 11 y Python 3.11. Acabo de migrar el proyecto **AUDITORIO V3.0 ULTRA** a esta laptop **Lenovo Legion 5 15IRX10** con:
- CPU: Intel Core i7-14700HX (20 núcleos / 28 hilos)
- GPU: NVIDIA GeForce RTX 5050 Laptop GPU (8 GB GDDR7, arquitectura **Blackwell `sm_120`**)
- RAM: 16 GB | Sistema Operativo: Windows 11

Tu misión es dejar el proyecto 100% instalado, verificado con aceleración CUDA real en la RTX 5050, con todos los modelos descargados y listo para arrancar sin errores. Sigue estrictamente estos 11 pasos en orden y valida cada uno antes de pasar al siguiente:

### 1. Verificación de Hardware, Driver NVIDIA y Modo Energía
- Ejecuta `nvidia-smi` en PowerShell. Confirma que detecta la `NVIDIA GeForce RTX 5050 Laptop GPU` (~8192 MiB) y que el driver es reciente (>= 572.x para soportar Blackwell y CUDA 12.8).
- Advierte al usuario si la laptop está con batería o en modo iGPU-only en Lenovo Vantage (recomienda conectar el cargador y usar modo **Hybrid-Auto** o **dGPU**).

### 2. Entorno Python 3.11 x64 y `.venv`
- Verifica la versión de Python (`py -3.11 --version` o `python --version`). Debe ser Python 3.11 (o 3.10–3.12) de **64 bits**.
- Dentro de la raíz del proyecto descomprimido (`AUDITORIO_V3_LEGION\`), crea el entorno virtual `.venv` (si no existe):
  ```powershell
  py -3.11 -m venv .venv
  .\.venv\Scripts\Activate.ps1
  python -m pip install --upgrade pip setuptools wheel
  ```

### 3. Instalar PyTorch + TorchAudio con CUDA 12.8 (`cu128`) — CRÍTICO
- **OBLIGATORIO:** La RTX 5050 usa arquitectura Blackwell (`sm_120`). **NO instales `cu121` ni `cu124`** porque fallarán con `no kernel image is available for execution on the device`.
- Instala PyTorch con **CUDA 12.8 (`cu128`)**:
  ```powershell
  python -m pip install --upgrade torch torchaudio --index-url https://download.pytorch.org/whl/cu128
  ```

### 4. Instalar dependencias del proyecto (`requirements_cuda12.txt`)
- Ejecuta:
  ```powershell
  python -m pip install -r requirements_cuda12.txt
  ```
- Verifica que se mantenga exactamente **`pandas==2.2.3`** (versiones 3.x provocan bloqueos DLL por Smart App Control en Windows 11) y que queden instalados `nvidia-cublas-cu12`, `nvidia-cudnn-cu12`, `ctranslate2>=4.5.0`, `python-dotenv`, `faster-whisper>=1.2.1` y `pyannote.audio>=3.1.1`.

### 5. Prueba Real de Kernel `sm_120` en la RTX 5050 y Config Backend
- Ejecuta una prueba real de multiplicación matricial en GPU y valida `backend.config`:
  ```powershell
  python -c "import torch; from backend import config; print('PyTorch:', torch.__version__); print('GPU:', torch.cuda.get_device_name(0), 'CC:', torch.cuda.get_device_capability(0)); print('Tensor test:', (torch.randn(64,64,device='cuda') @ torch.randn(64,64,device='cuda')).sum().item()); print('config.CUDA_AVAILABLE:', config.CUDA_AVAILABLE, '| WHISPER_MODEL:', config.WHISPER_MODEL_NAME, '| COMPUTE:', config.WHISPER_COMPUTE_TYPE, '| TINY_DEV:', config.WHISPER_TINY_DEVICE)"
  ```
- Si `CUDA_AVAILABLE` es `False` o falla `ctranslate2` por DLLs faltantes, diagnostica el error (revisa `_register_windows_cuda_dlls()` en `backend/config.py`, driver NVIDIA o reinstala `nvidia-cublas-cu12` y `nvidia-cudnn-cu12`).

### 6. Validar `.env` y Presupuesto de 8 GB VRAM
- Comprueba que existe el archivo `.env` en la raíz con `HF_TOKEN` configurado (SIN imprimir el valor secreto del token en pantalla). Si faltara o estuviera vacío, pídeselo al usuario basándote en `.env.example`.
- Configura/recomienda en `.env` los parámetros óptimos para 8 GB VRAM + 16 GB RAM:
  - `WHISPER_MODEL=medium` (o `large-v3-turbo` si prefiere máxima calidad y deja suficiente VRAM)
  - `WHISPER_COMPUTE_TYPE=int8_float16`
  - `WHISPER_TINY_DEVICE=cpu` (para mantener el streaming en vivo con 0 MB VRAM usando el i7-14700HX)

### 7. Instalar / Verificar Ollama y Modelos LLM Locales
- Verifica si Ollama está instalado y corriendo (`ollama --version` y consulta HTTP a `http://localhost:11434/api/tags`).
- Si no está instalado, indícale al usuario instalar Ollama para Windows y deja configurado opcionalmente `OLLAMA_KEEP_ALIVE=2m` como variable de entorno de usuario en Windows para liberar VRAM automáticamente entre consultas.
- Descarga los modelos declarados en `backend/config.py`:
  ```powershell
  ollama pull qwen2.5:7b-instruct
  ollama pull llama3.2:3b-instruct
  ```
  *(Si los 16 GB RAM + otras apps dejan poca VRAM libre, usa `OLLAMA_MODEL=qwen2.5:3b-instruct` o `llama3.2:3b-instruct` en `.env`).*

### 8. Pre-descargar Modelos Neuronales y Ejecutar Auditoría Completa (7/7)
- Ejecuta dentro de `.venv`:
  ```powershell
  python -u tests/test_hungarian_and_dsp.py
  python -u scripts/auditoria_salud_sistema.py
  ```
- Verifica que la salida final muestre exactamente **`AUDITORIA COMPLETADA: 7/7 VERIFICACIONES SUPERADAS AL 100% [OK]`** con:
  - `WeSpeaker ResNet34-LM activo: True`
  - `PyAnnote Diarization 3.1 activo: True`
  - `Faster-Whisper Heavy activo: True` (cargado en `cuda` con `int8_float16`)
  - `Faster-Whisper Tiny activo: True`
  - Todos los endpoints ASGI V3 en `200 OK`
- Verifica también que la telemetría NVML detecta la GPU RTX 5050 (`python -c "from backend.core import get_system_telemetry; print(get_system_telemetry())"`).

### 9. Verificar Sesiones Migradas y Firewall para Malla Móvil
- Comprueba que `data_reuniones/` cargue correctamente listando sesiones con `SessionManager().list_sessions()`. Ejecuta `python -u scripts/recalibrar_sesiones.py` **solo** si alguna huella biométrica falla o si deseas recalibrar explícitamente los perfiles.
- Si el usuario planea conectar celulares en la red local vía `/mobile`, abre o verifica la regla de entrada TCP puerto `8000` en Firewall de Windows (perfil Privado) e imprime la IP LAN local del equipo.

### 10. Arranque Final y Validación HTTP/WebSocket
- Arranca el servidor usando `.\iniciar_sistema.bat` (o `python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000` dentro de `.venv`).
- Comprueba que `http://localhost:8000` responde `200 OK` y que `GET http://localhost:8000/api/telemetry` reporta la NVIDIA RTX 5050 con `cuda_active: true`.

### 11. Solución de Fallos Conocidos (Windows 11 + RTX 5050)
Si aparece cualquiera de estos errores, resuélvelo siguiendo estas reglas:
1. **`CUDA error: no kernel image is available for execution on the device` (`sm_120`)**: Estás usando PyTorch `cu121`/`cu124` o CPU. Desinstala `torch torchaudio` e instala obligatoriamente desde `https://download.pytorch.org/whl/cu128`.
2. **`Could not locate cudnn_ops64_9.dll` o `cublas64_12.dll`**: Instala/repara `nvidia-cublas-cu12` y `nvidia-cudnn-cu12` dentro de `.venv` y verifica que `_register_windows_cuda_dlls()` en `backend/config.py` encuentra `.venv\Lib\site-packages\nvidia\cudnn\bin` y `cublas\bin`.
3. **Bloqueo de Smart App Control / DLL en `pandas`**: Asegúrate de mantener `pandas==2.2.3`.
4. **Warning `torchcodec` / `AudioDecoder`**: Si ves avisos sobre `torchcodec`, es inocuo porque `backend/diarization.py` inyecta el tensor `{"waveform": ..., "sample_rate": ...}` directamente desde RAM sin depender de FFmpeg.
5. **`CUDA Out Of Memory` al combinar Ollama + Whisper + PyAnnote**: Cambia en `.env` a `WHISPER_MODEL=medium`, `WHISPER_COMPUTE_TYPE=int8_float16`, `WHISPER_TINY_DEVICE=cpu`, o usa `OLLAMA_MODEL=llama3.2:3b-instruct` y `OLLAMA_KEEP_ALIVE=2m`.
````

---

## 3. Guía Manual Rápida (Sin Asistente IA)

Si prefieres configurarlo manualmente paso a paso:

1. **Requisitos previos en la Legion 5:**
   * Driver NVIDIA actualizado (versión **>= 572.x**).
   * [Python 3.11 (64-bit)](https://www.python.org/downloads/windows/) marcado *"Add Python to PATH"*.
   * [Ollama para Windows](https://ollama.com/download/windows).
2. **Descomprimir el ZIP** en una ruta limpia (por ejemplo `C:\Proyectos\AUDITORIO_V3_LEGION\`).
3. **Ejecutar el instalador automático:**
   * Haz doble clic en **`instalar_dependencias_legion.bat`** (crea `.venv`, instala PyTorch `cu128` para RTX 5050, instala `requirements_cuda12.txt`, prueba el kernel `sm_120` y corre la auditoría `7/7`).
4. **Descargar el modelo LLM local:**
   ```powershell
   ollama pull qwen2.5:7b-instruct
   ollama pull llama3.2:3b-instruct
   ```
5. **Iniciar AUDITORIO V3.0 ULTRA:**
   * Haz doble clic en **`iniciar_sistema.bat`**.
   * Dashboard: `http://localhost:8000`
   * Nodo móvil (en la misma red Wi-Fi / Hotspot): `http://[IP_DE_TU_LEGION]:8000/mobile`

---

## 4. Matriz Rápida de Diagnóstico (RTX 5050 + Windows 11)

| Síntoma / Error | Causa | Solución Inmediata |
| :--- | :--- | :--- |
| `no kernel image is available` | PyTorch compilado sin soporte `sm_120` (Blackwell) | Reinstalar `torch torchaudio` con `--index-url https://download.pytorch.org/whl/cu128` |
| `cudnn_ops64_9.dll` no encontrado | Faltan ruedas NVIDIA cuDNN 9 en `.venv` | `pip install --upgrade nvidia-cublas-cu12 nvidia-cudnn-cu12` |
| Smart App Control bloquea DLL de `pandas` | Versión `pandas>=3.x` sin firma tolerada | Mantener exactamente `pip install pandas==2.2.3` |
| VRAM llena (`CUDA OOM`) con Ollama abierto | Ollama `7B` + Whisper + PyAnnote superan 8 GB | Usar `WHISPER_COMPUTE_TYPE=int8_float16`, `WHISPER_TINY_DEVICE=cpu` y `OLLAMA_KEEP_ALIVE=2m` |
| `HF_TOKEN` inválido o PyAnnote en fallback | Token ausente o licencia HuggingFace no aceptada | Verificar `.env` y aceptar términos de `pyannote/speaker-diarization-3.1` y `pyannote/segmentation-3.0` |

---

## 5. Inventario Incluido en `AUDITORIO_MIGRACION_LEGION_5.zip`

Todo empaquetado bajo la carpeta raíz `AUDITORIO_V3_LEGION/`:
* `backend/` — Capas `core/`, `acoustics/`, `intelligence/`, `services/` y motores DSP, Bleed GCC-PHAT, VAD, PyAnnote 3.1, WeSpeaker ResNet34-LM, Faster-Whisper y Ollama RAG.
* `frontend/` — Dashboard Forense (`index.html`, `js/app.js`, `css/style.css`) y Nodo Móvil (`mobile.html`).
* `data_reuniones/` — Sesiones grabadas y perfiles biométricos existentes migrados intactos.
* `scripts/`, `tests/`, `docs/`, `exports/` — Scripts de auditoría (`auditoria_salud_sistema.py`), recalibración (`recalibrar_sesiones.py`), pruebas unitarias y documentación técnica completa.
* `.env` y `.env.example` — Configuración lista con tu `HF_TOKEN` preservado.
* `instalar_dependencias_legion.bat`, `iniciar_sistema.bat`, `iniciar_demo_consola.bat`, `requirements.txt`, `requirements_cuda12.txt`.
* `README_MIGRACION_LEGION_5.md` — Esta guía con el prompt listo para tu agente en la Legion.
