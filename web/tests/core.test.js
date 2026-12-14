import test from 'node:test';
import assert from 'node:assert/strict';

import { computeSessionCustodyHashes, getDubiousWordStats, sha256Hex, verifySealIntegrity } from '../src/core/custody.js';
import { queryForensicRagLocal } from '../src/core/ragEngine.js';
import { buildPreflightSimulation, selectHardwareStack } from '../src/core/hardwareProfiles.js';
import { buildForensicDossierHtml, buildForensicDossierMarkdown } from '../src/core/exporters.js';

test('sha256Hex matches FIPS 180-4 test vector and detects edits', () => {
  assert.equal(
    sha256Hex('abc'),
    'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'
  );

  const baseSession = {
    session_id: 'Exp_Test',
    blocks: [
      {
        bloque: 1,
        dir_name: 'bloque_01',
        duracion_seg: 30,
        dsp_metrics: { snr_db: 18.4 },
        data: {
          transcripcion: [
            {
              locutor: 'Dra. Morales',
              inicio: 12,
              fin: 18,
              texto_segmento: 'Se aprueba la resolución.',
              palabras: [
                { palabra: 'Se', confianza: 0.99, dudosa: false },
                { palabra: 'resolución.', confianza: 0.52, dudosa: true }
              ]
            }
          ]
        }
      }
    ]
  };

  const h1 = computeSessionCustodyHashes(baseSession);
  const sealedSession = {
    ...baseSession,
    custody: { status: 'SELLADA', title: 'Prueba', case_code: 'C-1', ...h1 }
  };

  assert.equal(verifySealIntegrity([sealedSession], h1.seal_code).integrity_match, true);
  assert.equal(verifySealIntegrity([sealedSession], h1.seal_code, 'f'.repeat(64)).integrity_match, false);
  assert.equal(getDubiousWordStats(baseSession.blocks).dubiousCount, 1);

  const md = buildForensicDossierMarkdown(sealedSession);
  const html = buildForensicDossierHtml(sealedSession);
  assert.match(md, /Dossier SHA-256/);
  assert.match(html, /Auditorio Forensic AI v3\.0/);
});

test('Spanish RAG normalizes accents and cites [MM:SS]', () => {
  const session = {
    session_id: 'Exp_Rag',
    blocks: [
      {
        bloque: 1,
        dir_name: 'bloque_01',
        data: {
          transcripcion: [
            { locutor: 'Perito Fiscal', inicio: 75, fin: 82, texto_segmento: 'Se presentó objeción técnica al anexo.' },
            { locutor: 'Secretario', inicio: 90, fin: 94, texto_segmento: 'Queda registrado en acta.' }
          ]
        }
      }
    ]
  };

  const ans = queryForensicRagLocal(session, 'Que objecion hubo al anexo?');
  assert.equal(ans.citations.length >= 1, true);
  assert.equal(ans.citations[0].tiempo_str, '01:15');
  assert.equal(ans.citations[0].locutor, 'Perito Fiscal');
});

test('Hardware tier selection and verify-first simulation match backend contract', () => {
  assert.equal(selectHardwareStack({ gpu: { cuda_ready: true, vram_total_mb: 8192 }, ram_total_gb: 16 }).whisper_model, 'large-v3-turbo');
  assert.equal(selectHardwareStack({ gpu: { cuda_ready: true, vram_total_mb: 4096 }, ram_total_gb: 16 }).whisper_model, 'medium');
  assert.equal(selectHardwareStack({ gpu: { cuda_ready: false, vram_total_mb: 0 }, ram_total_gb: 16 }).whisper_model, 'small');
  assert.equal(selectHardwareStack({ gpu: { cuda_ready: false, vram_total_mb: 0 }, ram_total_gb: 8 }).whisper_model, 'base');

  const preflight = buildPreflightSimulation('gpu_high', new Set(['whisper_heavy', 'whisper_tiny', 'pyannote_diarization']));
  assert.equal(preflight.status, 'ready');
});
