"""CLI hardware-aware para verificar y preparar modelos de Auditorio Forensic AI v3.0."""

import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.model_bootstrap import prepare_and_bootstrap


def main():
    parser = argparse.ArgumentParser(
        description="Auditorio Forensic AI v3.0 - Verificacion y aprovisionamiento automatico de modelos segun hardware"
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Solo verifica hardware, dependencias y modelos locales sin descargar (modo por defecto)",
    )
    parser.add_argument(
        "--auto-install",
        action="store_true",
        help="Descarga e instala unicamente los modelos faltantes compatibles con la maquina",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Imprime el diagnostico completo en formato JSON",
    )
    args = parser.parse_args()

    result = prepare_and_bootstrap(auto_install=args.auto_install and not args.check)

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return

    ver = result["verification"]
    hw = ver["hardware"]
    stack = ver["recommended_stack"]

    print("=== Auditorio Forensic AI v3.0 :: Bootstrap Hardware-Aware ===")
    print(f"CPU: {hw['cpu_physical']} fisicos / {hw['cpu_logical']} logicos | RAM: {hw['ram_total_gb']} GB | Disco libre: {hw['disk_free_gb']} GB")
    print(f"GPU: {hw['gpu']['name']} (CUDA ready={hw['gpu']['cuda_ready']}, VRAM={hw['gpu']['vram_total_mb']} MB)")
    print(f"Perfil seleccionado: {stack['tier']} -> {stack['tier_label']}")
    print(f"Stack optimo: Whisper={stack['whisper_model']} ({stack['whisper_device']}/{stack['whisper_compute_type']}, beam={stack['whisper_beam_size']}) | Ollama={stack['ollama_model']}")
    print(f"Accion: {result['action']} | Estado general: {ver['status']}")
    for chk in ver["checks"]:
        mark = "OK" if chk["ready"] else ("PENDIENTE" if chk["required"] else "OPCIONAL")
        print(f"  [{mark}] {chk['label']} -> {chk['detail']}")
    if result.get("downloaded"):
        print("Descargados:", ", ".join(result["downloaded"]))
    if result.get("errors"):
        print("Avisos/Errores:", "; ".join(result["errors"]))


if __name__ == "__main__":
    main()
