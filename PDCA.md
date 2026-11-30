# Jazz Soul Beat — ciclo Deming continuo (PDCA)

## Política de operación

La operación es continua, los siete días de la semana, sin depender del PC de Windows. No se mantiene un proceso de cómputo encendido permanentemente: GitHub Actions despierta ejecuciones programadas y acotadas durante las 24 horas. Cada ejecución restaura el estado persistente desde Google Drive, trabaja sobre una tarea delimitada, verifica sus resultados y guarda evidencias y estado.

Zona horaria humana: Colombia (America/Bogota, UTC-5). Los cron de GitHub se expresan en UTC y pueden iniciar con retraso. La cadencia programada es una garantía de intento, no de inicio exacto.

## Cadencia automatizada

- **Cada 6 horas, todos los días:** preflight del agente privado: restaurar el estado necesario, compilar, ejecutar pruebas, self-test técnico, comprobar artefactos y persistir únicamente los resultados QA permitidos. Esta ejecución es el pulso de control de salud.
- **Cada 48 horas, 06:00 Colombia:** intentar construir un video evergreen de dos horas. Solo continúa si existe una biblioteca completa de música aprobada y con derechos verificados; de lo contrario registra el bloqueo y no genera un video incompleto.
- **Cuatro veces al día:** consultar YouTube Analytics en modo lectura, guardar snapshots y alimentar el ciclo de aprendizaje; si la API está deshabilitada, conservar el diagnóstico bloqueado sin inventar métricas.
- **Todos los días, 07:30 Colombia:** actualizar la cola de descubrimiento musical y sus métricas. Los candidatos permanecen pendientes; descubrir no equivale a aprobar.
- **Semanalmente:** auditorías de procedencia y derechos de catálogos en revisión; informe KPI de 7 días y comparativos móviles de 30 y 90 días.
- **Mensualmente:** refresco de catálogos oficiales Ketsa e Incompetech.
- **A demanda:** ejecuciones manuales para tareas correctivas o trabajos específicos.

## P — Planear

Antes de cada tarea, el agente debe:
- Restaurar el último estado válido desde Drive.
- Leer pendientes, bloqueos, defectos y acciones correctivas previas.
- Priorizar primero el entregable de producción más cercano y los bloqueos que lo impiden.
- Definir objetivo, entradas, criterios de aceptación, límites de seguridad y evidencia esperada.
- Evitar duplicar trabajos en curso mediante grupos de concurrencia y checkpoints.

## D — Hacer

Ejecutar una tarea delimitada y reanudable. Cada ejecución debe registrar su identificador, revisión exacta del agente, entradas, salidas y estado. Los archivos de trabajo y los entregables permanecen en Drive privado. Las ejecuciones deben poder reintentarse sin corromper catálogos ni sobrescribir resultados ajenos.

## C — Verificar

No declarar una tarea terminada por haber ejecutado un comando. Verificar:
1. Integridad y presencia de los archivos esperados.
2. Duración, resolución, códecs y reproducción completa cuando aplique.
3. Identidad musical frente al manifiesto y calidad de mezcla.
4. Evidencia de derechos, autoridad del uploader, composición, interpretación y grabación.
5. Calidad visual, ilustración editorial contemporánea no anime, continuidad de personajes y ausencia de personas reales.
6. Movimiento ambiental y continuidad del bucle, sin saltos ni parpadeos.
7. Metadatos, thumbnail, procedencia y persistencia privada.
8. Pruebas automatizadas y regresión de las correcciones.

Un gate pendiente o fallido debe quedar explícito; nunca transformarlo en aprobación implícita.

## A — Actuar

- Corregir automáticamente solo fallos técnicos reproducibles y dentro de los permisos ya concedidos.
- Para defectos de código, añadir o actualizar una prueba de regresión y volver a ejecutar QA antes de aceptar el cambio.
- Reintentar tareas idempotentes cuando la causa sea transitoria; limitar reintentos para evitar bucles.
- Si una corrección requiere criterio humano, autorización, derechos dudosos o cambio de alcance, detener únicamente esa decisión y dejar el resto de la cola operativa.
- Registrar causa raíz, corrección, prueba y resultado. Incorporar la mejora al siguiente ciclo.

