# Jazz Soul Beat Cloud Runner

Controlador público mínimo para ejecutar el agente privado `dacorot/jazzsoulbeat-agent` en un runner efímero de GitHub Actions. El código de producción, la biblioteca musical, la base de datos y los videos permanecen en el repositorio privado o en el Google Drive privado de la propietaria.

## Estado operativo verificado

- El workflow `.github/workflows/private-cloud-agent.yml` está integrado en `main`: admite ejecución manual, marcador `PRIVATE_CLOUD_AGENT_START.md` y programación lunes/miércoles/viernes a las 06:00 de Colombia (11:00 UTC). En ejecución programada usa `build-evergreen` con gate estricto; si no hay música aprobada suficiente, termina sin render ni publicación.
- Usa `ubuntu-latest`, runner estándar en este repositorio público. No usa larger runners, servicios de pago ni facturación habilitada por este proyecto.
- Accede al repositorio privado con `PRIVATE_REPO_READ_TOKEN`, limitado a lectura.
- Restaura `tracks/`, `assets/visual-agents/`, `data/agent.db` y `output/` desde Google Drive; el flujo de producción solo recupera el audio de biblioteca aprobado y referenciado por manifiestos.
- La carga inicial de Drive y una recuperación independiente de los 96 objetos (316,051,164 bytes) se completaron y la comprobación de integridad SQLite devolvió `ok`.
- La ejecución cloud manual #3 terminó en `success` como validación histórica del pipeline inicial. Las validaciones posteriores están registradas en los informes de coordinación y en GitHub Actions; una prueba sintética exitosa no equivale a una producción musical final.
- La ejecución #3 fue `self-test`: **no** generó una mezcla musical de producción. `build-evergreen` estaba disponible pero se omitió; `build-original` no forma parte del formulario cloud actual.
- La biblioteca de terceros no tiene pistas con derechos comerciales completamente verificados; los candidatos en revisión permanecen pendientes.
- La ejecución `43541129670` generó un video QHD de revisión privada de 2 horas con ocho vistas de escena. Está marcado `PRIVATE_REVIEW_ONLY_NOT_APPROVED`: no se subió a YouTube y no es un master de publicación. El artefacto de GitHub se conserva 30 días.
- El paquete coordinado anterior registró 44 pistas de Incompetech descargadas para revisión, pero 0 derechos aprobados. El informe marca una discrepancia entre enlaces históricos CC BY 3.0 y las referencias actuales CC BY 4.0, además de dos créditos de terceros que requieren revisión.
- La biblioteca visual se controla por matriz estacional: primavera, verano, otoño e invierno, con cinco asignaciones de playlist y un mínimo de ocho familias de escena distintas. Hay cuatro candidatas estacionales nuevas y cuatro imágenes privadas previas válidas en revisión; ninguna se aprueba automáticamente y los duplicados de piano/estilo fotorealista permanecen fuera de la biblioteca válida.

## Tareas disponibles

| Tarea | Función |
|---|---|
| `self-test` | Genera un video sintético breve para comprobar el pipeline. |
| `build-evergreen` | Construye un video usando exclusivamente la biblioteca evergreen aprobada. Requiere pistas aprobadas suficientes. |

La generación original de audición está separada en `music-producer-stable-audio3.yml` para instrumentales jazz/soul de 3–6 minutos y `music-producer-diffrhythm2.yml` para Christian Jazz & Worship vocal. Ambos workflows son manuales, conservan el resultado como artefacto privado y no construyen todavía el video final. `music-producer.yml` permanece como diagnóstico manual heredado de ACE-Step y no es la ruta de producción activa. El comando `make-original` que aparece en algunas ramas del agente no está expuesto como tarea en este formulario cloud; no debe confundirse con una capacidad ya desplegada.

La duración configurada en el formulario manual está limitada a 1, 2 o 3 horas. La tarea estacional requiere un slug válido y una biblioteca estacional revisada.

## Validar una rama del agente

### Verificación local del controlador

