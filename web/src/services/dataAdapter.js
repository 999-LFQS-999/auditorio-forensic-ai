import {
  computeSessionCustodyHashes,
  sha256Hex,
  verifySealIntegrity
} from '../core/custody.js';
import { queryForensicRagLocal } from '../core/ragEngine.js';
import { buildPreflightSimulation } from '../core/hardwareProfiles.js';

export const APP_MODE = import.meta.env.VITE_APP_MODE === 'production' ? 'production' : 'showcase';
const API_BASE = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '');

export const DEMO_USERS = [
  {
    id: 1,
    email: 'director@auditorio.local',
    full_name: 'Dr. Director Forense',
    role: 'admin',
    role_label: 'Director Forense (Admin)',
    workspace: '/admin',
    description: 'Preflight hardware, Bootstrap de modelos, Cola GPU, Usuarios RBAC, Reapertura extraordinaria y Bitácora SHA-256.'
  },
  {
    id: 2,
    email: 'operador@auditorio.local',
    full_name: 'Tec. Operador de Sala',
    role: 'operador',
    role_label: 'Operador de Sala',
    workspace: '/sala',
    description: 'Malla de micrófonos /mobile, niveles SNR dB, Anti-Bleed GCC-PHAT, enrolamiento vocal y cola de procesamiento.'
  },
  {
    id: 3,
    email: 'secretario@auditorio.local',
    full_name: 'Lic. Secretario de Actas',
    role: 'secretario',
    role_label: 'Secretario / Editor',
    workspace: '/actas',
    description: 'Corrección Human-in-the-Loop (<0.60), renombrado de Invitados, Sellado SHA-256 y exportación oficial.'
  },
  {
    id: 4,
    email: 'auditor@auditorio.local',
    full_name: 'Abg. Auditor Fiscal',
    role: 'auditor',
    role_label: 'Auditor (Solo Lectura + RAG)',
    workspace: '/auditoria',
    description: 'Interrogatorio Forense RAG con citas clicables [MM:SS] y verificación de integridad sin permisos de escritura.'
  }
];

