/**
 * Motor puro JS de Cadena de Custodia SHA-256 y análisis de palabras dudosas.
 * Funciona de forma idéntica en navegador y en Node.js (tests unitarios).
 */

const SHA256_K = [
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2
];

function rotr(val, bits) {
  return (val >>> bits) | (val << (32 - bits));
}

export function sha256Hex(input) {
  const utf8 = new TextEncoder().encode(String(input));
  const bitLen = utf8.length * 8;
  const paddedLen = Math.ceil((utf8.length + 9) / 64) * 64;
  const bytes = new Uint8Array(paddedLen);
  bytes.set(utf8);
  bytes[utf8.length] = 0x80;

  const view = new DataView(bytes.buffer);
  const hi = Math.floor(bitLen / 0x100000000);
  const lo = bitLen >>> 0;
  view.setUint32(paddedLen - 8, hi, false);
  view.setUint32(paddedLen - 4, lo, false);

  const H = [
    0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
    0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19
  ];
  const W = new Uint32Array(64);

  for (let offset = 0; offset < paddedLen; offset += 64) {
    for (let t = 0; t < 16; t++) {
      W[t] = view.getUint32(offset + t * 4, false);
    }
    for (let t = 16; t < 64; t++) {
      const s0 = rotr(W[t - 15], 7) ^ rotr(W[t - 15], 18) ^ (W[t - 15] >>> 3);
      const s1 = rotr(W[t - 2], 17) ^ rotr(W[t - 2], 19) ^ (W[t - 2] >>> 10);
      W[t] = (W[t - 16] + s0 + W[t - 7] + s1) >>> 0;
    }

    let [a, b, c, d, e, f, g, h] = H;
    for (let t = 0; t < 64; t++) {
      const S1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
      const ch = (e & f) ^ (~e & g);
      const temp1 = (h + S1 + ch + SHA256_K[t] + W[t]) >>> 0;
      const S0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
      const maj = (a & b) ^ (a & c) ^ (b & c);
      const temp2 = (S0 + maj) >>> 0;

      h = g;
      g = f;
      f = e;
      e = (d + temp1) >>> 0;
      d = c;
      c = b;
      b = a;
      a = (temp1 + temp2) >>> 0;
    }

    H[0] = (H[0] + a) >>> 0;
    H[1] = (H[1] + b) >>> 0;
    H[2] = (H[2] + c) >>> 0;
    H[3] = (H[3] + d) >>> 0;
    H[4] = (H[4] + e) >>> 0;
    H[5] = (H[5] + f) >>> 0;
    H[6] = (H[6] + g) >>> 0;
    H[7] = (H[7] + h) >>> 0;
  }

  return H.map((x) => x.toString(16).padStart(8, '0')).join('');
}

export function computeSessionCustodyHashes(session) {
  const blocks = Array.isArray(session?.blocks) ? session.blocks : [];
  const audioCanonical = blocks.map((b) => ({
    block: b.dir_name || `bloque_${b.bloque}`,
    snr_db: b.dsp_metrics?.snr_db || 0,
    duracion_seg: b.duracion_seg || 0
  }));
  const transcriptCanonical = blocks.map((b) => ({
    block: b.dir_name || `bloque_${b.bloque}`,
    transcripcion: (b.data?.transcripcion || []).map((seg) => ({
      locutor: seg.locutor,
      inicio: seg.inicio,
      fin: seg.fin,
      texto_segmento: seg.texto_segmento
    }))
  }));

  const audio_sha256 = sha256Hex(JSON.stringify(audioCanonical));
  const transcript_sha256 = sha256Hex(JSON.stringify(transcriptCanonical));
  const dossier_sha256 = sha256Hex(`${audio_sha256}:${transcript_sha256}`);
  const seal_code = `AUD-2026-${dossier_sha256.slice(0, 6).toUpperCase()}`;

  return { audio_sha256, transcript_sha256, dossier_sha256, seal_code };
}

export function verifySealIntegrity(sessions, codeOrHash, candidateDossierHash = '') {
  const q = String(codeOrHash || '').trim().toLowerCase();
  if (!q) {
    return { verified: false, reason: 'Ingresa un código de acta (AUD-...) o hash SHA-256.' };
  }
  const match = (sessions || []).find((s) => {
    const c = s.custody || {};
    return (
      String(c.seal_code || '').toLowerCase() === q ||
      String(c.dossier_sha256 || '').toLowerCase() === q ||
      String(c.transcript_sha256 || '').toLowerCase() === q ||
      String(c.audio_sha256 || '').toLowerCase() === q
    );
  });

  if (!match) {
    return { verified: false, query: codeOrHash, reason: 'No existe ningún expediente sellado con ese código o hash.' };
  }

  const c = match.custody || {};
  const isSealed = c.status === 'SELLADA';
  const expected = String(c.dossier_sha256 || '').toLowerCase();
  const candidate = String(candidateDossierHash || '').trim().toLowerCase();
  const integrity_match = candidate ? candidate === expected : isSealed;

  return {
    verified: isSealed,
    integrity_match,
    status: c.status,
    session_id: match.session_id,
    title: c.title || match.session_id,
    case_code: c.case_code || '',
    seal_code: c.seal_code,
    dossier_sha256: c.dossier_sha256,
    transcript_sha256: c.transcript_sha256,
    audio_sha256: c.audio_sha256,
    sealed_by: c.sealed_by,
    sealed_at: c.sealed_at,
    tamper_reasons: candidate && !integrity_match ? ['El hash SHA-256 del documento no coincide con el sello registrado.'] : []
  };
}

export function getDubiousWordStats(blocks = []) {
  let totalWords = 0;
  let dubiousCount = 0;
  let correctedCount = 0;

  for (const b of blocks) {
    const segs = b.data?.transcripcion || [];
    for (const seg of segs) {
      for (const w of seg.palabras || []) {
        totalWords += 1;
        if (w.corregida_manualmente) correctedCount += 1;
        if (w.dudosa || (typeof w.confianza === 'number' && w.confianza < 0.6 && !w.corregida_manualmente)) {
          dubiousCount += 1;
        }
      }
    }
  }
  return { totalWords, dubiousCount, correctedCount };
}
