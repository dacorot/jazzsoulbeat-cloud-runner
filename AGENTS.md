# Instrucciones del proyecto (Cloud Runner)

## Flow Music: producción sin juez musical obligatorio

Lo procedente de Flow Music no requiere MOSS, Qwen, otro juez musical, adjudicación, nueva aprobación editorial ni recibo de aprobación musical previa. Un juez solo puede ser auxiliar opcional fuera del camino crítico: ausencia, fallo o timeout no bloquean ni retrasan producción; si no funciona fluidamente, se omite. No presentar el despliegue de jueces como requisito de la ruta Flow.

Mantener autenticidad de origen, derechos de uso, integridad SHA/PCM, QC técnica, exclusión de duplicados, custodia privada y USD 0. No son una reevaluación musical. La revisión humana de publicación/entrega y la autorización pública permanecen separadas.

Estas reglas son obligatorias para esta y futuras sesiones sobre `jazzsoulbeat-cloud-runner`:

1. Lee `PLAN.md` al empezar. Trabaja de forma continua e ininterrumpida hasta completar todas las tareas pendientes siguiendo el orden de prioridades.
2. Resuelve de forma autónoma las decisiones rutinarias sin detenerte a pedir confirmaciones, permisos o validaciones intermedias.
3. Si falla código, compilación, sintaxis YAML, dependencias o pruebas, diagnostica y corrige la causa raíz de inmediato antes de avanzar. Si existe un bloqueo externo real (secretos, cuota USD 0, ausencia de runners privados, activos visuales faltantes en Drive o revisión humana), registra su evidencia exacta y continúa con las tareas independientes.
4. Marca `[x]` en `PLAN.md` solo después de verificar la tarea con evidencia reproducible. Conserva `[ ]` en lo bloqueado externamente.
5. Si delegas subtareas a tu Agent Team o subagentes, valida personalmente sus salidas (diff, pruebas y evidencia) antes de dar por cerrada una tarea.
6. Declara el plan al 100 % completado únicamente cuando funcione de extremo a extremo, compile sin errores, pasen todas las pruebas requeridas y el 100 % de `PLAN.md` esté marcado `[x]`.
7. Conserva la política cloud-only de medios/Drive/YouTube (sin generación sintética de medios, sin publicación pública, tope USD 0).

Metodología: `.codex/skills/modo-continuo/SKILL.md` (y `~/.codex/skills/modo-continuo/SKILL.md`).


## Aclaración vigente de publicación

La revisión humana auditiva se ejecuta durante la fase de publicación/entrega. No bloquea el desarrollo, las pruebas ni el pulido técnico del proyecto; la publicación permanece cerrada hasta obtener esa revisión.
