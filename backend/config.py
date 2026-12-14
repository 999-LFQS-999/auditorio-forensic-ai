import os
import site
import sys
from pathlib import Path
from dotenv import load_dotenv


def _register_windows_cuda_dlls():
    """Registra rutas DLL de PyTorch y NVIDIA CUDA 12 en Windows para CTranslate2 / Faster-Whisper."""
    if os.name != "nt" or not hasattr(os, "add_dll_directory"):
        return []
    handles = []
    candidate_roots = []
    try:
        candidate_roots.extend(site.getsitepackages())
    except Exception:
        pass
    candidate_roots.extend([sys.prefix, sys.exec_prefix])
    rel_dirs = (
        ("torch", "lib"),
        ("nvidia", "cublas", "bin"),
        ("nvidia", "cudnn", "bin"),
        ("nvidia", "cuda_runtime", "bin"),
    )
    seen = set()
    for root in candidate_roots:
        if not root:
            continue
        root_path = Path(root)
        for parts in rel_dirs:
            dll_dir = root_path.joinpath(*parts)
            key = str(dll_dir).lower()
            if key not in seen and dll_dir.is_dir():
                seen.add(key)
                try:
                    handles.append(os.add_dll_directory(str(dll_dir)))
                except Exception:
                    pass
    return handles


_CUDA_DLL_HANDLES = _register_windows_cuda_dlls()

import torch

# Cargar variables desde .env si existe (ej. HF_TOKEN=hf_...)
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
DATA_DIR = BASE_DIR / "data_reuniones"
DATA_DIR.mkdir(parents=True, exist_ok=True)
EXPORTS_DIR = BASE_DIR / "exports"
EXPORTS_DIR.mkdir(parents=True, exist_ok=True)

# Especificación Acústica Base
SAMPLE_RATE = 16000
CHANNELS = 1
SAMPLE_WIDTH = 2  # 16-bit PCM = 2 bytes por muestra
BYTES_PER_SECOND = SAMPLE_RATE * CHANNELS * SAMPLE_WIDTH  # 32,000 bytes/s

# DSP Pre-Processing (Mitigación de Ruido Ambiental y Normalización)
DSP_BANDPASS_LOW_HZ = 85.0
DSP_BANDPASS_HIGH_HZ = 7600.0
DSP_NOISE_REDUCTION_STRENGTH = 0.65  # Atenuación espectral de ruido estacionario
DSP_TARGET_RMS_DBFS = -20.0          # Nivel objetivo AGC para igualar voces lejanas/cercanas

# Corte Dinámico con VAD (Silero-VAD + Energía Espectral)
MIN_CHUNK_SECONDS = 540
MAX_CHUNK_SECONDS = 660
TARGET_CHUNK_SECONDS = 600
VAD_SILENCE_TRIGGER_SECONDS = 1.2

# Modo de prueba rápida (para demostraciones ágiles en vivo)
FAST_TEST_MODE_MIN_SECONDS = 15
FAST_TEST_MODE_MAX_SECONDS = 35
FAST_TEST_MODE_SILENCE_TRIGGER = 0.9

# Diarización Multi-Escala e Interrupciones Rápidas
MACRO_WINDOW_SECONDS = 2.4
MICRO_INTERRUPTION_MIN_SECONDS = 0.30  # Captura interrupciones rápidas ("Objeción", "Sí", etc.)
OVERLAP_MIN_DURATION_SECONDS = 0.25    # Mínimo solapamiento para reportar Audio Bleed / Colisión

# Hardware & Aceleración GPU
AUDITORIO_LAZY_MODELS = os.getenv("AUDITORIO_LAZY_MODELS", "1") == "1"
AUDITORIO_VRAM_FLUSH = os.getenv("AUDITORIO_VRAM_FLUSH", "1") == "1"


def detect_working_cuda() -> bool:
    if os.getenv("AUDITORIO_SKIP_CUDA_PROBE", "0") == "1":
        return False
    try:
        if not torch.cuda.is_available():
            return False
        _ = torch.zeros(1, device="cuda").item()
        return True
    except Exception as e:
        print(f"[Config] AVISO: GPU CUDA detectada pero sin kernels compatibles ({e}). En RTX 5050 (Blackwell sm_120) instala PyTorch cu128.")
        return False


def _detect_working_cuda() -> bool:
    return detect_working_cuda()


CUDA_AVAILABLE = detect_working_cuda()
DEVICE = "cuda" if CUDA_AVAILABLE else "cpu"

# Configuración de Faster-Whisper (Multi-Pasada con Context Carryover)
WHISPER_MODEL_NAME = os.getenv("WHISPER_MODEL", "medium" if CUDA_AVAILABLE else "base")
WHISPER_COMPUTE_TYPE = os.getenv("WHISPER_COMPUTE_TYPE", "int8_float16" if CUDA_AVAILABLE else "int8")
WHISPER_TINY_DEVICE = os.getenv("WHISPER_TINY_DEVICE", "cpu")
WHISPER_BEAM_SIZE = int(os.getenv("WHISPER_BEAM_SIZE", "3"))
WHISPER_NO_SPEECH_THRESHOLD = 0.60
WHISPER_LOG_PROB_THRESHOLD = -1.0
WHISPER_COMPRESSION_RATIO_THRESHOLD = 2.4

# Biometría Vocal Open-Set (512 Dimensiones)
HF_TOKEN = os.getenv("HF_TOKEN", "")
PYANNOTE_MODEL = "pyannote/speaker-diarization-3.1"
SIMILARITY_THRESHOLD = 0.55         # Umbral calibrado para embeddings centrados (mismo locutor >0.55, distinto <0.35)
GUEST_CLUSTER_THRESHOLD = 0.50      # Umbral para mantener identidad consistente de Invitados No Registrados
CONFIDENCE_WARNING_THRESHOLD = 0.60 # Palabras < 0.60 se marcan como dudosas (rojo) con sugerencia IA

# Motor Semántico LLM (Ollama Local)
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b-instruct")
OLLAMA_FALLBACK_MODEL = os.getenv("OLLAMA_FALLBACK_MODEL", "llama3.2:3b-instruct")
OLLAMA_KEEP_ALIVE = os.getenv("OLLAMA_KEEP_ALIVE", "5m")
OLLAMA_NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "4096"))

# Persistencia v3 (RBAC, Cadena de Custodia SHA-256 y Cola de Procesamiento)
CUSTODY_DB_PATH = Path(os.getenv("AUDITORIO_DB_PATH", str(DATA_DIR / "auditorio_v3.db")))

# Red y Malla de Dispositivos
SERVER_HOST = "0.0.0.0"
SERVER_PORT = 8000
