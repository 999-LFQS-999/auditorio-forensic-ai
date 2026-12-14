import React, { Suspense, lazy } from 'react';
import { Route, Routes } from 'react-router-dom';
import Navbar from './components/Navbar.jsx';
import ProtectedRoute from './components/ProtectedRoute.jsx';
import ShowcaseLanding from './pages/ShowcaseLanding.jsx';
import ArchitecturePage from './pages/ArchitecturePage.jsx';
import PublicVerifierPage from './pages/PublicVerifierPage.jsx';
import LoginPage from './pages/LoginPage.jsx';

const SalaWorkspace = lazy(() => import('./pages/SalaWorkspace.jsx'));
const ActasWorkspace = lazy(() => import('./pages/ActasWorkspace.jsx'));
const AuditoriaWorkspace = lazy(() => import('./pages/AuditoriaWorkspace.jsx'));
const AdminWorkspace = lazy(() => import('./pages/AdminWorkspace.jsx'));

function ChunkLoader() {
  return (
    <div className="container">
      <div className="card muted">Cargando consola desacoplada...</div>
    </div>
  );
}

export default function App() {
  return (
    <>
      <Navbar />
      <Suspense fallback={<ChunkLoader />}>
        <Routes>
          <Route path="/" element={<ShowcaseLanding />} />
          <Route path="/arquitectura" element={<ArchitecturePage />} />
          <Route path="/verificar" element={<PublicVerifierPage />} />
          <Route path="/login" element={<LoginPage />} />

          <Route
            path="/sala"
            element={
              <ProtectedRoute allowedRoles={['operador', 'admin']}>
                <SalaWorkspace />
              </ProtectedRoute>
            }
          />
          <Route
            path="/actas"
            element={
              <ProtectedRoute allowedRoles={['secretario', 'admin']}>
                <ActasWorkspace />
              </ProtectedRoute>
            }
          />
          <Route
            path="/auditoria"
            element={
              <ProtectedRoute allowedRoles={['auditor', 'secretario', 'admin']}>
                <AuditoriaWorkspace />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin"
            element={
              <ProtectedRoute allowedRoles={['admin']}>
                <AdminWorkspace />
              </ProtectedRoute>
            }
          />
        </Routes>
      </Suspense>
    </>
  );
}
