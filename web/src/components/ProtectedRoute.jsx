import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/authState.js';

export default function ProtectedRoute({ allowedRoles, children }) {
  const { user } = useAuth();
  const location = useLocation();

  if (!user) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }

  if (allowedRoles && !allowedRoles.includes(user.role)) {
    return (
      <div className="container">
        <div className="card">
          <h2>Acceso Restringido por RBAC (403)</h2>
          <p className="muted">
            Tu perfil actual (<strong>{user.role_label}</strong>) no tiene autorización para abrir esta consola desacoplada.
          </p>
        </div>
      </div>
    );
  }

  return children;
}
