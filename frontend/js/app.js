/**
 * AUDITORIO V2.5 ULTRA - Controlador SPA Forense, Acústico y Semántico
 * Autor: Luis Fernando Quispe Sullca
 */

const state = {
  activeSessionId: null,
  activeBlockDir: null,
  isRecording: false,
  audioSource: 'local_mic',
  sessions: [],
  blocks: [],
  profiles: [],
  currentBlockData: null,
  wavesurfer: null,
  localAudio: {
    stream: null,
    context: null,
    processor: null,
    analyser: null,
    ws: null
  },
  editingWordRef: null,
  renamingSpeakerTarget: null
};

const dom = {
  sessionSelect: document.getElementById('sessionSelect'),
  btnNewSessionModal: document.getElementById('btnNewSessionModal'),
  modalNewSession: document.getElementById('modalNewSession'),
  btnCloseNewSessionModal: document.getElementById('btnCloseNewSessionModal'),
  inputNewSessionId: document.getElementById('inputNewSessionId'),
  btnConfirmCreateSession: document.getElementById('btnConfirmCreateSession'),

  headerGpuBadge: document.getElementById('headerGpuBadge'),
  wsStatusBadge: document.getElementById('wsStatusBadge'),
  cpuUsageVal: document.getElementById('cpuUsageVal'),
  cpuUsageBar: document.getElementById('cpuUsageBar'),
  cpuCoresLabel: document.getElementById('cpuCoresLabel'),
  ramUsageVal: document.getElementById('ramUsageVal'),
  ramUsageBar: document.getElementById('ramUsageBar'),
  ramGbLabel: document.getElementById('ramGbLabel'),
  gpuNameLabel: document.getElementById('gpuNameLabel'),
  gpuTempLabel: document.getElementById('gpuTempLabel'),
  vramUsageVal: document.getElementById('vramUsageVal'),
  vramUsageBar: document.getElementById('vramUsageBar'),
  gpuLoadVal: document.getElementById('gpuLoadVal'),
  cudaStatusVal: document.getElementById('cudaStatusVal'),

  liveSnrVal: document.getElementById('liveSnrVal'),
  livePitchVal: document.getElementById('livePitchVal'),
  liveBleedCount: document.getElementById('liveBleedCount'),
  activeNodesCountBadge: document.getElementById('activeNodesCountBadge'),

  srcLocalMic: document.getElementById('srcLocalMic'),
  srcMobileWs: document.getElementById('srcMobileWs'),
  btnToggleRecord: document.getElementById('btnToggleRecord'),
  recordBtnText: document.getElementById('recordBtnText'),
  btnUploadTestAudio: document.getElementById('btnUploadTestAudio'),
  inputTestAudio: document.getElementById('inputTestAudio'),

  speakerNameInput: document.getElementById('speakerNameInput'),
  btnRecordEnrollment: document.getElementById('btnRecordEnrollment'),
  enrollBtnText: document.getElementById('enrollBtnText'),
  enrollmentStatus: document.getElementById('enrollmentStatus'),
  enrolledProfilesList: document.getElementById('enrolledProfilesList'),
  profileCountBadge: document.getElementById('profileCountBadge'),

  toggleDspBandpass: document.getElementById('toggleDspBandpass'),
  toggleDspDenoise: document.getElementById('toggleDspDenoise'),
  toggleDspAgc: document.getElementById('toggleDspAgc'),
  toggleBleedSuppression: document.getElementById('toggleBleedSuppression'),
  toggleFiltrarImplicados: document.getElementById('toggleFiltrarImplicados'),
  toggleDiarizacion: document.getElementById('toggleDiarizacion'),
  toggleOllama: document.getElementById('toggleOllama'),
  toggleCorteVAD: document.getElementById('toggleCorteVAD'),
  toggleFastMode: document.getElementById('toggleFastMode'),
  inputGlossary: document.getElementById('inputGlossary'),

  liveIndicatorDot: document.getElementById('liveIndicatorDot'),
  liveOscilloscopeCanvas: document.getElementById('liveOscilloscopeCanvas'),
  liveVolatileText: document.getElementById('liveVolatileText'),
  vadStatusText: document.getElementById('vadStatusText'),

  blocksChipsContainer: document.getElementById('blocksChipsContainer'),
  activeBlockTitle: document.getElementById('activeBlockTitle'),
  activeBlockMeta: document.getElementById('activeBlockMeta'),
  activeBlockSnrBadge: document.getElementById('activeBlockSnrBadge'),
  wavesurferContainer: document.getElementById('wavesurferContainer'),
  btnWsPlayPause: document.getElementById('btnWsPlayPause'),
  playPauseIcon: document.getElementById('playPauseIcon'),
  playPauseLabel: document.getElementById('playPauseLabel'),
  btnWsSkipBack: document.getElementById('btnWsSkipBack'),
  btnWsSkipForward: document.getElementById('btnWsSkipForward'),
  wsSpeedSelect: document.getElementById('wsSpeedSelect'),
  wsTimeDisplay: document.getElementById('wsTimeDisplay'),

  speakerAnalyticsBar: document.getElementById('speakerAnalyticsBar'),
  blockInterruptionsCount: document.getElementById('blockInterruptionsCount'),
  speakerDominanceCards: document.getElementById('speakerDominanceCards'),

  overlapAlertBox: document.getElementById('overlapAlertBox'),
  overlapColumnsContainer: document.getElementById('overlapColumnsContainer'),
  transcriptContainer: document.getElementById('transcriptContainer'),

  tabBtnActa: document.getElementById('tabBtnActa'),
  tabBtnRag: document.getElementById('tabBtnRag'),
  tabBtnCapitulos: document.getElementById('tabBtnCapitulos'),
  tabBtnExtracto: document.getElementById('tabBtnExtracto'),
  tabContentActa: document.getElementById('tabContentActa'),
  tabContentRag: document.getElementById('tabContentRag'),
  tabContentCapitulos: document.getElementById('tabContentCapitulos'),
  tabContentExtracto: document.getElementById('tabContentExtracto'),
  actaMarkdownContent: document.getElementById('actaMarkdownContent'),
  btnCopyActa: document.getElementById('btnCopyActa'),

  ragChatHistory: document.getElementById('ragChatHistory'),
  inputRagQuestion: document.getElementById('inputRagQuestion'),
  btnAskRag: document.getElementById('btnAskRag'),

  btnConsolidarGlobal: document.getElementById('btnConsolidarGlobal'),
  capitulosListContainer: document.getElementById('capitulosListContainer'),
  inputExtractStart: document.getElementById('inputExtractStart'),
  inputExtractEnd: document.getElementById('inputExtractEnd'),
  btnGenerarExtracto: document.getElementById('btnGenerarExtracto'),
  extractResultCard: document.getElementById('extractResultCard'),

  modalEditWord: document.getElementById('modalEditWord'),
  btnCloseModalWord: document.getElementById('btnCloseModalWord'),
  modalOriginalWord: document.getElementById('modalOriginalWord'),
  modalConfidenceVal: document.getElementById('modalConfidenceVal'),
  modalTimestampVal: document.getElementById('modalTimestampVal'),
  modalWordSuggestions: document.getElementById('modalWordSuggestions'),
  inputNewWordText: document.getElementById('inputNewWordText'),
  btnPlayWordAudio: document.getElementById('btnPlayWordAudio'),
  btnSaveWordEdit: document.getElementById('btnSaveWordEdit'),

  modalRenameSpeaker: document.getElementById('modalRenameSpeaker'),
  btnCloseRenameModal: document.getElementById('btnCloseRenameModal'),
  renameOldSpeakerLabel: document.getElementById('renameOldSpeakerLabel'),
  inputRenameSpeakerNew: document.getElementById('inputRenameSpeakerNew'),
  btnConfirmRenameSpeaker: document.getElementById('btnConfirmRenameSpeaker'),

  btnOpenMobileModal: document.getElementById('btnOpenMobileModal'),
  modalMobileLink: document.getElementById('modalMobileLink'),
  btnCloseMobileModal: document.getElementById('btnCloseMobileModal'),
  mobileUrlDisplay: document.getElementById('mobileUrlDisplay'),
  meshNodesModalList: document.getElementById('meshNodesModalList'),
  btnCopyMobileUrl: document.getElementById('btnCopyMobileUrl'),

  btnExportDossier: document.getElementById('btnExportDossier'),
  btnRecalibrateProfiles: document.getElementById('btnRecalibrateProfiles'),
  btnReprocessBlock: document.getElementById('btnReprocessBlock'),
  pipelineProgressContainer: document.getElementById('pipelineProgressContainer'),
  pipelineProgressBar: document.getElementById('pipelineProgressBar')
};

