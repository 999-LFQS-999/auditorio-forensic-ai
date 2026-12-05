# ARQUITECTURA DE INGENIERÍA: EJECUCIÓN EN SEGUNDO PLANO (DAEMON) Y MALLA ACÚSTICA MULTI-DISPOSITIVO

**Proyecto:** Diarización Acústica y Análisis Semántico mediante Whisper y PyAnnote (`AUDITORIO V2.5 ULTRA`)  
**Autor:** Luis Fernando Quispe Sullca  
**Hardware Objetivo:** Lenovo Legion 5 15IRX10 (Intel Core i7-14700HX 20C/28T + NVIDIA GeForce RTX 5050 8GB GDDR6)

---

## 1. Visión General de la Arquitectura Distribuida en Segundo Plano

En un entorno real de auditoría judicial, directorio corporativo o sala de crisis, los participantes no hablan frente a un único micrófono de estudio; hablan alrededor de una mesa amplia donde coexisten la laptop central, micrófonos USB omnidireccionales y **múltiples smartphones colocados frente a cada interviniente**.

El sistema resuelve cuatro desafíos físicos fundamentales cuando opera como un servicio invisible en segundo plano:
1. **Persistencia del Demonio (Zero-UI Background Daemon):** El motor acústico corre como un servicio de sistema operativo con prioridad de tiempo real sin depender de una ventana abierta.
2. **Supervivencia en Segundo Plano en Móviles (WakeLock + Audio Keep-Alive):** Evita que Android/iOS corte el micrófono cuando el participante bloquea la pantalla del celular.
3. **Sincronización Temporal Sub-Milisegundo (Clock Skew & Jitter Buffer):** Alinea las muestras PCM que llegan desde distintos dispositivos por WiFi con distinta latencia.
4. **Cancelación de Fuga Acústica (Cross-Node Audio Bleed Suppression mediante GCC-PHAT):** Cuando el Locutor A habla fuerte en su celular, su voz viaja por el aire a $343\text{ m/s}$ y se cuela en el celular del Locutor B con un retardo $\Delta \tau$. El nodo central detecta ese retardo y suprime la voz parásita.

```mermaid
flowchart TB
    subgraph Sala["Sala de Reuniones (Malla Acústica WiFi / LAN)"]
        M1["📱 Smartphone 1 (Juez)\nWakeLock + PCM 16kHz"]
        M2["📱 Smartphone 2 (Abogado A)\nWakeLock + PCM 16kHz"]
        M3["📱 Smartphone 3 (Abogado B)\nWakeLock + PCM 16kHz"]
        USB["🎙️ Micrófono Ambiental USB\n16kHz Direct DMA"]
    end

    subgraph Daemon["Servidor Central en Segundo Plano (Legion 5 - Windows Service)"]
        MDNS["Servicio mDNS ZeroConf\n(auditorio.local:8000)"]
        JITTER["Jitter Buffer & Sincronizador PTP/NTP\n(Alineación de Tramas por Timestamp)"]
        GCC["Motor Anti-Bleed GCC-PHAT\n(Correlación Cruzada de Fase)"]
        DSP["Pre-Procesador DSP\n(Butterworth 85-7600Hz + Wiener + AGC)"]
        VAD["Silero-VAD Multi-Escala\n(Macro 540-660s | Micro 20ms)"]
    end

    subgraph GPU_Pipeline["Worker Asíncrono en GPU (RTX 5050 8GB CUDA)"]
        DIAR["PyAnnote 3.1 + Biometría 512D\n(CMVN + Open-Set Guest Clustering)"]
        WHISPER["Faster-Whisper (ES)\n(Prompt Dinámico + Context Carryover)"]
        ALIGN["Alineador Sub-Palabra IoU\n(WPM, SNR, Tono, Interrupciones)"]
        RAG["Motor Semántico Ollama + RAG\n(Actas, Capítulos y Consultas)"]
    end

    M1 & M2 & M3 -->|WebSocket Binario| JITTER
    USB -->|PortAudio DMA| JITTER
    MDNS -.->|Auto-Descubrimiento| M1 & M2 & M3
    JITTER --> GCC --> DSP --> VAD
    VAD -->|Bloque Inmutable .WAV| DIAR & WHISPER
    DIAR & WHISPER --> ALIGN --> RAG
```

