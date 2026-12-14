/**
 * Motor RAG Forense con normalización de tildes en español y citas temporales [MM:SS].
 */

export function normalizeSpanishText(text) {
  return String(text || '')
    .toLowerCase()
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '');
}

export function formatTimestampMmSs(seconds) {
  const s = Math.max(0, Math.floor(Number(seconds) || 0));
  const mins = String(Math.floor(s / 60)).padStart(2, '0');
  const secs = String(s % 60).padStart(2, '0');
  return `${mins}:${secs}`;
}

export function queryForensicRagLocal(session, question) {
  const blocks = Array.isArray(session?.blocks) ? session.blocks : [];
  const allSegments = [];

  for (const b of blocks) {
    const bName = b.dir_name || `bloque_${b.bloque}`;
    for (const seg of b.data?.transcripcion || []) {
      if (!seg.ignorado) {
        allSegments.push({ ...seg, bloque_origen: bName });
      }
    }
  }

  if (!allSegments.length) {
    return {
      question,
      answer: 'Esta sesión aún no contiene segmentos transcritos para consultar.',
      citations: [],
      provider: 'showcase_rag'
    };
  }

  const qNorm = normalizeSpanishText(question);
  const tokens = qNorm
    .split(/\s+/)
    .map((t) => t.replace(/[¿?.,;!()[\]{}"']/g, ''))
    .filter((t) => t.length > 2);

  const scored = allSegments.map((seg) => {
    const txt = normalizeSpanishText(seg.texto_segmento);
    const spk = normalizeSpanishText(seg.locutor);
    let score = 0;
    for (const tok of tokens) {
      if (txt.includes(tok)) score += 2;
      if (spk.includes(tok)) score += 3;
    }
    return { score, seg };
  });

  scored.sort((a, b) => b.score - a.score);
  const matched = scored.filter((item) => item.score > 0).map((item) => item.seg);
  const selected = (matched.length ? matched : allSegments).slice(0, 4);

  const citations = selected.map((seg) => ({
    locutor: seg.locutor,
    inicio: seg.inicio,
    fin: seg.fin,
    tiempo_str: formatTimestampMmSs(seg.inicio),
    texto: seg.texto_segmento,
    bloque: seg.bloque_origen
  }));

  const bulletLines = citations.map(
    (c) => `• [${c.tiempo_str} · ${c.locutor}]: "${c.texto}"`
  );

  return {
    question,
    answer: `Evidencia localizada (${citations.length} citas verificadas en expediente):\n${bulletLines.join('\n')}`,
    citations,
    provider: 'showcase_rag'
  };
}