document.addEventListener('DOMContentLoaded', async () => {
  if (window.lucide) lucide.createIcons();
  initOscilloscope();
  initWavesurfer();
  initTelemetryWebSocket();
  setupEventListeners();
  await loadSessions();

  const mobileUrl = `${window.location.protocol}//${window.location.hostname}:${window.location.port}/mobile`;
  dom.mobileUrlDisplay.innerHTML = `<span>${mobileUrl}</span>`;
});

// ==========================================
// TELEMETRÍA HARDWARE, ACÚSTICA Y MALLA
// ==========================================

function initTelemetryWebSocket() {
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  const wsUrl = `${proto}//${window.location.host}/ws/telemetry`;
  const ws = new WebSocket(wsUrl);

  ws.onopen = () => {
    dom.wsStatusBadge.className = 'flex items-center space-x-1 text-[10px] text-emerald-400 bg-emerald-950/50 border border-emerald-800/60 px-1.5 py-0.5 rounded';
    dom.wsStatusBadge.innerHTML = '<span class="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-ping"></span><span>En Línea</span>';
  };

  ws.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data);
      updateTelemetryUI(data);
    } catch (e) {}
  };

  ws.onclose = () => {
    dom.wsStatusBadge.className = 'flex items-center space-x-1 text-[10px] text-red-400 bg-red-950/50 border border-red-800/60 px-1.5 py-0.5 rounded';
    dom.wsStatusBadge.innerHTML = '<span class="w-1.5 h-1.5 rounded-full bg-red-400"></span><span>Reconectando</span>';
    setTimeout(initTelemetryWebSocket, 3000);
  };
}

function updateTelemetryUI(data) {
  if (data.cpu) {
    dom.cpuUsageVal.textContent = `${data.cpu.percent}%`;
    dom.cpuUsageBar.style.width = `${Math.min(100, data.cpu.percent)}%`;
    dom.cpuCoresLabel.textContent = `${data.cpu.physical_cores}P / ${data.cpu.logical_cores}L núcleos`;
  }

  if (data.ram) {
    dom.ramUsageVal.textContent = `${data.ram.percent}%`;
    dom.ramUsageBar.style.width = `${Math.min(100, data.ram.percent)}%`;
    dom.ramGbLabel.textContent = `${data.ram.used_gb} / ${data.ram.total_gb} GB`;
  }

  if (data.gpu) {
    const gpuName = data.gpu.name || 'No GPU detectada';
    dom.gpuNameLabel.textContent = gpuName;
    dom.headerGpuBadge.textContent = gpuName.replace('NVIDIA GeForce ', '');
    dom.gpuTempLabel.textContent = data.gpu.temperature_c > 0 ? `${data.gpu.temperature_c}°C` : '--°C';

    const vramUsed = data.gpu.vram_used_mb || 0;
    const vramTotal = data.gpu.vram_total_mb || 0;
    const vramPct = data.gpu.vram_percent || 0;
    dom.vramUsageVal.textContent = `${vramUsed} / ${vramTotal} MB`;
    dom.vramUsageBar.style.width = `${Math.min(100, vramPct)}%`;

    dom.gpuLoadVal.textContent = `${data.gpu.gpu_utilization_percent || 0}%`;
    dom.cudaStatusVal.textContent = data.gpu.cuda_active ? 'CUDA Activo' : 'CPU INT8';
    dom.cudaStatusVal.className = data.gpu.cuda_active ? 'text-emerald-400 font-bold' : 'text-cyan-400';
  }

  if (data.session_state) {
    if (data.session_state.live_text) {
      dom.liveVolatileText.textContent = data.session_state.live_text;
    }
    const ac = data.session_state.live_acoustics;
    if (ac) {
      dom.liveSnrVal.textContent = `${ac.snr_db || 0} dB`;
      dom.livePitchVal.textContent = `${ac.pitch_f0_hz || 0} Hz`;
      dom.liveBleedCount.textContent = `${ac.bleed_events || 0}`;
    }
    const nodes = data.session_state.active_nodes || [];
    dom.activeNodesCountBadge.textContent = nodes.length;
    renderMeshNodesModal(nodes);

    const prog = data.session_state.pipeline_progress || 0;
    const stage = data.session_state.pipeline_stage || '';
    if (prog > 0 && prog < 100 && dom.pipelineProgressContainer) {
      dom.pipelineProgressContainer.classList.remove('hidden');
      dom.pipelineProgressBar.style.width = `${prog}%`;
      if (stage) dom.vadStatusText.textContent = `${stage} (${prog}%)`;
    } else if (dom.pipelineProgressContainer && !state.isRecording) {
      dom.pipelineProgressContainer.classList.add('hidden');
    }
  }
}

function renderMeshNodesModal(nodes) {
  if (!nodes || nodes.length === 0) {
    dom.meshNodesModalList.innerHTML = '<span class="text-slate-500 italic text-[11px]">Ningún nodo externo transmitiendo actualmente.</span>';
    return;
  }
  dom.meshNodesModalList.innerHTML = '';
  nodes.forEach(n => {
    const row = document.createElement('div');
    const isOnline = n.status === 'online';
    row.className = 'flex items-center justify-between p-1.5 bg-slate-900 border border-slate-800 rounded';
    row.innerHTML = `
      <div class="flex items-center space-x-2">
        <span class="w-2 h-2 rounded-full ${isOnline ? 'bg-emerald-400' : 'bg-slate-500'}"></span>
        <div>
          <span class="font-bold text-slate-200 block text-[11px]">${n.label} (${n.node_id})</span>
          <span class="text-[10px] text-slate-400 font-mono-code">IP: ${n.ip} • Latencia: ${n.latency_ms}ms</span>
        </div>
      </div>
      <div class="text-right font-mono-code text-[10px]">
        <span class="text-cyan-300 block">${n.last_rms_dbfs} dBFS</span>
        <span class="text-amber-400">Bleed: ${n.bleed_suppressed_events}</span>
      </div>
    `;
    dom.meshNodesModalList.appendChild(row);
  });
}

// ==========================================
// SESIONES Y CONFIGURACIÓN
// ==========================================

async function loadSessions() {
  try {
    const res = await fetch('/api/sesiones');
    const sessions = await res.json();
    state.sessions = sessions;

    dom.sessionSelect.innerHTML = '';
    if (sessions.length === 0) {
      const defaultId = `Auditorio_V2_${new Date().toISOString().slice(0, 10)}_Caso01`;
      await createSession(defaultId);
      return;
    }

    sessions.forEach(s => {
      const opt = document.createElement('option');
      opt.value = s.session_id;
      opt.textContent = s.session_id;
      dom.sessionSelect.appendChild(opt);
    });

    const initialSession = sessions[0].session_id;
    dom.sessionSelect.value = initialSession;
    await selectSession(initialSession);
  } catch (err) {
    console.error('Error cargando sesiones:', err);
  }
}

async function createSession(sessionId) {
  try {
    const res = await fetch('/api/sesiones', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        session_id: sessionId,
        filtrar_implicados: dom.toggleFiltrarImplicados.checked,
        diarizacion_activa: dom.toggleDiarizacion.checked,
        resumen_ollama_activo: dom.toggleOllama.checked,
        corte_dinamico_vad: dom.toggleCorteVAD.checked,
        dsp_bandpass_activo: dom.toggleDspBandpass.checked,
        dsp_denoise_activo: dom.toggleDspDenoise.checked,
        dsp_agc_activo: dom.toggleDspAgc.checked,
        bleed_suppression_activo: dom.toggleBleedSuppression.checked,
        glosario_contextual: dom.inputGlossary.value,
        fast_test_mode: dom.toggleFastMode.checked
      })
    });
    const data = await res.json();
    await loadSessions();
    dom.sessionSelect.value = data.session_id;
    await selectSession(data.session_id);
  } catch (err) {
    alert('Error al crear sesión: ' + err.message);
  }
}

