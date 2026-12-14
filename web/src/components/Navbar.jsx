import React from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import { ShieldCheck, LogOut, Cpu } from 'lucide-react';
import { useAuth } from '../context/authState.js';

const ROLE_ROUTE = {
  admin: '/admin',
  operador: '/sala',
  secretario: '/actas',
  auditor: '/auditoria'
};

export default function Navbar() {
  const { user, mode, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate('/');
  };

  return (
    <header className="navbar">
      <div className="navbar-inner">
        <Link to="/" className="brand">
          <ShieldCheck size={22} color="#38bdf8" />
          <span>Auditorio Forensic AI</span>
          <span className="badge">
            <Cpu size={12} />
            {mode === 'showcase' ? 'Render Showcase' : 'On-Premise Prod'}
          </span>
        </Link>

        <nav className="nav-links">
          <NavLink to="/" className="nav-link" end>Vitrina</NavLink>
          <NavLink to="/verificar" className="nav-link">Verificar SHA-256</NavLink>
          <NavLink to="/arquitectura" className="nav-link">Arquitectura</NavLink>

          {user && (
            <>
              {(user.role === 'operador' || user.role === 'admin') && (
                <NavLink to="/sala" className="nav-link">Sala & Audio</NavLink>
              )}
              {(user.role === 'secretario' || user.role === 'admin') && (
                <NavLink to="/actas" className="nav-link">Editor Actas</NavLink>
              )}
              {(user.role === 'auditor' || user.role === 'secretario' || user.role === 'admin') && (
                <NavLink to="/auditoria" className="nav-link">Auditoría RAG</NavLink>
              )}
              {user.role === 'admin' && (
                <NavLink to="/admin" className="nav-link">Director / Sistema</NavLink>
              )}
            </>
          )}
        </nav>

        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          {user ? (
            <>
              <Link to={ROLE_ROUTE[user.role] || '/'} className="badge ok">
                {user.role_label}
              </Link>
              <button type="button" className="btn" onClick={handleLogout} title="Cerrar sesión">
                <LogOut size={14} /> Salir
              </button>
            </>
          ) : (
            <Link to="/login" className="btn btn-primary">Ingresar por Rol</Link>
          )}
        </div>
      </div>
    </header>
  );
}
