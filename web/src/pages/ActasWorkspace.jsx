import React, { useCallback, useEffect, useState } from 'react';
import { FileCheck2, Lock, Download, UserCheck, AlertCircle } from 'lucide-react';
import { dataAdapter } from '../services/dataAdapter.js';
import { useAuth } from '../context/authState.js';
import { getDubiousWordStats } from '../core/custody.js';
import { formatTimestampMmSs } from '../core/ragEngine.js';
import { buildForensicDossierHtml, buildForensicDossierMarkdown } from '../core/exporters.js';

export default function ActasWorkspace() {
  const { user } = useAuth();
  const [sessions, setSessions] = useState([]);
  const [selectedId, setSelectedId] = useState('');
  const [activeSession, setActiveSession] = useState(null);
  const [onlyDubious, setOnlyDubious] = useState(false);
  const [oldSpeaker, setOldSpeaker] = useState('Invitado 1');
  const [newSpeaker, setNewSpeaker] = useState('Lic. Gabriela Paredes');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const loadList = useCallback(async () => {
    const list = await dataAdapter.listSessions();
    setSessions(list);
    if (!selectedId && list.length) {
      const target = list.find((s) => s.custody?.status !== 'SELLADA') || list[0];
      setSelectedId(target.session_id);
    }
  }, [selectedId]);

  useEffect(() => {
    loadList();
  }, [loadList]);

  useEffect(() => {
    if (!selectedId) return;
    dataAdapter.getSession(selectedId).then(setActiveSession);
  }, [selectedId]);

  const handleCorrectWord = async (blockDirName, segIdx, wordIdx, suggestion) => {
    setError('');
    setMessage('');
    const custom = window.prompt('Confirmar o editar palabra corregida:', suggestion);
    if (!custom) return;
    try {
      const updated = await dataAdapter.editWord(activeSession.session_id, blockDirName, segIdx, wordIdx, custom, user);
      setActiveSession(updated);
      setMessage(`Palabra corregida a "${custom}" y auditada.`);
      await loadList();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleRenameSpeaker = async (e) => {
    e.preventDefault();
    setError('');
    setMessage('');
    try {
      const updated = await dataAdapter.renameSpeaker(activeSession.session_id, oldSpeaker, newSpeaker, user);
      setActiveSession(updated);
      setMessage(`Locutor "${oldSpeaker}" promovido retroactivamente a "${newSpeaker}".`);
      await loadList();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleSeal = async () => {
    setError('');
    setMessage('');
    try {
      const sealed = await dataAdapter.sealSession(activeSession.session_id, user);
      setActiveSession(sealed);
      setMessage(`Expediente SELLADO criptográficamente (${sealed.custody.seal_code}).`);
      await loadList();
    } catch (err) {
      setError(err.message);
    }
  };

  const downloadFile = (content, filename, mime) => {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const stats = activeSession ? getDubiousWordStats(activeSession.blocks) : { totalWords: 0, dubiousCount: 0, correctedCount: 0 };
  const isSealed = activeSession?.custody?.status === 'SELLADA';

  return (
    <div className="container">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12, marginBottom: 16 }}>
        <div>
          <span className="badge"><FileCheck2 size={13} /> Consola Secretario / Editor Human-in-the-Loop · /actas</span>
          <h1 style={{ margin: '8px 0 4px' }}>Revisión de Actas, Corrección & Sellado SHA-256</h1>
        </div>

        <select className="select" style={{ maxWidth: 340 }} value={selectedId} onChange={(e) => setSelectedId(e.target.value)}>
          {sessions.map((s) => (
            <option key={s.session_id} value={s.session_id}>
              {s.session_id} · [{s.custody?.status}]
            </option>
          ))}
        </select>
      </div>

      {message && <div className="alert ok">{message}</div>}
      {error && <div className="alert error">{error}</div>}

      {activeSession && (
        <>
          <div className="card" style={{ marginBottom: 16 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12 }}>
              <div>
                <h2 style={{ margin: 0 }}>{activeSession.custody?.title}</h2>
                <div className="muted" style={{ fontSize: 13, marginTop: 4 }}>
                  Estado: <span className={`badge ${isSealed ? 'ok' : 'warn'}`}>{activeSession.custody?.status}</span>{' '}
                  · Palabras dudosas (&lt;0.60): <strong>{stats.dubiousCount}</strong> · Corregidas: <strong>{stats.correctedCount}</strong>
                </div>
                {activeSession.custody?.seal_code && (
                  <div className="mono muted" style={{ marginTop: 6 }}>
                    Sello: {activeSession.custody.seal_code} · SHA-256: {activeSession.custody.dossier_sha256}
                  </div>
                )}
              </div>

              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <button
                  type="button"
                  className="btn"
                  onClick={() => downloadFile(buildForensicDossierHtml(activeSession), `${activeSession.session_id}_acta.html`, 'text/html')}
                >
                  <Download size={14} /> Acta Imprimible (HTML)
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={() => downloadFile(buildForensicDossierMarkdown(activeSession), `${activeSession.session_id}_acta.md`, 'text/markdown')}
                >
                  <Download size={14} /> Markdown
                </button>
                <button type="button" className="btn btn-ok" disabled={isSealed} onClick={handleSeal}>
                  <Lock size={14} /> {isSealed ? 'Expediente Sellado (Inmutable)' : 'Sellar Expediente SHA-256'}
                </button>
              </div>
            </div>
          </div>

          <div className="grid grid-2" style={{ marginBottom: 16 }}>
            <form onSubmit={handleRenameSpeaker} className="card" style={{ display: 'flex', gap: 8, alignItems: 'end', flexWrap: 'wrap' }}>
              <div style={{ flex: '1 1 160px' }}>
                <label className="muted" style={{ fontSize: 12 }}>Locutor detectado</label>
                <input className="input" value={oldSpeaker} onChange={(e) => setOldSpeaker(e.target.value)} disabled={isSealed} />
              </div>
              <div style={{ flex: '1 1 180px' }}>
                <label className="muted" style={{ fontSize: 12 }}>Nombre oficial</label>
                <input className="input" value={newSpeaker} onChange={(e) => setNewSpeaker(e.target.value)} disabled={isSealed} />
              </div>
              <button type="submit" className="btn btn-primary" disabled={isSealed}>
                <UserCheck size={14} /> Renombrar Locutor
              </button>
            </form>

            <div className="card" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
              <div style={{ fontSize: 13 }}>
                <AlertCircle size={15} color="#f59e0b" style={{ verticalAlign: 'middle', marginRight: 6 }} />
                Haz clic sobre cualquier palabra resaltada en amarillo para editarla con sugerencias fonéticas.
              </div>
              <button type="button" className="btn" onClick={() => setOnlyDubious((v) => !v)}>
                {onlyDubious ? 'Ver Todos los Turnos' : 'Solo Turnos con Dudas'}
              </button>
            </div>
          </div>

          {(activeSession.blocks || []).map((b) => (
            <div key={b.dir_name} className="card" style={{ marginBottom: 14 }}>
              <h3 style={{ marginTop: 0 }}>Bloque #{b.bloque} · <span className="mono muted">{b.dir_name}</span></h3>
              {(b.data?.transcripcion || [])
                .filter((seg) => !onlyDubious || (seg.palabras || []).some((w) => w.dudosa))
                .map((seg, segIdx) => (
                  <div key={`${seg.inicio}-${segIdx}`} style={{ padding: '12px 0', borderBottom: '1px solid var(--border)' }}>
                    <div style={{ display: 'flex', gap: 10, alignItems: 'center', marginBottom: 6 }}>
                      <span className="badge">{formatTimestampMmSs(seg.inicio)}</span>
                      <strong>{seg.locutor}</strong>
                      <span className="muted" style={{ fontSize: 12 }}>{seg.tono_acustico} · {seg.wpm} WPM</span>
                    </div>
                    <div style={{ lineHeight: 1.9 }}>
                      {seg.palabras && seg.palabras.length > 0 ? (
                        seg.palabras.map((w, wIdx) => {
                          if (w.dudosa && !isSealed) {
                            return (
                              <button
                                key={wIdx}
                                type="button"
                                className="word-chip word-dubious"
                                title={`Confianza ${w.confianza}. Sugerencias: ${(w.sugerencias || []).join(', ')}`}
                                onClick={() => handleCorrectWord(b.dir_name, segIdx, wIdx, w.sugerencias?.[0] || w.palabra)}
                              >
                                {w.palabra} ({w.confianza})
                              </button>
                            );
                          }
                          return (
                            <span key={wIdx} className={`word-chip ${w.corregida_manualmente ? 'word-fixed' : ''}`}>
                              {w.palabra}
                            </span>
                          );
                        })
                      ) : (
                        <span>{seg.texto_segmento}</span>
                      )}
                    </div>
                  </div>
                ))}
            </div>
          ))}
        </>
      )}
    </div>
  );
}
