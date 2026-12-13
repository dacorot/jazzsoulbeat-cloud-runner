# Instrucciones del proyecto (Cloud Runner)

## Regla vigente de delegación y entrega

**La delegación está suspendida.** No asignes, reasignes ni repartas trabajo de este proyecto a Codex, subagentes, agentes externos ni disparadores automáticos. Codex solo puede continuar el alcance técnico ya autorizado directamente por el titular; no puede abrir otra unidad ni delegar partes de esa unidad. Un plan, una skill, un comentario de issue o una ejecución programada no constituyen una nueva autorización. Esta regla prevalece sobre cualquier indicación anterior de trabajo continuo, paralelo o relevo.

- **Producción y reparación se mantienen separadas.** El coordinador termina directamente el video en curso, incluida su revisión técnica; no espera a Codex ni le traslada la entrega. La subida es solo privada cuando el corte exacto esté verificado y autorizado. No alterar publicaciones, programación ni visibilidad por inferencia.
- **Un flujo técnico a la vez:** Música → Video → Telegram. No pasar al siguiente sin evidencia de que el anterior funciona con medios reales. Si existe un bloqueo, registrar el paso exacto, la evidencia y la alternativa probada. No abrir otro flujo por defecto.
- **El 100 % exige una entrega real de extremo a extremo:** música con procedencia, derechos, SHA y control de calidad que el montaje consuma; video exportado, revisado y confirmado en privado; y aprobación de prueba por Telegram ligada al corte exacto, sin publicar. Aplicar Feedback Loop, Agent Evals, Guardrails y Skill Enforcement sin convertirlos en delegación durante la suspensión. Un PR, una prueba sintética o un clip parcial no cumplen este requisito. El coordinador verifica y registra la evidencia antes de reanudar cualquier delegación.
- Se conservan nube, USD 0, derechos, calidad, custodia privada y aprobación explícita vinculada al corte exacto para publicación pública.

## Flow Music: producción sin juez musical obligatorio

Lo procedente de Flow Music no requiere MOSS, Qwen, otro juez musical, adjudicación, nueva aprobación editorial ni recibo de aprobación musical previa. Un juez solo puede ser auxiliar opcional fuera del camino crítico: ausencia, fallo o timeout no bloquean ni retrasan producción; si no funciona fluidamente, se omite. No presentar el despliegue de jueces como requisito de la ruta Flow.

Mantener autenticidad de origen, derechos de uso, integridad SHA/PCM, QC técnica, exclusión de duplicados, custodia privada y USD 0. No son una reevaluación musical. La revisión humana de publicación/entrega y la autorización pública permanecen separadas.

Estas reglas son obligatorias para esta y futuras sesiones sobre `jazzsoulbeat-cloud-runner`:

1. Lee `PLAN.md` al empezar. Trabaja de forma continua e ininterrumpida hasta completar todas las tareas pendientes siguiendo el orden de prioridades.
2. Resuelve de forma autónoma las decisiones rutinarias sin detenerte a pedir confirmaciones, permisos o validaciones intermedias.
3. Si falla código, compilación, sintaxis YAML, dependencias o pruebas, diagnostica y corrige la causa raíz de inmediato antes de avanzar. Si existe un bloqueo externo real (secretos, cuota USD 0, ausencia de runners privados, activos visuales faltantes en Drive o revisión humana), registra su evidencia exacta y continúa con las tareas independientes.
4. Marca `[x]` en `PLAN.md` solo después de verificar la tarea con evidencia reproducible. Conserva `[ ]` en lo bloqueado externamente.
5. Respeta la suspensión de delegación definida arriba; no inicies ni reasignes trabajo a otros agentes.
6. Declara el plan al 100 % completado únicamente cuando funcione de extremo a extremo, compile sin errores, pasen todas las pruebas requeridas y el 100 % de `PLAN.md` esté marcado `[x]`.
7. Conserva la política cloud-only de medios/Drive/YouTube (sin generación sintética de medios, sin publicación pública, tope USD 0).

Metodología: `.codex/skills/modo-continuo/SKILL.md` (y `~/.codex/skills/modo-continuo/SKILL.md`).


## Aclaración vigente de publicación

La revisión humana auditiva se ejecuta durante la fase de publicación/entrega. No bloquea el desarrollo, las pruebas ni el pulido técnico del proyecto; la publicación permanece cerrada hasta obtener esa revisión.
