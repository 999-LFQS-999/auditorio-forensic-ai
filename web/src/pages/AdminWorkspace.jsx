import React, { useCallback, useEffect, useState } from 'react';
import { Settings2, Cpu, ShieldAlert, LockOpen, Users } from 'lucide-react';
import { dataAdapter } from '../services/dataAdapter.js';
import { useAuth } from '../context/authState.js';
import { HARDWARE_PRESETS } from '../core/hardwareProfiles.js';

export default function AdminWorkspace() {
  const { user, mode } = useAuth();
  const [preflight, setPreflight] = useState(null);
  const [presetKey, setPresetKey] = useState('gpu_mid');
  const [sessions, setSessions] = useState([]);
  const [users, setUsers] = useState([]);
  const [auditData, setAuditData] = useState({ chain: { chain_valid: true }, entries: [] });
  const [reopenReason, setReopenReason] = useState('');
  const [feedback, setFeedback] = useState('');

  const refresh = useCallback(async () => {
    const [pf, ses, usr, aud] = await Promise.all([
      dataAdapter.getPreflight(mode === 'showcase' ? presetKey : undefined),
      dataAdapter.listSessions(),
      dataAdapter.listUsers(),
      dataAdapter.listAuditLogs()
    ]);
    setPreflight(pf);
    setSessions(ses);
    setUsers(usr);
    setAuditData(aud);
  }, [mode, presetKey]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const handleBootstrap = async (autoInstall) => {
    const res = await dataAdapter.runAutoBootstrap(autoInstall, user);
    setFeedback(`${res.action}: ${res.message}`);
    setPreflight(res.verification);
    const aud = await dataAdapter.listAuditLogs();
    setAuditData(aud);
  };

  const handleReopen = async (sessionId) => {
    if (reopenReason.trim().length < 5) {
      setFeedback('Ingresa un motivo formal de al menos 5 caracteres para reabrir un expediente sellado.');
      return;
    }
    await dataAdapter.reopenSession(sessionId, reopenReason, user);
    setReopenReason('');
    setFeedback(`Expediente ${sessionId} reabierto bajo auditoría criptográfica.`);
    await refresh();
  };

  return (
    <div className="container">
      <div style={{ marginBottom: 16 }}>
        <span className="badge"><Settings2 size={13} /> Consola Director Forense (Admin) · /admin</span>
        <h1 style={{ margin: '8px 0 4px' }}>Gobernanza Hardware-Aware, RBAC & Bitácora Encadenada</h1>
      </div>

      {feedback && <div className="alert ok">{feedback}</div>}

      {preflight && (
        <div className="card" style={{ marginBottom: 18 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
            <div>
              <h2 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: 8 }}>
                <Cpu size={18} color="#38bdf8" /> Preflight & Bootstrap Automático Verify-First
              </h2>
              <div className="muted" style={{ fontSize: 13, marginTop: 4 }}>
                Perfil: <strong>{preflight.recommended_stack.tier_label}</strong> · Stack: <code>{preflight.recommended_stack.whisper_model}</code> + <code>{preflight.recommended_stack.ollama_model}</code>
              </div>
            </div>

            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
              {mode === 'showcase' && (
                <select className="select" style={{ width: 250 }} value={presetKey} onChange={(e) => setPresetKey(e.target.value)}>
                  {Object.entries(HARDWARE_PRESETS).map(([k, v]) => (
                    <option key={k} value={k}>{v.label}</option>
                  ))}
                </select>
              )}
              <button type="button" className="btn" onClick={() => handleBootstrap(false)}>
                Verificar Caché (Verify-First)
              </button>
              <button type="button" className="btn btn-primary" onClick={() => handleBootstrap(true)}>
                Aprovisionar Faltantes
              </button>
            </div>
          </div>

          <table className="table" style={{ marginTop: 12 }}>
            <thead><tr><th>Componente</th><th>Estado</th><th>Detalle</th></tr></thead>
            <tbody>
              {preflight.checks.map((c) => (
                <tr key={c.key}>
                  <td><strong>{c.label}</strong></td>
                  <td>
                    <span className={`badge ${c.ready ? 'ok' : c.required ? 'danger' : 'warn'}`}>
                      {c.ready ? 'LISTO' : c.required ? 'PENDIENTE' : 'OPCIONAL'}
                    </span>
                  </td>
                  <td className="muted">{c.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="grid grid-2" style={{ marginBottom: 18 }}>
        <div className="card">
          <h2 style={{ marginTop: 0, display: 'flex', alignItems: 'center', gap: 8 }}>
            <Users size={18} color="#10b981" /> Matriz de Usuarios RBAC
          </h2>
          <table className="table">
            <thead><tr><th>Usuario</th><th>Rol</th><th>Estado</th></tr></thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id}>
                  <td><strong>{u.full_name}</strong><div className="mono muted">{u.email}</div></td>
                  <td><span className="badge">{u.role}</span></td>
                  <td><span className={`badge ${u.is_active ? 'ok' : 'danger'}`}>{u.is_active ? 'Activo' : 'Inactivo'}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="card">
          <h2 style={{ marginTop: 0, display: 'flex', alignItems: 'center', gap: 8 }}>
            <LockOpen size={18} color="#f59e0b" /> Reapertura Extraordinaria Auditada
          </h2>
          <input
            className="input"
            placeholder="Motivo formal para reabrir un expediente SELLADO"
            value={reopenReason}
            onChange={(e) => setReopenReason(e.target.value)}
            style={{ marginBottom: 12 }}
          />
          {sessions.map((s) => (
            <div key={s.session_id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '8px 0', borderBottom: '1px solid var(--border)' }}>
              <div>
                <strong>{s.session_id}</strong>
                <div className="muted" style={{ fontSize: 12 }}>{s.custody?.status} {s.custody?.seal_code ? `(${s.custody.seal_code})` : ''}</div>
              </div>
              <button
                type="button"
                className="btn btn-danger"
                disabled={s.custody?.status !== 'SELLADA'}
                onClick={() => handleReopen(s.session_id)}
              >
                Reabrir
              </button>
            </div>
          ))}
        </div>
      </div>

      <div className="card">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
          <h2 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: 8 }}>
            <ShieldAlert size={18} color="#38bdf8" /> Bitácora Inmutable Encadenada SHA-256
          </h2>
          <span className={`badge ${auditData.chain?.chain_valid ? 'ok' : 'danger'}`}>
            {auditData.chain?.chain_valid ? 'Cadena Íntegra (SHA-256 Chain OK)' : 'ALERTA DE INTEGRIDAD'}
          </span>
        </div>
        <div style={{ overflowX: 'auto' }}>
          <table className="table">
            <thead><tr><th>ID</th><th>Actor</th><th>Acción</th><th>Objetivo</th><th>Entry Hash</th></tr></thead>
            <tbody>
              {auditData.entries.map((entry) => (
                <tr key={entry.id}>
                  <td className="mono">{entry.id}</td>
                  <td>{entry.actor_email}<div className="mono muted">{entry.actor_role}</div></td>
                  <td><span className="badge">{entry.action}</span></td>
                  <td className="mono">{entry.target_id}</td>
                  <td className="mono muted">{entry.entry_hash?.slice(0, 22)}...</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