async function selectSession(sessionId) {
  state.activeSessionId = sessionId;
  state.activeBlockDir = null;

  try {
    const res = await fetch(`/api/sesiones/${sessionId}`);
    const data = await res.json();

    if (data.config) {
      dom.toggleFiltrarImplicados.checked = !!data.config.filtrar_implicados;
      dom.toggleDiarizacion.checked = data.config.diarizacion_activa !== false;
      dom.toggleOllama.checked = data.config.resumen_ollama_activo !== false;
      dom.toggleCorteVAD.checked = data.config.corte_dinamico_vad !== false;
      dom.toggleDspBandpass.checked = data.config.dsp_bandpass_activo !== false;
      dom.toggleDspDenoise.checked = data.config.dsp_denoise_activo !== false;
      dom.toggleDspAgc.checked = data.config.dsp_agc_activo !== false;
      dom.toggleBleedSuppression.checked = data.config.bleed_suppression_activo !== false;
      dom.toggleFastMode.checked = !!data.config.fast_test_mode;
      if (data.config.glosario_contextual) {
        dom.inputGlossary.value = data.config.glosario_contextual;
      }
    }

    renderEnrolledProfiles(data.profiles || []);
    state.blocks = data.blocks || [];
    renderBlocksChips(state.blocks);

    if (state.blocks.length > 0) {
      loadBlock(state.blocks[0].dir_name);
    } else {
      resetCenterPanel();
    }

    if (data.capitulos && data.capitulos.capitulos) {
      renderCapitulos(data.capitulos.capitulos);
    } else {
      dom.capitulosListContainer.innerHTML = '<p class="text-xs text-slate-500 italic">Presiona "Consolidar" para generar capitulos.json de toda la reunión.</p>';
    }
  } catch (err) {
    console.error('Error seleccionando sesión:', err);
  }
}

async function updateActiveSessionConfig() {
  if (!state.activeSessionId) return;
  try {
    await fetch(`/api/sesiones/${state.activeSessionId}/config`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        filtrar_implicados: dom.toggleFiltrarImplicados.checked,
        diarizacion_activa: dom.toggleDiarizacion.checked,
        resumen_ollama_activo: dom.toggleOllama.checked,
        corte_dinamico_vad: dom.toggleCorteVAD.checked,
        dsp_bandpass_activo: dom.toggleDspBandpass.checked,
        dsp_denoise_activo: dom.toggleDspDenoise.checked,
        dsp_agc_activo: dom.toggleDspAgc.checked,
        bleed_suppression_activo: dom.toggleBleedSuppression.checked,
        glosario_contextual: dom.inputGlossary.value,
        fast_test_mode: dom.toggleFastMode.checked
      })
    });

    if (state.activeBlockDir && state.currentBlockData) {
      renderTranscript(state.currentBlockData.datos.transcripcion || []);
    }
  } catch (e) {}
}

// ==========================================
// BIOMETRÍA OPEN-SET Y RENOMBRADO RETROACTIVO
// ==========================================

let activeProfileAudio = null;

function renderEnrolledProfiles(profiles) {
  dom.profileCountBadge.textContent = profiles.length;
  if (!profiles || profiles.length === 0) {
    dom.enrolledProfilesList.innerHTML = '<div class="text-[11px] text-slate-500 italic text-center py-1">Sin perfiles registrados (Open-Set activo).</div>';
    return;
  }

  dom.enrolledProfilesList.innerHTML = '';
  profiles.forEach(p => {
    const item = document.createElement('div');
    item.className = 'p-1.5 bg-slate-900 border border-slate-800 rounded text-xs space-y-1';

    const calColor = p.calidad === 'Óptima'
      ? 'text-emerald-400 bg-emerald-950 border-emerald-800/50'
      : (p.calidad === 'Baja - Regrabar' ? 'text-red-400 bg-red-950 border-red-800/50' : 'text-amber-300 bg-amber-950 border-amber-800/50');

    const metaStr = p.snr_db ? `SNR ${p.snr_db}dB • ${p.duracion_seg}s` : `${p.vector_len || 256}D`;

    item.innerHTML = `
      <div class="flex items-center justify-between">
        <div class="flex items-center space-x-1.5 min-w-0">
          <span class="w-2 h-2 rounded-full bg-emerald-400 shrink-0"></span>
          <span class="font-bold text-slate-200 truncate">${p.nombre}</span>
        </div>
        <div class="flex items-center space-x-1 shrink-0">
          ${p.audio_url ? `<button class="btn-play-profile px-1.5 py-0.5 bg-cyan-950 hover:bg-cyan-700 text-cyan-300 hover:text-white rounded text-[10px] border border-cyan-800/60 transition" title="Escuchar muestra grabada para verificar ruido">▶ Escuchar</button>` : ''}
          <button class="btn-del-profile px-1.5 py-0.5 bg-slate-800 hover:bg-red-700 text-slate-400 hover:text-white rounded text-[10px] transition" title="Eliminar y regrabar">✕</button>
        </div>
      </div>
      <div class="flex items-center justify-between text-[9px] font-mono-code">
        <span class="text-slate-400">${metaStr}</span>
        <span class="px-1 rounded border ${calColor}">${p.calidad || 'Neural'}</span>
      </div>
    `;

    const playBtn = item.querySelector('.btn-play-profile');
    if (playBtn && p.audio_url) {
      playBtn.addEventListener('click', () => {
        if (activeProfileAudio) {
          activeProfileAudio.pause();
          activeProfileAudio = null;
        }
        activeProfileAudio = new Audio(p.audio_url + '?t=' + Date.now());
        activeProfileAudio.play();
      });
    }

    const delBtn = item.querySelector('.btn-del-profile');
    if (delBtn) {
      delBtn.addEventListener('click', async () => {
        if (!confirm(`¿Eliminar el perfil biométrico de "${p.nombre}" para volver a grabarlo?`)) return;
        await fetch(`/api/sesiones/${state.activeSessionId}/perfiles/${encodeURIComponent(p.nombre)}`, { method: 'DELETE' });
        await selectSession(state.activeSessionId);
      });
    }

    dom.enrolledProfilesList.appendChild(item);
  });
}

function resampleFloat32To16kHz(inputBuffer, inputSampleRate) {
  if (!inputSampleRate || inputSampleRate === 16000) return inputBuffer;
  const ratio = inputSampleRate / 16000;
  const newLength = Math.round(inputBuffer.length / ratio);
  const result = new Float32Array(newLength);
  for (let i = 0; i < newLength; i++) {
    const srcIdx = i * ratio;
    const idx0 = Math.floor(srcIdx);
    const idx1 = Math.min(idx0 + 1, inputBuffer.length - 1);
    const frac = srcIdx - idx0;
    result[i] = inputBuffer[idx0] * (1 - frac) + inputBuffer[idx1] * frac;
  }
  return result;
}

function encodePCM16ToWAV(samplesInt16, sampleRate = 16000) {
  const buffer = new ArrayBuffer(44 + samplesInt16.length * 2);
  const view = new DataView(buffer);
  const writeStr = (offset, str) => {
    for (let i = 0; i < str.length; i++) view.setUint8(offset + i, str.charCodeAt(i));
  };
  writeStr(0, 'RIFF');
  view.setUint32(4, 36 + samplesInt16.length * 2, true);
  writeStr(8, 'WAVE');
  writeStr(12, 'fmt ');
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // Mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeStr(36, 'data');
  view.setUint32(40, samplesInt16.length * 2, true);
  let offset = 44;
  for (let i = 0; i < samplesInt16.length; i++, offset += 2) {
    view.setInt16(offset, samplesInt16[i], true);
  }
  return new Blob([view], { type: 'audio/wav' });
}

