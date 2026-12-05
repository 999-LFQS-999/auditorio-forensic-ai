# GUÍA DE ARQUITECTURA DE INTELIGENCIA ARTIFICIAL: SISTEMA "AUDITORIO"

**Proyecto:** Diarización Acústica y Análisis Semántico mediante Whisper y PyAnnote  
**Autor:** Luis Fernando Quispe Sullca  
**Enfoque:** Orquestación de Modelos Preentrenados (Zero-Shot / Transfer Learning), Procesamiento Digital de Señales (DSP), Biometría Vocal Open-Set y Análisis Semántico con LLM.

---

## 1. Filosofía de Diseño: ¿Por qué Modelos Preentrenados + Ingeniería de Pipeline?

Entrenar desde cero un sistema capaz de reconocer habla en español, separar voces simultáneas e identificar hablantes requeriría decenas de miles de horas de audio etiquetado al milisegundo y granjas de cómputo masivas. En la ingeniería moderna de Inteligencia Artificial, el enfoque de mayor precisión y eficiencia consiste en **orquestar modelos fundacionales preentrenados (Zero-Shot / Transfer Learning)** entrenados sobre millones de horas de habla diversa, y **elevar su rendimiento mediante ingeniería acústica, alineación matemática y post-procesamiento especializado**.

Ningún modelo preentrenado resuelve el problema por sí solo:
* **Whisper** transcribe el habla con altísima precisión, pero **es ciego a la identidad de los locutores** (no sabe quién dijo qué ni distingue a dos personas hablando al mismo tiempo).
* **PyAnnote** segmenta la señal en turnos de locutores y detecta solapamientos, pero **no entiende el lenguaje ni produce texto**.
* **WeSpeaker** genera huellas matemáticas de voz, pero **su precisión cae drásticamente si recibe segmentos muy cortos (<1s), ruidosos o mezclados con otra voz**.
* **Un LLM** comprende semántica y resume, pero **necesita una transcripción estructurada, limpia y atribuida por locutor** para no alucinar.

El valor arquitectónico de **AUDITORIO** radica en cómo acopla, limpia, sincroniza y potencia estos cuatro paradigmas de IA en un pipeline coherente que resuelve los cuatro desafíos más complejos del audio conversacional real: **solapamientos acústicos (*Audio Bleed*), interrupciones rápidas, ruido ambiental y hablantes no registrados (*Open-Set*)**.

---

## 2. Arquitectura del Pipeline de Inteligencia Artificial

```mermaid
flowchart TB
    A["Señal de Audio Cruda\n(PCM Lineal 16 kHz, Mono, 16-bit)"] --> B

    subgraph PreProc["Capa 1: Acondicionamiento Acústico (DSP)"]
        B["Filtro Pasa-Banda Butterworth (85 - 7600 Hz)\n+ Sustracción Espectral Wiener + AGC (-20 dBFS)"]
        C["Cancelación de Audio Bleed\nGCC-PHAT (Multi-Micrófono) / TF-SoftMask"]
        B --> C
    end

    C --> D["Capa 2: Detección de Actividad Vocal (VAD Dual)\nCorte Dinámico en Pausas > 1.2s + Micro-VAD 20ms"]

    D --> E & F

    subgraph RamaDiar["Capa 3: Diarización y Biometría Open-Set"]
        E["PyAnnote 3.1 (PyanNet + PLDA)\nSegmentación Multi-Etiqueta y Solapamientos"]
        E --> E2["Filtrado de Voz Pura por Cluster\n(Excluye intervalos con colisión vocal)"]
        E2 --> E3["WeSpeaker ResNet34-LM (256D)\nSimilitud Coseno en Esfera Unitaria L2"]
        E3 --> E4["Clasificación Open-Set\nRegistrados vs Clustering Persistente EMA (Invitados)"]
    end

    subgraph RamaASR["Capa 4: Transcripción Contextual (ASR)"]
        F["Faster-Whisper (Transformer Encoder-Decoder)\nInyección de Glosario + Context Carryover"]
        F --> F2["Decodificación con word_timestamps=True\nEscudo Anti-Alucinación + Confianza por Palabra"]
    end

    E4 & F2 --> G["Capa 5: Alineador Temporal Sub-Palabra (IoU)\nCruce Palabra-Locutor + Oraciones Cortas + Colisiones"]
    G --> H["Capa 6: Capa Semántica LLM y RAG Forense\nActas Estructuradas, Capítulos, Extractos y Consultas [MM:SS]"]
```

