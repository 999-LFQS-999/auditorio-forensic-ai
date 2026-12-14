import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ShieldCheck, AlertTriangle, Search } from 'lucide-react';
import { dataAdapter } from '../services/dataAdapter.js';

export default function PublicVerifierPage() {
  const [searchParams] = useSearchParams();
  const [code, setCode] = useState(searchParams.get('code') || '');
  const [candidateHash, setCandidateHash] = useState('');
  const [result, setResult] = useState(null);
  const [sampleSeal, setSampleSeal] = useState(null);

  useEffect(() => {
    dataAdapter.listSessions().then((list) => {
      const sealed = list.find((s) => s.custody?.status === 'SELLADA');
      if (sealed?.custody) {
        setSampleSeal(sealed.custody);
        if (!searchParams.get('code')) {
          setCode(sealed.custody.seal_code);
        }
      }
    });
  }, [searchParams]);

  const handleVerify = async (e) => {
    if (e) e.preventDefault();
    const res = await dataAdapter.verifyPublicSeal(code, candidateHash);
    setResult(res);
  };

  const simulateTamper = async () => {
    if (!sampleSeal) return;
    const tamperedHash = 'f'.repeat(64);
    setCode(sampleSeal.seal_code);
    setCandidateHash(tamperedHash);
    const res = await dataAdapter.verifyPublicSeal(sampleSeal.seal_code, tamperedHash);
    setResult(res);
  };

  const simulateAuthentic = async () => {
    if (!sampleSeal) return;
    setCode(sampleSeal.seal_code);
    setCandidateHash(sampleSeal.dossier_sha256);
    const res = await dataAdapter.verifyPublicSeal(sampleSeal.seal_code, sampleSeal.dossier_sha256);
    setResult(res);
  };

  return (
    <div className="container">
      <div className="card" style={{ maxWidth: 820, margin: '0 auto' }}>
        <span className="badge ok"><ShieldCheck size={13} /> Acceso Público Sin Login · Zero Knowledge de Contenido</span>
        <h1 style={{ margin: '10px 0 8px' }}>Verificador de Integridad SHA-256</h1>
        <p className="muted" style={{ fontSize: 14, lineHeight: 1.5 }}>
          Comprueba si un acta oficial emitida por Auditorio Forensic AI mantiene su integridad criptográfica.
          Esta consulta pública nunca expone audios ni transcripciones reservadas.
        </p>

        <form onSubmit={handleVerify} className="grid" style={{ marginTop: 16 }}>
          <div>
            <label className="muted" style={{ fontSize: 12 }}>Código de Sello (<code>AUD-YYYY-...</code>) o Hash SHA-256</label>
            <input
              className="input mono"
              value={code}
              onChange={(e) => setCode(e.target.value)}
              placeholder="Ej. AUD-2026-9F4C2A"
            />
          </div>
          <div>
            <label className="muted" style={{ fontSize: 12 }}>Hash Dossier SHA-256 del documento recibido (opcional para prueba de alteración)</label>
            <input
              className="input mono"
              value={candidateHash}
              onChange={(e) => setCandidateHash(e.target.value)}
              placeholder="Opcional: pega el SHA-256 de 64 caracteres del PDF/JSON"
            />
          </div>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            <button type="submit" className="btn btn-primary">
              <Search size={15} /> Verificar Sello Oficial
            </button>
            {sampleSeal && (
              <>
                <button type="button" className="btn btn-ok" onClick={simulateAuthentic}>
                  Probar Documento Auténtico
                </button>
                <button type="button" className="btn btn-danger" onClick={simulateTamper}>
                  Simular Documento Alterado
                </button>
              </>
            )}
          </div>
        </form>

        {result && (
          <div className={`alert ${result.verified && result.integrity_match !== false ? 'ok' : 'error'}`} style={{ marginTop: 18 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 700, fontSize: 15 }}>
              {result.verified && result.integrity_match !== false ? (
                <>
                  <ShieldCheck size={18} /> EXPEDIENTE ÍNTEGRO Y SELLADO OFICIALMENTE
                </>
              ) : (
                <>
                  <AlertTriangle size={18} /> FALLO DE VERIFICACIÓN O DOCUMENTO ALTERADO
                </>
              )}
            </div>
            {result.verified ? (
              <div style={{ marginTop: 10, fontSize: 13, lineHeight: 1.7 }}>
                <div><strong>Expediente:</strong> {result.title} (<code>{result.case_code}</code>)</div>
                <div><strong>Código de Sello:</strong> <code className="mono">{result.seal_code}</code></div>
                <div><strong>Sellado por:</strong> {result.sealed_by} · <strong>UTC:</strong> {result.sealed_at}</div>
                <div><strong>Dossier SHA-256:</strong> <code className="mono">{result.dossier_sha256}</code></div>
                <div><strong>Audio SHA-256:</strong> <code className="mono">{result.audio_sha256}</code></div>
                {result.tamper_reasons?.length > 0 && (
                  <div style={{ marginTop: 8, color: '#fecaca' }}>
                    <strong>Motivo de alerta:</strong> {result.tamper_reasons.join('; ')}
                  </div>
                )}
              </div>
            ) : (
              <p style={{ margin: '8px 0 0' }}>{result.reason}</p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