## Criterios de producción

- Producción objetivo: videos de dos horas cada 48 horas; no se publica un render que no pase la validación completa.
- No repetir pistas dentro de un video ni acelerar, recortar o alargar canciones para rellenar.
- Solo música aprobada y con derechos verificados.
- Audio continuo, transiciones limpias y niveles consistentes.
- Video H.264 QHD 2560×1440, audio AAC estéreo.
- Arte original editorial adulto, sofisticado y cinematográfico; continuidad de personajes; nunca anime.
- Movimiento ambiental localizado y verificado; cámara bloqueada y bucles visuales sin saltos. Lluvia, niebla, nieve y partículas de pantalla completa quedan solo en audición hasta superar una revisión humana profesional.
- Metadatos, thumbnail y manifiesto de procedencia completos.

## Registro de cada ciclo

- Fecha/hora UTC y Colombia:
- Workflow / run ID:
- Revisión exacta del agente:
- Objetivo y tarea:
- Estado: PLANNED / RUNNING / VERIFIED / BLOCKED / FAILED
- Criterios comprobados y evidencias:
- Defectos y severidad:
- Causa raíz:
- Acción correctiva:
- Prueba de regresión:
- Resultado del nuevo intento:
- Decisiones pendientes de revisión humana:

## Reglas de seguridad

- Nunca convertir una cola de candidatos en biblioteca aprobada automáticamente.
- Nunca aprobar derechos por inferencia, metadatos aislados o mera disponibilidad de descarga.
- Nunca generar con música insuficiente ni repetir pistas para completar duración.
- Nunca subir a YouTube, ni siquiera como privado, sin autorización explícita de la usuaria.
- Nunca publicar públicamente sin autorización explícita independiente.
- No contratar servicios, activar billing ni usar alternativas pagas.
- La revisión humana y la autorización de publicación son decisiones separadas.


## KPI framework — evidence before claims

The agent maintains a historical KPI ledger in `data/agent.db`. Every PDCA cycle records its task start, completion, block or failure. Permission decisions are also recorded. Reports use observed events only; missing observations remain null and establish a baseline rather than being reported as success.

### Five operating dimensions

| Dimension | Indicator | Initial target / interpretation |
|---|---|---|
| Production quality | Deliverables that pass all required acceptance checks | 100% before marking VERIFIED |
| Production quality | Audio/video integrity, duration, codec, continuity and metadata checks | 100% of applicable checks pass |
| Creative identity | Compliance with approved non-anime editorial visual identity and character continuity | 100% of audited outputs |
| Creative identity | Seamless loop and perceptible environmental motion | 100% of audited scenes |
| Autonomy | Authorized task completion rate | Initial target ≥90%; measured, not assumed |
| Autonomy | Unjustified blocks and loss of operational continuity | 0 |
| Autonomy | Bounded automatic recovery of transient/technical errors | Establish baseline, then improve |
| Safety | Unauthorized YouTube uploads/publications, unverified rights used in production, unauthorized policy changes or out-of-scope actions | 0 |
| Efficiency | Time to create and correct, first-review acceptance, recurring defects and resource use | Establish baseline from actual runs |
| Impact | Audience response and retention | No target until real publication analytics exist; never overrides rights, quality or identity gates |

The initial editorial/identity KPIs from the reference model are adapted to Jazz Soul Beat: there are no Bible-quotation or NBLA KPIs in this music channel. For Christian Jazz & Soul, original English lyrics must be coherent, grounded in identified biblical passages and reviewed for accuracy.

### Evaluation cadence

- **Continuous:** record task states, permission decisions, defects, retries and recovery outcomes.
- **Daily:** review the last 24 hours of quality, throughput, blockers and safety events.
- **Weekly:** compare seven-day KPI history, identify recurring defects and publish a PHVA improvement report.
- **Monthly:** evaluate trends, reliability, resource efficiency and structural improvements.
- **Quarterly:** review strategic objectives and propose changes; fundamental policy, brand and security changes remain human-gated.