async function recordBiometricSample(speakerName) {
  if (!speakerName.trim()) {
    alert('Ingresa el nombre del participante antes de grabar su muestra vocal.');
    return;
  }

  try {
    dom.enrollBtnText.textContent = 'Abriendo micrófono...';
    dom.enrollmentStatus.classList.remove('hidden');
    dom.btnRecordEnrollment.disabled = true;

    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { sampleRate: 16000, channelCount: 1, echoCancellation: false, noiseSuppression: false, autoGainControl: false }
    });
    const audioCtx = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: 16000 });
    const source = audioCtx.createMediaStreamSource(stream);
    const processor = audioCtx.createScriptProcessor(4096, 1, 1);

    const TARGET_SAMPLES = 16000 * 8; // Exactamente 8.0 segundos reales a 16kHz
    let capturedSamples = 0;
    let finalized = false;
    const pcmChunks = [];

    processor.onaudioprocess = async (e) => {
      if (finalized) return;
      const inputRaw = e.inputBuffer.getChannelData(0);
      const resampled = resampleFloat32To16kHz(inputRaw, audioCtx.sampleRate);

      const pcm16 = new Int16Array(resampled.length);
      for (let i = 0; i < resampled.length; i++) {
        const s = Math.max(-1, Math.min(1, resampled[i]));
        pcm16[i] = s < 0 ? s * 0x8000 : s * 0x7FFF;
      }
      pcmChunks.push(pcm16);
      capturedSamples += pcm16.length;

      const pct = Math.min(100, Math.round((capturedSamples / TARGET_SAMPLES) * 100));
      dom.enrollBtnText.textContent = `Grabando ${pct}%`;

      if (capturedSamples >= TARGET_SAMPLES) {
        finalized = true;
        processor.disconnect();
        source.disconnect();
        audioCtx.close();
        stream.getTracks().forEach(t => t.stop());

        dom.enrollBtnText.textContent = 'Extrayendo huella...';
        const merged = new Int16Array(TARGET_SAMPLES);
        let pos = 0;
        for (const arr of pcmChunks) {
          const remaining = TARGET_SAMPLES - pos;
          if (remaining <= 0) break;
          merged.set(arr.subarray(0, Math.min(arr.length, remaining)), pos);
          pos += Math.min(arr.length, remaining);
        }

        const wavBlob = encodePCM16ToWAV(merged, 16000);
        const formData = new FormData();
        formData.append('nombre', speakerName.trim());
        formData.append('audio_file', wavBlob, 'muestra.wav');

        try {
          const res = await fetch(`/api/sesiones/${state.activeSessionId}/enrolar`, {
            method: 'POST',
            body: formData
          });
          const info = await res.json();
          dom.speakerNameInput.value = '';
          if (info.calidad === 'Baja - Regrabar') {
            alert(`Muestra grabada con SNR bajo (${info.snr_db} dB). Te recomendamos usar "▶ Escuchar" o regrabar más cerca del micrófono.`);
          }
          await selectSession(state.activeSessionId);
        } catch (err) {
          alert('Error enrolando: ' + err.message);
        } finally {
          dom.enrollBtnText.textContent = 'Enrolar Huella Vocal (8s)';
          dom.enrollmentStatus.classList.add('hidden');
          dom.btnRecordEnrollment.disabled = false;
        }
      }
    };

    source.connect(processor);
    processor.connect(audioCtx.destination);
  } catch (err) {
    alert('Error accediendo al micrófono: ' + err.message);
    dom.enrollBtnText.textContent = 'Enrolar Huella Vocal (8s)';
    dom.enrollmentStatus.classList.add('hidden');
    dom.btnRecordEnrollment.disabled = false;
  }
}

function openRenameSpeakerModal(oldName) {
  state.renamingSpeakerTarget = oldName;
  dom.renameOldSpeakerLabel.textContent = oldName;
  dom.inputRenameSpeakerNew.value = '';
  dom.modalRenameSpeaker.classList.remove('hidden');
  dom.inputRenameSpeakerNew.focus();
}

async function confirmRenameSpeaker() {
  const newName = dom.inputRenameSpeakerNew.value.trim();
  if (!newName || !state.renamingSpeakerTarget) return;

  try {
    const res = await fetch(`/api/sesiones/${state.activeSessionId}/renombrar-locutor`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        old_name: state.renamingSpeakerTarget,
        new_name: newName
      })
    });
    if (res.ok) {
      dom.modalRenameSpeaker.classList.add('hidden');
      const prevBlock = state.activeBlockDir;
      await selectSession(state.activeSessionId);
      if (prevBlock) await loadBlock(prevBlock);
    }
  } catch (err) {
    alert('Error al renombrar locutor: ' + err.message);
  }
}

// ==========================================
// CAPTURA EN VIVO + OSCILOSCOPIO + FFT
// ==========================================

async function toggleRecording() {
  if (!state.isRecording) {
    await startSessionCapture();
  } else {
    await stopSessionCapture();
  }
}

async function startSessionCapture() {
  if (!state.activeSessionId) return;

  try {
    await fetch(`/api/sesiones/${state.activeSessionId}/iniciar-captura`, { method: 'POST' });
    if (state.audioSource === 'local_mic') {
      await startLocalAudioStream();
    }

    state.isRecording = true;
    dom.recordBtnText.textContent = 'Detener y Consolidar Bloque';
    dom.btnToggleRecord.className = 'w-full py-2 px-3 bg-red-600 hover:bg-red-500 text-white font-bold rounded-lg flex items-center justify-center space-x-2 transition shadow-lg text-xs mb-1.5 pulse-recording';
    dom.liveIndicatorDot.className = 'w-2.5 h-2.5 rounded-full bg-red-500 animate-ping';
    dom.vadStatusText.textContent = 'Capturando 16kHz PCM...';
  } catch (err) {
    alert('Error iniciando captura: ' + err.message);
  }
}

async function stopSessionCapture() {
  try {
    if (state.localAudio.stream) state.localAudio.stream.getTracks().forEach(t => t.stop());
    if (state.localAudio.processor) state.localAudio.processor.disconnect();
    if (state.localAudio.context) state.localAudio.context.close();
    if (state.localAudio.ws) state.localAudio.ws.close();

    dom.vadStatusText.textContent = 'Consolidando y ejecutando Pipeline V2...';
    await fetch(`/api/sesiones/${state.activeSessionId}/detener-captura`, { method: 'POST' });

    state.isRecording = false;
    dom.recordBtnText.textContent = 'Iniciar Captura Forense';
    dom.btnToggleRecord.className = 'w-full py-2 px-3 bg-emerald-600 hover:bg-emerald-500 text-white font-bold rounded-lg flex items-center justify-center space-x-2 transition shadow-lg text-xs mb-1.5';
    dom.liveIndicatorDot.className = 'w-2.5 h-2.5 rounded-full bg-slate-600';
    dom.vadStatusText.textContent = 'Bloque Consolidado';

    await selectSession(state.activeSessionId);
  } catch (err) {
    alert('Error deteniendo captura: ' + err.message);
  }
}

async function startLocalAudioStream() {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: {
      sampleRate: 16000,
      channelCount: 1,
      echoCancellation: false,
      noiseSuppression: false,
      autoGainControl: false
    }
  });

  state.localAudio.stream = stream;
  const audioContext = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: 16000 });
  state.localAudio.context = audioContext;

  const source = audioContext.createMediaStreamSource(stream);
  const analyser = audioContext.createAnalyser();
  analyser.fftSize = 128;
  state.localAudio.analyser = analyser;

  const processor = audioContext.createScriptProcessor(4096, 1, 1);
  state.localAudio.processor = processor;

  source.connect(analyser);
  analyser.connect(processor);
  processor.connect(audioContext.destination);

  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  const ws = new WebSocket(`${proto}//${window.location.host}/stream_audio?node_id=laptop_master&label=Laptop_Principal&role=Master`);
  state.localAudio.ws = ws;

  ws.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data);
      if (data.status === 'block_consolidated') {
        dom.vadStatusText.textContent = `¡Bloque #${data.block_num} consolidado por VAD!`;
        selectSession(state.activeSessionId);
      } else if (data.status === 'accumulating') {
        dom.vadStatusText.textContent = `${data.current_seconds}s | ${data.reason || ''}`;
      }
    } catch (e) {}
  };

  const freqData = new Uint8Array(analyser.frequencyBinCount);

  processor.onaudioprocess = (e) => {
    if (!state.isRecording || ws.readyState !== WebSocket.OPEN) return;
    const inputRaw = e.inputBuffer.getChannelData(0);
    analyser.getByteFrequencyData(freqData);
    drawOscilloscopeAndFFT(inputRaw, freqData);

    const resampled = resampleFloat32To16kHz(inputRaw, audioContext.sampleRate);
    const pcm16 = new Int16Array(resampled.length);
    for (let i = 0; i < resampled.length; i++) {
      const s = Math.max(-1, Math.min(1, resampled[i]));
      pcm16[i] = s < 0 ? s * 0x8000 : s * 0x7FFF;
    }
    ws.send(pcm16.buffer);
  };
}