---

## 2. Protocolo Binario de Trama para Nodos Remotos (Low-Overhead Framing)

Para transmitir audio PCM de 16kHz, 16-bit Mono desde $N$ dispositivos sin saturar el ancho de banda ni perder la referencia temporal de quién habló primero, cada paquete WebSocket utiliza una cabecera binaria compacta de **24 bytes (Little-Endian)** seguida de la carga útil PCM:

```text
+-------------------+-------------------+-------------------+-------------------+
| Bytes 0..7        | Bytes 8..11       | Bytes 12..19      | Bytes 20..23      |
| Node_ID (ASCII 8) | Seq_Number (u32)  | Timestamp_us(u64) | RMS_Level (f32)   |
+-------------------+-------------------+-------------------+-------------------+
| Bytes 24..N                                                                   |
| Payload: Muestras de Audio PCM Lineal 16-bit Mono a 16000 Hz (4096 muestras)  |
+-------------------------------------------------------------------------------+
```

### Cálculo de Ancho de Banda por Dispositivo
* **Frecuencia de muestreo:** $16,000\text{ muestras/s} \times 2\text{ bytes} = 32\text{ KB/s}$ ($256\text{ kbps}$).
* **Para 10 smartphones simultáneos en la misma sala:** $10 \times 32\text{ KB/s} = 320\text{ KB/s}$ ($2.56\text{ Mbps}$), lo cual representa menos del **1%** de la capacidad de una red WiFi doméstica o corporativa estándar ($300\text{ Mbps}$).

---

## 3. Sincronización de Reloj y Cancelación de Audio Bleed entre Dispositivos

### 3.1 Estimación de Desfase de Reloj (NTP-Style Handshake)
Cada smartphone tiene un reloj interno ligeramente desfasado respecto a la laptop central. Al abrir el WebSocket (`/stream_audio`), se ejecuta un intercambio de 3 pasos:
1. El cliente envía su tiempo local $t_1$.
2. El servidor registra la recepción en $t_2$ y responde en $t_3$.
3. El cliente recibe en $t_4$.
   $$\text{Latencia de Red (RTT)} = (t_4 - t_1) - (t_3 - t_2)$$
   $$\text{Offset del Reloj } (\Delta t_{\text{clock}}) = \frac{(t_2 - t_1) + (t_3 - t_4)}{2}$$