function createSeededState() {
  const revisionSession = {
    session_id: 'AUD-EXP-2026-014',
    creado_en: '2026-12-12T09:15:00Z',
    total_bloques: 1,
    config: {
      diarizacion_activa: true,
      dsp_bandpass_activo: true,
      dsp_denoise_activo: true,
      dsp_agc_activo: true,
      bleed_suppression_activo: true,
      glosario_contextual: 'audiencia, expediente, dictamen, objeción, peritaje'
    },
    custody: {
      session_id: 'AUD-EXP-2026-014',
      title: 'Audiencia de Licitación Pública Nº 014/2026',
      case_code: 'EXP-LIC-014',
      status: 'EN_REVISION',
      seal_code: null,
      audio_sha256: null,
      transcript_sha256: null,
      dossier_sha256: null,
      sealed_by: null,
      sealed_at: null,
      reopen_reason: null
    },
    profiles: [
      { nombre: 'Juez Torres', calidad: 'Óptima', snr_db: 21.4, duracion_seg: 5.2 },
      { nombre: 'Perito Vargas', calidad: 'Óptima', snr_db: 19.1, duracion_seg: 4.8 }
    ],
    blocks: [
      {
        bloque: 1,
        dir_name: 'bloque_01_00m_02m',
        duracion_seg: 124,
        dsp_metrics: { snr_db: 18.7, snr_improvement_db: 6.4, pitch_f0_hz: 158.2 },
        data: {
          bloque: 1,
          inicio_ms: 0,
          fin_ms: 124000,
          analitica: {
            resumen_locutores: [
              { locutor: 'Juez Torres', porcentaje_dominancia: 44, tiempo_total_seg: 54, wpm_promedio: 132, snr_promedio_db: 19.4, interrupciones_realizadas: 0 },
              { locutor: 'Perito Vargas', porcentaje_dominancia: 36, tiempo_total_seg: 45, wpm_promedio: 141, snr_promedio_db: 18.1, interrupciones_realizadas: 1 },
              { locutor: 'Invitado 1', porcentaje_dominancia: 20, tiempo_total_seg: 25, wpm_promedio: 148, snr_promedio_db: 16.9, interrupciones_realizadas: 1 }
            ]
          },
          transcripcion: [
            {
              locutor: 'Juez Torres',
              inicio: 12,
              fin: 24,
              tono_acustico: 'Estable',
              wpm: 130,
              texto_segmento: 'Se instala la sesión técnica para revisar el dictamen pericial de infraestructura.',
              palabras: [
                { palabra: 'Se', confianza: 0.97, dudosa: false },
                { palabra: 'instala', confianza: 0.95, dudosa: false },
                { palabra: 'la', confianza: 0.98, dudosa: false },
                { palabra: 'sesión', confianza: 0.91, dudosa: false },
                { palabra: 'técnica', confianza: 0.89, dudosa: false },
                { palabra: 'para', confianza: 0.96, dudosa: false },
                { palabra: 'revisar', confianza: 0.93, dudosa: false },
                { palabra: 'el', confianza: 0.98, dudosa: false },
                { palabra: 'dictamen', confianza: 0.54, dudosa: true, sugerencias: ['dictamen', 'certamen', 'indicador'] },
                { palabra: 'pericial', confianza: 0.92, dudosa: false },
                { palabra: 'de', confianza: 0.98, dudosa: false },
                { palabra: 'infraestructura.', confianza: 0.87, dudosa: false }
              ]
            },
            {
              locutor: 'Perito Vargas',
              inicio: 48,
              fin: 66,
              tono_acustico: 'Enfático',
              wpm: 142,
              texto_segmento: 'Confirmamos que los registros de telemetría mantienen integridad física y calibración vigente.',
              palabras: [
                { palabra: 'Confirmamos', confianza: 0.94, dudosa: false },
                { palabra: 'que', confianza: 0.98, dudosa: false },
                { palabra: 'los', confianza: 0.96, dudosa: false },
                { palabra: 'registros', confianza: 0.91, dudosa: false },
                { palabra: 'de', confianza: 0.97, dudosa: false },
                { palabra: 'telemetría', confianza: 0.56, dudosa: true, sugerencias: ['telemetría', 'biometría', 'geometría'] },
                { palabra: 'mantienen', confianza: 0.92, dudosa: false },
                { palabra: 'integridad', confianza: 0.95, dudosa: false },
                { palabra: 'física', confianza: 0.90, dudosa: false },
                { palabra: 'y', confianza: 0.99, dudosa: false },
                { palabra: 'calibración', confianza: 0.89, dudosa: false },
                { palabra: 'vigente.', confianza: 0.93, dudosa: false }
              ]
            },
            {
              locutor: 'Invitado 1',
              inicio: 78,
              fin: 96,
              tono_acustico: 'Crítico',
              wpm: 150,
              texto_segmento: 'Se deja constancia de objeción sobre el plazo de entrega del anexo cuatro.',
              palabras: [
                { palabra: 'Se', confianza: 0.96, dudosa: false },
                { palabra: 'deja', confianza: 0.93, dudosa: false },
                { palabra: 'constancia', confianza: 0.91, dudosa: false },
                { palabra: 'de', confianza: 0.98, dudosa: false },
                { palabra: 'objeción', confianza: 0.52, dudosa: true, sugerencias: ['objeción', 'observación', 'opción'] },
                { palabra: 'sobre', confianza: 0.94, dudosa: false },
                { palabra: 'el', confianza: 0.98, dudosa: false },
                { palabra: 'plazo', confianza: 0.90, dudosa: false },
                { palabra: 'de', confianza: 0.97, dudosa: false },
                { palabra: 'entrega', confianza: 0.93, dudosa: false },
                { palabra: 'del', confianza: 0.96, dudosa: false },
                { palabra: 'anexo', confianza: 0.89, dudosa: false },
                { palabra: 'cuatro.', confianza: 0.94, dudosa: false }
              ]
            }
          ]
        }
      }
    ]
  };

  const sealedBase = {
    session_id: 'AUD-EXP-2026-009',
    creado_en: '2026-12-10T14:30:00Z',
    total_bloques: 1,
    config: {
      diarizacion_activa: true,
      dsp_bandpass_activo: true,
      dsp_denoise_activo: true,
      dsp_agc_activo: true,
      bleed_suppression_activo: true,
      glosario_contextual: 'conciliación, laudo, conformidad, auditoría'
    },
    profiles: [
      { nombre: 'Dra. Morales', calidad: 'Óptima', snr_db: 22.1, duracion_seg: 5.0 },
      { nombre: 'Lic. Mendoza', calidad: 'Óptima', snr_db: 19.6, duracion_seg: 4.4 }
    ],
    blocks: [
      {
        bloque: 1,
        dir_name: 'bloque_01_00m_01m',
        duracion_seg: 95,
        dsp_metrics: { snr_db: 20.3, snr_improvement_db: 7.1, pitch_f0_hz: 195.0 },
        data: {
          bloque: 1,
          inicio_ms: 0,
          fin_ms: 95000,
          analitica: {
            resumen_locutores: [
              { locutor: 'Dra. Morales', porcentaje_dominancia: 58, tiempo_total_seg: 55, wpm_promedio: 136, snr_promedio_db: 21.2, interrupciones_realizadas: 0 },
              { locutor: 'Lic. Mendoza', porcentaje_dominancia: 42, tiempo_total_seg: 40, wpm_promedio: 129, snr_promedio_db: 19.5, interrupciones_realizadas: 0 }
            ]
          },
          transcripcion: [
            {
              locutor: 'Dra. Morales',
              inicio: 10,
              fin: 32,
              tono_acustico: 'Estable',
              wpm: 134,
              texto_segmento: 'Se declara conformidad unánime con el cierre financiero y la retención del cinco por ciento en garantía.',
              palabras: []
            },
            {
              locutor: 'Lic. Mendoza',
              inicio: 45,
              fin: 68,
              tono_acustico: 'Estable',
              wpm: 128,
              texto_segmento: 'Queda ratificada la custodia digital SHA-256 del expediente y su archivo permanente on-premise.',
              palabras: []
            }
          ]
        }
      }
    ]
  };
  const sealedHashes = computeSessionCustodyHashes(sealedBase);
  sealedBase.custody = {
    session_id: 'AUD-EXP-2026-009',
    title: 'Sesión de Conciliación Contractual Nº 009/2026',
    case_code: 'CONC-009',
    status: 'SELLADA',
    ...sealedHashes,
    sealed_by: 'secretario@auditorio.local',
    sealed_at: '2026-12-10T15:10:00Z',
    reopen_reason: null
  };

  const firstAuditHash = sha256Hex('GENESIS:AUD-EXP-2026-009:SESSION_SEALED');
  const secondAuditHash = sha256Hex(`${firstAuditHash}:AUD-EXP-2026-014:JOB_ENQUEUED`);

  return {
    sessions: [revisionSession, sealedBase],
    users: DEMO_USERS.map((u) => ({ ...u, is_active: true })),
    jobs: [
      {
        id: 'job_8841a9f0b21c',
        session_id: 'AUD-EXP-2026-014',
        job_type: 'PROCESS_BLOCK',
        status: 'COMPLETED',
        priority: 8,
        progress_pct: 100,
        stage: 'Completado (GPU VRAM liberada)',
        attempts: 1,
        max_attempts: 3,
        created_by: 'operador@auditorio.local',
        created_at: '2026-12-12T09:20:00Z'
      },
      {
        id: 'job_9914c2e17d04',
        session_id: 'AUD-EXP-2026-014',
        job_type: 'CONSOLIDATE',
        status: 'QUEUED',
        priority: 5,
        progress_pct: 0,
        stage: 'En cola persistente SQLite',
        attempts: 0,
        max_attempts: 3,
        created_by: 'operador@auditorio.local',
        created_at: '2026-12-12T09:24:00Z'
      }
    ],
    nodes: [
      { node_id: 'nodo_sala_central', label: 'Mesa Central USB 16kHz', role: 'Presidencia', snr_db: 21.4, rms_dbfs: -19.2, bleed_suppressed: false, active: true },
      { node_id: 'mobile_perito_01', label: 'Móvil Perito (/mobile WS)', role: 'Perito', snr_db: 18.6, rms_dbfs: -22.1, bleed_suppressed: true, active: true },
      { node_id: 'mobile_defensa_02', label: 'Móvil Defensa (/mobile WS)', role: 'Defensa', snr_db: 17.8, rms_dbfs: -23.4, bleed_suppressed: true, active: true }
    ],
    hardwarePreset: 'gpu_mid',
    installedModels: ['whisper_tiny', 'pyannote_diarization'],
    auditLogs: [
      {
        id: 2,
        actor_email: 'operador@auditorio.local',
        actor_role: 'operador',
        action: 'JOB_ENQUEUED',
        target_type: 'job',
        target_id: 'job_9914c2e17d04',
        details: { job_type: 'CONSOLIDATE', session_id: 'AUD-EXP-2026-014' },
        prev_hash: firstAuditHash,
        entry_hash: secondAuditHash,
        created_at: '2026-12-12T09:24:00Z'
      },
      {
        id: 1,
        actor_email: 'secretario@auditorio.local',
        actor_role: 'secretario',
        action: 'SESSION_SEALED',
        target_type: 'session',
        target_id: 'AUD-EXP-2026-009',
        details: { seal_code: sealedHashes.seal_code, dossier_sha256: sealedHashes.dossier_sha256 },
        prev_hash: 'GENESIS',
        entry_hash: firstAuditHash,
        created_at: '2026-12-10T15:10:00Z'
      }
    ]
  };
}

