import psutil
import torch

try:
    import pynvml
    pynvml.nvmlInit()
    NVML_INITIALIZED = True
except Exception:
    NVML_INITIALIZED = False

def get_system_telemetry() -> dict:
    cpu_percent = psutil.cpu_percent(interval=None)
    cpu_cores_logical = psutil.cpu_count(logical=True)
    cpu_cores_physical = psutil.cpu_count(logical=False) or cpu_cores_logical

    vm = psutil.virtual_memory()
    ram_total_gb = round(vm.total / (1024 ** 3), 2)
    ram_used_gb = round(vm.used / (1024 ** 3), 2)
    ram_percent = vm.percent

    gpu_data = {
        "available": False,
        "name": "No GPU detectada",
        "vram_total_mb": 0,
        "vram_used_mb": 0,
        "vram_free_mb": 0,
        "vram_percent": 0.0,
        "gpu_utilization_percent": 0,
        "temperature_c": 0,
        "cuda_active": torch.cuda.is_available()
    }

    if NVML_INITIALIZED:
        try:
            device_count = pynvml.nvmlDeviceGetCount()
            if device_count > 0:
                handle = pynvml.nvmlDeviceGetHandleByIndex(0)
                name = pynvml.nvmlDeviceGetName(handle)
                if isinstance(name, bytes):
                    name = name.decode("utf-8")
                mem_info = pynvml.nvmlDeviceGetMemoryInfo(handle)
                util_rates = pynvml.nvmlDeviceGetUtilizationRates(handle)
                try:
                    temp = pynvml.nvmlDeviceGetTemperature(handle, pynvml.NVML_TEMPERATURE_GPU)
                except Exception:
                    temp = 0

                vram_total = round(mem_info.total / (1024 ** 2), 1)
                vram_used = round(mem_info.used / (1024 ** 2), 1)
                vram_free = round(mem_info.free / (1024 ** 2), 1)
                vram_pct = round((mem_info.used / mem_info.total) * 100, 1) if mem_info.total > 0 else 0

                gpu_data = {
                    "available": True,
                    "name": name,
                    "vram_total_mb": vram_total,
                    "vram_used_mb": vram_used,
                    "vram_free_mb": vram_free,
                    "vram_percent": vram_pct,
                    "gpu_utilization_percent": util_rates.gpu,
                    "temperature_c": temp,
                    "cuda_active": torch.cuda.is_available()
                }
        except Exception as e:
            gpu_data["error"] = str(e)

    return {
        "cpu": {
            "percent": cpu_percent,
            "logical_cores": cpu_cores_logical,
            "physical_cores": cpu_cores_physical
        },
        "ram": {
            "total_gb": ram_total_gb,
            "used_gb": ram_used_gb,
            "percent": ram_percent
        },
        "gpu": gpu_data
    }
