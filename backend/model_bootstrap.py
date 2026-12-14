"""Provisionamiento hardware-aware con verificación previa (Verify-First) para Auditorio Forensic AI v3.0."""

import importlib.util
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
import psutil

from backend.config import BASE_DIR, HF_TOKEN, OLLAMA_HOST


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _find_hf_hub_dir() -> Path:
    custom = os.getenv("HF_HUB_CACHE") or os.getenv("HUGGINGFACE_HUB_CACHE")
    if custom:
        return Path(custom)
    hf_home = os.getenv("HF_HOME")
    if hf_home:
        return Path(hf_home) / "hub"
    return Path.home() / ".cache" / "huggingface" / "hub"


def _has_hf_snapshot(repo_prefix: str, hub_dir: Optional[Path] = None) -> bool:
    root = hub_dir or _find_hf_hub_dir()
    if not root.exists():
        return False
    norm_prefix = repo_prefix.lower().replace("/", "--")
    for candidate in root.iterdir():
        if candidate.is_dir() and norm_prefix in candidate.name.lower():
            snapshots = candidate / "snapshots"
            if snapshots.exists() and any(snapshots.iterdir()):
                return True
    return False


def _probe_ollama(host: str = OLLAMA_HOST) -> Dict[str, Any]:
    target = host.rstrip("/")
    try:
        with httpx.Client(timeout=httpx.Timeout(1.0, connect=0.7)) as client:
            res = client.get(f"{target}/api/tags")
            if res.status_code == 200:
                data = res.json()
                models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
                return {"reachable": True, "host": target, "models": models}
    except Exception:
        pass
    return {"reachable": False, "host": target, "models": []}


def detect_hardware_profile(skip_cuda_probe: Optional[bool] = None) -> Dict[str, Any]:
    """Inspecciona CPU, RAM, disco libre, GPU NVIDIA/VRAM y estado de Ollama."""
    if skip_cuda_probe is None:
        skip_cuda_probe = os.getenv("AUDITORIO_SKIP_CUDA_PROBE", "0") == "1"

    vm = psutil.virtual_memory()
    disk = shutil.disk_usage(str(BASE_DIR))

    gpu_info = {
        "available": False,
        "cuda_ready": False,
        "name": "Solo CPU",
        "vram_total_mb": 0,
        "vram_free_mb": 0,
    }

    if not skip_cuda_probe:
        try:
            import pynvml

            pynvml.nvmlInit()
            if pynvml.nvmlDeviceGetCount() > 0:
                handle = pynvml.nvmlDeviceGetHandleByIndex(0)
                name = pynvml.nvmlDeviceGetName(handle)
                if isinstance(name, bytes):
                    name = name.decode("utf-8", errors="ignore")
                mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
                gpu_info["available"] = True
                gpu_info["name"] = str(name)
                gpu_info["vram_total_mb"] = round(mem.total / (1024 ** 2))
                gpu_info["vram_free_mb"] = round(mem.free / (1024 ** 2))
        except Exception:
            pass

        try:
            import torch

            if torch.cuda.is_available():
                _ = torch.zeros(1, device="cuda").item()
                gpu_info["cuda_ready"] = True
                if not gpu_info["available"]:
                    props = torch.cuda.get_device_properties(0)
                    gpu_info["available"] = True
                    gpu_info["name"] = props.name
                    gpu_info["vram_total_mb"] = round(props.total_memory / (1024 ** 2))
                    gpu_info["vram_free_mb"] = gpu_info["vram_total_mb"]
        except Exception:
            gpu_info["cuda_ready"] = False

    ollama = _probe_ollama()

    return {
        "checked_at": _utc_now(),
        "cpu_logical": psutil.cpu_count(logical=True) or 2,
        "cpu_physical": psutil.cpu_count(logical=False) or 2,
        "ram_total_gb": round(vm.total / (1024 ** 3), 2),
        "ram_available_gb": round(vm.available / (1024 ** 3), 2),
        "disk_free_gb": round(disk.free / (1024 ** 3), 2),
        "gpu": gpu_info,
        "ollama": ollama,
    }