class DemoAdapter {
  constructor() {
    this.state = createSeededState();
  }

  _appendAudit(actorEmail, actorRole, action, targetType, targetId, details = {}) {
    const prevHash = this.state.auditLogs[0]?.entry_hash || 'GENESIS';
    const nextId = (this.state.auditLogs[0]?.id || 0) + 1;
    const createdAt = new Date().toISOString();
    const entryHash = sha256Hex(`${prevHash}:${targetId}:${action}:${createdAt}`);
    this.state.auditLogs.unshift({
      id: nextId,
      actor_email: actorEmail,
      actor_role: actorRole,
      action,
      target_type: targetType,
      target_id: targetId,
      details,
      prev_hash: prevHash,
      entry_hash: entryHash,
      created_at: createdAt
    });
  }

  async loginWithDemoRole(role) {
    const user = DEMO_USERS.find((u) => u.role === role) || DEMO_USERS[0];
    return { access_token: `demo.${user.role}.token`, user };
  }

  async listSessions() {
    return this.state.sessions.map((s) => ({ ...s }));
  }

  async getSession(sessionId) {
    const found = this.state.sessions.find((s) => s.session_id === sessionId);
    return found ? structuredClone(found) : null;
  }

  async createSession({ sessionId, title, caseCode }, actor) {
    const cleanId = (sessionId || `AUD-EXP-2026-${Math.floor(100 + Math.random() * 899)}`).trim();
    const newSession = {
      session_id: cleanId,
      creado_en: new Date().toISOString(),
      total_bloques: 0,
      config: { diarizacion_activa: true, bleed_suppression_activo: true },
      custody: {
        session_id: cleanId,
        title: title || cleanId,
        case_code: caseCode || 'EXP-NUEVO',
        status: 'ABIERTA',
        seal_code: null,
        audio_sha256: null,
        transcript_sha256: null,
        dossier_sha256: null,
        sealed_by: null,
        sealed_at: null,
        reopen_reason: null
      },
      profiles: [],
      blocks: []
    };
    this.state.sessions.unshift(newSession);
    this._appendAudit(actor.email, actor.role, 'SESSION_CREATED', 'session', cleanId, { case_code: caseCode });
    return newSession;
  }