El controlador cloud tiene un entorno de desarrollo separado del agente privado. Para preparar una copia local:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m unittest discover -s tests -v
```

FFmpeg y `ffprobe` también deben estar disponibles en `PATH` para ejecutar renders reales. Las pruebas de seguridad y aprobación usan mocks y no contactan Telegram, YouTube ni proveedores musicales.

El formulario manual incluye `agent_ref`, que permite seleccionar una rama o SHA del repositorio privado. Por defecto apunta a `fix/real-music-and-cinematic-motion`, la rama usada por el pipeline de revisión actual. Así se puede compilar y ejecutar la suite completa de pruebas contra otra rama de trabajo sin fusionarla primero. La referencia se valida antes del checkout.

Para una validación técnica sin generar producción, seleccionar:
- `task = self-test`
- `hours = 1` (no afecta a self-test)
- `agent_ref = feature/original-arrangement-development` (o el SHA exacto que se quiera probar)

La tarea `self-test` genera únicamente el video sintético de comprobación; no genera una mezcla musical de producción. Para probar generación musical original, usa el workflow separado `music-producer-diffrhythm2.yml`; su salida de aproximadamente 240 segundos requiere revisión y todavía no se integra con el render de video. Toda ejecución del agente privado sigue guardando el estado y los resultados en Drive privado.

## Seguridad y límites

- La automatización está separada por función: `discover-music-candidates.yml` ejecuta descubrimiento diario a las 11:00 Colombia (16:00 UTC); `private-cloud-agent.yml` intenta producción evergreen lunes, miércoles y viernes a las 06:00 Colombia (11:00 UTC), siempre sujeta al gate de derechos y duración; `private-agent-preflight.yml` valida cada seis horas. Otros workflows de investigación/revisión tienen sus propios horarios y límites. Son ejecuciones programadas en runners efímeros, no un proceso persistente 24/7.
- `music-producer-diffrhythm2.yml` solo se ejecuta manualmente; intenta generar una audición original de aproximadamente 240 segundos con el Space público DiffRhythm2 y falla sin recurrir a proveedores de pago si el servicio no responde. `music-producer.yml` es únicamente diagnóstico heredado de ACE-Step. Ninguno equivale todavía a producción musical autónoma de larga duración.
- `private-cloud-agent.yml` es manual y conserva el flujo de restauración/guardado en Drive. `parallel-production.yml` también queda manual: cada ejecución reúne auditoría de derechos, generación visual y render de varias horas, por lo que no debe dispararse por cada cambio de código.
- La ejecución automática no garantiza puntualidad: GitHub puede retrasar o descartar schedules con alta carga y desactiva schedules en repositorios públicos tras 60 días sin actividad.
- El workflow no recibe `YOUTUBE_TOKEN_JSON`, no ejecuta `--upload` y no publica videos. Los resultados se guardan únicamente en Google Drive privado.
- No se aprueban pistas automáticamente. La licencia comercial, autoridad del publicador y derechos de composición, interpretación y master requieren evidencia y revisión humana.
- No se deben guardar secretos, tokens, audios, bases de datos ni videos en este repositorio público.
- No activar pagos, runners grandes, suscripciones ni servicios externos de pago.
- Mantener `PRIVATE_REPO_READ_TOKEN` con permiso `Contents: Read-only` únicamente y proteger `DRIVE_TOKEN_JSON` como secreto.

## Ejecución manual

1. Abre [el workflow privado](https://github.com/dacorot/jazzsoulbeat-cloud-runner/actions/workflows/private-cloud-agent.yml).
2. Selecciona **Run workflow** en la rama `main`.
3. Elige la tarea y los parámetros que correspondan. Para validar una rama sin producir música, usa `self-test` y establece `agent_ref` a la rama de trabajo.
4. Revisa el resultado en la ejecución. No se realiza ninguna publicación en YouTube.

El runner es efímero: no conserva archivos después del trabajo. La continuidad depende de Google Drive y de los workflows programados/manuales. Esto ofrece ejecución por horarios, no un proceso 24/7 permanentemente activo. La producción se bloquea mientras no exista una hora completa de música aprobada con derechos verificados. Todos los workflows que escriben en la base SQLite o en la carpeta de estado de Drive comparten el mismo grupo de concurrencia; así se evita que dos ejecuciones sobrescriban estados mutuamente.