let canvasCtx = null;
function initOscilloscope() {
  const canvas = dom.liveOscilloscopeCanvas;
  canvas.width = canvas.offsetWidth || 300;
  canvas.height = canvas.offsetHeight || 56;
  canvasCtx = canvas.getContext('2d');
  drawEmptyOscilloscope();
}

function drawEmptyOscilloscope() {
  if (!canvasCtx) return;
  const canvas = dom.liveOscilloscopeCanvas;
  canvasCtx.fillStyle = '#020617';
  canvasCtx.fillRect(0, 0, canvas.width, canvas.height);
  canvasCtx.strokeStyle = '#1e293b';
  canvasCtx.beginPath();
  canvasCtx.moveTo(0, canvas.height / 2);
  canvasCtx.lineTo(canvas.width, canvas.height / 2);
  canvasCtx.stroke();
}

function drawOscilloscopeAndFFT(timeData, freqData) {
  if (!canvasCtx) return;
  const canvas = dom.liveOscilloscopeCanvas;
  const w = canvas.width;
  const h = canvas.height;

  canvasCtx.fillStyle = '#020617';
  canvasCtx.fillRect(0, 0, w, h);

  // 1. Dibujar Barras Espectrales FFT de fondo
  if (freqData) {
    const barWidth = (w / freqData.length);
    for (let i = 0; i < freqData.length; i++) {
      const barHeight = (freqData[i] / 255.0) * h;
      canvasCtx.fillStyle = 'rgba(6, 182, 212, 0.22)';
      canvasCtx.fillRect(i * barWidth, h - barHeight, barWidth - 1, barHeight);
    }
  }

  // 2. Dibujar Forma de Onda Temporal encima
  canvasCtx.lineWidth = 1.5;
  canvasCtx.strokeStyle = '#22d3ee';
  canvasCtx.beginPath();
  const sliceWidth = w / timeData.length;
  let x = 0;
  for (let i = 0; i < timeData.length; i += 4) {
    const y = (timeData[i] + 1) / 2 * h;
    if (i === 0) canvasCtx.moveTo(x, y);
    else canvasCtx.lineTo(x, y);
    x += sliceWidth * 4;
  }
  canvasCtx.stroke();
}

// ==========================================
// WAVESURFER & BLOQUES FORENSES
// ==========================================

function initWavesurfer() {
  state.wavesurfer = WaveSurfer.create({
    container: dom.wavesurferContainer,
    waveColor: '#334155',
    progressColor: '#06b6d4',
    cursorColor: '#f43f5e',
    cursorWidth: 2,
    height: 58,
    barWidth: 2,
    barGap: 1,
    barRadius: 2,
    responsive: true
  });

  state.wavesurfer.on('play', () => {
    dom.playPauseLabel.textContent = 'Pausa';
    dom.playPauseIcon.setAttribute('data-lucide', 'pause');
    if (window.lucide) lucide.createIcons();
  });

  state.wavesurfer.on('pause', () => {
    dom.playPauseLabel.textContent = 'Reproducir';
    dom.playPauseIcon.setAttribute('data-lucide', 'play');
    if (window.lucide) lucide.createIcons();
  });

  state.wavesurfer.on('timeupdate', (currentTime) => {
    const totalDuration = state.wavesurfer.getDuration() || 0;
    dom.wsTimeDisplay.textContent = `${formatSeconds(currentTime)} / ${formatSeconds(totalDuration)}`;
  });
}

function formatSeconds(sec) {
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
}

function renderBlocksChips(blocks) {
  dom.blocksChipsContainer.innerHTML = '';
  if (!blocks || blocks.length === 0) {
    dom.blocksChipsContainer.innerHTML = '<span class="text-xs text-slate-500 italic">No hay bloques consolidados aún.</span>';
    return;
  }

  blocks.forEach(b => {
    const btn = document.createElement('button');
    const isSelected = state.activeBlockDir === b.dir_name;
    btn.className = `px-3 py-1 rounded text-xs font-mono-code font-bold transition flex items-center space-x-1.5 shrink-0 ${
      isSelected
        ? 'bg-cyan-600 text-white shadow'
        : 'bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700'
    }`;
    btn.innerHTML = `
      <i data-lucide="box" class="w-3.5 h-3.5"></i>
      <span>Bloque ${b.bloque} [${formatSeconds((b.inicio_ms || 0) / 1000)} - ${formatSeconds((b.fin_ms || 0) / 1000)}]</span>
    `;
    btn.addEventListener('click', () => loadBlock(b.dir_name));
    dom.blocksChipsContainer.appendChild(btn);
  });
  if (window.lucide) lucide.createIcons();
}

async function loadBlock(blockDirName) {
  state.activeBlockDir = blockDirName;
  renderBlocksChips(state.blocks);

  try {
    const res = await fetch(`/api/sesiones/${state.activeSessionId}/bloques/${blockDirName}`);
    const data = await res.json();
    state.currentBlockData = data;

    const datos = data.datos || {};
    dom.activeBlockTitle.textContent = blockDirName.replace(/_/g, ' ').toUpperCase();
    dom.activeBlockMeta.textContent = `${formatSeconds((datos.inicio_ms || 0) / 1000)} a ${formatSeconds((datos.fin_ms || 0) / 1000)}`;

    if (datos.dsp_metrics && datos.dsp_metrics.snr_db !== undefined) {
      dom.activeBlockSnrBadge.classList.remove('hidden');
      const imp = datos.dsp_metrics.snr_improvement_db ? ` (+${datos.dsp_metrics.snr_improvement_db}dB DSP)` : '';
      dom.activeBlockSnrBadge.textContent = `SNR: ${datos.dsp_metrics.snr_db} dB${imp}`;
    } else {
      dom.activeBlockSnrBadge.classList.add('hidden');
    }

    if (data.audio_url) {
      state.wavesurfer.load(data.audio_url);
    }

    if (dom.btnReprocessBlock) {
      dom.btnReprocessBlock.classList.remove('hidden');
    }

    renderSpeakerAnalytics(datos.analitica);
    renderOverlaps(datos.solapamientos || []);
    renderTranscript(datos.transcripcion || []);
    renderActaMarkdown(data.resumen_md || '');
  } catch (err) {
    console.error('Error cargando bloque:', err);
  }
}

function renderSpeakerAnalytics(analitica) {
  if (!analitica || !analitica.resumen_locutores || analitica.resumen_locutores.length === 0) {
    dom.speakerAnalyticsBar.classList.add('hidden');
    return;
  }

  dom.speakerAnalyticsBar.classList.remove('hidden');
  const intCount = (analitica.eventos_interrupcion || []).length;
  dom.blockInterruptionsCount.textContent = `${intCount} interrupciones rápidas | ${analitica.total_solapamientos || 0} solapamientos`;

  dom.speakerDominanceCards.innerHTML = '';
  analitica.resumen_locutores.forEach(sp => {
    const chip = document.createElement('div');
    chip.className = 'bg-slate-900 border border-slate-800 px-2.5 py-1 rounded text-[11px] flex items-center space-x-2';
    chip.innerHTML = `
      <span class="font-bold text-cyan-300">${sp.locutor}</span>
      <span class="font-mono-code text-white bg-slate-800 px-1 rounded">${sp.porcentaje_dominancia}% (${sp.tiempo_total_seg}s)</span>
      <span class="font-mono-code text-slate-400">${sp.wpm_promedio} WPM</span>
      <span class="font-mono-code text-emerald-400">${sp.snr_promedio_db}dB</span>
    `;
    dom.speakerDominanceCards.appendChild(chip);
  });
}

function renderOverlaps(overlaps) {
  if (!overlaps || overlaps.length === 0) {
    dom.overlapAlertBox.classList.add('hidden');
    return;
  }

  dom.overlapAlertBox.classList.remove('hidden');
  dom.overlapColumnsContainer.innerHTML = '';

  overlaps.forEach(ov => {
    const card = document.createElement('div');
    card.className = 'bg-slate-900/95 border border-amber-600/40 hover:border-amber-400 p-2 rounded cursor-pointer transition';
    card.title = 'Click para saltar el audio a este solapamiento';
    card.innerHTML = `
      <div class="flex justify-between text-[10px] font-mono-code text-amber-300 font-bold mb-1">
        <span>▶ ${formatSeconds(ov.inicio)} - ${formatSeconds(ov.fin)} (${ov.duracion || (ov.fin - ov.inicio).toFixed(2)}s)</span>
        <span>${ov.tipo || 'Colisión Vocal'}</span>
      </div>
      <div class="flex items-center space-x-2 text-xs text-slate-200">
        <span class="px-1.5 py-0.5 bg-amber-950 text-amber-300 rounded border border-amber-800/40">${ov.voces[0] || 'Voz 1'}</span>
        <span class="text-amber-500 font-bold">⚡</span>
        <span class="px-1.5 py-0.5 bg-amber-950 text-amber-300 rounded border border-amber-800/40">${ov.voces[1] || 'Voz 2'}</span>
      </div>
    `;
    card.addEventListener('click', () => {
      if (state.wavesurfer) {
        state.wavesurfer.setTime(ov.inicio);
        state.wavesurfer.play();
      }
    });
    dom.overlapColumnsContainer.appendChild(card);
  });
}

