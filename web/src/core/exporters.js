import { formatTimestampMmSs } from './ragEngine.js';

function escapeHtml(text) {
  return String(text || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

export function buildForensicDossierMarkdown(session) {
  const c = session.custody || {};
  const lines = [
    `# Expediente Forense Oficial · ${c.title || session.session_id}`,
    '',
    `- **Sesión ID:** \`${session.session_id}\``,
    `- **Código de Expediente:** \`${c.case_code || 'N/D'}\``,
    `- **Estado de Custodia:** **${c.status || 'ABIERTA'}**`,
    `- **Código de Sello:** \`${c.seal_code || 'Pendiente de sellado'}\``,
    `- **Dossier SHA-256:** \`${c.dossier_sha256 || 'No calculado'}\``,
    ''
  ];

  for (const b of session.blocks || []) {
    lines.push(`## Bloque #${b.bloque} (\`${b.dir_name}\`)`);
    lines.push('');
    for (const seg of b.data?.transcripcion || []) {
      lines.push(`- **[${formatTimestampMmSs(seg.inicio)}] ${seg.locutor}** *(${seg.tono_acustico || 'Estable'}, ${seg.wpm || 120} WPM)*: ${seg.texto_segmento}`);
    }
    lines.push('');
  }

  return lines.join('\n');
}

export function buildForensicDossierHtml(session) {
  const c = session.custody || {};
  const blocksHtml = (session.blocks || [])
    .map((b) => {
      const segs = (b.data?.transcripcion || [])
        .map(
          (seg) => `
          <tr>
            <td class="ts">${escapeHtml(formatTimestampMmSs(seg.inicio))}</td>
            <td class="spk">${escapeHtml(seg.locutor)}</td>
            <td>${escapeHtml(seg.texto_segmento)}</td>
          </tr>`
        )
        .join('');
      return `
        <section>
          <h3>Bloque #${b.bloque} · ${escapeHtml(b.dir_name)} (SNR ${b.dsp_metrics?.snr_db || 0} dB)</h3>
          <table>
            <thead><tr><th>Tiempo</th><th>Locutor</th><th>Transcripción Literal Verificada</th></tr></thead>
            <tbody>${segs}</tbody>
          </table>
        </section>`;
    })
    .join('');

  return `<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <title>Acta Forense · ${escapeHtml(c.title || session.session_id)}</title>
  <style>
    body { font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 900px; margin: 32px auto; padding: 0 20px; }
    header { border-bottom: 2px solid #0f172a; padding-bottom: 14px; margin-bottom: 20px; }
    .seal { background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 12px 16px; margin-bottom: 24px; font-size: 13px; }
    code { font-family: ui-monospace, monospace; background: #e2e8f0; padding: 2px 6px; border-radius: 4px; }
    table { width: 100%; border-collapse: collapse; margin-bottom: 24px; font-size: 14px; }
    th, td { border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; vertical-align: top; }
    th { background: #f1f5f9; }
    .ts { width: 70px; font-family: ui-monospace, monospace; color: #0369a1; }
    .spk { width: 180px; font-weight: 600; }
    @media print { body { margin: 0; } }
  </style>
</head>
<body>
  <header>
    <h1>Auditorio Forensic AI v3.0 · Acta Oficial</h1>
    <p><strong>${escapeHtml(c.title || session.session_id)}</strong> · Expediente ${escapeHtml(c.case_code || session.session_id)}</p>
  </header>
  <div class="seal">
    <div><strong>Estado de Custodia:</strong> ${escapeHtml(c.status || 'ABIERTA')} &nbsp;|&nbsp; <strong>Código de Sello:</strong> <code>${escapeHtml(c.seal_code || 'SIN SELLAR')}</code></div>
    <div style="margin-top:6px;"><strong>Dossier SHA-256:</strong> <code>${escapeHtml(c.dossier_sha256 || 'N/D')}</code></div>
    <div style="margin-top:4px;"><strong>Sellado por:</strong> ${escapeHtml(c.sealed_by || 'N/D')} &nbsp;|&nbsp; <strong>Fecha UTC:</strong> ${escapeHtml(c.sealed_at || 'N/D')}</div>
  </div>
  ${blocksHtml}
</body>
</html>`;
}