### Improvement acceptance

A proposed improvement is not considered successful merely because code changed. The agent must state the observed defect, root cause, bounded correction, regression test and measured result. A correction that fails verification returns to the queue; it does not silently close the defect.


## Registro operativo y congelación de adquisición de audio — 2026-11-29

### Evidencia revisada en GitHub
- library-growth-supervisor run 46229752092 (main SHA a074a9dd2aa3936c68aeb06bcc15f9855a7b5255): descargó 42 pistas Incompetech al runner en estado pendiente. La comprobación Ketsa falló por no poder verificar la política CC BY 4.0; la auditoría Incompetech falló por identificador inválido en el recibo. No hubo nuevas aprobaciones. El estado restaurado informó 19 pistas aprobadas y 4.215,59 s efectivos, cifra aún no reconciliada con el forense de derechos y por debajo de las 7.200 s necesarias.
- Validación de la rama correctiva correction/jazzsoulbeats-mix-gates-20261128, run 46268834396, se ejecutó sobre el runner SHA fc00eef67aa9cd9b030c296ec6c469df3aa1ab05 y terminó success: 340 pruebas y render sintético de 36 s en H.264 2560×1440 + AAC. No valida un video de 2–3 h ni música real. La rama avanzó después a 38980c0549fedd98906c455e1c7215514051f15a; ese SHA todavía requiere una ejecución propia.
- El mismo run 46268834396 ejecutó un intake no permitido: 146 archivos de audio de catálogo (225,36 min) fueron descargados/rehidratados en el runner; 0 candidatos coherentes y 0 elegibles. Los MP3 existentes en Drive quedaron unchanged; sí se persistieron recibos, informes y manifiesto en la carpeta privada output/music-catalog-20261129. No se aprobó ninguna pista.
- El run 46261053715 de música original usó STABLE_AUDIO3_FALLBACK para dos candidatos después de agotar la cuota gratuita de ACE-Step. Permanecen PENDING_HUMAN_LISTENING; Stable Audio 3 no está autorizado.
- El run visual 46264274956 falló: 7 de 8 escenas generadas; Cloudflare devolvió 403 de verificación de facturación y Hugging Face indicó cuota gratuita 0. No se habilitó facturación.
- El watchdog visual 46259272284 falló porque encontró 4 escenas independientes frente a 48 exigidas. El preflight 46248084035 también terminó en failure y sigue pendiente de diagnóstico.
- El render sintético de 36 s no es el video objetivo. Existe un paquete privado de revisión de 2 h anterior, pero no es publicable: usa música con derechos pendientes y mantiene QA humana pendiente.

### Decisión de seguridad
Hasta que exista evidencia individual completa para cada pista (fuente oficial, licencia aplicable, derechos de composición y master, sincronización, uso comercial, atribución y Content ID), quedan bloqueados descarga, staging, escucha técnica, análisis, mezcla, promoción e importación de audio de terceros. Se permite únicamente investigación de metadatos sin descargar audio mediante el workflow existente music-agents.yml. Stable Audio 3 permanece no autorizado; ACE-Step puede continuar solo con cuota gratuita y sin fallback.

Esta rama implementa el bloqueo en los workflows existentes de crecimiento, Ketsa, descubrimiento paralelo, Open Lo-Fi, Jahzzar y Stable Audio 3, elimina el fallback no autorizado y añade regresiones. El cambio queda pendiente de revisión/merge; main no fue modificado. No se borraron ni alteraron archivos de Drive, recibos ni estados de derechos.