function renderTranscript(transcriptionSegments) {
  dom.transcriptContainer.innerHTML = '';
  if (!transcriptionSegments || transcriptionSegments.length === 0) {
    dom.transcriptContainer.innerHTML = '<div class="text-center py-8 text-slate-500 italic">No se detectaron palabras habladas en este bloque de audio.</div>';
    return;
  }

  const filtrarSoloImplicados = dom.toggleFiltrarImplicados.checked;

  transcriptionSegments.forEach((seg, segIndex) => {
    if (filtrarSoloImplicados && !seg.es_implicado) return;

    const segDiv = document.createElement('div');
    const isOverlap = !!seg.en_solapamiento;
    segDiv.className = isOverlap
      ? 'mb-3 p-3 bg-amber-950/20 border-l-4 border-l-amber-500 border border-amber-700/40 rounded-lg transition'
      : 'mb-2.5 p-2.5 bg-slate-900/75 border border-slate-800/90 rounded-lg hover:border-slate-700 transition';

    const header = document.createElement('div');
    header.className = 'flex items-center justify-between mb-1.5 pb-1 border-b border-slate-800/80 flex-wrap gap-1';

    const isEnrolled = seg.es_implicado;
    const badgeColor = isEnrolled ? 'bg-emerald-950 text-emerald-300 border-emerald-800/60' : 'bg-slate-800 text-amber-300 border-slate-700';
    const badgeText = isEnrolled ? 'Implicado Verificado' : 'Invitado Open-Set';

    const ac = seg.acustica || {};
    const wpm = seg.wpm ? `${seg.wpm} WPM` : '';
    const snr = ac.snr_db ? `SNR ${ac.snr_db}dB` : '';
    const tono = seg.tono_acustico || '';

    const simScore = seg.similitud_biometrica ? `Sim ${(seg.similitud_biometrica * 100).toFixed(0)}%` : '';
    const cands = seg.candidatos_similitud || {};
    const candTitle = Object.keys(cands).length > 0
      ? 'Candidatos: ' + Object.entries(cands).map(([k, v]) => `${k}: ${(v * 100).toFixed(1)}%`).join(' | ')
      : '';

    header.innerHTML = `
      <div class="flex items-center space-x-2 flex-wrap">
        <span class="font-bold text-white text-xs">${seg.locutor}</span>
        <span class="text-[10px] px-1.5 py-0.2 rounded border font-mono-code ${badgeColor}" title="${candTitle}">${badgeText} ${simScore ? `(${simScore})` : ''}</span>
        ${!isEnrolled ? `<button class="btn-rename-guest text-[10px] bg-cyan-950 hover:bg-cyan-900 text-cyan-300 border border-cyan-800/50 px-1.5 py-0.2 rounded transition" title="Bautizar y renombrar en todos los bloques">Renombrar</button>` : ''}
        ${seg.es_interrupcion_rapida ? `<span class="text-[10px] bg-purple-950 text-purple-300 border border-purple-800/50 px-1.5 py-0.2 rounded font-mono-code">⚡ Interrupción Rápida</span>` : ''}
        ${isOverlap ? `<span class="text-[10px] bg-amber-900/70 text-amber-200 border border-amber-500/60 px-1.5 py-0.2 rounded font-mono-code font-bold">⚠️ INTERFERENCIA CON: ${seg.locutor_solapado || 'Otra Voz'}</span>` : ''}
      </div>
      <div class="flex items-center space-x-2 text-[10px] font-mono-code text-slate-400">
        <span>${wpm}</span>
        <span>•</span>
        <span>${snr}</span>
        <span>•</span>
        <span class="text-slate-300">${tono}</span>
        <span class="text-cyan-400 cursor-pointer hover:underline ml-1 time-jump-btn">▶ ${formatSeconds(seg.inicio)} - ${formatSeconds(seg.fin)}</span>
      </div>
    `;

    header.querySelector('.time-jump-btn').addEventListener('click', () => {
      if (state.wavesurfer) {
        state.wavesurfer.setTime(seg.inicio);
        state.wavesurfer.play();
      }
    });

    const renameBtn = header.querySelector('.btn-rename-guest');
    if (renameBtn) {
      renameBtn.addEventListener('click', () => openRenameSpeakerModal(seg.locutor));
    }

    const bodyContainer = document.createElement('div');
    if (isOverlap) {
      bodyContainer.className = 'grid grid-cols-12 gap-2 items-start';
    }

    const bodyP = document.createElement('p');
    bodyP.className = isOverlap
      ? 'col-span-8 text-xs text-slate-100 leading-relaxed bg-slate-950/60 p-2 rounded border border-slate-800'
      : 'text-xs text-slate-200 leading-relaxed';

    (seg.palabras || []).forEach((w, wordIndex) => {
      const span = document.createElement('span');
      span.textContent = w.palabra + ' ';

      const isDubious = w.dudosa || (w.confianza < 0.60);
      if (isDubious) {
        span.className = 'word-dubious';
        span.title = `Confianza baja (${(w.confianza * 100).toFixed(0)}%). Click para reparación asistida con IA.`;
      } else if (w.en_solapamiento) {
        span.className = 'word-normal word-overlap';
        span.title = `Palabra pronunciada en solapamiento (${(w.confianza * 100).toFixed(0)}%)`;
      } else {
        span.className = 'word-normal';
      }

      span.addEventListener('click', () => {
        handleWordClick(segIndex, wordIndex, w, seg.texto_segmento);
      });

      bodyP.appendChild(span);
    });

    bodyContainer.appendChild(bodyP);

    if (isOverlap) {
      const sideCol = document.createElement('div');
      sideCol.className = 'col-span-4 bg-amber-950/45 border border-amber-600/40 p-2 rounded text-[11px] text-amber-200';
      sideCol.innerHTML = `
        <div class="font-bold text-amber-400 font-mono-code text-[10px] mb-0.5">⚡ VOZ SIMULTÁNEA</div>
        <div class="font-semibold text-white">${seg.locutor_solapado || 'Segundo Locutor'}</div>
        <div class="text-[10px] text-amber-300/80 mt-0.5">Intervención simultánea detectada en [${formatSeconds(seg.inicio)} - ${formatSeconds(seg.fin)}]</div>
      `;
      bodyContainer.appendChild(sideCol);
    }

    segDiv.appendChild(header);
    segDiv.appendChild(bodyContainer);
    dom.transcriptContainer.appendChild(segDiv);
  });
}

async function handleWordClick(segmentIndex, wordIndex, wordObj, fullSentence) {
  state.editingWordRef = { segmentIndex, wordIndex, wordObj, fullSentence };

  if (state.wavesurfer) {
    state.wavesurfer.setTime(wordObj.inicio);
    state.wavesurfer.play();
  }

  dom.modalOriginalWord.textContent = wordObj.palabra;
  dom.modalConfidenceVal.textContent = `${(wordObj.confianza * 100).toFixed(1)}%`;
  dom.modalTimestampVal.textContent = `${wordObj.inicio.toFixed(2)}s - ${wordObj.fin.toFixed(2)}s`;
  dom.inputNewWordText.value = wordObj.palabra;

  // Renderizar sugerencias locales o pedir a IA
  renderWordSuggestions(wordObj.sugerencias || [wordObj.palabra]);
  dom.modalEditWord.classList.remove('hidden');
  dom.inputNewWordText.focus();

  try {
    const res = await fetch(`/api/sesiones/${state.activeSessionId}/sugerir-palabra`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ sentence: fullSentence, dubious_word: wordObj.palabra })
    });
    if (res.ok) {
      const data = await res.json();
      if (data.suggestions && data.suggestions.length > 0) {
        renderWordSuggestions(data.suggestions);
      }
    }
  } catch (e) {}
}

