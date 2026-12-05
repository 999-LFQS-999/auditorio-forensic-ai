"""
================================================================================
SISTEMA AUDITORIO V2.5 ULTRA - DEMOSTRADOR CIENTÍFICO EN CONSOLA
Autor: Luis Fernando Quispe Sullca
Proyecto: Diarización Acústica y Análisis Semántico mediante Whisper y PyAnnote
Alcance: Solapamientos (Audio Bleed), Interrupciones Rápidas, Ruido Ambiental y Open-Set
================================================================================
"""

import time
import wave
from pathlib import Path
import numpy as np

from backend.config import SAMPLE_RATE, CONFIDENCE_WARNING_THRESHOLD, SIMILARITY_THRESHOLD
from backend.dsp_enhancer import DSPEnhancerEngine
from backend.bleed_separator import AudioBleedSeparatorEngine
from backend.vad import DynamicVADCutEngine
from backend.biometrics import BiometricsEngine
from backend.diarization import DiarizationEngine
from backend.transcription import TranscriptionEngine
from backend.aligner import TimestampAligner
from backend.llm_ollama import OllamaEngine

try:
    import sounddevice as sd
    AUDIO_RECORDING_AVAILABLE = True
except Exception:
    AUDIO_RECORDING_AVAILABLE = False

CYAN = "\033[96m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
MAGENTA = "\033[95m"
BOLD = "\033[1m"
RESET = "\033[0m"

def print_header():
    print(f"\n{CYAN}{BOLD}" + "=" * 78)
    print("   AUDITORIO V2.5 ULTRA: LABORATORIO FORENSE ACÚSTICO Y SEMÁNTICO")
    print("   Autor: Luis Fernando Quispe Sullca")
    print("   DSP + GCC-PHAT Bleed Separator + PyAnnote Multi-Scale + Faster-Whisper + RAG")
    print("=" * 78 + f"{RESET}\n")

def record_audio(duration_sec: int = 8) -> np.ndarray:
    if not AUDIO_RECORDING_AVAILABLE:
        print(f"{RED}sounddevice no disponible.{RESET}")
        return np.zeros(SAMPLE_RATE * duration_sec, dtype=np.int16)

    print(f"{YELLOW}{BOLD}[CAPTURANDO MICRÓFONO] Habla durante {duration_sec} segundos...{RESET}")
    audio = sd.rec(int(duration_sec * SAMPLE_RATE), samplerate=SAMPLE_RATE, channels=1, dtype="int16")
    for i in range(duration_sec, 0, -1):
        print(f" -> Grabando en vivo (16000 Hz PCM Mono)... restante: {i}s  ", end="\r", flush=True)
        time.sleep(1.0)
    sd.wait()
    print(f"\n{GREEN} -> Muestra capturada correctamente.{RESET}")
    return audio.flatten()

