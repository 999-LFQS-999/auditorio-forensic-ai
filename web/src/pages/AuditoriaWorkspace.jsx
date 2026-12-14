import React, { useEffect, useState } from 'react';
import { Search, ShieldCheck, MessageSquareText } from 'lucide-react';
import { dataAdapter } from '../services/dataAdapter.js';
import { formatTimestampMmSs } from '../core/ragEngine.js';

export default function AuditoriaWorkspace() {
  const [sessions, setSessions] = useState([]);
  const [selectedId, setSelectedId] = useState('');
  const [activeSession, setActiveSession] = useState(null);
  const [question, setQuestion] = useState('¿Qué acuerdos o objeciones se registraron en la sesión?');
  const [ragResult, setRagResult] = useState(null);
  const [highlightTime, setHighlightTime] = useState(null);

  useEffect(() => {
    dataAdapter.listSessions().then((list) => {
      setSessions(list);
      if (list.length) {
        const sealed = list.find((s) => s.custody?.status === 'SELLADA') || list[0];
        setSelectedId(sealed.session_id);
      }
    });
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    setRagResult(null);
    setHighlightTime(null);
    dataAdapter.getSession(selectedId).then(setActiveSession);
  }, [selectedId]);

  const handleAskRag = async (e) => {
    e.preventDefault();
    if (!selectedId || !question.trim()) return;
    const res = await dataAdapter.askForensicRag(selectedId, question);
    setRagResult(res);
  };

  return (
    <div className="container">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12, marginBottom: 16 }}>
        <div>
          <span className="badge ok"><Search size={13} /> Consola Auditor / Fiscal (Solo Lectura + RAG) · /auditoria</span>
          <h1 style={{ margin: '8px 0 4px' }}>Interrogatorio Forense RAG & Trazabilidad Probatoria</h1>
        </div>
        <select className="select" style={{ maxWidth: 340 }} value={selectedId} onChange={(e) => setSelectedId(e.target.value)}>
          {sessions.map((s) => (
            <option key={s.session_id} value={s.session_id}>
              {s.session_id} · [{s.custody?.status}]
            </option>
          ))}
        </select>
      </div>

      {activeSession && (
        <div className="grid grid-2" style={{ alignItems: 'start' }}>
          <div className="card">
            <h2 style={{ marginTop: 0, display: 'flex', alignItems: 'center', gap: 8 }}>
              <MessageSquareText size={18} color="#38bdf8" /> Preguntar al Expediente (Citas [MM:SS])
            </h2>
            <form onSubmit={handleAskRag} className="grid">
              <input
                className="input"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ej. ¿Qué dijo Perito Vargas sobre telemetría u objeción?"
              />
              <button type="submit" className="btn btn-primary">Consultar Evidencia RAG</button>
            </form>

            {ragResult && (
              <div className="alert ok" style={{ marginTop: 14 }}>
                <div style={{ whiteSpace: 'pre-line', lineHeight: 1.6 }}>{ragResult.answer}</div>
                {ragResult.citations?.length > 0 && (
                  <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 12 }}>
                    {ragResult.citations.map((c, idx) => (
                      <button
                        key={idx}
                        type="button"
                        className="btn"
                        onClick={() => setHighlightTime(c.inicio)}
                      >
                        Saltar a [{c.tiempo_str}] · {c.locutor}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}

            <h3 style={{ marginTop: 20 }}>Métricas Acústicas por Locutor</h3>
            <table className="table">
              <thead><tr><th>Locutor</th><th>Dominancia</th><th>Velocidad</th><th>SNR</th></tr></thead>
              <tbody>
                {(activeSession.blocks?.[0]?.data?.analitica?.resumen_locutores || []).map((sp) => (
                  <tr key={sp.locutor}>
                    <td><strong>{sp.locutor}</strong></td>
                    <td>{sp.porcentaje_dominancia}%</td>
                    <td>{sp.wpm_promedio} WPM</td>
                    <td>{sp.snr_promedio_db} dB</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
              <h2 style={{ margin: 0 }}>Transcripción Auditada (Solo Lectura)</h2>
              <span className="badge ok"><ShieldCheck size={13} /> {activeSession.custody?.status}</span>
            </div>
            {(activeSession.blocks || []).map((b) => (
              <div key={b.dir_name}>
                {(b.data?.transcripcion || []).map((seg, i) => {
                  const isHighlighted = highlightTime !== null && Number(seg.inicio) === Number(highlightTime);
                  return (
                    <div
                      key={i}
                      style={{
                        padding: 10,
                        borderRadius: 8,
                        marginBottom: 8,
                        background: isHighlighted ? 'rgba(56, 189, 248, 0.16)' : '#09101f',
                        border: isHighlighted ? '1px solid #38bdf8' : '1px solid var(--border)'
                      }}
                    >
                      <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 4 }}>
                        <span className="badge">{formatTimestampMmSs(seg.inicio)}</span>
                        <strong>{seg.locutor}</strong>
                      </div>
                      <p style={{ margin: 0, fontSize: 14, lineHeight: 1.5 }}>{seg.texto_segmento}</p>
                    </div>
                  );
                })}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