function renderWordSuggestions(suggestions) {
  dom.modalWordSuggestions.innerHTML = '';
  suggestions.forEach(sug => {
    const btn = document.createElement('button');
    btn.className = 'px-2 py-1 bg-slate-800 hover:bg-cyan-700 text-cyan-300 hover:text-white rounded text-xs font-mono-code border border-slate-700 transition';
    btn.textContent = sug;
    btn.addEventListener('click', () => {
      dom.inputNewWordText.value = sug;
    });
    dom.modalWordSuggestions.appendChild(btn);
  });
}

async function saveWordEdit() {
  if (!state.editingWordRef || !state.activeBlockDir) return;
  const newText = dom.inputNewWordText.value.trim();
  if (!newText) return;

  try {
    const res = await fetch(`/api/sesiones/${state.activeSessionId}/bloques/${state.activeBlockDir}/editar-palabra`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        segment_index: state.editingWordRef.segmentIndex,
        word_index: state.editingWordRef.wordIndex,
        new_text: newText
      })
    });

    if (res.ok) {
      dom.modalEditWord.classList.add('hidden');
      const currentTime = state.wavesurfer ? state.wavesurfer.getCurrentTime() : 0;
      await loadBlock(state.activeBlockDir);
      if (state.wavesurfer) state.wavesurfer.setTime(currentTime);
    }
  } catch (err) {
    alert('Error guardando palabra: ' + err.message);
  }
}

function resetCenterPanel() {
  dom.activeBlockTitle.textContent = 'Selecciona un bloque';
  dom.activeBlockMeta.textContent = '--:--';
  dom.activeBlockSnrBadge.classList.add('hidden');
  dom.speakerAnalyticsBar.classList.add('hidden');
  dom.transcriptContainer.innerHTML = '<div class="text-center py-12 text-slate-500"><p>Sin bloques en esta sesión.</p></div>';
  dom.actaMarkdownContent.innerHTML = '<p class="text-xs text-slate-500 italic">Sin acta disponible.</p>';
  dom.overlapAlertBox.classList.add('hidden');
}

// ==========================================
// ACTAS, CHAT FORENSE RAG, CAPÍTULOS & EXTRACTOS
// ==========================================

function renderActaMarkdown(markdownText) {
  if (!markdownText) {
    dom.actaMarkdownContent.innerHTML = '<p class="text-xs text-slate-500 italic">No hay acta generada.</p>';
    return;
  }
  dom.actaMarkdownContent.innerHTML = window.marked ? marked.parse(markdownText) : markdownText;
}

async function askForensicRag() {
  const q = dom.inputRagQuestion.value.trim();
  if (!q || !state.activeSessionId) return;

  dom.inputRagQuestion.value = '';
  const userBubble = document.createElement('div');
  userBubble.className = 'bg-cyan-950/60 border border-cyan-800/50 p-2 rounded-lg text-cyan-200 text-right';
  userBubble.textContent = q;
  dom.ragChatHistory.appendChild(userBubble);
  dom.ragChatHistory.scrollTop = dom.ragChatHistory.scrollHeight;

  try {
    const res = await fetch(`/api/sesiones/${state.activeSessionId}/preguntar`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: q })
    });
    const data = await res.json();

    const botBubble = document.createElement('div');
    botBubble.className = 'bg-slate-900 border border-slate-800 p-2.5 rounded-lg text-slate-200 space-y-1.5';
    const ansHtml = window.marked ? marked.parse(data.answer || '') : data.answer;
    botBubble.innerHTML = `<div class="markdown-acta text-xs">${ansHtml}</div>`;

    if (data.citations && data.citations.length > 0) {
      const citContainer = document.createElement('div');
      citContainer.className = 'flex flex-wrap gap-1 pt-1 border-t border-slate-800';
      data.citations.forEach(c => {
        const cBtn = document.createElement('button');
        cBtn.className = 'text-[10px] bg-slate-800 hover:bg-cyan-700 text-cyan-300 hover:text-white px-1.5 py-0.5 rounded font-mono-code transition';
        cBtn.textContent = `▶ [${c.tiempo_str}] ${c.locutor}`;
        cBtn.addEventListener('click', () => {
          if (state.wavesurfer) {
            state.wavesurfer.setTime(c.inicio);
            state.wavesurfer.play();
          }
        });
        citContainer.appendChild(cBtn);
      });
      botBubble.appendChild(citContainer);
    }

    dom.ragChatHistory.appendChild(botBubble);
    dom.ragChatHistory.scrollTop = dom.ragChatHistory.scrollHeight;
  } catch (err) {
    alert('Error en consulta RAG: ' + err.message);
  }
}

async function consolidarSesionGlobal() {
  if (!state.activeSessionId) return;
  dom.btnConsolidarGlobal.disabled = true;
  try {
    const res = await fetch(`/api/sesiones/${state.activeSessionId}/consolidar`, { method: 'POST' });
    const data = await res.json();
    if (data.capitulos && data.capitulos.capitulos) {
      renderCapitulos(data.capitulos.capitulos);
    }
  } catch (err) {
    alert('Error consolidando: ' + err.message);
  } finally {
    dom.btnConsolidarGlobal.disabled = false;
  }
}

function renderCapitulos(capitulos) {
  dom.capitulosListContainer.innerHTML = '';
  if (!capitulos || capitulos.length === 0) return;

  capitulos.forEach(cap => {
    const card = document.createElement('div');
    card.className = 'bg-slate-900 border border-slate-800 p-2.5 rounded-lg';
    card.innerHTML = `
      <div class="flex items-center justify-between mb-1">
        <span class="font-bold text-xs text-cyan-300">${cap.titulo}</span>
        <button class="text-[10px] bg-slate-800 hover:bg-slate-700 text-cyan-400 font-mono-code px-1.5 py-0.5 rounded border border-slate-700">
          ${cap.tiempo_formateado}
        </button>
      </div>
      <p class="text-[11px] text-slate-300 mb-1">${cap.tematica}</p>
      <div class="text-[10px] text-slate-400 font-mono-code">Locutores: ${(cap.locutores_clave || []).join(', ')}</div>
    `;
    card.querySelector('button').addEventListener('click', () => {
      if (state.wavesurfer) {
        state.wavesurfer.setTime(cap.inicio_seg || 0);
        state.wavesurfer.play();
      }
    });
    dom.capitulosListContainer.appendChild(card);
  });
}

async function generarExtractoPersonalizado() {
  if (!state.activeSessionId) return;
  const start = parseFloat(dom.inputExtractStart.value);
  const end = parseFloat(dom.inputExtractEnd.value);
  if (isNaN(start) || isNaN(end) || end <= start) {
    alert('Rango inválido.');
    return;
  }

  dom.btnGenerarExtracto.disabled = true;
  try {
    const res = await fetch(`/api/sesiones/${state.activeSessionId}/extracto-personalizado`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ start_time: start, end_time: end })
    });
    if (!res.ok) {
      const err = await res.json();
      alert(err.detail || 'No se encontraron intervenciones en ese rango.');
      return;
    }
    const cardData = await res.json();
    dom.extractResultCard.classList.remove('hidden');
    const html = window.marked ? marked.parse(cardData.acta_markdown) : cardData.acta_markdown;
    dom.extractResultCard.innerHTML = `
      <div class="border-b border-slate-800 pb-1.5 mb-2 flex justify-between items-center">
        <span class="text-xs font-bold text-cyan-400">Extracto [${cardData.rango_formateado}]</span>
        <span class="text-[10px] font-mono-code text-slate-400">${cardData.duracion_segundos}s • ${cardData.total_segmentos} turnos</span>
      </div>
      <div class="markdown-acta text-xs">${html}</div>
    `;
  } catch (err) {
    alert('Error generando extracto: ' + err.message);
  } finally {
    dom.btnGenerarExtracto.disabled = false;
  }
}

