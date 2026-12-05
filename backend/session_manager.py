import html
import json
import re
import wave
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
from backend.config import DATA_DIR, EXPORTS_DIR, SAMPLE_RATE, CHANNELS, SAMPLE_WIDTH

_SAFE_SESSION_RE = re.compile(r"^[A-Za-z0-9 _.-]+$")

class SessionManager:
    def __init__(self, base_dir: Path = DATA_DIR):
        self.base_dir = base_dir
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _validate_session_id(self, session_id: str) -> str:
        """Valida que session_id sea un nombre seguro sin traversal fuera de base_dir."""
        if not session_id or not isinstance(session_id, str):
            raise ValueError("Invalid session_id: vacío")
        clean = session_id.strip()
        if (
            not clean
            or clean in (".", "..")
            or "/" in clean
            or "\\" in clean
            or ".." in clean
            or not _SAFE_SESSION_RE.match(clean)
        ):
            raise ValueError(f"Invalid session_id: {session_id!r}")
        base_resolved = self.base_dir.resolve()
        candidate = (self.base_dir / clean).resolve()
        if candidate.parent != base_resolved:
            raise ValueError(f"Invalid session_id path traversal: {session_id!r}")
        return clean

    def create_session(self, session_id: Optional[str] = None, config: Optional[dict] = None) -> dict:
        if not session_id:
            now_str = datetime.now().strftime("%Y-%m-%d_%H%M%S")
            session_id = f"Sesion_Forense_{now_str}"
        else:
            session_id = self._validate_session_id(session_id)

        session_path = self.base_dir / session_id
        session_path.mkdir(parents=True, exist_ok=True)
        (session_path / "perfiles_voz_muestras").mkdir(parents=True, exist_ok=True)

        default_config = {
            "session_id": session_id,
            "creado_en": datetime.now().isoformat(),
            "filtrar_implicados": False,
            "diarizacion_activa": True,
            "resumen_ollama_activo": True,
            "corte_dinamico_vad": True,
            "dsp_bandpass_activo": True,
            "dsp_denoise_activo": True,
            "dsp_agc_activo": True,
            "bleed_suppression_activo": True,
            "glosario_contextual": "Luis Fernando Quispe Sullca, audiencia, expediente, dictamen, objeción, conformidad",
            "origen_audio": "local_mic",
            "fast_test_mode": False
        }
        if config:
            default_config.update(config)

        config_path = session_path / "config.json"
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(default_config, f, indent=2, ensure_ascii=False)

        perfiles_path = session_path / "perfiles.json"
        if not perfiles_path.exists():
            with open(perfiles_path, "w", encoding="utf-8") as f:
                json.dump({}, f, indent=2, ensure_ascii=False)

        return default_config

    def get_session_dir(self, session_id: str) -> Path:
        clean_id = self._validate_session_id(session_id)
        p = self.base_dir / clean_id
        if not p.exists():
            p.mkdir(parents=True, exist_ok=True)
        return p

    def get_config(self, session_id: str) -> dict:
        p = self.get_session_dir(session_id) / "config.json"
        if p.exists():
            try:
                with open(p, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def update_config(self, session_id: str, new_settings: dict) -> dict:
        p = self.get_session_dir(session_id) / "config.json"
        cfg = self.get_config(session_id)
        cfg.update(new_settings)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
        return cfg

    def list_sessions(self) -> List[dict]:
        sessions = []
        for p in self.base_dir.iterdir():
            if p.is_dir():
                cfg = self.get_config(p.name)
                sessions.append({
                    "session_id": p.name,
                    "creado_en": cfg.get("creado_en", ""),
                    "total_bloques": len(self.list_blocks(p.name)),
                    "config": cfg
                })
        sessions.sort(key=lambda s: s["creado_en"], reverse=True)
        return sessions

    def enroll_speaker(
        self,
        session_id: str,
        speaker_name: str,
        embedding: List[float],
        wav_bytes: bytes,
        quality_meta: Optional[dict] = None
    ) -> dict:
        s_dir = self.get_session_dir(session_id)
        samples_dir = s_dir / "perfiles_voz_muestras"
        samples_dir.mkdir(parents=True, exist_ok=True)

        clean_name = re.sub(r"[^a-z0-9_-]", "_", speaker_name.strip().lower()).strip("_") or "speaker"
        wav_file = samples_dir / f"{clean_name}.wav"
        if wav_bytes:
            with open(wav_file, "wb") as f:
                f.write(wav_bytes)

        perfiles_file = s_dir / "perfiles.json"
        perfiles = {}
        if perfiles_file.exists():
            try:
                with open(perfiles_file, "r", encoding="utf-8") as f:
                    perfiles = json.load(f)
            except Exception:
                perfiles = {}

        qm = quality_meta or {}
        perfiles[speaker_name.strip()] = {
            "nombre": speaker_name.strip(),
            "muestra_wav": str(wav_file.name) if wav_bytes else "promovido_de_invitado",
            "enrolado_en": datetime.now().isoformat(),
            "dimensiones": len(embedding),
            "snr_db": qm.get("snr_db", 0.0),
            "duracion_seg": qm.get("duracion_seg", 0.0),
            "calidad": qm.get("calidad", "Estándar"),
            "vector": embedding
        }

        with open(perfiles_file, "w", encoding="utf-8") as f:
            json.dump(perfiles, f, indent=2, ensure_ascii=False)

        return perfiles[speaker_name.strip()]

    def delete_speaker_profile(self, session_id: str, speaker_name: str) -> dict:
        """Elimina un perfil biométrico y su muestra .wav para poder regrabarlo limpio."""
        s_dir = self.get_session_dir(session_id)
        perfiles_file = s_dir / "perfiles.json"
        if not perfiles_file.exists():
            return {"status": "not_found"}

        with open(perfiles_file, "r", encoding="utf-8") as f:
            perfiles = json.load(f)

        if speaker_name in perfiles:
            wav_name = Path(perfiles[speaker_name].get("muestra_wav", "")).name
            del perfiles[speaker_name]
            with open(perfiles_file, "w", encoding="utf-8") as f:
                json.dump(perfiles, f, indent=2, ensure_ascii=False)
            wav_path = s_dir / "perfiles_voz_muestras" / wav_name
            if wav_name and wav_path.exists():
                try:
                    wav_path.unlink()
                except Exception:
                    pass
            return {"status": "deleted", "nombre": speaker_name}
        return {"status": "not_found"}

    def get_enrolled_profiles(self, session_id: str) -> Dict[str, List[float]]:
        perfiles_file = self.get_session_dir(session_id) / "perfiles.json"
        if not perfiles_file.exists():
            return {}
        try:
            with open(perfiles_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                res = {}
                for name, item in data.items():
                    if isinstance(item, dict) and "vector" in item:
                        res[name] = item["vector"]
                    elif isinstance(item, list):
                        res[name] = item
                return res
        except Exception:
            return {}

    def get_enrolled_profiles_metadata(self, session_id: str) -> List[dict]:
        perfiles_file = self.get_session_dir(session_id) / "perfiles.json"
        if not perfiles_file.exists():
            return []
        try:
            with open(perfiles_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                return [
                    {
                        "nombre": name,
                        "muestra_wav": item.get("muestra_wav", ""),
                        "audio_url": f"/api/sesiones/{session_id}/perfiles/audio/{item.get('muestra_wav', '')}" if item.get("muestra_wav", "").endswith(".wav") else None,
                        "enrolado_en": item.get("enrolado_en", ""),
                        "vector_len": len(item.get("vector", [])),
                        "snr_db": item.get("snr_db", 0.0),
                        "duracion_seg": item.get("duracion_seg", 0.0),
                        "calidad": item.get("calidad", "Estándar")
                    }
                    for name, item in data.items()
                ]
        except Exception:
            return []

    def rename_speaker_retroactively(
        self,
        session_id: str,
        old_name: str,
        new_name: str,
        guest_embedding: Optional[List[float]] = None
    ) -> dict:
        """
        Bautiza o renombra retroactivamente a un 'Invitado X' en todos los bloques de la sesión,
        lo marca como implicado verificado y promueve su vector a perfiles.json.
        """
        old_clean = old_name.strip()
        new_clean = new_name.strip()
        blocks_updated = 0

        for b in self.list_blocks(session_id):
            b_dir = self.get_session_dir(session_id) / b["dir_name"]
            datos_file = b_dir / "datos.json"
            resumen_file = b_dir / "resumen.md"

            if datos_file.exists():
                with open(datos_file, "r", encoding="utf-8") as f:
                    datos = json.load(f)

                changed = False
                for seg in datos.get("transcripcion", []):
                    if seg.get("locutor") == old_clean:
                        seg["locutor"] = new_clean
                        seg["es_implicado"] = True
                        seg["ignorado"] = False
                        changed = True
                    if seg.get("interrumpio_a") == old_clean:
                        seg["interrumpio_a"] = new_clean
                    if seg.get("locutor_solapado") == old_clean:
                        seg["locutor_solapado"] = new_clean

                for ov in datos.get("solapamientos", []):
                    if old_clean in ov.get("voces", []):
                        ov["voces"] = [new_clean if v == old_clean else v for v in ov["voces"]]
                        changed = True

                if "analitica" in datos and "resumen_locutores" in datos["analitica"]:
                    for sp in datos["analitica"]["resumen_locutores"]:
                        if sp.get("locutor") == old_clean:
                            sp["locutor"] = new_clean
                            sp["es_implicado"] = True
                            changed = True

                if changed:
                    blocks_updated += 1
                    with open(datos_file, "w", encoding="utf-8") as f:
                        json.dump(datos, f, indent=2, ensure_ascii=False)

            if resumen_file.exists():
                txt = resumen_file.read_text(encoding="utf-8")
                if old_clean in txt:
                    resumen_file.write_text(txt.replace(old_clean, new_clean), encoding="utf-8")

        if guest_embedding is not None:
            self.enroll_speaker(session_id, new_clean, guest_embedding, b"")

        return {
            "status": "renamed",
            "old_name": old_clean,
            "new_name": new_clean,
            "blocks_updated": blocks_updated
        }

    def list_blocks(self, session_id: str) -> List[dict]:
        s_dir = self.get_session_dir(session_id)
        blocks = []
        for p in s_dir.glob("bloque_*"):
            if p.is_dir():
                datos_file = p / "datos.json"
                resumen_file = p / "resumen.md"
                wav_file = p / "audio.wav"

                block_info = {
                    "dir_name": p.name,
                    "audio_existe": wav_file.exists(),
                    "audio_size_bytes": wav_file.stat().st_size if wav_file.exists() else 0,
                    "tiene_datos": datos_file.exists(),
                    "tiene_resumen": resumen_file.exists()
                }

                if datos_file.exists():
                    try:
                        with open(datos_file, "r", encoding="utf-8") as f:
                            d = json.load(f)
                            block_info["bloque"] = d.get("bloque", 1)
                            block_info["inicio_ms"] = d.get("inicio_ms", 0)
                            block_info["fin_ms"] = d.get("fin_ms", 0)
                            block_info["duracion_seg"] = round((d.get("fin_ms", 0) - d.get("inicio_ms", 0)) / 1000.0, 1)
                            block_info["solapamientos_count"] = len(d.get("solapamientos", []))
                            block_info["dsp_metrics"] = d.get("dsp_metrics", {})
                            locs = sorted(list({seg.get("locutor", "") for seg in d.get("transcripcion", []) if seg.get("locutor")}))
                            block_info["locutores"] = locs
                    except Exception:
                        pass
                blocks.append(block_info)

        blocks.sort(key=lambda b: b.get("bloque", 0))
        return blocks

    def get_block_data(self, session_id: str, block_dir_name: str) -> dict:
        b_dir = self.get_session_dir(session_id) / block_dir_name
        if not b_dir.exists():
            return {}

        datos_file = b_dir / "datos.json"
        resumen_file = b_dir / "resumen.md"

        result = {
            "block_dir": block_dir_name,
            "audio_url": f"/api/sesiones/{session_id}/bloques/{block_dir_name}/audio",
            "datos": {},
            "resumen_md": ""
        }

        if datos_file.exists():
            with open(datos_file, "r", encoding="utf-8") as f:
                result["datos"] = json.load(f)

        if resumen_file.exists():
            with open(resumen_file, "r", encoding="utf-8") as f:
                result["resumen_md"] = f.read()

        return result

    def edit_word_text(
        self,
        session_id: str,
        block_dir_name: str,
        segment_index: int,
        word_index: int,
        new_text: str
    ) -> dict:
        b_dir = self.get_session_dir(session_id) / block_dir_name
        datos_file = b_dir / "datos.json"

        if not datos_file.exists():
            raise FileNotFoundError(f"No existe datos.json en {block_dir_name}")

        with open(datos_file, "r", encoding="utf-8") as f:
            datos = json.load(f)

        trans = datos.get("transcripcion", [])
        if 0 <= segment_index < len(trans):
            seg = trans[segment_index]
            words = seg.get("palabras", [])
            if 0 <= word_index < len(words):
                old_word = words[word_index]["palabra"]
                words[word_index]["palabra"] = new_text.strip()
                words[word_index]["corregida_manualmente"] = True
                words[word_index]["dudosa"] = False
                seg["texto_segmento"] = " ".join([p["palabra"] for p in words])

                with open(datos_file, "w", encoding="utf-8") as f:
                    json.dump(datos, f, indent=2, ensure_ascii=False)

                return {
                    "status": "success",
                    "old_word": old_word,
                    "new_word": new_text.strip(),
                    "segment_index": segment_index,
                    "word_index": word_index,
                    "nuevo_texto_segmento": seg["texto_segmento"]
                }

        raise IndexError("Índice de segmento o palabra fuera de rango.")

    def save_capitulos(self, session_id: str, capitulos_json: dict):
        p = self.get_session_dir(session_id) / "capitulos.json"
        with open(p, "w", encoding="utf-8") as f:
            json.dump(capitulos_json, f, indent=2, ensure_ascii=False)

    def get_capitulos(self, session_id: str) -> Optional[dict]:
        p = self.get_session_dir(session_id) / "capitulos.json"
        if p.exists():
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
        return None

    def get_dialogue_slice(self, session_id: str, start_time: float, end_time: float) -> List[dict]:
        blocks = self.list_blocks(session_id)
        extracted_slice = []

        for b in blocks:
            b_name = b["dir_name"]
            block_data = self.get_block_data(session_id, b_name)
            datos = block_data.get("datos", {})
            offset_sec = datos.get("inicio_ms", 0) / 1000.0
            trans = datos.get("transcripcion", [])

            for seg in trans:
                # Soportar tanto tiempo relativo al bloque como tiempo absoluto de sesión
                seg_start_abs = seg["inicio"] if seg["inicio"] >= offset_sec else offset_sec + seg["inicio"]
                seg_end_abs = seg["fin"] if seg["fin"] >= offset_sec else offset_sec + seg["fin"]

                if (max(seg_start_abs, start_time) < min(seg_end_abs, end_time)) or (
                    max(seg["inicio"], start_time) < min(seg["fin"], end_time)
                ):
                    words_in_range = [
                        p for p in seg.get("palabras", [])
                        if (max(p["inicio"], start_time) <= min(p["fin"], end_time))
                        or (max(p["inicio"] + offset_sec, start_time) <= min(p["fin"] + offset_sec, end_time))
                    ]
                    if words_in_range:
                        extracted_slice.append({
                            "bloque_origen": b_name,
                            "locutor": seg["locutor"],
                            "inicio": words_in_range[0]["inicio"],
                            "fin": words_in_range[-1]["fin"],
                            "texto_segmento": " ".join([p["palabra"] for p in words_in_range]),
                            "palabras": words_in_range
                        })

        return extracted_slice

    def get_all_session_segments(self, session_id: str) -> List[dict]:
        """Recupera todas las intervenciones de todos los bloques para el Asistente RAG Forense."""
        blocks = self.list_blocks(session_id)
        all_segs = []
        for b in blocks:
            b_name = b["dir_name"]
            b_data = self.get_block_data(session_id, b_name)
            trans = b_data.get("datos", {}).get("transcripcion", [])
            for seg in trans:
                all_segs.append({**seg, "bloque_origen": b_name})
        return all_segs

    def export_forensic_dossier(self, session_id: str) -> dict:
        """
        Genera un Expediente Forense completo (.md y .html imprimible) dentro de /exports/
        con perfiles biométricos, analítica, solapamientos, transcripción y actas de toda la sesión.
        """
        EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
        cfg = self.get_config(session_id)
        profiles = self.get_enrolled_profiles_metadata(session_id)
        blocks = self.list_blocks(session_id)
        capitulos = self.get_capitulos(session_id)

        md_lines = [
            f"# EXPEDIENTE FORENSE ACÚSTICO Y SEMÁNTICO: {session_id}",
            f"**Generado:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  ",
            f"**Total de Bloques:** {len(blocks)} | **Perfiles Biométricos Registrados:** {len(profiles)}",
            "",
            "---",
            "## 1. Perfiles Biométricos Enrolados",
        ]
        if profiles:
            for p in profiles:
                md_lines.append(
                    f"* **{p['nombre']}** — Dimensión: `{p['vector_len']}D` | "
                    f"SNR: `{p.get('snr_db', 0)} dB` | Calidad: `{p.get('calidad', 'Estándar')}`"
                )
        else:
            md_lines.append("* Sin perfiles previos (sesión operada íntegramente en modo Open-Set).")

        html_blocks = []
        for b in blocks:
            b_name = b["dir_name"]
            b_data = self.get_block_data(session_id, b_name)
            datos = b_data.get("datos", {})
            resumen = b_data.get("resumen_md", "")
            dsp = datos.get("dsp_metrics", {})
            overlaps = datos.get("solapamientos", [])
            trans = datos.get("transcripcion", [])

            md_lines.extend([
                "",
                "---",
                f"## Bloque {datos.get('bloque', b_name)} (`{b_name}`)",
                f"**SNR Acústico:** `{dsp.get('snr_db', 0)} dB` | **Solapamientos Detectados:** `{len(overlaps)}`",
                "",
                "### Transcripción Estructurada"
            ])

            rows_html = []
            for seg in trans:
                t_ini = f"{int(seg['inicio']//60):02d}:{int(seg['inicio']%60):02d}"
                t_fin = f"{int(seg['fin']//60):02d}:{int(seg['fin']%60):02d}"
                ov_badge = f" [SOLAPAMIENTO con {seg.get('locutor_solapado')}]" if seg.get("en_solapamiento") else ""
                md_lines.append(f"* **[{t_ini} - {t_fin}] {seg['locutor']}{ov_badge}:** {seg['texto_segmento']}")

                words_html = []
                for w in seg.get("palabras", []):
                    w_esc = html.escape(w["palabra"])
                    if w.get("dudosa") or w.get("confianza", 1.0) < 0.60:
                        words_html.append(f"<span style='color:#dc2626;font-weight:bold;text-decoration:underline dashed'>{w_esc}</span>")
                    else:
                        words_html.append(w_esc)

                ov_tag = f"<span style='background:#fef3c7;color:#92400e;padding:2px 6px;border-radius:4px;font-size:11px;margin-left:6px;'>⚡ Interferencia: {html.escape(str(seg.get('locutor_solapado', '')))}</span>" if seg.get("en_solapamiento") else ""
                rows_html.append(
                    f"<div style='border:1px solid #e2e8f0;border-radius:6px;padding:10px;margin-bottom:8px;background:#f8fafc;'>"
                    f"<div style='font-size:12px;color:#0f172a;margin-bottom:4px;'><strong>{html.escape(seg['locutor'])}</strong> "
                    f"<span style='color:#64748b;font-family:monospace;'>[{t_ini} - {t_fin}]</span>{ov_tag}</div>"
                    f"<div style='font-size:13px;line-height:1.5;'>{' '.join(words_html)}</div></div>"
                )

            if overlaps:
                md_lines.append("\n### Colisiones Vocales (Audio Bleed)")
                for ov in overlaps:
                    md_lines.append(f"* `{ov['inicio']}s - {ov['fin']}s` ({ov.get('tipo', 'Colisión')}): {', '.join(ov.get('voces', []))}")

            if resumen:
                md_lines.extend(["", resumen])

            html_blocks.append(
                f"<section style='margin-top:24px;border-top:2px solid #0284c7;padding-top:14px;'>"
                f"<h2 style='color:#0369a1;'>Bloque {datos.get('bloque', b_name)} ({html.escape(b_name)})</h2>"
                f"<p style='font-size:12px;color:#475569;'>SNR: {dsp.get('snr_db', 0)} dB | Solapamientos: {len(overlaps)}</p>"
                f"{''.join(rows_html)}"
                f"<pre style='white-space:pre-wrap;background:#f1f5f9;padding:12px;border-radius:6px;font-size:12px;'>{html.escape(resumen)}</pre>"
                f"</section>"
            )

        if capitulos and capitulos.get("capitulos"):
            md_lines.extend(["", "---", "## Índice Temático Global"])
            for cap in capitulos["capitulos"]:
                md_lines.append(f"* **{cap['titulo']}** (`{cap['tiempo_formateado']}`): {cap['tematica']}")

        safe_id = session_id.replace(" ", "_")
        md_path = EXPORTS_DIR / f"{safe_id}_EXPEDIENTE_FORENSE.md"
        html_path = EXPORTS_DIR / f"{safe_id}_EXPEDIENTE_FORENSE.html"

        md_path.write_text("\n".join(md_lines), encoding="utf-8")

        html_doc = f"""<!DOCTYPE html>
<html lang="es">
<head><meta charset="UTF-8"><title>Expediente Forense - {html.escape(session_id)}</title></head>
<body style="font-family:Segoe UI,Arial,sans-serif;max-width:960px;margin:24px auto;padding:0 16px;color:#1e293b;">
  <h1 style="border-bottom:3px solid #0ea5e9;padding-bottom:8px;">EXPEDIENTE FORENSE AUDITORIO: {html.escape(session_id)}</h1>
  <p style="font-size:13px;color:#475569;">Generado: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | Bloques: {len(blocks)} | Perfiles Enrolados: {len(profiles)}</p>
  {''.join(html_blocks)}
</body></html>"""
        html_path.write_text(html_doc, encoding="utf-8")

        return {
            "session_id": session_id,
            "md_path": str(md_path),
            "html_path": str(html_path),
            "html_filename": html_path.name
        }
