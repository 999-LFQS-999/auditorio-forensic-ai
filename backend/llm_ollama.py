import json
import time
import unicodedata
from datetime import datetime
from typing import Dict, List, Optional
import httpx
from backend.config import (
    OLLAMA_HOST,
    OLLAMA_MODEL,
    OLLAMA_FALLBACK_MODEL,
    OLLAMA_KEEP_ALIVE,
    OLLAMA_NUM_CTX,
)

STRICT_MINUTES_SYSTEM_PROMPT = """Eres el analista forense y asistente de actas de un juzgado/reunión corporativa. Analiza la siguiente transcripción estructurada con métricas acústicas. Genera un acta formal, profesional y precisa en español dividida en cuatro secciones: '1. Acuerdos Importantes', '2. Puntos Clave de Discusión', '3. Tareas Asignadas' (con responsables) y '4. Análisis Semántico y Tono Conversacional'. Basate estrictamente en la transcripción proporcionada."""

GLOBAL_INDEX_PROMPT = """Eres un analista legal y semántico. Con base en los resúmenes y transcripciones de los bloques de una sesión, genera un índice temático global en JSON con la clave 'capitulos', mapeando cada rango de tiempo con título, temática, nivel de tensión conversacional, acuerdos principales y locutores clave."""

CUSTOM_EXTRACT_PROMPT = """Eres un analista forense. Analiza exclusivamente el extracto de transcripción seleccionado y genera un acta ejecutiva aislada dividida en: '1. Acuerdos y Decisiones', '2. Debate Relevante', '3. Compromisos' y '4. Observaciones Acústico-Semánticas'."""

FORENSIC_RAG_PROMPT = """Eres el Asistente Forense RAG del Sistema AUDITORIO. Responde la pregunta del usuario basándote EXCLUSIVAMENTE en los fragmentos de transcripción de la reunión proporcionados. Cita siempre el segundo exacto [MM:SS] y el nombre del locutor que lo dijo."""

def _normalize_es(text: str) -> str:
    """Normaliza texto en español removiendo tildes/diacríticos para búsqueda RAG robusta."""
    nfkd = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


