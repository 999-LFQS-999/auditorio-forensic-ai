import React, { useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { KeyRound, ShieldCheck } from 'lucide-react';
import { DEMO_USERS } from '../services/dataAdapter.js';
import { useAuth } from '../context/authState.js';

export default function LoginPage() {
  const { mode, loginWithRole, loginWithCredentials } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState('director@auditorio.local');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');

  const handleDemoEnter = async (userItem) => {
    try {
      await loginWithRole(userItem.role);
      const from = location.state?.from;
      navigate(from || userItem.workspace);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    try {
      const user = await loginWithCredentials(email, password);
      const target = DEMO_USERS.find((d) => d.role === user.role)?.workspace || '/';
      navigate(location.state?.from || target);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="container" style={{ maxWidth: 760 }}>
      <div className="card">
        <span className="badge"><KeyRound size={13} /> Autenticación RBAC · Auditorio Forensic AI v3.0</span>
        <h1 style={{ margin: '10px 0 8px' }}>Acceso por Rol Autorizado</h1>

        {error && <div className="alert error">{error}</div>}

        {mode === 'showcase' ? (
          <>
            <p className="muted" style={{ fontSize: 14 }}>
              Estás en <strong>Modo Render Showcase</strong>. Selecciona cualquier rol para inspeccionar su consola aislada con datos forenses demostrativos.
            </p>
            <div className="grid grid-2" style={{ marginTop: 14 }}>
              {DEMO_USERS.map((u) => (
                <button
                  key={u.role}
                  type="button"
                  className="card"
                  style={{ textAlign: 'left', cursor: 'pointer', borderColor: '#2d3f66' }}
                  onClick={() => handleDemoEnter(u)}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <strong>{u.role_label}</strong>
                    <ShieldCheck size={16} color="#38bdf8" />
                  </div>
                  <div className="mono muted" style={{ marginTop: 4 }}>{u.email}</div>
                  <p className="muted" style={{ fontSize: 12, margin: '8px 0 0' }}>{u.description}</p>
                </button>
              ))}
            </div>
          </>
        ) : (
          <form onSubmit={handleSubmit} className="grid" style={{ marginTop: 14 }}>
            <div>
              <label className="muted" style={{ fontSize: 12 }}>Correo institucional</label>
              <input className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
            </div>
            <div>
              <label className="muted" style={{ fontSize: 12 }}>Contraseña</label>
              <input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
            </div>
            <button type="submit" className="btn btn-primary">Iniciar Sesión con JWT</button>
          </form>
        )}
      </div>
    </div>
  );
}