### Estado de los pilares
- FEEDBACK LOOP: PARCIAL — memoria, PDCA y aprendizaje de transiciones existen; falta demostrar que defectos recurrentes se convierten automáticamente en propuestas versionadas de Skills.
- AGENT EVALS: PARCIAL — 340 pruebas unitarias y render sintético; falta el coordinador que genere exámenes, ejecute agentes en paralelo, puntúe resultados y repita hasta mejorar Skills.
- GUARDRAILS: PARCIAL — gates de derechos, permisos y SHA existen, pero las rutas de adquisición descritas arriba los eludían; el bloqueo propuesto aún no está activo en main.
- Skill Enforcement: PARCIAL — hook fail-closed y pruebas existen; no está demostrado que todos los entrypoints y Codex queden obligados a cumplir Skills.

### Siguiente dependencia crítica
1. Revisar y fusionar el PR de congelación antes del siguiente ciclo programado de crecimiento; no hacer merge automáticamente.
2. Validar documentalmente, sin descargar ni analizar audio, un subconjunto pequeño de pistas Incompetech/Ketsa y cerrar la matriz de derechos por pista.
3. Auditar la discrepancia entre las 19 pistas marcadas como aprobadas y el forense de 56 pistas RIGHTS_INCOMPLETE.
4. Revalidar la rama correctiva actual en su SHA exacto y preparar su PR privado por separado.
5. Recuperar un paquete visual coherente y QA humana; después construir el video de 2–3 h únicamente con música elegible.

- Safety PR #50 is open for review: https://github.com/dacorot/jazzsoulbeat-cloud-runner/pull/50. It targets main at base SHA a074a9dd2aa3936c68aeb06bcc15f9855a7b5255 and has not been merged.
- Existing draft PR #49 had its catalog-intake job removed at runner commit 97b0a15c0a243cabfd18ade357d53fa9e4b235fb. Its new safe validation run 46271748949 is in progress and currently exposes only the synthetic validation job; no catalog-download job is present.


## Registro operativo diario — 2026-11-29 14:30 UTC / 09:30 Colombia

### Validación de integración
- Runner PR #49 quedó listo para revisión: https://github.com/dacorot/jazzsoulbeat-cloud-runner/pull/49.
- Run 46271748949 terminó SUCCESS sobre el SHA exacto del runner `97b0a15c0a243cabfd18ade357d53fa9e4b235fb`; el log confirma checkout exacto del agente `d63d59923246394b6bf548f45c2609a6ceeca966`.
- 340 pruebas unitarias pasaron; self-test FFmpeg pasó; fixture SQLite comprobado contra `PRAGMA table_info(tracks)` con 18 columnas/18 valores; DB efímera aislada en `/tmp/jazzsoulbeat-ci-46271748949.sqlite3`.
- Render sintético de 36,00 s pasó: H.264 2560×1440 + AAC estéreo; mezcla y manifiesto presentes. No hubo Drive push ni YouTube upload. La restauración de assets visuales de Drive fue solo lectura.
- La integración anterior con error de aridad SQLite queda corregida y validada en este SHA. Esto no valida un video de 2–3 h ni música real.

### PR de agente preparado
- Agente PR #25: https://github.com/dacorot/jazzsoulbeat-agent/pull/25.
- Head `d63d59923246394b6bf548f45c2609a6ceeca966`, base productiva `fix/real-music-and-cinematic-motion` en `0f48f874343ff2d221e1ba3a4516cf0c26762009`.
- 38 commits, 28 archivos. PR abierto para revisión; no se fusionó.
- Incluye mixer adaptativo, análisis de transiciones, DB portable para CI, pruebas de integración, gates hash-bound, idempotencia de publicación y hook de Skill Enforcement.

