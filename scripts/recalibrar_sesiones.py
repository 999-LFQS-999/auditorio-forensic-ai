"""
Recalibra automáticamente todas las huellas biométricas almacenadas en data_reuniones/
usando el pipeline DSP unificado y extracción multi-ventana WeSpeaker ResNet34-LM.
"""
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from backend.services import SessionManager, AudioManager


def main():
    sm = SessionManager()
    am = AudioManager(sm)
    sessions = sm.list_sessions()
    print(f"Sesiones encontradas en data_reuniones/: {len(sessions)}")
    for s in sessions:
        sid = s["session_id"]
        res = am.recalibrate_session_profiles(sid)
        print(f" -> [{sid}] estado={res['status']}, perfiles recalibrados={res['recalibrated']} ({res.get('profiles', [])})")


if __name__ == "__main__":
    main()
