import time
from typing import Dict, List, Optional
import numpy as np

class DeviceNodeMeshManager:
    """
    Gestor de Malla Multi-Dispositivo en Segundo Plano.
    Administra múltiples nodos de captura conectados simultáneamente (Smartphones,
    Micrófonos USB, Nodos Remotos), mide latencia, energía RMS por nodo y coordina
    la cancelación de Audio Bleed entre micrófonos cercanos.
    """
    def __init__(self):
        self.nodes: Dict[str, dict] = {}
        self._recent_buffers: Dict[str, np.ndarray] = {}

    def register_node(self, node_id: str, label: str = "Nodo Móvil", role: str = "General", ip: str = "127.0.0.1") -> dict:
        now = time.time()
        self.nodes[node_id] = {
            "node_id": node_id,
            "label": label,
            "role": role,
            "ip": ip,
            "connected_at": now,
            "last_seen": now,
            "status": "online",
            "packets_received": 0,
            "bytes_received": 0,
            "last_rms_dbfs": -60.0,
            "bleed_suppressed_events": 0,
            "latency_ms": 12.0
        }
        return self.nodes[node_id]

    def update_node_activity(self, node_id: str, pcm_bytes: bytes, rms_dbfs: float, bleed_suppressed: bool = False):
        now = time.time()
        if node_id not in self.nodes:
            self.register_node(node_id, label=f"Dispositivo-{node_id[:6]}")

        node = self.nodes[node_id]
        dt_ms = (now - node["last_seen"]) * 1000.0
        node["last_seen"] = now
        node["status"] = "online"
        node["packets_received"] += 1
        node["bytes_received"] += len(pcm_bytes)
        node["last_rms_dbfs"] = round(float(rms_dbfs), 1)
        node["latency_ms"] = round(float(np.clip(dt_ms if dt_ms < 500 else 25.0, 5.0, 250.0)), 1)
        if bleed_suppressed:
            node["bleed_suppressed_events"] += 1

        # Guardar buffer reciente para comparación cruzada de Audio Bleed
        pcm_np = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        self._recent_buffers[node_id] = pcm_np[-16000:]  # Último 1 segundo

    def get_dominant_reference_buffer(self, exclude_node_id: str) -> Optional[np.ndarray]:
        """
        Devuelve el buffer de audio del nodo alternativo con mayor energía activa
        en los últimos 400ms para ejecutar cancelación de Audio Bleed (GCC-PHAT).
        """
        now = time.time()
        best_node = None
        best_rms = -50.0

        for nid, info in self.nodes.items():
            if nid == exclude_node_id:
                continue
            if now - info["last_seen"] <= 1.2 and info["last_rms_dbfs"] > best_rms:
                best_rms = info["last_rms_dbfs"]
                best_node = nid

        if best_node and best_node in self._recent_buffers:
            return self._recent_buffers[best_node]
        return None

    def disconnect_node(self, node_id: str):
        if node_id in self.nodes:
            self.nodes[node_id]["status"] = "offline"

    def list_active_nodes(self) -> List[dict]:
        now = time.time()
        result = []
        for nid, info in self.nodes.items():
            if now - info["last_seen"] > 10.0 and info["status"] == "online":
                info["status"] = "idle"
            result.append(info)
        return result