def run_v2_pipeline(
    audio_data: np.ndarray,
    enrolled_profiles: dict,
    bio: BiometricsEngine,
    transcriber: TranscriptionEngine,
    filename_label: str = "Captura_En_Vivo.wav"
):
    total_seconds = len(audio_data) / float(SAMPLE_RATE)
    raw_bytes = audio_data.tobytes()

    print(f"\n{BOLD}──────────────────────────────────────────────────────────────────────────────{RESET}")
    print(f"{CYAN}{BOLD}[PASO 1] ADQUISICIÓN Y PARÁMETROS FÍSICOS DE SEÑAL{RESET}")
    print(f" -> Fuente: {filename_label} | Duración: {total_seconds:.2f}s ({len(audio_data)} muestras)")
    print(f" -> Formato: PCM Lineal 16-bit | Frecuencia: {SAMPLE_RATE} Hz | Canales: 1 (Mono)")

    # --- PASO 2: DSP PRE-PROCESSING ---
    print(f"\n{CYAN}{BOLD}[PASO 2] PRE-PROCESAMIENTO DSP (MITIGACIÓN DE RUIDO AMBIENTAL Y AGC){RESET}")
    dsp = DSPEnhancerEngine(sample_rate=SAMPLE_RATE)
    clean_bytes, dsp_metrics = dsp.process_pcm_bytes(
        raw_bytes,
        enable_bandpass=True,
        enable_denoise=True,
        enable_agc=True
    )
    clean_np = np.frombuffer(clean_bytes, dtype=np.int16)
    print(f" -> Filtro Pasa-Banda Butterworth 4º Orden (85 Hz - 7600 Hz): APLICADO")
    print(f" -> Sustracción Espectral Adaptativa Wiener + AGC Dinámico: APLICADO")
    print(f" -> SNR Original: {dsp_metrics['raw_snr_db']} dB  ──►  SNR Mejorado: {GREEN}{BOLD}{dsp_metrics['snr_db']} dB (+{dsp_metrics['snr_improvement_db']} dB){RESET}")
    print(f" -> Pitch Fundamental F0: {dsp_metrics['pitch_f0_hz']} Hz | Nivel RMS: {dsp_metrics['rms_dbfs']} dBFS")

    # --- PASO 3: SEPARACIÓN DE SOLAPAMIENTOS & AUDIO BLEED ---
    print(f"\n{CYAN}{BOLD}[PASO 3] ANÁLISIS DE SOLAPAMIENTO ACÚSTICO Y SEPARACIÓN DE FUENTES (AUDIO BLEED){RESET}")
    separator = AudioBleedSeparatorEngine(sample_rate=SAMPLE_RATE)
    _, _, sep_info = separator.separate_overlapped_segment(clean_np[:min(len(clean_np), SAMPLE_RATE * 5)])
    print(f" -> Algoritmo de descomposición: {sep_info['method']} ({sep_info['separated_streams']} sub-canales armónicos)")

    # --- PASO 4: MICRO-VAD E INTERRUPCIONES RÁPIDAS ---
    print(f"\n{CYAN}{BOLD}[PASO 4] DETECCIÓN DE ACTIVIDAD DE VOZ MULTI-ESCALA (INTERRUPCIONES RÁPIDAS){RESET}")
    vad = DynamicVADCutEngine(sample_rate=SAMPLE_RATE)
    speech_regions = vad.detect_speech_regions(clean_np.astype(np.float32) / 32768.0)
    rapid_count = sum(1 for r in speech_regions if r.get("es_interrupcion_rapida"))
    print(f" -> Regiones activas de habla detectadas: {len(speech_regions)} (Interrupciones rápidas <1.1s: {rapid_count})")
    for r in speech_regions[:6]:
        tag = f"{MAGENTA}[INTERRUPCIÓN RÁPIDA]{RESET}" if r["es_interrupcion_rapida"] else "[TURNO ESTÁNDAR]"
        print(f"    • {r['inicio']:.2f}s - {r['fin']:.2f}s (dur: {r['duracion']:.2f}s) {tag}")

    # Guardar WAV limpio temporal
    temp_wav = Path("demo_v2_temp.wav")
    with wave.open(str(temp_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(clean_bytes)

    # --- PASO 5: BIOMETRÍA OPEN-SET 512D & CLUSTERING PERSISTENTE ---
    print(f"\n{CYAN}{BOLD}[PASO 5] BIOMETRÍA VOCAL OPEN-SET (512D CMVN + CLUSTERING DE INVITADOS){RESET}")
    emb = bio.extract_embedding(clean_np, sample_rate=SAMPLE_RATE)
    print(f" -> Embedding extraído: {emb.shape[0]} dimensiones (Norma L2 = {np.linalg.norm(emb):.4f})")
    print(f" -> Primeras 6 dimensiones: {np.round(emb[:6], 4)}")

    # --- PASO 6: DIARIZACIÓN MULTI-ESCALA ---
    print(f"\n{CYAN}{BOLD}[PASO 6] DIARIZACIÓN ACÚSTICA Y DETECCIÓN DE PUNTOS DE CAMBIO ESPECTRAL{RESET}")
    diarizer = DiarizationEngine(biometrics=bio, vad=vad, dsp=dsp)
    speaker_turns = diarizer.diarize(temp_wav, enrolled_profiles, session_id="demo_v2")
    for t in speaker_turns:
        status_tag = f"{GREEN}[REGISTRADO]{RESET}" if t["es_implicado"] else f"{YELLOW}[OPEN-SET INVITADO]{RESET}"
        print(
            f"    • [{t['inicio']:.2f}s - {t['fin']:.2f}s] {BOLD}{t['locutor']}{RESET} {status_tag} "
            f"| Similitud: {t['similitud']:.3f} | SNR: {t['acustica']['snr_db']}dB | F0: {t['acustica']['pitch_f0_hz']}Hz"
        )

    overlaps = TimestampAligner.detect_overlaps(speaker_turns)
    if overlaps:
        print(f" -> {RED}{BOLD}Solapamientos detectados: {len(overlaps)}{RESET}")
        for ov in overlaps:
            print(f"    • {ov['inicio']}s - {ov['fin']}s ({ov['tipo']}): {ov['voces']}")

    # --- PASO 7: FASTER-WHISPER CON INYECCIÓN DE CONTEXTO ---
    print(f"\n{CYAN}{BOLD}[PASO 7] TRANSCRIPCIÓN FASTER-WHISPER CON PROMPT DINÁMICO Y ANTI-ALUCINACIÓN{RESET}")
    enrolled_names = list(enrolled_profiles.keys())
    words = transcriber.transcribe_block(
        temp_wav,
        speaker_names=enrolled_names,
        custom_glossary="Luis Fernando Quispe Sullca, diarización, biometría, solapamiento, audiencia"
    )
    print(f" -> Total palabras decodificadas con timestamp exacto: {len(words)}")

    # --- PASO 8: ALINEACIÓN SUB-PALABRA Y ANALÍTICA CONVERSACIONAL ---
    print(f"\n{CYAN}{BOLD}[PASO 8] ALINEACIÓN SUB-PALABRA (IoU) Y DINÁMICA CONVERSACIONAL{RESET}")
    aligned = TimestampAligner.align(words, speaker_turns)
    analytics = TimestampAligner.compute_speaker_analytics(aligned, overlaps)

    if aligned:
        for seg in aligned:
            print(
                f"    {GREEN}{BOLD}[{seg['inicio']:.1f}s - {seg['fin']:.1f}s] {seg['locutor']}{RESET} "
                f"({seg['wpm']} WPM | {seg['tono_acustico']}): {seg['texto_segmento']}"
            )
    else:
        print(f"    {YELLOW}(No se detectó habla inteligible en la grabación){RESET}")

    if analytics["resumen_locutores"]:
        print(f"\n -> {BOLD}Métricas de Dominancia por Locutor:{RESET}")
        for sp in analytics["resumen_locutores"]:
            print(
                f"    • {sp['locutor']}: {sp['porcentaje_dominancia']}% del tiempo ({sp['tiempo_total_seg']}s) | "
                f"{sp['wpm_promedio']} WPM | SNR {sp['snr_promedio_db']} dB | "
                f"Palabras dudosas: {sp['palabras_dudosas']}"
            )

    if temp_wav.exists():
        temp_wav.unlink()

    print(f"\n{GREEN}{BOLD}=== PIPELINE V2.5 ULTRA EJECUTADO CON ÉXITO ==={RESET}\n")
    return aligned

def main():
    print_header()
    bio = BiometricsEngine()
    print("Inicializando motor neuronal Faster-Whisper...")
    transcriber = TranscriptionEngine()
    llm = OllamaEngine()
    enrolled_profiles = {}
    session_segments = []

    while True:
        print(f"{BOLD}Menú de Laboratorio Forense V2 ULTRA:{RESET}")
        print("  1. Grabar y analizar voz desde el micrófono (8 segundos)")
        print("  2. Enrolar huella biométrica de locutor (5 segundos)")
        print("  3. Procesar archivo .WAV existente")
        print("  4. Hacer una pregunta al Asistente Forense RAG sobre lo hablado")
        print("  5. Salir")

        choice = input(f"\n{CYAN}Selecciona opción (1-5): {RESET}").strip()

        if choice == "1":
            audio = record_audio(duration_sec=8)
            segs = run_v2_pipeline(audio, enrolled_profiles, bio, transcriber, "Microfono_Directo_V2.wav")
            session_segments.extend(segs)

        elif choice == "2":
            name = input("Nombre completo del locutor (ej: Luis Fernando Quispe): ").strip() or "Luis Fernando Quispe"
            audio_enroll = record_audio(duration_sec=5)
            emb = bio.extract_embedding(audio_enroll, sample_rate=SAMPLE_RATE)
            enrolled_profiles[name] = emb.tolist()
            print(f"{GREEN}{BOLD} -> Huella vocal de '{name}' registrada (512D CMVN).{RESET}\n")

        elif choice == "3":
            wavs = list(Path(".").glob("**/*.wav"))
            if not wavs:
                print(f"{RED}No se encontraron archivos .wav.{RESET}\n")
                continue
            for idx, w in enumerate(wavs[:8]):
                print(f"  {idx + 1}. {w}")
            sel = input("Número de archivo: ").strip()
            try:
                wav_path = wavs[int(sel) - 1]
                with wave.open(str(wav_path), "rb") as wf:
                    frames = wf.readframes(wf.getnframes())
                    audio = np.frombuffer(frames, dtype=np.int16)
                    if wf.getnchannels() > 1:
                        audio = audio[::wf.getnchannels()]
                segs = run_v2_pipeline(audio, enrolled_profiles, bio, transcriber, wav_path.name)
                session_segments.extend(segs)
            except Exception as e:
                print(f"{RED}Error: {e}{RESET}\n")

        elif choice == "4":
            if not session_segments:
                print(f"{YELLOW}Primero graba o procesa al menos una intervención (opción 1 o 3).{RESET}\n")
                continue
            q = input("Pregunta sobre lo dicho en la sesión: ").strip()
            if q:
                ans = llm.ask_forensic_rag("Sesion_Consola_V2", q, session_segments)
                print(f"\n{GREEN}{BOLD}[RESPUESTA RAG FORENSE]:{RESET}\n{ans['answer']}\n")

        elif choice == "5":
            break

if __name__ == "__main__":
    main()
