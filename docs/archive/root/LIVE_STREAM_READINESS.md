# Transmisión en directo: estado y siguiente entrega

El workflow `live-readiness.yml` es un **planificador**, no un transmisor. El run
`48719191799` terminó correctamente al consultar la API y guardar un calendario
privado; no creó una emisión ni envió señal. No usar su `success` como prueba de
directo listo ni inferir que falta activar el canal.

## Qué falta

1. Fuente audiovisual privada por SHA, duración neta, QC y derechos para directo.
   Flow Music no requiere juez musical ni una aprobación editorial nueva.
2. Verificar los permisos de creación ya concedidos: la lectura no prueba
   escritura. YouTube exige `youtube` o `youtube.force-ssl` para crear emisiones
   y streams; no se inspeccionaron valores de tokens ni se ampliaron permisos.
3. Implementar creación/enlace idempotentes de una emisión **privada**, sin
   autoinicio público y con controles de identidad/privacidad.
4. Implementar transmisor RTMPS, protección de clave, monitor de salud,
   reconexión acotada, cierre y recibo privado de sesión.
5. Acreditar capacidad y coste USD 0 para toda la prueba. El primer objetivo es
   una sesión privada de 4 h; prever preparación/cierre y margen bajo las 6 h
   máximas por job hosted. Esto no es una solución 24/7.
6. Prueba sostenida de señal, recepción y reproducción, más revisión de entrega.
   El directo público requiere autorización explícita separada.

El cambio del agente #180 corrige el falso positivo `live_enabled=true` basado
solo en una consulta y añade diagnóstico del canal, errores sin datos privados y
presupuesto temporal. Sus tests no acreditan emisión real.

El cron permanece de planificación: no transmite, no crea emisiones y no sirve
para activar producción. No se descargan ni publican medios en esta auditoría.
