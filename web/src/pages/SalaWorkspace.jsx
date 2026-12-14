import React, { useCallback, useEffect, useState } from 'react';
import { Mic, Radio, Play, Cpu, PlusCircle } from 'lucide-react';
import { dataAdapter } from '../services/dataAdapter.js';
import { useAuth } from '../context/authState.js';

export default function SalaWorkspace() {
  const { user, mode } = useAuth();
  const [nodes, setNodes] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [sessions, setSessions] = useState([]);
  const [newTitle, setNewTitle] = useState('');
  const [newCaseCode, setNewCaseCode] = useState('');
  const [feedback, setFeedback] = useState('');

  const refresh = useCallback(async () => {
    const [n, j, s] = await Promise.all([
      dataAdapter.listMeshNodes(),
      dataAdapter.listJobs(),
      dataAdapter.listSessions()
    ]);
    setNodes(n);
    setJobs(j);
    setSessions(s);
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const handleCreateSession = async (e) => {
    e.preventDefault();
    if (!newTitle.trim()) return;
    await dataAdapter.createSession({ title: newTitle, caseCode: newCaseCode }, user);
    setNewTitle('');
    setNewCaseCode('');
    setFeedback('Sesión forense creada y lista para captura WebSocket /mobile.');
    await refresh();
  };

  const handleEnqueue = async (sessionId, jobType) => {
    await dataAdapter.enqueueJob(sessionId, jobType, user);
    setFeedback(`Trabajo ${jobType} encolado en SQLite persistente para ${sessionId}.`);
    await refresh();
  };

  const handleStepWorker = async () => {
    const done = await dataAdapter.runNextJob(user);
    setFeedback(done ? `Worker completó ${done.id} (${done.job_type}).` : 'No hay trabajos QUEUED pendientes.');
    await refresh();
  };

  return (
    <div className="container">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12, marginBottom: 18 }}>
        <div>
          <span className="badge"><Mic size={13} /> Consola Operador de Sala · /sala</span>
          <h1 style={{ margin: '8px 0 4px' }}>Malla Acústica WebSocket & Cola de Procesamiento</h1>
          <p className="muted" style={{ margin: 0, fontSize: 13 }}>
            Controla micrófonos distribuidos (<code>/mobile</code>), anti-bleed GCC-PHAT y trabajos en cola. Sin acceso a alterar actas selladas.
          </p>
        </div>
      </div>

      {feedback && <div className="alert ok">{feedback}</div>}

      <div className="grid grid-2" style={{ marginBottom: 18 }}>
        <div className="card">
          <h2 style={{ marginTop: 0, display: 'flex', alignItems: 'center', gap: 8 }}>
            <Radio size={18} color="#38bdf8" /> Malla Multi-Micrófono Activa
          </h2>
          <table className="table">
            <thead>
              <tr><th>Nodo</th><th>Rol Sala</th><th>SNR</th><th>RMS</th><th>Anti-Bleed</th></tr>
            </thead>
            <tbody>
              {nodes.map((n) => (
                <tr key={n.node_id}>
                  <td><strong>{n.label}</strong><div className="mono muted">{n.node_id}</div></td>
                  <td>{n.role}</td>
                  <td><span className="badge ok">{n.snr_db} dB</span></td>
                  <td className="mono">{n.rms_dbfs} dBFS</td>
                  <td>{n.bleed_suppressed ? <span className="badge warn">Atenuado</span> : <span className="badge">Limpio</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="card">
          <h2 style={{ marginTop: 0, display: 'flex', alignItems: 'center', gap: 8 }}>
            <PlusCircle size={18} color="#10b981" /> Abrir Nueva Sesión de Grabación
          </h2>
          <form onSubmit={handleCreateSession} className="grid">
            <input
              className="input"
              placeholder="Título de la audiencia o comité"
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
            />
            <input
              className="input"
              placeholder="Código de expediente (ej. EXP-2026-088)"
              value={newCaseCode}
              onChange={(e) => setNewCaseCode(e.target.value)}
            />
            <button type="submit" className="btn btn-primary">Crear Sesión & Habilitar Captura</button>
          </form>
        </div>
      </div>

      <div className="card" style={{ marginBottom: 18 }}>
        <h2 style={{ marginTop: 0 }}>Sesiones Disponibles para Encolar Procesamiento</h2>
        <div className="grid grid-2">
          {sessions.map((s) => (
            <div key={s.session_id} className="card" style={{ background: '#09101f' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <strong>{s.custody?.title || s.session_id}</strong>
                <span className={`badge ${s.custody?.status === 'SELLADA' ? 'ok' : 'warn'}`}>{s.custody?.status}</span>
              </div>
              <div className="mono muted" style={{ margin: '4px 0 10px' }}>{s.session_id} · Bloques: {s.blocks?.length || s.total_bloques || 0}</div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <button
                  type="button"
                  className="btn"
                  disabled={s.custody?.status === 'SELLADA'}
                  onClick={() => handleEnqueue(s.session_id, 'REPROCESS_BLOCK')}
                >
                  <Cpu size={14} /> Reprocesar Biometría
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={() => handleEnqueue(s.session_id, 'CONSOLIDATE')}
                >
                  Consolidar Capítulos RAG
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="card">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <h2 style={{ margin: 0 }}>Cola Persistente SQLite WAL (Un Worker GPU Secuencial)</h2>
          {mode === 'showcase' && (
            <button type="button" className="btn btn-ok" onClick={handleStepWorker}>
              <Play size={14} /> Simular Ejecución Siguiente Job
            </button>
          )}
        </div>
        <div style={{ overflowX: 'auto', marginTop: 12 }}>
          <table className="table">
            <thead>
              <tr><th>Job ID</th><th>Sesión</th><th>Tipo</th><th>Estado</th><th>Etapa</th><th>Intentos</th></tr>
            </thead>
            <tbody>
              {jobs.map((j) => (
                <tr key={j.id}>
                  <td className="mono">{j.id}</td>
                  <td className="mono">{j.session_id}</td>
                  <td>{j.job_type}</td>
                  <td>
                    <span className={`badge ${j.status === 'COMPLETED' ? 'ok' : j.status === 'FAILED' ? 'danger' : 'warn'}`}>
                      {j.status}
                    </span>
                  </td>
                  <td>{j.stage}</td>
                  <td className="mono">{j.attempts}/{j.max_attempts}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