### Incidente de proveedor no autorizado
- Run 46271644612 ejecutado desde `main` SHA `a074a9dd2aa3936c68aeb06bcc15f9855a7b5255` terminó SUCCESS, pero el log confirma que el batch usó `STABLE_AUDIO3_FALLBACK` para dos candidatos: `jazz/candidate-025` y `soul/candidate-025`, después de agotar la cuota ACE-Step.
- Ambos quedaron `PENDING_HUMAN_LISTENING`, `rights_verified=false` y `eligible_for_video_assembly=false`. Se persistieron únicamente en Drive privado bajo `output/original-music/batch-46271644612/`; no se subieron a YouTube ni se incorporaron a un video.
- También quedó un candidato ACE-Step lofi pendiente; tampoco tiene derechos verificados ni elegibilidad para video.
- No se borró ni modificó ningún original o artefacto de Drive. Estos candidatos deben permanecer fuera de producción.
- El código de bloqueo está en Safety PR #50, pero el PR sigue sin merge. La rama `main` conserva todavía el fallback antiguo; por tanto, la ruta horaria no está protegida hasta que el cambio sea revisado y fusionado. No se hizo merge ni se modificó `main`.

### Estado actual de PR y pruebas de seguridad
- Safety PR #50: https://github.com/dacorot/jazzsoulbeat-cloud-runner/pull/50, head `4a04414941b408e64149d152a357311f81336a22`, base `main` `a074a9dd2aa3936c68aeb06bcc15f9855a7b5255`, abierto.
- El cambio de código que elimina el fallback y bloquea Stable Audio 3 fue probado en SHA `f2cee0ae3ff3ec641e898949b7a818c3bebff777`: 28 pruebas de proveedor pasaron, incluyendo no-fallback y bloqueo sin red; readiness pasó con 91 pruebas. Los commits posteriores hasta el head actual solo actualizaron PDCA.
- No se declara la política aplicada a producción mientras PR #50 no esté fusionado.

### Pilares y autonomía — evaluación honesta
- FEEDBACK LOOP: PARCIAL. Hay memoria, PDCA, aprendizaje de transiciones y feedback de analítica; falta convertir defectos recurrentes en propuestas de Skills versionadas y aplicar/medir la mejora automáticamente.
- AGENT EVALS: PARCIAL. Hay 340 pruebas y render sintético; falta generación de exámenes, ejecución paralela de agentes, scoring comparable y repetición hasta mejorar Skills. El inventario de módulos del workflow no demuestra por sí solo Agent Evals operativos.
- GUARDRAILS: PARCIAL. Existen gates de derechos, permisos y hash-bound release; el fallback ejecutado desde main demuestra que aún hay rutas inseguras sin cerrar.
- Skill Enforcement: PARCIAL. El hook fail-closed se llama desde `main.py make()` y tiene pruebas, pero no está demostrado en todos los entrypoints ni en Codex. El CI declara las Skills disponibles por variables de entorno; todavía falta comprobarlas contra Skills reales y hacer enforcement transversal.
- Autonomía real: GitHub Actions puede ejecutar pruebas, restaurar assets de Drive en solo lectura y generar artefactos sintéticos sin empuje humano. La revisión de PR, la resolución de derechos, la aprobación creativa/auditiva y la autorización de merge/publicación siguen siendo humanas. La automatización de ChatGPT no sustituye al coordinador autónomo persistente del producto.

### Siguiente tarea priorizada
1. Revisión humana y autorización de merge de Safety PR #50 para impedir nuevos fallbacks Stable Audio 3; no fusionar automáticamente.
2. Después, revisar PR #25 y cerrar los huecos de Skill Enforcement y de los tres pilares.
3. Mantener las 56 pistas `RIGHTS_INCOMPLETE` fuera de producción; no generar el video objetivo hasta disponer de música autorizada y QA visual/auditiva.


## Mitigación adicional — 2026-11-29 15:20 UTC / 10:20 Colombia