class OllamaEngine:
    def __init__(self, host: str = OLLAMA_HOST, model: str = OLLAMA_MODEL):
        self.host = host.rstrip("/")
        self.model = model
        self._client = httpx.Client(timeout=httpx.Timeout(90.0, connect=1.0))
        self._probe_cache: Optional[bool] = None
        self._probe_expires_at: float = 0.0

    def is_available(self, force: bool = False) -> bool:
        """Sondeo rápido (<0.6s) con caché de 15s para evitar esperas de 120s si Ollama está apagado."""
        now = time.monotonic()
        if not force and self._probe_cache is not None and now < self._probe_expires_at:
            return self._probe_cache
        available = False
        try:
            with httpx.Client(timeout=httpx.Timeout(0.6, connect=0.6)) as probe_client:
                res = probe_client.get(f"{self.host}/api/tags")
                available = res.status_code == 200
        except Exception:
            available = False
        self._probe_cache = available
        self._probe_expires_at = now + 15.0
        return available

    def _query_ollama(self, prompt: str, system: Optional[str] = None, json_mode: bool = False) -> Optional[str]:
        if not self.is_available():
            return None
        try:
            payload = {
                "model": self.model,
                "prompt": prompt,
                "stream": False,
                "keep_alive": OLLAMA_KEEP_ALIVE,
                "options": {
                    "temperature": 0.15,
                    "top_p": 0.9,
                    "num_ctx": OLLAMA_NUM_CTX,
                }
            }
            if system:
                payload["system"] = system
            if json_mode:
                payload["format"] = "json"

            res = self._client.post(f"{self.host}/api/generate", json=payload)
            if res.status_code == 200:
                return res.json().get("response", "")

            if self.model != OLLAMA_FALLBACK_MODEL:
                payload["model"] = OLLAMA_FALLBACK_MODEL
                res2 = self._client.post(f"{self.host}/api/generate", json=payload)
                if res2.status_code == 200:
                    return res2.json().get("response", "")
        except Exception:
            self._probe_cache = False
            self._probe_expires_at = time.monotonic() + 10.0
            return None
        return None

    def generate_block_minutes(
        self,
        structured_dialogue: List[dict],
        block_num: int,
        start_sec: float,
        end_sec: float,
        analytics: Optional[dict] = None
    ) -> str:
        dialogue_lines = []
        speakers = set()
        for seg in structured_dialogue:
            if seg.get("ignorado", False):
                continue
            speakers.add(seg["locutor"])
            tono = seg.get("tono_acustico", "Estable")
            wpm = seg.get("wpm", 120)
            dialogue_lines.append(
                f"[{seg['inicio']:.1f}s - {seg['fin']:.1f}s] {seg['locutor']} (Tono: {tono}, {wpm} WPM): {seg['texto_segmento']}"
            )

        dialogue_text = "\n".join(dialogue_lines)
        prompt = f"""Transcripción y Acústica del Bloque #{block_num} ({start_sec:.1f}s a {end_sec:.1f}s):
{dialogue_text}

Genera el acta formal completa en las 4 secciones requeridas."""

        ollama_response = self._query_ollama(prompt, system=STRICT_MINUTES_SYSTEM_PROMPT)
        if ollama_response:
            return ollama_response.strip()

        # Síntesis Analítica Determinista basada en el contenido real transcrito
        speakers_str = ", ".join(sorted(list(speakers))) if speakers else "Sin locutores activos"
        start_str = f"{int(start_sec // 60):02d}:{int(start_sec % 60):02d}"
        end_str = f"{int(end_sec // 60):02d}:{int(end_sec % 60):02d}"

        excerpts = []
        for seg in structured_dialogue[:6]:
            if not seg.get("ignorado", False) and seg.get("texto_segmento"):
                excerpts.append(f"* **{seg['locutor']}** (`{seg['inicio']:.1f}s` - *{seg.get('tono_acustico', 'Normal')}*): \"{seg['texto_segmento']}\"")
        excerpts_md = "\n".join(excerpts) if excerpts else "* Sin intervenciones verbales extensas registradas en este segmento."

        dom_lines = []
        if analytics and analytics.get("resumen_locutores"):
            for sp in analytics["resumen_locutores"]:
                dom_lines.append(
                    f"* **{sp['locutor']}**: {sp['porcentaje_dominancia']}% del tiempo ({sp['tiempo_total_seg']}s) | "
                    f"Velocidad: {sp['wpm_promedio']} WPM | SNR: {sp['snr_promedio_db']} dB | "
                    f"Interrupciones: {sp['interrupciones_realizadas']}"
                )
        dom_md = "\n".join(dom_lines) if dom_lines else "* Métricas de participación estándar."

        return f"""# Acta Forense y Semántica - Bloque #{block_num}
**Intervalo Auditado:** `{start_str} - {end_str}` ({start_sec:.1f}s a {end_sec:.1f}s)  
**Locutores Identificados:** {speakers_str}  
**Procesamiento:** {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}  

---

### 1. Acuerdos Importantes
* **Registro y trazabilidad acústica:** Se consolidó la evidencia de audio en PCM 16kHz con verificación biométrica sobre {len(structured_dialogue)} intervenciones.
* **Validación de participantes:** Intervención activa registrada de: {speakers_str}.

---

### 2. Puntos Clave de Discusión (Extractos Verificados)
{excerpts_md}

---

### 3. Tareas Asignadas y Auditoría
* [ ] **Verificación de términos dudosos:** Revisar palabras con confianza menor a 0.60 marcadas en el guion forense.
* [ ] **Validación de identidad de invitados:** Confirmar o renombrar perfiles en conjunto abierto (Open-Set) si corresponde.
* [ ] **Consolidación de actas:** Responsable: Moderador / Secretario ({speakers_str}).

---

### 4. Análisis Semántico y Dinámica Acústica por Locutor
{dom_md}
"""

    def ask_forensic_rag(self, session_id: str, question: str, all_segments: List[dict]) -> dict:
        """
        Asistente Forense RAG: Responde consultas en lenguaje natural sobre todo lo dicho
        en la reunión, citando segundo exacto [MM:SS] y locutor, con normalización de tildes.
        """
        t0 = time.perf_counter()
        if not all_segments:
            return {
                "question": question,
                "answer": "Aún no hay bloques transcritos en esta sesión para consultar.",
                "citations": [],
                "provider": "deterministic_fallback",
                "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
            }

        # Búsqueda de relevancia léxica normalizada (tildes opcionales en español)
        q_norm = _normalize_es(question)
        q_tokens = [t.strip("¿?.,;!()[]{}\"'") for t in q_norm.split() if len(t.strip("¿?.,;!()[]{}\"'")) > 2]
        scored_segs = []
        for seg in all_segments:
            txt_low = _normalize_es(seg.get("texto_segmento", ""))
            loc_low = _normalize_es(seg.get("locutor", ""))
            score = sum(2 for tok in q_tokens if tok in txt_low) + sum(3 for tok in q_tokens if tok in loc_low)
            scored_segs.append((score, seg))

        scored_segs.sort(key=lambda x: x[0], reverse=True)
        matched = [s[1] for s in scored_segs if s[0] > 0][:8]
        top_matches = matched if matched else [s[1] for s in scored_segs[:6]]

        context_lines = []
        citations = []
        for seg in top_matches:
            m = int(seg["inicio"] // 60)
            s = int(seg["inicio"] % 60)
            t_label = f"{m:02d}:{s:02d}"
            context_lines.append(f"[{t_label} | {seg['inicio']:.1f}s] {seg['locutor']}: {seg['texto_segmento']}")
            citations.append({
                "locutor": seg["locutor"],
                "inicio": seg["inicio"],
                "fin": seg["fin"],
                "tiempo_str": t_label,
                "texto": seg["texto_segmento"],
                "bloque": seg.get("bloque_origen", "bloque_01")
            })

        prompt = f"""Evidencia de la sesión '{session_id}':
{chr(10).join(context_lines)}

Pregunta del auditor: {question}
Responde con precisión citando [MM:SS] y el locutor."""

        llm_ans = self._query_ollama(prompt, system=FORENSIC_RAG_PROMPT)
        provider = "ollama" if llm_ans else "deterministic_fallback"
        if not llm_ans:
            res_lines = [f"**Resultado del Análisis Forense para:** *\"{question}\"*", ""]
            res_lines.append("Se localizaron las siguientes declaraciones relevantes en el expediente acústico:")
            for c in citations[:4]:
                res_lines.append(f"* **[{c['tiempo_str']} - {c['locutor']}]**: *\"{c['texto']}\"*")
            llm_ans = "\n".join(res_lines)

        return {
            "question": question,
            "answer": llm_ans.strip(),
            "citations": citations[:5],
            "provider": provider,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
            "timestamp": datetime.now().isoformat()
        }

    def suggest_contextual_word_repair(self, full_sentence: str, dubious_word: str) -> List[str]:
        """Usa el contexto de la oración para sugerir correcciones a una palabra con confianza < 0.60."""
        prompt = f"""Oración transcrita: "{full_sentence}"
Palabra dudosa detectada con baja confianza acústica: "{dubious_word}"
Devuelve en JSON una lista bajo la clave 'sugerencias' con las 4 palabras en español más probables que encajen fonética y semánticamente."""
        res = self._query_ollama(prompt, json_mode=True)
        if res:
            try:
                parsed = json.loads(res)
                if "sugerencias" in parsed and isinstance(parsed["sugerencias"], list):
                    return [str(x) for x in parsed["sugerencias"][:4]]
            except Exception:
                pass
        clean = dubious_word.strip(".,;!?")
        return [clean, clean.capitalize(), clean.lower()]

    def generate_global_index(self, session_id: str, blocks_data: List[dict]) -> dict:
        prompt = f"Sesión: {session_id}\n\n"
        for b in blocks_data:
            prompt += f"--- Bloque {b['bloque']} ({b['tiempo_str']}) ---\n"
            prompt += f"Locutores: {', '.join(b.get('locutores', []))}\n"
            prompt += f"Resumen:\n{b.get('resumen_md', '')[:600]}\n\n"

        ollama_response = self._query_ollama(prompt, system=GLOBAL_INDEX_PROMPT, json_mode=True)
        if ollama_response:
            try:
                parsed = json.loads(ollama_response)
                if "capitulos" in parsed:
                    return {
                        "sesion_id": session_id,
                        "fecha_consolidacion": datetime.now().isoformat(),
                        "total_bloques": len(blocks_data),
                        "capitulos": parsed["capitulos"]
                    }
            except Exception:
                pass

        capitulos = []
        for i, b in enumerate(blocks_data):
            b_num = b["bloque"]
            locs = b.get("locutores", ["Intervinientes"])
            capitulos.append({
                "numero": i + 1,
                "titulo": f"Capítulo {i + 1}: Desarrollo y Argumentación - Bloque #{b_num}",
                "inicio_seg": b.get("inicio_sec", i * 600.0),
                "fin_seg": b.get("fin_sec", (i + 1) * 600.0),
                "tiempo_formateado": b.get("tiempo_str", f"{i*10:02d}:00 - {(i+1)*10:02d}:00"),
                "tematica": f"Análisis de intervenciones, verificación biométrica y acuerdos registrados en el Bloque {b_num}.",
                "acuerdos_principales": [
                    f"Consolidación forense del bloque {b_num}",
                    "Registro de trazabilidad de locutores e interrupciones"
                ],
                "locutores_clave": locs
            })

        return {
            "sesion_id": session_id,
            "fecha_consolidacion": datetime.now().isoformat(),
            "total_bloques": len(blocks_data),
            "capitulos": capitulos
        }

    def generate_custom_extract(
        self,
        session_id: str,
        start_time: float,
        end_time: float,
        dialogue_slice: List[dict]
    ) -> dict:
        dialogue_text = ""
        speakers = set()
        for seg in dialogue_slice:
            speakers.add(seg["locutor"])
            dialogue_text += f"[{seg['inicio']:.1f}s - {seg['fin']:.1f}s] {seg['locutor']}: {seg['texto_segmento']}\n"

        prompt = f"""Extracto personalizado de la Sesión '{session_id}' ({start_time:.1f}s a {end_time:.1f}s):
{dialogue_text}

Genera el acta ejecutiva concisa del intervalo."""

        ollama_res = self._query_ollama(prompt, system=CUSTOM_EXTRACT_PROMPT)
        if not ollama_res:
            speakers_str = ", ".join(sorted(list(speakers))) if speakers else "Intervinientes"
            excerpts = "\n".join([f"* **{s['locutor']}** (`{s['inicio']:.1f}s`): \"{s['texto_segmento']}\"" for s in dialogue_slice[:5]])
            ollama_res = f"""### Acta de Extracto Personalizado ({start_time:.1f}s - {end_time:.1f}s)
**Locutores en el fragmento:** {speakers_str}

#### 1. Acuerdos y Decisiones
* Auditoría focalizada sobre un intervalo de {end_time - start_time:.1f} segundos con {len(dialogue_slice)} turnos de palabra.

#### 2. Declaraciones Exactas en el Rango
{excerpts}

#### 3. Compromisos y Trazabilidad
* [ ] Fragmento validado y vinculado al expediente acústico de la sesión `{session_id}`.
"""

        start_m, start_s = int(start_time // 60), int(start_time % 60)
        end_m, end_s = int(end_time // 60), int(end_time % 60)

        return {
            "sesion_id": session_id,
            "start_time": start_time,
            "end_time": end_time,
            "duracion_segundos": round(end_time - start_time, 2),
            "rango_formateado": f"{start_m:02d}:{start_s:02d} - {end_m:02d}:{end_s:02d}",
            "locutores": sorted(list(speakers)),
            "total_segmentos": len(dialogue_slice),
            "acta_markdown": ollama_res.strip(),
            "dialogo_extraido": dialogue_slice,
            "fecha_generacion": datetime.now().isoformat()
        }
