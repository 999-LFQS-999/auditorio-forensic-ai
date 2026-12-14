import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ShieldCheck, Mic, FileCheck2, Search, Settings2, ArrowRight, Lock, Cpu } from 'lucide-react';
import { DEMO_USERS, dataAdapter } from '../services/dataAdapter.js';
import { useAuth } from '../context/authState.js';

const ICONS = {
  admin: Settings2,
  operador: Mic,
  secretario: FileCheck2,
  auditor: Search
};

export default function ShowcaseLanding() {
  const { mode, loginWithRole } = useAuth();
  const navigate = useNavigate();
  const [sealedExample, setSealedExample] = useState(null);

  useEffect(() => {
    dataAdapter.listSessions().then((list) => {
      const sealed = list.find((s) => s.custody?.status === 'SELLADA');
      if (sealed) setSealedExample(sealed.custody);
    });
  }, []);

  const openRole = async (role, workspace) => {
    await loginWithRole(role);
    navigate(workspace);
  };

  return (
    <div className="container">
      <section className="card" style={{ padding: 28, marginBottom: 20 }}>
        <span className="badge" style={{ marginBottom: 12 }}>
          <Lock size={13} /> 100% On-Premise · Cero Audio en la Nube · Cadena de Custodia SHA-256
        </span>
        <h1 style={{ fontSize: 34, margin: '8px 0 10px', lineHeight: 1.15 }}>
          Auditorio Forensic AI v3.0
        </h1>
        <p className="muted" style={{ fontSize: 16, maxWidth: 820, lineHeight: 1.6 }}>
          Plataforma forense de diarización acústica multi-micrófono, separación de cruces vocales (GCC-PHAT),
          transcripción con Faster-Whisper, corrección <em>Human-in-the-Loop</em> y sellado criptográfico inmutable
          para juzgados, concejos municipales, universidades y comités médicos.
        </p>

        <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', marginTop: 18 }}>
          <Link to="/verificar" className="btn btn-primary">
            <ShieldCheck size={16} /> Verificador Público SHA-256
          </Link>
          <Link to="/arquitectura" className="btn">
            <Cpu size={16} /> Arquitectura Dual-Mode & Cola Persistente
          </Link>
        </div>

        <div className="grid grid-4" style={{ marginTop: 22 }}>
          <div className="card" style={{ background: '#09101f' }}>
            <div className="muted" style={{ fontSize: 12 }}>Privacidad Acústica</div>
            <div className="kpi-val">100% Local</div>
            <div className="muted" style={{ fontSize: 12 }}>PyAnnote + Whisper + Ollama</div>
          </div>
          <div className="card" style={{ background: '#09101f' }}>
            <div className="muted" style={{ fontSize: 12 }}>Integridad Probatoria</div>
            <div className="kpi-val">SHA-256</div>
            <div className="muted" style={{ fontSize: 12 }}>Sello inmutable + Audit Log encadenado</div>
          </div>
          <div className="card" style={{ background: '#09101f' }}>
            <div className="muted" style={{ fontSize: 12 }}>Resiliencia Worker</div>
            <div className="kpi-val">SQLite WAL</div>
            <div className="muted" style={{ fontSize: 12 }}>Reencolado automático ante caídas</div>
          </div>
          <div className="card" style={{ background: '#09101f' }}>
            <div className="muted" style={{ fontSize: 12 }}>Aprovisionamiento IA</div>
            <div className="kpi-val">4 Perfiles HW</div>
            <div className="muted" style={{ fontSize: 12 }}>Verify-First sin descargas redundantes</div>
          </div>
        </div>
      </section>

      {sealedExample && (
        <div className="alert ok" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12 }}>
          <div>
            <strong>Acta Demo Sellada Lista para Verificar:</strong> Código{' '}
            <code className="mono">{sealedExample.seal_code}</code> · Dossier SHA-256:{' '}
            <code className="mono">{sealedExample.dossier_sha256?.slice(0, 20)}...</code>
          </div>
          <Link to={`/verificar?code=${encodeURIComponent(sealedExample.seal_code)}`} className="btn btn-ok">
            Comprobar Sello <ArrowRight size={14} />
          </Link>
        </div>
      )}

      <h2 style={{ margin: '24px 0 12px' }}>
        {mode === 'showcase' ? 'Consolas Desacopladas por Rol (Acceso Directo en 1 Clic)' : 'Consolas del Sistema'}
      </h2>
      <div className="grid grid-2">
        {DEMO_USERS.map((u) => {
          const Icon = ICONS[u.role] || ShieldCheck;
          return (
            <div key={u.role} className="card" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between', gap: 12 }}>
              <div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                  <span className="badge"><Icon size={13} /> {u.role_label}</span>
                  <span className="mono muted">{u.workspace}</span>
                </div>
                <p className="muted" style={{ fontSize: 14, lineHeight: 1.5, margin: '8px 0 0' }}>
                  {u.description}
                </p>
              </div>
              {mode === 'showcase' ? (
                <button type="button" className="btn btn-primary" onClick={() => openRole(u.role, u.workspace)}>
                  Entrar como {u.role_label} <ArrowRight size={14} />
                </button>
              ) : (
                <Link to="/login" className="btn btn-primary">
                  Iniciar Sesión como {u.role_label} <ArrowRight size={14} />
                </Link>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