---

## 3. Funcionamiento Detallado de Cada Capa de IA

### Capa 1: Pre-procesamiento Acústico y Mitigación de Ruido / Bleed
Antes de que una sola muestra toque una red neuronal, la señal se estandariza para maximizar la relación señal/ruido (**SNR**):
1. **Filtro Pasa-Banda Butterworth de 4º Orden (`85 Hz – 7600 Hz`):** Elimina el ruido eléctrico de red (`50/60 Hz`), golpes de mesa y frecuencias ultrasónicas fuera del espectro vocal humano, preservando la frecuencia fundamental ($F_0$) y los formantes ($F_1, F_2, F_3$).
2. **Sustracción Espectral Adaptativa (tipo Wiener):** Calcula la STFT (*Short-Time Fourier Transform*), estima el espectro del ruido estacionario a partir del 15% de tramas con menor energía y aplica una máscara de atenuación suave que limpia el fondo sin degradar la inteligibilidad.
3. **Control Automático de Ganancia (AGC a `-20 dBFS`):** Nivela hablantes distantes y cercanos con un limitador hiperbólico suave (`tanh`) para evitar saturación.
4. **Cancelación de *Audio Bleed* mediante GCC-PHAT:** En configuraciones de múltiples micrófonos, estima el retardo de propagación acústica ($\Delta\tau$) por correlación cruzada de fase:
   $$R_{AB}(\tau) = \mathcal{F}^{-1}\left(\frac{X_A(f)X_B^*(f)}{|X_A(f)X_B^*(f)| + \epsilon}\right)$$
   permitiendo suprimir la voz filtrada desde un micrófono vecino. En un solo canal, aplica máscaras suaves tiempo-frecuencia (`TF-Harmonic-SoftMask`).

---

### Capa 2: Detección de Actividad Vocal (VAD Dual) y Corte Dinámico
Un corte rígido de tiempo (ej. cada 600 segundos exactos) mutila palabras y destruye el contexto semántico. AUDITORIO implementa un **VAD Dual**:
* **Macro-VAD (Corte Dinámico):** Opera en una ventana elástica de `540s` a `660s` y dispara la consolidación del bloque **exclusivamente** al detectar una pausa natural (`silence_duration > 1.2s`), garantizando integridad sintáctica.
* **Micro-VAD (`20 ms` por trama):** Identifica intervenciones ultrarrápidas desde `0.25s` (ej. *"¡Sí!"*, *"¡Objeción!"*, *"Exacto"*), evitando que las interrupciones breves sean descartadas como ruido.

---

### Capa 3: Diarización Neuronal y Biometría Vocal Open-Set

#### 3.1 Segmentación Multi-Etiqueta (`pyannote/speaker-diarization-3.1`)
El núcleo de diarización combina tres modelos preentrenados:
* **`pyannote/segmentation-3.0` (PyanNet):** Arquitectura basada en **SincNet + BiLSTM** con clasificación *Powerset* multi-etiqueta. A diferencia de modelos clásicos que solo permiten un locutor por instante, PyanNet activa múltiples salidas simultáneas cuando dos o más personas hablan a la vez, detectando **solapamientos al centisegundo**.
* **`pyannote/speaker-diarization-community-1` (PLDA):** Modelo probabilístico de análisis discriminante lineal que agrupa todos los segmentos de una misma persona a lo largo de toda la grabación bajo un identificador único de cluster (`SPEAKER_00`, `SPEAKER_01`, ...).