  async editWord(sessionId, blockDirName, segmentIndex, wordIndex, newText, actor) {
    const s = this.state.sessions.find((x) => x.session_id === sessionId);
    if (!s) throw new Error('Sesión no encontrada');
    if (s.custody.status === 'SELLADA') {
      throw new Error('Expediente SELLADO: inmutable por Cadena de Custodia SHA-256.');
    }
    const blk = s.blocks.find((b) => b.dir_name === blockDirName);
    const seg = blk?.data?.transcripcion?.[segmentIndex];
    const word = seg?.palabras?.[wordIndex];
    if (!word) throw new Error('Palabra fuera de rango');
    word.palabra = newText.trim();
    word.corregida_manualmente = true;
    word.dudosa = false;
    seg.texto_segmento = seg.palabras.map((w) => w.palabra).join(' ');
    s.custody.status = 'EN_REVISION';
    this._appendAudit(actor.email, actor.role, 'WORD_EDITED', 'block', `${sessionId}/${blockDirName}`, { new_text: newText });
    return structuredClone(s);
  }

  async renameSpeaker(sessionId, oldName, newName, actor) {
    const s = this.state.sessions.find((x) => x.session_id === sessionId);
    if (!s) throw new Error('Sesión no encontrada');
    if (s.custody.status === 'SELLADA') {
      throw new Error('Expediente SELLADO: inmutable por Cadena de Custodia SHA-256.');
    }
    for (const blk of s.blocks) {
      for (const seg of blk.data?.transcripcion || []) {
        if (seg.locutor === oldName) seg.locutor = newName.trim();
      }
      for (const sp of blk.data?.analitica?.resumen_locutores || []) {
        if (sp.locutor === oldName) sp.locutor = newName.trim();
      }
    }
    s.custody.status = 'EN_REVISION';
    this._appendAudit(actor.email, actor.role, 'SPEAKER_RENAMED', 'session', sessionId, { old_name: oldName, new_name: newName });
    return structuredClone(s);
  }

