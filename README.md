# Jazz Soul Beat Cloud Runner

Controlador cloud de GitHub Actions para ejecutar el agente privado `dacorot/jazzsoulbeat-agent`. La biblioteca musical, la base de datos, los artefactos de producción y el estado privado permanecen en Google Drive o en el repositorio privado correspondiente.

## Política operativa y de seguridad

- El objetivo de producción es un video profesional de 2–3 horas, con música calmada y continuidad de ritmo, mezcla y transiciones.
- No se procesa la biblioteca completa de 694 pistas para buscar elegibilidad. Solo se incorporarán pistas incluidas en un manifiesto acotado y con evidencia individual de derechos.
- Incompetech y Ketsa son fuentes preferidas, no fuentes preaprobadas. Cada pista requiere verificar licencia, autoridad del publicador y derechos de composición, interpretación y master.
- Ningún test, preflight o validación debe generar audio o video sintético. Las pruebas permitidas son compilación, pruebas unitarias, validaciones estáticas y auditorías no destructivas de metadatos.
- Los originales de Drive no se modifican ni eliminan como parte de la validación.
- YouTube permanece privado. La publicación pública no forma parte de estos workflows y exige aprobación humana separada vinculada al SHA-256 del artefacto exacto.
- No se leen ni imprimen secretos. No se activan pagos, runners de pago ni servicios externos de pago.

## Estado de la rama de seguridad

Esta sección describe el comportamiento propuesto en la rama de este PR; no afirma que ya esté activo en `main`.

- Se elimina el schedule de 48 horas de `.github/workflows/private-cloud-agent.yml`.
- `build-evergreen` falla cerrado antes de restaurar, migrar o escanear la biblioteca, hasta que exista una restauración limitada a un manifiesto de pistas con derechos verificados individualmente.
- El watchdog deja de despachar `private-cloud-agent.yml`; conserva el ciclo separado `visual-production-batch.yml`, que genera escenas visuales originales y persiste sus artefactos privados. Ese ciclo visual no equivale a generar el video musical final.
- Se elimina la opción `self-test` y cualquier generación/persistencia de medios sintéticos desde el workflow privado.
- La integración solo debe considerarse completa después de revisar el diff y obtener validaciones cloud que no generen medios ni ejecuten producción.

Mientras este PR permanezca abierto, `main` conserva el comportamiento de workflows que ya contiene. No se debe interpretar esta rama como una protección ya desplegada.

## Validación cloud sin medios

El preflight debe limitarse a:

1. Compilar el código del agente.
2. Ejecutar pruebas unitarias que no creen audio ni video.
3. Verificar estáticamente los límites de seguridad del workflow.
4. Registrar estado de gobernanza y PDCA en Drive privado, sin persistir medios de QA.

El workflow de preflight tiene un schedule independiente. Su eliminación de medios depende de la integración del PR que modifica `.github/workflows/reusable-private-agent.yml`.

## Arquitectura de mejora continua

La evolución de Jazz Soul Beat debe incorporar de forma verificable cuatro capacidades:

- **Feedback Loop:** capturar resultados, fallos, métricas y acciones correctivas.
- **Agent Evals:** especificaciones de evaluación, ejecución independiente por varios agentes, puntuación reproducible y reevaluación.
- **Guardrails:** controles técnicos que bloqueen acciones no autorizadas y mantengan separados derechos, revisión creativa y publicación.
- **Skill Enforcement:** pruebas y controles que demuestren que cada Skill se cumple; una Skill documentada no se considera enforcement.

El coordinador debe definir el examen, los agentes deben evaluarse entre sí y un evaluador independiente debe puntuar evidencias. Un fallo bloquea el avance y exige corrección antes de repetir. Se distinguirá siempre entre diseñado, implementado, probado y efectivamente impuesto.

## Reanudación de producción

La pausa solo podrá levantarse cuando exista:

- Manifiesto pequeño y explícito de pistas autorizadas, con IDs y SHA-256.
- Evidencia individual y trazable de derechos para cada pista.
- Continuidad musical y duración efectiva suficiente para el video de 2–3 horas.
- Restauración cloud limitada al manifiesto, sin escanear la biblioteca completa.
- QA técnico y revisión auditiva humana del artefacto exacto.
- Subida privada únicamente después de superar todos los gates.

La revisión auditiva humana permanece pendiente hasta que el usuario escuche el resultado.