#### 3.2 Verificación Biométrica Open-Set (`WeSpeaker ResNet34-LM`)
En lugar de usar un clasificador cerrado (que fallaría ante cualquier visitante nuevo), el sistema emplea **aprendizaje métrico en espacio vectorial**:
1. **Mismo DSP para Enrolamiento y Reunión:** Las muestras de registro inicial (`8 segundos`) pasan por el mismo filtrado DSP que los bloques de reunión para evitar desfase de dominio acústico.
2. **Matching por Cluster Puro (Sin Solapamientos):** Para cada cluster detectado por PyAnnote (`SPEAKER_00`, `SPEAKER_01`...), el sistema **excluye automáticamente los segundos solapados**, concatena hasta 20 segundos de voz limpia de ese cluster y extrae un único **embedding neuronal de 256 dimensiones** con `pyannote/wespeaker-voxceleb-resnet34-LM` normalizado en norma $L_2$ ($\|u\|_2 = 1$).
3. **Similitud Coseno y Conjunto Abierto (*Open-Set*):**
   $$\text{Similitud}(u, v) = \frac{u \cdot v}{\|u\|_2 \|v\|_2} = u \cdot v$$
   * Si la similitud supera el umbral crítico contra un perfil registrado, **todos los turnos de ese cluster** (incluidas interrupciones rápidas de `0.3s`) heredan el nombre verificado.
   * Si no coincide con ningún registrado, se compara contra **centroides dinámicos de invitados**, asignando una identidad persistente (`Invitado 1`, `Invitado 2`) cuyo centroide se refina mediante media móvil exponencial (EMA):
     $$c_k \leftarrow \frac{0.8 c_k + 0.2 u}{\|0.8 c_k + 0.2 u\|_2}$$

---

### Capa 4: Transcripción Contextual de Alta Precisión (`Faster-Whisper`)
Se utiliza la implementación optimizada **CTranslate2** de la arquitectura Transformer Encoder-Decoder de Whisper:
* **Inyección Dinámica de Contexto (`initial_prompt`):** Antes de decodificar cada bloque, el sistema inyecta automáticamente los nombres de los locutores registrados y el glosario del dominio, mejorando drásticamente el reconocimiento de nombres propios y terminología técnica.
* **Context Carryover:** Transfiere las últimas 25 palabras del bloque anterior al siguiente para mantener coherencia gramatical entre bloques.
* **Escudo Anti-Alucinación:** Combina filtrado VAD interno, `no_speech_threshold`, `log_prob_threshold` y `compression_ratio_threshold` para impedir que silencios o ruidos generen frases repetitivas inventadas.
* **Auditoría Forense por Confianza (`word_timestamps=True`):** Extrae inicio, fin y probabilidad de cada palabra. Cualquier palabra con probabilidad `< 0.60` se etiqueta como dudosa y recibe sugerencias de corrección contextual.

---

### Capa 5: Algoritmo de Alineación Temporal Sub-Palabra (IoU)
Para fusionar las salidas independientes de PyAnnote y Whisper, el alineador calcula la **Intersección Temporal (IoU)** entre cada intervalo de palabra $[w_{\text{ini}}, w_{\text{fin}}]$ y los turnos diarizados $[s_{\text{ini}}, s_{\text{fin}}]$:
* Asigna el locutor dominante y marca si la palabra ocurrió bajo **solapamiento activo** (`en_solapamiento: true`, registrando también al segundo locutor en colisión).
* Segmenta el guion en **oraciones cortas con timestamp exacto** ante cambios de locutor, pausas $\ge 0.85\text{s}$, signos de puntuación o fronteras de interferencia.
* Calcula analítica conversacional por locutor: **% de dominancia temporal**, velocidad en **Palabras por Minuto (WPM)**, **SNR promedio**, **tono acústico** y **matriz de interrupciones**.

---

### Capa 6: Inteligencia Semántica y RAG Forense (LLM)
Sobre el guion ya diarizado y verificado, el motor LLM ejecuta cuatro tareas semánticas avanzadas:
1. **Generación de Actas Estructuradas:** Extrae acuerdos importantes, puntos clave de discusión, tareas asignadas con responsables y observaciones de dinámica acústica.
2. **Consolidación de Índice Temático Global:** Sintetiza múltiples bloques en una línea temporal de capítulos temáticos (`capitulos.json`).
3. **Mega-Bloques Personalizados:** Extrae y resume cualquier rango arbitrario `[start_time, end_time]` solicitado por el usuario.
4. **Interrogatorio Forense RAG:** Recupera los fragmentos relevantes de toda la sesión y responde preguntas en lenguaje natural citando el **segundo exacto `[MM:SS]`** y el locutor responsable.