  async sealSession(sessionId, actor) {
    const s = this.state.sessions.find((x) => x.session_id === sessionId);
    if (!s) throw new Error('Sesión no encontrada');
    const hashes = computeSessionCustodyHashes(s);
    s.custody = {
      ...s.custody,
      status: 'SELLADA',
      ...hashes,
      sealed_by: actor.email,
      sealed_at: new Date().toISOString(),
      reopen_reason: null
    };
    this._appendAudit(actor.email, actor.role, 'SESSION_SEALED', 'session', sessionId, { seal_code: hashes.seal_code });
    return structuredClone(s);
  }

  async reopenSession(sessionId, reason, actor) {
    if (!reason || reason.trim().length < 5) {
      throw new Error('Ingresa un motivo formal de al menos 5 caracteres.');
    }
    const s = this.state.sessions.find((x) => x.session_id === sessionId);
    if (!s) throw new Error('Sesión no encontrada');
    s.custody.status = 'EN_REVISION';
    s.custody.reopen_reason = reason.trim();
    this._appendAudit(actor.email, actor.role, 'SESSION_REOPENED', 'session', sessionId, { reason: reason.trim() });
    return structuredClone(s);
  }

  async verifyPublicSeal(codeOrHash, candidateDossierHash = '') {
    return verifySealIntegrity(this.state.sessions, codeOrHash, candidateDossierHash);
  }

  async askForensicRag(sessionId, question) {
    const s = this.state.sessions.find((x) => x.session_id === sessionId);
    return queryForensicRagLocal(s, question);
  }

  async listMeshNodes() {
    return structuredClone(this.state.nodes);
  }

  async listJobs() {
    return structuredClone(this.state.jobs);
  }

  async enqueueJob(sessionId, jobType, actor) {
    const job = {
      id: `job_${Math.random().toString(16).slice(2, 12)}`,
      session_id: sessionId,
      job_type: jobType,
      status: 'QUEUED',
      priority: 6,
      progress_pct: 0,
      stage: 'En cola persistente SQLite',
      attempts: 0,
      max_attempts: 3,
      created_by: actor.email,
      created_at: new Date().toISOString()
    };
    this.state.jobs.unshift(job);
    this._appendAudit(actor.email, actor.role, 'JOB_ENQUEUED', 'job', job.id, { job_type: jobType, session_id: sessionId });
    return job;
  }

  async runNextJob(actor) {
    const next = this.state.jobs.find((j) => j.status === 'QUEUED');
    if (!next) return null;
    next.status = 'COMPLETED';
    next.progress_pct = 100;
    next.attempts += 1;
    next.stage = 'Completado (VRAM liberada)';
    this._appendAudit(actor.email, actor.role, `JOB_${next.job_type}_COMPLETED`, 'job', next.id, { session_id: next.session_id });
    return structuredClone(next);
  }

  async getPreflight(presetKey) {
    if (presetKey) this.state.hardwarePreset = presetKey;
    return buildPreflightSimulation(this.state.hardwarePreset, new Set(this.state.installedModels));
  }

  async runAutoBootstrap(autoInstall, actor) {
    const before = await this.getPreflight();
    if (before.all_ready) {
      return {
        action: 'already_verified',
        message: 'Todos los modelos compatibles ya están verificados localmente; no se requirió descarga.',
        downloaded: [],
        verification: before
      };
    }
    if (!autoInstall) {
      return {
        action: 'verification_only',
        message: 'Verificación completada. Activa el aprovisionamiento automático para preparar los modelos faltantes.',
        downloaded: [],
        verification: before
      };
    }
    const newlyInstalled = [];
    for (const chk of before.checks) {
      if (!chk.ready && (chk.key === 'whisper_heavy' || chk.key === 'whisper_tiny' || chk.key === 'pyannote_diarization')) {
        this.state.installedModels.push(chk.key);
        newlyInstalled.push(chk.label);
      }
    }
    const after = await this.getPreflight();
    this._appendAudit(actor.email, actor.role, 'MODEL_BOOTSTRAP', 'system', this.state.hardwarePreset, { downloaded: newlyInstalled });
    return {
      action: newlyInstalled.length ? 'installed_missing' : 'no_changes',
      message: `Aprovisionamiento verify-first completado (${newlyInstalled.length} artefactos instalados).`,
      downloaded: newlyInstalled,
      verification: after
    };
  }

