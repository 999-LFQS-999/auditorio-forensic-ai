import React from 'react';
import { Server, Cpu, ShieldCheck, Layers } from 'lucide-react';
import { selectHardwareStack, HARDWARE_PRESETS } from '../core/hardwareProfiles.js';

export default function ArchitecturePage() {
  const tiers = Object.entries(HARDWARE_PRESETS).map(([key, hw]) => ({
    key,
    hw,
    stack: selectHardwareStack(hw)
  }));

  return (
    <div className="container">
      <div className="card" style={{ marginBottom: 20 }}>
        <span className="badge"><Layers size={13} /> Diseño Dual-Mode & Cola Persistente</span>
        <h1 style={{ margin: '10px 0 8px' }}>Arquitectura de Producción vs. Render Showcase</h1>
        <p className="muted" style={{ lineHeight: 1.6 }}>
          Auditorio Forensic AI separa la vitrina estática demostrativa en Render (cero GPU, cero exposición de expedientes)
          del núcleo productivo On-Premise ejecutado sobre FastAPI + Cola SQLite WAL + Worker GPU secuencial + Ollama local.
        </p>

        <div className="grid grid-3" style={{ marginTop: 16 }}>
          <div className="card" style={{ background: '#09101f' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 600 }}>
              <Server size={16} color="#38bdf8" /> Cola Persistente SQLite WAL
            </div>
            <p className="muted" style={{ fontSize: 13, lineHeight: 1.5 }}>
              Los trabajos pesados (<code>PROCESS_BLOCK</code>, <code>REPROCESS_BLOCK</code>, <code>CONSOLIDATE</code>) se
              persisten en SQLite. Si el equipo se reinicia, <code>recover_interrupted_jobs()</code> reencola trabajos activos.
            </p>
          </div>
          <div className="card" style={{ background: '#09101f' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 600 }}>
              <Cpu size={16} color="#10b981" /> Flujo GPU con VRAM Flush
            </div>
            <p className="muted" style={{ fontSize: 13, lineHeight: 1.5 }}>
              Carga perezosa de modelos (<code>AUDITORIO_LAZY_MODELS=1</code>), caché de matriz QR en Biometría 512D,
              stream Live no bloqueante y liberación de VRAM entre PyAnnote, Whisper y Ollama.
            </p>
          </div>
          <div className="card" style={{ background: '#09101f' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 600 }}>
              <ShieldCheck size={16} color="#f59e0b" /> Cadena de Custodia Criptográfica
            </div>
            <p className="muted" style={{ fontSize: 13, lineHeight: 1.5 }}>
              El sellado calcula <code>audio_sha256</code>, <code>transcript_sha256</code> y <code>dossier_sha256</code>,
              bloquea ediciones (HTTP 409) y registra cada acción en una bitácora <code>audit_logs</code> encadenada por hash.
            </p>
          </div>
        </div>
      </div>

      <div className="card">
        <h2 style={{ marginTop: 0 }}>Matriz Automática de Aprovisionamiento Hardware-Aware (Verify-First)</h2>
        <p className="muted" style={{ fontSize: 13 }}>
          El script <code>scripts/bootstrap_models.py</code> inspecciona CPU/RAM/GPU/Ollama, verifica primero qué modelos
          existen en caché local y descarga solo los faltantes compatibles con la máquina.
        </p>
        <div style={{ overflowX: 'auto' }}>
          <table className="table">
            <thead>
              <tr>
                <th>Perfil</th>
                <th>Hardware de Referencia</th>
                <th>Faster-Whisper</th>
                <th>Beam / Compute</th>
                <th>LLM Local (Ollama)</th>
              </tr>
            </thead>
            <tbody>
              {tiers.map(({ key, hw, stack }) => (
                <tr key={key}>
                  <td><span className="badge">{stack.tier}</span></td>
                  <td>{hw.label}</td>
                  <td><strong>{stack.whisper_model}</strong></td>
                  <td className="mono">{stack.whisper_device}/{stack.whisper_compute_type} (beam={stack.whisper_beam_size})</td>
                  <td className="mono">{stack.ollama_model}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
