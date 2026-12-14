/**
 * Selector hardware-aware (4 perfiles) + simulación verify-first para entorno Showcase.
 */

export const HARDWARE_PRESETS = {
  gpu_high: {
    label: 'Workstation NVIDIA RTX 4070 / 5070 (8+ GB VRAM)',
    cpu_physical: 8,
    cpu_logical: 16,
    ram_total_gb: 32,
    disk_free_gb: 640,
    gpu: { available: true, cuda_ready: true, name: 'NVIDIA GeForce RTX 4070', vram_total_mb: 8192 },
    ollama: { reachable: true, models: ['qwen2.5:7b-instruct'] }
  },
  gpu_mid: {
    label: 'Laptop RTX 3050 / 4050 (6 GB VRAM)',
    cpu_physical: 6,
    cpu_logical: 12,
    ram_total_gb: 16,
    disk_free_gb: 420,
    gpu: { available: true, cuda_ready: true, name: 'NVIDIA GeForce RTX 4050 Laptop', vram_total_mb: 6144 },
    ollama: { reachable: true, models: ['qwen2.5:3b'] }
  },
  cpu_high: {
    label: 'Servidor CPU Alto Rendimiento (16 GB RAM, sin GPU)',
    cpu_physical: 4,
    cpu_logical: 8,
    ram_total_gb: 15.75,
    disk_free_gb: 838.8,
    gpu: { available: false, cuda_ready: false, name: 'Solo CPU', vram_total_mb: 0 },
    ollama: { reachable: false, models: [] }
  },
  cpu_lite: {
    label: 'Mini-PC / Edge 8 GB RAM (CPU Compacta)',
    cpu_physical: 4,
    cpu_logical: 4,
    ram_total_gb: 8,
    disk_free_gb: 120,
    gpu: { available: false, cuda_ready: false, name: 'Solo CPU', vram_total_mb: 0 },
    ollama: { reachable: false, models: [] }
  }
};

export function selectHardwareStack(hw) {
  const cudaReady = Boolean(hw?.gpu?.cuda_ready);
  const vramMb = Number(hw?.gpu?.vram_total_mb || 0);
  const ramGb = Number(hw?.ram_total_gb || 8);

  if (cudaReady && vramMb >= 7500) {
    return {
      tier: 'gpu_high',
      tier_label: 'GPU Workstation (>= 8 GB VRAM)',
      whisper_model: 'large-v3-turbo',
      whisper_device: 'cuda',
      whisper_compute_type: 'float16',
      whisper_beam_size: 5,
      ollama_model: 'qwen2.5:7b-instruct',
      vram_budget_mb: 6200
    };
  }
  if (cudaReady && vramMb >= 3500) {
    return {
      tier: 'gpu_mid',
      tier_label: 'GPU Compacta (4-7 GB VRAM)',
      whisper_model: 'medium',
      whisper_device: 'cuda',
      whisper_compute_type: 'int8_float16',
      whisper_beam_size: 3,
      ollama_model: 'qwen2.5:3b',
      vram_budget_mb: 3100
    };
  }
  if (ramGb >= 14) {
    return {
      tier: 'cpu_high',
      tier_label: 'Servidor CPU Alto Rendimiento (>= 16 GB RAM)',
      whisper_model: 'small',
      whisper_device: 'cpu',
      whisper_compute_type: 'int8',
      whisper_beam_size: 2,
      ollama_model: 'llama3.2:3b',
      vram_budget_mb: 0
    };
  }
  return {
    tier: 'cpu_lite',
    tier_label: 'Entorno Ligero CPU (< 14 GB RAM)',
    whisper_model: 'base',
    whisper_device: 'cpu',
    whisper_compute_type: 'int8',
    whisper_beam_size: 1,
    ollama_model: 'qwen2.5:1.5b',
    vram_budget_mb: 0
  };
}

export function buildPreflightSimulation(presetKey = 'gpu_mid', installedSet = new Set(['whisper_tiny'])) {
  const hw = HARDWARE_PRESETS[presetKey] || HARDWARE_PRESETS.gpu_mid;
  const stack = selectHardwareStack(hw);
  const checks = [
    {
      key: 'python_core',
      label: 'Dependencias Python (FastAPI / Torch / Faster-Whisper)',
      ready: true,
      required: true,
      detail: 'fastapi, numpy, scipy, torch, faster_whisper, httpx'
    },
    {
      key: 'whisper_heavy',
      label: `Faster-Whisper (${stack.whisper_model} · ${stack.whisper_device}/${stack.whisper_compute_type})`,
      ready: installedSet.has('whisper_heavy'),
      required: true,
      detail: installedSet.has('whisper_heavy') ? 'Caché local verificada' : 'Pendiente de descarga automática'
    },
    {
      key: 'whisper_tiny',
      label: 'Faster-Whisper Stream (tiny · cpu/int8)',
      ready: installedSet.has('whisper_tiny'),
      required: true,
      detail: installedSet.has('whisper_tiny') ? 'Caché local verificada' : 'Pendiente de descarga'
    },
    {
      key: 'pyannote_diarization',
      label: 'PyAnnote 3.1 + WeSpeaker (Diarización neuronal)',
      ready: installedSet.has('pyannote_diarization'),
      required: false,
      detail: installedSet.has('pyannote_diarization') ? 'Caché neuronal verificada' : 'Modo acústico MFCC+F0 activo'
    },
    {
      key: 'ollama_llm',
      label: `Ollama Local (${stack.ollama_model})`,
      ready: Boolean(hw.ollama?.reachable),
      required: false,
      detail: hw.ollama?.reachable ? `Modelo ${stack.ollama_model} listo` : 'Respaldo analítico determinista activo'
    }
  ];

  const required_ready = checks.filter((c) => c.required).every((c) => c.ready);
  const all_ready = checks.every((c) => c.ready);

  return {
    status: all_ready ? 'ready' : required_ready ? 'degraded' : 'needs_install',
    required_ready,
    all_ready,
    hardware: hw,
    recommended_stack: stack,
    checks
  };
}