def select_recommended_stack(hw: Dict[str, Any]) -> Dict[str, Any]:
    """Selecciona el stack de modelos óptimo (Whisper + VAD + Ollama) según hardware detectado."""
    gpu = hw.get("gpu", {})
    cuda_ready = bool(gpu.get("cuda_ready"))
    vram_mb = int(gpu.get("vram_total_mb") or 0)
    ram_gb = float(hw.get("ram_total_gb") or 8.0)

    if cuda_ready and vram_mb >= 7500:
        return {
            "tier": "gpu_high",
            "tier_label": "GPU Workstation (>= 8 GB VRAM)",
            "whisper_model": "large-v3-turbo",
            "whisper_device": "cuda",
            "whisper_compute_type": "float16",
            "whisper_beam_size": 5,
            "tiny_model": "tiny",
            "tiny_device": "cpu",
            "ollama_model": "qwen2.5:7b-instruct",
            "ollama_num_ctx": 8192,
            "vram_budget_mb": 6200,
        }

    if cuda_ready and vram_mb >= 3500:
        return {
            "tier": "gpu_mid",
            "tier_label": "GPU Compacta (4-7 GB VRAM)",
            "whisper_model": "medium",
            "whisper_device": "cuda",
            "whisper_compute_type": "int8_float16",
            "whisper_beam_size": 3,
            "tiny_model": "tiny",
            "tiny_device": "cpu",
            "ollama_model": "qwen2.5:3b",
            "ollama_num_ctx": 4096,
            "vram_budget_mb": 3100,
        }

    if ram_gb >= 14.0:
        return {
            "tier": "cpu_high",
            "tier_label": "Servidor CPU Alto Rendimiento (>= 16 GB RAM)",
            "whisper_model": "small",
            "whisper_device": "cpu",
            "whisper_compute_type": "int8",
            "whisper_beam_size": 2,
            "tiny_model": "tiny",
            "tiny_device": "cpu",
            "ollama_model": "llama3.2:3b",
            "ollama_num_ctx": 4096,
            "vram_budget_mb": 0,
        }

    return {
        "tier": "cpu_lite",
        "tier_label": "Entorno Ligero CPU (< 14 GB RAM)",
        "whisper_model": "base",
        "whisper_device": "cpu",
        "whisper_compute_type": "int8",
        "whisper_beam_size": 1,
        "tiny_model": "tiny",
        "tiny_device": "cpu",
        "ollama_model": "qwen2.5:1.5b",
        "ollama_num_ctx": 2048,
        "vram_budget_mb": 0,
    }