### 3.2 Cancelación de Fuga Acústica (Audio Bleed) mediante GCC-PHAT
Cuando el participante 1 (Celular A) y el participante 2 (Celular B) están sentados a $d = 1.5\text{ metros}$ de distancia:
* El sonido tarda $\Delta \tau = \frac{1.5\text{ m}}{343\text{ m/s}} \approx 4.37\text{ ms}$ ($\approx 70\text{ muestras}$ a 16kHz) en viajar del Celular A al Celular B.
* El motor [`backend/bleed_separator.py`](file:///e:/IA%202/audios/backend/bleed_separator.py) calcula la **Correlación Cruzada Generalizada con Transformada de Fase (GCC-PHAT)** entre el canal primario $x_B(t)$ y el canal dominante de referencia $x_A(t)$:
  $$R_{AB}(\tau) = \mathcal{F}^{-1} \left( \frac{X_A(f) X_B^*(f)}{|X_A(f) X_B^*(f)| + \epsilon} \right)$$
* Si el pico de correlación supera el umbral $\gamma = 0.12$ dentro de la ventana física de una sala ($\tau \in [-50\text{ ms}, +50\text{ ms}]$) y la energía $E_A > 1.25 E_B$, el algoritmo estima la función de transferencia acústica $\alpha(f)$ y sustrae la energía espectral infiltrada:
  $$|Y_B(f, t)| = \max\left(0.05 |X_B(f, t)|,\; |X_B(f, t)| - \lambda \cdot \alpha(f) |X_A(f, t)|\right)$$

---

## 4. Ejecución Persistente en Segundo Plano en el Servidor (Windows Legion 5)

Para que el sistema corra en segundo plano en la **Lenovo Legion 5 (i7-14700HX + RTX 5050)** como un demonio del sistema operativo y aproveche la arquitectura híbrida del procesador:

### 4.1 Asignación de Afinidad de Núcleos en el Intel Core i7-14700HX
El i7-14700HX posee **8 P-Cores (Performance)** y **12 E-Cores (Efficiency)**:
* **E-Cores (Núcleos de Eficiencia):** Se asignan al bucle de eventos `asyncio` de Uvicorn/FastAPI, recepción de WebSockets, buffer circular en RAM y telemetría NVML.
* **P-Cores (Núcleos de Rendimiento) + GPU RTX 5050:** Se reservan para los workers de DSP (filtros Butterworth/STFT), PyAnnote 3.1 y Faster-Whisper CTranslate2.

### 4.2 Instalación como Servicio Nativo de Windows (Sin Ventana CMD)
Puedes registrar `AUDITORIO V2 ULTRA` como un servicio de Windows que arranca automáticamente al encender la laptop usando **NSSM (Non-Sucking Service Manager)** o el programador de tareas nativo de Windows:

#### Opción A: Mediante PowerShell Nativo (Tarea en Segundo Plano al Inicio)
```powershell
$Action = New-ScheduledTaskAction -Execute "pythonw.exe" -Argument "-m uvicorn backend.main:app --host 0.0.0.0 --port 8000" -WorkingDirectory "E:\IA 2\audios"
$Trigger = New-ScheduledTaskTrigger -AtLogOn
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -Priority 4 -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName "AuditorioForenseDaemon" -Action $Action -Trigger $Trigger -Settings $Settings -Description "Demonio en segundo plano de Diarizacion Acustica y Whisper"
```

#### Opción B: Mediante NSSM como Servicio del Sistema (`AuditorioService`)
```cmd
nssm install AuditorioService "C:\Users\luisf\AppData\Local\Programs\Python\Python311\python.exe" "-m uvicorn backend.main:app --host 0.0.0.0 --port 8000"
nssm set AuditorioService AppDirectory "E:\IA 2\audios"
nssm set AuditorioService AppPriority HIGH_PRIORITY_CLASS
nssm set AuditorioService AppStdout "E:\IA 2\audios\data_reuniones\daemon_stdout.log"
nssm set AuditorioService AppStderr "E:\IA 2\audios\data_reuniones\daemon_stderr.log"
nssm start AuditorioService
```

---

## 5. Ejecución en Segundo Plano en Smartphones (Evitar Suspensión del Micrófono)

Cuando un participante conecta su celular a `http://[IP_LEGION]:8000/mobile`, los sistemas operativos móviles (Android / iOS) intentan suspender el navegador tras 60 segundos de inactividad táctil. Para mantener la captura continua durante reuniones de 2 a 4 horas se implementan tres capas:

1. **Screen WakeLock API (`navigator.wakeLock.request('screen')`):** Solicita al kernel del teléfono mantener activo el bus de energía mientras dure la audiencia.
2. **AudioContext Keep-Alive Loop:** El nodo mantiene un grafo `AudioContext` activo con una ganancia nula conectada al destino, lo cual registra la pestaña ante el sistema operativo como una sesión multimedia prioritaria.
3. **Reconexión Automática con Backoff Exponencial:** Si el participante experimenta un micro-corte de WiFi, el cliente móvil almacena los frames en un anillo local y reconecta el WebSocket automáticamente sin intervención humana.

---

## 6. Descubrimiento Automático de Red y Punto de Acceso Directo (Modo Sin Router)

Si llevas tu **Lenovo Legion 5** a un juzgado o sala de reuniones donde **no existe red WiFi o está restringida**:
1. Activas el **Mobile Hotspot (Zona con cobertura inalámbrica móvil)** integrado en Windows 11 en tu tarjeta WiFi de la Legion 5 (SSID: `AUDITORIO_MESH_5GHZ`).
2. Los celulares se conectan directamente a la tarjeta WiFi de la Legion 5 (latencia directa $< 3\text{ ms}$, sin pasar por ningún router externo).
3. El servidor FastAPI escucha en `0.0.0.0:8000` (IP por defecto de Hotspot en Windows: `192.168.137.1:8000`), logrando un sistema **100% autónomo, aislado de internet (Air-Gapped) y de grado militar**.