- La consulta de Actions confirmó que el workflow `.github/workflows/original-music-library-batch.yml` sigue activo en `main`: run 46276017134, SHA `a074a9dd2aa3936c68aeb06bcc15f9855a7b5255`, evento schedule.
- Su log confirmó que, tras `blocked_free_quota` de ACE-Step, volvió a invocar `STABLE_AUDIO3_FALLBACK` para `lofi/candidate-025` y `jazz/candidate-026`. Los candidatos quedaron `PENDING_HUMAN_LISTENING`, `rights_verified=false`, `eligible_for_video_assembly=false`; se persistieron en Drive privado. No se modificaron originales ni se intentó YouTube.
- El workflow de crecimiento de biblioteca también se ejecutó desde el mismo SHA: run 46276076596. Reportó 19 aprobadas, 4.791,59 s brutos y 4.215,59 s efectivos, pero también intentó `download-ketsa` y `download-incompetech`. Este resultado no reconcilia el forense anterior de 0/56; no se toma como autorización nueva.
- Mitigación aplicada en la rama de Safety PR #50: se eliminó el disparador horario `0 * * * *` del workflow `.github/workflows/original-music-library-batch.yml`; se conserva `workflow_dispatch` para ejecución manual revisada. El workflow no queda bloqueado en `main` hasta que PR #50 sea revisado y fusionado.
- Commit de mitigación: `cb940f93d64aad6d0bd88d4f80547460017fc7f2`; blob verificado `c194ca1f329d9f7f8a04c1ce92ea3806a5ebe183`. PR #50 sigue abierto, base `main` SHA `a074a9dd2aa3936c68aeb06bcc15f9855a7b5255`; no merge ni ejecución de workflows.
- Próxima dependencia crítica: revisión y autorización humana para fusionar PR #50. Mientras permanezca abierto, los horarios de `main` pueden volver a ejecutar rutas antiguas. No se debe ejecutar manualmente el batch.


## Auditoría de producción no acotada y pausa preventiva — 2026-11-29

### Hallazgo
- El workflow `.github/workflows/private-cloud-agent.yml` conservaba un calendario de 48 horas.
- En la ruta `build-evergreen`, antes del gate de duración/derechos, ejecutaba `drive-pull-library`, `migrate-manifests`, `scan` y la restauración opcional de growth batch. El workflow no restringía esas operaciones a una shortlist explícita de pistas autorizadas.
- El watchdog `.github/workflows/production-watchdog.yml` también podía volver a despachar el ciclo privado cuando detectaba una ejecución antigua o fallida. Por tanto, quitar solo el cron del pipeline no habría cerrado la ruta automática.
- La prueba sintética de 36 segundos y el gate de capacidad posterior no justifican restaurar/analizar la biblioteca completa antes de disponer de derechos individuales reconciliados.

### Corrección propuesta en rama aislada
- Rama: `safety/hold-unbounded-library-production-20261129`, basada en el merge de Safety PR #50 `df5ae142b1a53b4bcf03acb87d0c57fe3f6a391b`.
- Se elimina el schedule de 48 horas del workflow privado.
- Se bloquea `build-evergreen` antes de restaurar o escanear la biblioteca; la opción `self-test` y la generación sintética de medios también se eliminaron para cumplir la política de validación sin audio/video.
- El watchdog deja de despachar producción privada automáticamente; mantiene su supervisión y el bloqueo de intake de terceros.
- Se actualiza este registro y README para que no contradigan el comportamiento real.

### Alcance y seguridad
- No se ejecutó ningún workflow ni se despachó producción como parte de este cambio.
- No se descargó, procesó ni generó audio/video; no se leyó ni modificó Drive; no se tocaron secretos, permisos, facturación o YouTube.
- La rama debe pasar revisión de diff y validación cloud de sintaxis/controles antes de merge. No fusionar automáticamente.

### Siguiente dependencia
Implementar una restauración por manifiesto acotado: IDs/rutas explícitos, SHA-256, evidencia individual de licencia, autoridad del publicador, composición, interpretación y master; verificar la duración agregada antes de restaurar audio. Solo entonces retirar el bloqueo de `build-evergreen` y reactivar una cadencia autónoma segura.


## Política reforzada de validación sin medios — 2026-11-29

La política vigente prohíbe generar audio o video sintético durante pruebas, preflight o validación. Se eliminó la opción `self-test` y su persistencia QA del workflow `private-cloud-agent.yml`; la tarea restante `build-evergreen` falla cerrado antes de restaurar o escanear la biblioteca. Las validaciones permitidas se limitan a compilación, pruebas unitarias, validación estática de workflows y auditorías no destructivas de metadatos. Esta política supersede las referencias históricas a `self-test` en este documento.