def verify_models_and_environment(
    hw: Optional[Dict[str, Any]] = None,
    stack: Optional[Dict[str, Any]] = None,
    hub_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Verifica librerías y caché local de modelos ANTES de descargar cualquier artefacto."""
    hw = hw or detect_hardware_profile()
    stack = stack or select_recommended_stack(hw)
    hf_hub = hub_dir or _find_hf_hub_dir()

    packages = {
        pkg: bool(importlib.util.find_spec(pkg))
        for pkg in ("fastapi", "numpy", "scipy", "torch", "faster_whisper", "httpx")
    }
    packages_ok = all(packages.values())

    whisper_name = stack["whisper_model"]
    whisper_heavy_ok = _has_hf_snapshot(f"faster-whisper-{whisper_name}", hf_hub)
    whisper_tiny_ok = _has_hf_snapshot("faster-whisper-tiny", hf_hub)

    try:
        import torch

        silero_dir = Path(torch.hub.get_dir()) / "snakers4_silero-vad_master"
        silero_ok = silero_dir.exists()
    except Exception:
        silero_ok = False

    pyannote_configured = bool(HF_TOKEN)
    pyannote_cached = _has_hf_snapshot("pyannote--speaker-diarization-3.1", hf_hub)

    ollama_info = hw.get("ollama", {})
    ollama_models = ollama_info.get("models", [])
    target_ollama = stack["ollama_model"]
    target_family = target_ollama.split(":")[0]
    ollama_model_ok = any(target_ollama in m or target_family in m for m in ollama_models)

    items = [
        {
            "key": "python_core",
            "label": "Dependencias Python (FastAPI / Torch / Faster-Whisper)",
            "ready": packages_ok,
            "required": True,
            "detail": ", ".join([k for k, ok in packages.items() if ok]),
        },
        {
            "key": "whisper_heavy",
            "label": f"Faster-Whisper ({whisper_name} · {stack['whisper_device']}/{stack['whisper_compute_type']})",
            "ready": whisper_heavy_ok,
            "required": True,
            "detail": "Caché local verificada" if whisper_heavy_ok else "Pendiente de descarga",
        },
        {
            "key": "whisper_tiny",
            "label": "Faster-Whisper Stream (tiny · cpu/int8)",
            "ready": whisper_tiny_ok,
            "required": True,
            "detail": "Caché local verificada" if whisper_tiny_ok else "Pendiente de descarga",
        },
        {
            "key": "silero_vad",
            "label": "Silero-VAD (Corte dinámico + respaldo RMS)",
            "ready": silero_ok,
            "required": False,
            "detail": "Modelo local disponible" if silero_ok else "Usando VAD RMS/ZCR adaptativo",
        },
        {
            "key": "pyannote_diarization",
            "label": "PyAnnote 3.1 + WeSpeaker (Diarización neuronal)",
            "ready": pyannote_cached,
            "required": False,
            "detail": (
                "Caché neuronal verificada"
                if pyannote_cached
                else ("HF_TOKEN presente, listo para descarga" if pyannote_configured else "Sin HF_TOKEN -> usa diarización acústica MFCC+F0")
            ),
        },
        {
            "key": "ollama_llm",
            "label": f"Ollama Local ({target_ollama})",
            "ready": bool(ollama_info.get("reachable") and ollama_model_ok),
            "required": False,
            "detail": (
                f"Modelo '{target_ollama}' listo"
                if (ollama_info.get("reachable") and ollama_model_ok)
                else ("Ollama activo pero falta modelo" if ollama_info.get("reachable") else "Ollama no detectado -> respaldo determinista activo")
            ),
        },
    ]

    required_ready = all(it["ready"] for it in items if it["required"])
    optional_ready = all(it["ready"] for it in items if not it["required"])
    overall = "ready" if (required_ready and optional_ready) else ("degraded" if required_ready else "needs_install")

    return {
        "status": overall,
        "required_ready": required_ready,
        "all_ready": required_ready and optional_ready,
        "hardware": hw,
        "recommended_stack": stack,
        "checks": items,
        "packages": packages,
        "verified_at": _utc_now(),
    }


def prepare_and_bootstrap(
    auto_install: bool = False,
    hw: Optional[Dict[str, Any]] = None,
    hub_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Ejecuta verificación previa de hardware y modelos.
    - Si los modelos requeridos ya existen y cumplen verificación, NO descarga nada.
    - Si faltan y auto_install=True, descarga solo los faltantes y re-verifica.
    """
    initial = verify_models_and_environment(hw=hw, hub_dir=hub_dir)
    if initial["all_ready"]:
        return {
            "action": "already_verified",
            "message": "Todos los modelos y dependencias ya están verificados para este hardware.",
            "downloaded": [],
            "errors": [],
            "verification": initial,
        }

    if not auto_install:
        missing = [c["key"] for c in initial["checks"] if not c["ready"]]
        return {
            "action": "verification_only",
            "message": "Verificación completada. Ejecute con --auto-install para aprovisionar modelos faltantes.",
            "missing": missing,
            "downloaded": [],
            "errors": [],
            "verification": initial,
        }

    stack = initial["recommended_stack"]
    checks_map = {c["key"]: c["ready"] for c in initial["checks"]}
    downloaded: List[str] = []
    errors: List[str] = []

    # 1. Descargar Faster-Whisper (heavy & tiny) solo si faltan
    if not checks_map.get("whisper_heavy") or not checks_map.get("whisper_tiny"):
        try:
            from faster_whisper import WhisperModel

            if not checks_map.get("whisper_heavy"):
                WhisperModel(
                    stack["whisper_model"],
                    device=stack["whisper_device"],
                    compute_type=stack["whisper_compute_type"],
                )
                downloaded.append(f"whisper:{stack['whisper_model']}")

            if not checks_map.get("whisper_tiny"):
                WhisperModel("tiny", device="cpu", compute_type="int8")
                downloaded.append("whisper:tiny")
        except Exception as e:
            errors.append(f"Whisper bootstrap error: {e}")

    # 2. Descargar modelo Ollama solo si el servicio Ollama está levantado y falta el modelo
    ollama_info = initial["hardware"].get("ollama", {})
    if ollama_info.get("reachable") and not checks_map.get("ollama_llm"):
        model_tag = stack["ollama_model"]
        try:
            with httpx.Client(timeout=httpx.Timeout(300.0, connect=2.0)) as client:
                res = client.post(
                    f"{OLLAMA_HOST.rstrip('/')}/api/pull",
                    json={"name": model_tag, "stream": False},
                )
                if res.status_code == 200:
                    downloaded.append(f"ollama:{model_tag}")
                else:
                    errors.append(f"Ollama pull status {res.status_code}")
        except Exception as e:
            errors.append(f"Ollama bootstrap error: {e}")

    final_verification = verify_models_and_environment(hub_dir=hub_dir)
    return {
        "action": "installed_missing" if downloaded else "no_changes",
        "message": (
            f"Aprovisionamiento finalizado ({len(downloaded)} modelos descargados)."
            if downloaded
            else "No se descargaron modelos adicionales; revisa errores o disponibilidad de red/Ollama."
        ),
        "downloaded": downloaded,
        "errors": errors,
        "verification": final_verification,
    }