  async listUsers() {
    return structuredClone(this.state.users);
  }

  async listAuditLogs() {
    return {
      chain: { chain_valid: true, entries: this.state.auditLogs.length },
      entries: structuredClone(this.state.auditLogs)
    };
  }
}

class ApiAdapter {
  constructor() {
    this.token = null;
  }

  setToken(token) {
    this.token = token;
  }

  async _fetch(path, options = {}) {
    const headers = { 'Content-Type': 'application/json', ...(options.headers || {}) };
    if (this.token) headers.Authorization = `Bearer ${this.token}`;
    const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || `Error HTTP ${res.status}`);
    return data;
  }

  async loginCredentials(email, password) {
    const data = await this._fetch('/api/v3/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password })
    });
    this.setToken(data.access_token);
    return data;
  }

  async listSessions() {
    const data = await this._fetch('/api/v3/sessions');
    return data.sessions || [];
  }

  async getSession(sessionId) {
    return this._fetch(`/api/v3/sessions/${encodeURIComponent(sessionId)}`);
  }

  async createSession({ sessionId, title, caseCode }) {
    return this._fetch('/api/v3/sessions', {
      method: 'POST',
      body: JSON.stringify({ session_id: sessionId || null, title, case_code: caseCode })
    });
  }

  async editWord(sessionId, blockDirName, segmentIndex, wordIndex, newText) {
    await this._fetch(`/api/v3/sessions/${encodeURIComponent(sessionId)}/blocks/${encodeURIComponent(blockDirName)}/edit-word`, {
      method: 'POST',
      body: JSON.stringify({ segment_index: segmentIndex, word_index: wordIndex, new_text: newText })
    });
    return this.getSession(sessionId);
  }

  async renameSpeaker(sessionId, oldName, newName) {
    await this._fetch(`/api/v3/sessions/${encodeURIComponent(sessionId)}/speakers/rename`, {
      method: 'POST',
      body: JSON.stringify({ old_name: oldName, new_name: newName })
    });
    return this.getSession(sessionId);
  }

  async sealSession(sessionId) {
    await this._fetch(`/api/v3/sessions/${encodeURIComponent(sessionId)}/seal`, { method: 'POST' });
    return this.getSession(sessionId);
  }

  async reopenSession(sessionId, reason) {
    await this._fetch(`/api/v3/sessions/${encodeURIComponent(sessionId)}/reopen`, {
      method: 'POST',
      body: JSON.stringify({ reason })
    });
    return this.getSession(sessionId);
  }

  async verifyPublicSeal(codeOrHash, candidateDossierHash = '') {
    if (candidateDossierHash) {
      return this._fetch('/api/v3/verify/payload', {
        method: 'POST',
        body: JSON.stringify({ seal_code_or_hash: codeOrHash, dossier_sha256: candidateDossierHash })
      });
    }
    return this._fetch(`/api/v3/verify/${encodeURIComponent(codeOrHash)}`);
  }

  async askForensicRag(sessionId, question) {
    return this._fetch(`/api/v3/sessions/${encodeURIComponent(sessionId)}/rag`, {
      method: 'POST',
      body: JSON.stringify({ question })
    });
  }

  async listMeshNodes() {
    return this._fetch('/api/nodos');
  }

  async listJobs() {
    const data = await this._fetch('/api/v3/jobs');
    return data.jobs || [];
  }

  async enqueueJob(sessionId, jobType) {
    return this._fetch('/api/v3/jobs', {
      method: 'POST',
      body: JSON.stringify({ session_id: sessionId, job_type: jobType })
    });
  }

  async runNextJob() {
    return null;
  }

  async getPreflight() {
    return this._fetch('/api/v3/system/preflight');
  }

  async runAutoBootstrap(autoInstall) {
    return this._fetch('/api/v3/system/bootstrap', {
      method: 'POST',
      body: JSON.stringify({ auto_install: autoInstall })
    });
  }

  async listUsers() {
    const data = await this._fetch('/api/v3/admin/users');
    return data.users || [];
  }

  async listAuditLogs() {
    return this._fetch('/api/v3/admin/audit-logs');
  }
}

export const dataAdapter = APP_MODE === 'production' ? new ApiAdapter() : new DemoAdapter();