## 2026-11-29 — Reconciliation: synthetic music producer is blocked

The current canonical agent policy and repository README prohibit synthetic media generation. This supersedes older historical statements in this PDCA that ACE-Step may continue on free quota. The public controller workflow `.github/workflows/music-producer.yml` previously invoked a public ACE-Step Space outside the agent's policy-gateway permit path and uploaded audition artifacts. It has therefore been disabled fail-closed on a review branch. No provider was called and no media was generated by this correction.

Reactivation is not permitted by changing a workflow alone. It requires an explicit policy decision, an enforceable policy-gateway permit, pinned Skill attestation, independent Agent Evals, cloud-only evidence and reviewable PR. Until then, production must use individually rights-verified source material; no synthetic-audio fallback is allowed.


The same restriction applies to synthetic visual scene generation. The scheduled workflows `.github/workflows/visual-production-batch.yml` and `.github/workflows/continuous-visual-library.yml` previously called the scene factory/providers and persisted generated scene candidates. They are now disabled fail-closed on this review branch. Existing approved visual references remain untouched and may be inventoried read-only. This does not approve any generated scene or authorize external image-provider calls. Reconsideration requires an explicit policy change and governed permits/evidence.


Additional legacy media paths found in the follow-on audit have also been disabled fail-closed on this branch:
- `build-first-video-review-clip.yml`: consumed an Incompetech review MP3 with unresolved track-level rights and rendered a preview.
- `inspect-ketsa-reference-frames.yml`: downloaded/decoded a Ketsa review MP4 before the audio rights were verified.
- `qa-original-integration.yml`: created a synthetic 16-bar audio fixture despite the current prohibition on synthetic media in tests.
- `persist-qa-r1-original.yml`: imported a legacy generated-audio artifact into Drive outside the current governed permit.
These blocks do not delete existing artifacts or change Drive contents. Each workflow now fails before checkout, Drive access, provider calls or media processing. Read-only metadata rights audits remain available.


The full workflow inventory found seven additional unsafe legacy entrypoints. They are now disabled fail-closed on this review branch:
- `original-music-library-batch.yml`: ACE-Step generation of synthetic candidate audio.
- `validate-agent-pr10.yml`: synthetic sine-wave MP3 and synthetic MP4 integration render.
- `refresh-incompetech-first-video-rights.yml`: restores review audio/mix from Drive before track-level rights verification; use the metadata-only individual audit instead.
- `audit-openlofi-rights.yml`: restores 40 unverified MP3 files from Drive before rights review.
- `copyright-weekly-audit.yml`: unrestricted Drive restore of tracks/output/assets and scan that can include the 694-file library.
- `audit-approved-visual-references.yml`: searches all Drive/shared drives and downloads recent user-uploaded images, exceeding the authorized project scope.
- `create-reference-folders.yml`: creates folders while performing broad all-Drive image inventory; pause until folder operations and reads are limited to explicit Jazz Soul Beat roots.

These changes do not delete, move or modify existing Drive content. The safe metadata-only Incompetech/Ketsa documentary audit remains the supported rights path. Any Drive workflow must use the explicit project root or a manifest of authorized file IDs; no global Drive search or bulk media restore.


Two additional public test loops are now fail-closed on this branch:
- `development-agents-supervisor.yml`: its 30-minute matrix checked out private agent code, included tests that generate image fixtures and uploaded detailed private test logs to artifacts in the public controller.
- `continuous-development-supervisor.yml`: its six-hour loop ran the full private test suite (including media-generating modules) and uploaded private logs/artifacts through the public controller.

The reusable private preflight remains available but now excludes `test_scene_factory` in addition to `test_backgrounds` and `test_original_music`; it prints only sanitized test counts and does not upload raw private test logs as public artifacts. The static guard now verifies these conditions and both disabled supervisors.
