from typing import List, Dict, Any
from backend.config import OVERLAP_MIN_DURATION_SECONDS

class TimestampAligner:
    """
    Alineador Temporal Forense de Alta Precisión (IoU + Punto Medio) y Analizador de
    Dinámica Conversacional (Interrupciones Rápidas, Solapamientos / Audio Bleed, WPM y Dominancia).
    """
    @staticmethod
    def find_speaker_for_word(word_start: float, word_end: float, speaker_segments: List[dict]) -> dict:
        """
        Determina el locutor primario y detecta si hay un segundo locutor en colisión (Audio Bleed)
        usando intersección temporal exacta + respaldo de punto medio.
        """
        word_mid = (word_start + word_end) / 2.0
        matching_segs = []

        for seg in speaker_segments:
            inter_start = max(word_start, seg["inicio"])
            inter_end = min(word_end, seg["fin"])
            overlap = max(0.0, inter_end - inter_start)
            if overlap > 0.0 or (seg["inicio"] <= word_mid <= seg["fin"]):
                matching_segs.append((overlap, seg))

        if matching_segs:
            matching_segs.sort(key=lambda x: x[0], reverse=True)
            primary = matching_segs[0][1]
            secondary_speaker = None
            for _, cand in matching_segs[1:]:
                if cand["locutor"] != primary["locutor"]:
                    secondary_speaker = cand["locutor"]
                    break
            return {
                **primary,
                "en_solapamiento": secondary_speaker is not None,
                "locutor_solapado": secondary_speaker
            }

        # Búsqueda por proximidad si cae en micro-frontera
        closest_seg = None
        min_dist = float("inf")
        for seg in speaker_segments:
            dist = min(abs(seg["inicio"] - word_mid), abs(seg["fin"] - word_mid))
            if dist < min_dist:
                min_dist = dist
                closest_seg = seg

        if closest_seg is not None and min_dist <= 2.5:
            return {**closest_seg, "en_solapamiento": False, "locutor_solapado": None}

        return {
            "locutor": "Invitado 1",
            "es_implicado": False,
            "similitud": 0.0,
            "en_solapamiento": False,
            "locutor_solapado": None,
            "acustica": {"snr_db": 18.0, "pitch_f0_hz": 145.0, "rms_dbfs": -22.0}
        }

    @classmethod
    def align(
        cls,
        words: List[dict],
        speaker_segments: List[dict],
        filtrar_implicados: bool = False
    ) -> List[dict]:
        if not words:
            return []

        annotated_words = []
        for w in words:
            spk_info = cls.find_speaker_for_word(w["inicio"], w["fin"], speaker_segments)
            annotated_words.append({
                **w,
                "locutor": spk_info["locutor"],
                "es_implicado": spk_info.get("es_implicado", False),
                "similitud_biometrica": spk_info.get("similitud", 0.0),
                "candidatos_similitud": spk_info.get("candidatos_similitud", {}),
                "en_solapamiento": spk_info.get("en_solapamiento", False),
                "locutor_solapado": spk_info.get("locutor_solapado"),
                "acustica": spk_info.get("acustica", {"snr_db": 18.0, "pitch_f0_hz": 145.0, "rms_dbfs": -22.0})
            })

        grouped_segments = []
        current_segment = None

        for w in annotated_words:
            is_ignored = filtrar_implicados and (not w["es_implicado"])

            should_split = False
            if current_segment is None:
                should_split = True
            elif current_segment["locutor"] != w["locutor"]:
                should_split = True
            elif current_segment["en_solapamiento"] != w["en_solapamiento"]:
                # Separar exactamente donde inicia o termina un solapamiento/interferencia
                should_split = True
            else:
                last_word = current_segment["palabras"][-1]
                pause_gap = w["inicio"] - last_word["fin"]
                seg_dur = last_word["fin"] - current_segment["inicio"]
                n_words = len(current_segment["palabras"])
                ends_sentence = last_word["palabra"].endswith((".", "?", "!"))

                # Dividir en oraciones cortas y legibles con su propio timestamp
                if pause_gap >= 0.85:
                    should_split = True
                elif ends_sentence and (n_words >= 8 or seg_dur >= 4.0):
                    should_split = True
                elif seg_dur >= 12.0 and n_words >= 18:
                    should_split = True

            if should_split:
                if current_segment is not None:
                    cls._finalize_segment_metrics(current_segment, grouped_segments)
                    grouped_segments.append(current_segment)

                current_segment = {
                    "locutor": w["locutor"],
                    "inicio": w["inicio"],
                    "fin": w["fin"],
                    "es_implicado": w["es_implicado"],
                    "similitud_biometrica": w["similitud_biometrica"],
                    "candidatos_similitud": w.get("candidatos_similitud", {}),
                    "ignorado": is_ignored,
                    "en_solapamiento": w["en_solapamiento"],
                    "locutor_solapado": w["locutor_solapado"],
                    "acustica": w["acustica"],
                    "texto_segmento": "",
                    "palabras": [cls._clean_word_dict(w)]
                }
            else:
                current_segment["fin"] = w["fin"]
                if w["en_solapamiento"]:
                    current_segment["en_solapamiento"] = True
                    current_segment["locutor_solapado"] = w["locutor_solapado"]
                current_segment["palabras"].append(cls._clean_word_dict(w))

        if current_segment is not None:
            cls._finalize_segment_metrics(current_segment, grouped_segments)
            grouped_segments.append(current_segment)

        return grouped_segments

    @staticmethod
    def _clean_word_dict(w: dict) -> dict:
        return {
            "palabra": w["palabra"],
            "inicio": w["inicio"],
            "fin": w["fin"],
            "confianza": w["confianza"],
            "dudosa": w.get("dudosa", False),
            "sugerencias": w.get("sugerencias", []),
            "en_solapamiento": w.get("en_solapamiento", False)
        }

    @staticmethod
    def _finalize_segment_metrics(seg: dict, prev_segments: List[dict]):
        words = seg["palabras"]
        seg["texto_segmento"] = " ".join([p["palabra"] for p in words])
        dur = max(0.2, seg["fin"] - seg["inicio"])
        seg["duracion"] = round(dur, 2)
        seg["wpm"] = int(round((len(words) / dur) * 60.0))
        confs = [p["confianza"] for p in words]
        seg["confianza_media"] = round(sum(confs) / len(confs), 2) if confs else 1.0

        # Detectar si este turno fue una interrupción rápida sobre el locutor previo
        is_rapid_interruption = False
        interrupted_speaker = None
        if prev_segments:
            prev = prev_segments[-1]
            gap = seg["inicio"] - prev["fin"]
            if gap < 0.25 or dur <= 1.2:
                is_rapid_interruption = True
                if gap < 0.25 and prev["locutor"] != seg["locutor"]:
                    interrupted_speaker = prev["locutor"]

        seg["es_interrupcion_rapida"] = is_rapid_interruption
        seg["interrumpio_a"] = interrupted_speaker

        # Clasificar tono acústico (Calmo, Enfático, Tenso/Elevado)
        ac = seg.get("acustica", {})
        pitch = ac.get("pitch_f0_hz", 140.0)
        rms = ac.get("rms_dbfs", -22.0)
        if pitch > 210 or rms > -14.0 or seg["wpm"] > 175:
            seg["tono_acustico"] = "Enfático / Elevado"
        elif seg["wpm"] < 95 and rms < -25.0:
            seg["tono_acustico"] = "Pausado / Bajo"
        else:
            seg["tono_acustico"] = "Normal / Estable"

    @staticmethod
    def detect_overlaps(speaker_segments: List[dict], min_overlap_sec: float = OVERLAP_MIN_DURATION_SECONDS) -> List[dict]:
        """Detecta colisiones de voz (Solapamientos / Audio Bleed) entre locutores."""
        overlaps = []
        n = len(speaker_segments)

        for i in range(n):
            for j in range(i + 1, n):
                s1 = speaker_segments[i]
                s2 = speaker_segments[j]
                if s1["locutor"] == s2["locutor"]:
                    continue

                overlap_start = max(s1["inicio"], s2["inicio"])
                overlap_end = min(s1["fin"], s2["fin"])
                dur = overlap_end - overlap_start

                if dur >= min_overlap_sec:
                    voces = sorted(list({s1["locutor"], s2["locutor"]}))
                    exists = any(
                        abs(ex["inicio"] - overlap_start) < 0.25 and ex["voces"] == voces
                        for ex in overlaps
                    )
                    if not exists:
                        overlaps.append({
                            "inicio": round(overlap_start, 2),
                            "fin": round(overlap_end, 2),
                            "duracion": round(dur, 2),
                            "voces": voces,
                            "tipo": "Colisión Directa" if dur >= 0.8 else "Interrupción Rápida / Bleed"
                        })
        return overlaps

    @staticmethod
    def compute_speaker_analytics(aligned_segments: List[dict], overlaps: List[dict]) -> Dict[str, Any]:
        """
        Calcula la analítica conversacional completa del bloque:
        - Porcentaje de participación (dominancia temporal) por locutor.
        - Palabras por minuto (WPM) promedio por locutor.
        - Matriz de interrupciones (quién interrumpió a quién).
        - SNR promedio y confianza promedio.
        """
        speakers: Dict[str, dict] = {}
        total_talk_time = sum(max(0.1, s.get("duracion", s["fin"] - s["inicio"])) for s in aligned_segments) or 1.0
        interruption_events = []

        for seg in aligned_segments:
            loc = seg["locutor"]
            dur = max(0.1, seg.get("duracion", seg["fin"] - seg["inicio"]))
            n_words = len(seg.get("palabras", []))
            dubious = sum(1 for w in seg.get("palabras", []) if w.get("dudosa"))

            if loc not in speakers:
                speakers[loc] = {
                    "locutor": loc,
                    "es_implicado": seg.get("es_implicado", False),
                    "tiempo_total_seg": 0.0,
                    "porcentaje_dominancia": 0.0,
                    "total_palabras": 0,
                    "palabras_dudosas": 0,
                    "turnos": 0,
                    "interrupciones_realizadas": 0,
                    "wpm_promedio": 0,
                    "snr_promedio_db": 0.0,
                    "tono_predominante": seg.get("tono_acustico", "Normal / Estable")
                }

            st = speakers[loc]
            st["tiempo_total_seg"] = round(st["tiempo_total_seg"] + dur, 2)
            st["total_palabras"] += n_words
            st["palabras_dudosas"] += dubious
            st["turnos"] += 1
            snr_seg = seg.get("acustica", {}).get("snr_db", 18.0)
            st["snr_promedio_db"] = round(
                ((st["snr_promedio_db"] * (st["turnos"] - 1)) + snr_seg) / st["turnos"], 1
            )

            if seg.get("interrumpio_a"):
                st["interrupciones_realizadas"] += 1
                interruption_events.append({
                    "instante": seg["inicio"],
                    "interrumpidor": loc,
                    "interrumpido": seg["interrumpio_a"],
                    "texto": seg["texto_segmento"][:80]
                })

        for loc, st in speakers.items():
            st["porcentaje_dominancia"] = round((st["tiempo_total_seg"] / total_talk_time) * 100.0, 1)
            st["wpm_promedio"] = int(round((st["total_palabras"] / max(1.0, st["tiempo_total_seg"])) * 60.0))

        return {
            "resumen_locutores": list(speakers.values()),
            "eventos_interrupcion": interruption_events,
            "total_solapamientos": len(overlaps),
            "tiempo_total_habla_seg": round(total_talk_time, 2)
        }