function setupEventListeners() {
  dom.sessionSelect.addEventListener('change', e => selectSession(e.target.value));

  dom.btnNewSessionModal.addEventListener('click', () => {
    dom.inputNewSessionId.value = `Auditorio_V2_${new Date().toISOString().slice(0, 10)}_${Math.floor(Math.random()*900 + 100)}`;
    dom.modalNewSession.classList.remove('hidden');
  });
  dom.btnCloseNewSessionModal.addEventListener('click', () => dom.modalNewSession.classList.add('hidden'));
  dom.btnConfirmCreateSession.addEventListener('click', async () => {
    const newId = dom.inputNewSessionId.value.trim();
    if (newId) {
      dom.modalNewSession.classList.add('hidden');
      await createSession(newId);
    }
  });

  dom.btnOpenMobileModal.addEventListener('click', () => dom.modalMobileLink.classList.remove('hidden'));
  dom.btnCloseMobileModal.addEventListener('click', () => dom.modalMobileLink.classList.add('hidden'));
  dom.btnCopyMobileUrl.addEventListener('click', () => {
    navigator.clipboard.writeText(dom.mobileUrlDisplay.textContent.trim());
    alert('Enlace copiado.');
  });

  dom.srcLocalMic.addEventListener('click', () => {
    state.audioSource = 'local_mic';
    dom.srcLocalMic.className = 'text-[11px] py-1 px-2 rounded font-semibold bg-cyan-600 text-white';
    dom.srcMobileWs.className = 'text-[11px] py-1 px-2 rounded font-semibold text-slate-400 hover:text-white';
  });
  dom.srcMobileWs.addEventListener('click', () => {
    state.audioSource = 'websocket_mobile';
    dom.srcMobileWs.className = 'text-[11px] py-1 px-2 rounded font-semibold bg-cyan-600 text-white';
    dom.srcLocalMic.className = 'text-[11px] py-1 px-2 rounded font-semibold text-slate-400 hover:text-white';
    dom.modalMobileLink.classList.remove('hidden');
  });

  dom.btnToggleRecord.addEventListener('click', toggleRecording);

  dom.btnUploadTestAudio.addEventListener('click', () => dom.inputTestAudio.click());
  dom.inputTestAudio.addEventListener('change', async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const formData = new FormData();
    formData.append('audio_file', file);

    try {
      dom.btnUploadTestAudio.disabled = true;
      dom.btnUploadTestAudio.innerHTML = '<span>Procesando DSP + Whisper...</span>';
      await fetch(`/api/sesiones/${state.activeSessionId}/cargar-audio-prueba`, {
        method: 'POST',
        body: formData
      });
      await selectSession(state.activeSessionId);
    } catch (err) {
      alert('Error procesando audio: ' + err.message);
    } finally {
      dom.btnUploadTestAudio.disabled = false;
      dom.btnUploadTestAudio.innerHTML = '<i data-lucide="upload-cloud" class="w-3.5 h-3.5 text-cyan-400"></i><span>Procesar Archivo .WAV en Pipeline V2</span>';
      if (window.lucide) lucide.createIcons();
      e.target.value = '';
    }
  });

  dom.btnRecordEnrollment.addEventListener('click', () => recordBiometricSample(dom.speakerNameInput.value));

  [
    dom.toggleDspBandpass,
    dom.toggleDspDenoise,
    dom.toggleDspAgc,
    dom.toggleBleedSuppression,
    dom.toggleFiltrarImplicados,
    dom.toggleDiarizacion,
    dom.toggleOllama,
    dom.toggleCorteVAD,
    dom.toggleFastMode,
    dom.inputGlossary
  ].forEach(el => {
    if (el) el.addEventListener('change', updateActiveSessionConfig);
  });

  dom.btnWsPlayPause.addEventListener('click', () => {
    if (state.wavesurfer) state.wavesurfer.playPause();
  });
  dom.btnWsSkipBack.addEventListener('click', () => {
    if (state.wavesurfer) state.wavesurfer.skip(-5);
  });
  dom.btnWsSkipForward.addEventListener('click', () => {
    if (state.wavesurfer) state.wavesurfer.skip(5);
  });
  dom.wsSpeedSelect.addEventListener('change', (e) => {
    if (state.wavesurfer) state.wavesurfer.setPlaybackRate(parseFloat(e.target.value));
  });

  dom.btnCloseModalWord.addEventListener('click', () => dom.modalEditWord.classList.add('hidden'));
  dom.btnSaveWordEdit.addEventListener('click', saveWordEdit);
  dom.btnPlayWordAudio.addEventListener('click', () => {
    if (state.wavesurfer && state.editingWordRef) {
      state.wavesurfer.setTime(state.editingWordRef.wordObj.inicio);
      state.wavesurfer.play();
    }
  });

  dom.btnCloseRenameModal.addEventListener('click', () => dom.modalRenameSpeaker.classList.add('hidden'));
  dom.btnConfirmRenameSpeaker.addEventListener('click', confirmRenameSpeaker);

  dom.btnCopyActa.addEventListener('click', () => {
    if (state.currentBlockData && state.currentBlockData.resumen_md) {
      navigator.clipboard.writeText(state.currentBlockData.resumen_md);
      alert('Acta copiada.');
    }
  });

  dom.tabBtnActa.addEventListener('click', () => switchTab('acta'));
  dom.tabBtnRag.addEventListener('click', () => switchTab('rag'));
  dom.tabBtnCapitulos.addEventListener('click', () => switchTab('capitulos'));
  dom.tabBtnExtracto.addEventListener('click', () => switchTab('extracto'));

  dom.btnAskRag.addEventListener('click', askForensicRag);
  dom.inputRagQuestion.addEventListener('keydown', e => {
    if (e.key === 'Enter') askForensicRag();
  });

  dom.btnConsolidarGlobal.addEventListener('click', consolidarSesionGlobal);
  dom.btnGenerarExtracto.addEventListener('click', generarExtractoPersonalizado);

  if (dom.btnRecalibrateProfiles) {
    dom.btnRecalibrateProfiles.addEventListener('click', async () => {
      if (!state.activeSessionId) return;
      dom.btnRecalibrateProfiles.disabled = true;
      dom.btnRecalibrateProfiles.textContent = '...';
      try {
        const res = await fetch(`/api/sesiones/${state.activeSessionId}/recalibrar-perfiles`, { method: 'POST' });
        const data = await res.json();
        await selectSession(state.activeSessionId);
        alert(`Perfiles recalibrados con WeSpeaker Multi-Ventana: ${data.recalibrated}`);
      } catch (err) {
        alert('Error recalibrando perfiles: ' + err.message);
      } finally {
        dom.btnRecalibrateProfiles.disabled = false;
        dom.btnRecalibrateProfiles.textContent = 'Recalibrar';
      }
    });
  }

  if (dom.btnReprocessBlock) {
    dom.btnReprocessBlock.addEventListener('click', async () => {
      if (!state.activeSessionId || !state.activeBlockDir) return;
      dom.btnReprocessBlock.disabled = true;
      dom.btnReprocessBlock.innerHTML = '<span>Reprocesando...</span>';
      try {
        await fetch(`/api/sesiones/${state.activeSessionId}/bloques/${state.activeBlockDir}/reprocesar`, {
          method: 'POST'
        });
        await loadBlock(state.activeBlockDir);
      } catch (err) {
        alert('Error reprocesando bloque: ' + err.message);
      } finally {
        dom.btnReprocessBlock.disabled = false;
        dom.btnReprocessBlock.innerHTML = '<i data-lucide="refresh-cw" class="w-3 h-3"></i><span>Reprocesar</span>';
        if (window.lucide) lucide.createIcons();
      }
    });
  }

  if (dom.btnExportDossier) {
    dom.btnExportDossier.addEventListener('click', () => {
      if (!state.activeSessionId) return;
      window.open(`/api/sesiones/${state.activeSessionId}/exportar-expediente?format=html`, '_blank');
    });
  }
}

function switchTab(tab) {
  const map = {
    acta: [dom.tabBtnActa, dom.tabContentActa],
    rag: [dom.tabBtnRag, dom.tabContentRag],
    capitulos: [dom.tabBtnCapitulos, dom.tabContentCapitulos],
    extracto: [dom.tabBtnExtracto, dom.tabContentExtracto]
  };
  Object.keys(map).forEach(k => {
    const [btn, content] = map[k];
    if (k === tab) {
      btn.className = 'py-1.5 text-[11px] font-bold rounded text-center text-cyan-400 bg-slate-800 transition';
      content.classList.remove('hidden');
    } else {
      btn.className = 'py-1.5 text-[11px] font-bold rounded text-center text-slate-400 hover:text-white transition';
      content.classList.add('hidden');
    }
  });
}
