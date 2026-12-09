# Video B — lista única de activación administrativa

Esta es la única lista que debe ejecutar el administrador del repositorio. No requiere comprar capacidad, modificar la facturación, cambiar permisos del Drive ni abrir audio.

## 1. Entorno privado

- [ ] Runner GitHub Actions privado, aislado y verificable, con etiqueta exacta `jsb-private-evaluator`.
- [ ] El runner permite `id-token: write`, `ffprobe` y Python con las dependencias fijadas del workflow.
- [ ] El runner tiene dos raíces privadas separadas y persistentes: staging de entrada y ledger de admisión; ambas con propietario del proceso, modo 0700/0600 y sin artefactos públicos.
- [ ] El job puede leer únicamente el paquete privado de Video B y escribir únicamente el ledger de admisión.

## 2. Identidad que firma la reserva

- [ ] Emisor de reservas del proveedor ya autorizado para este repositorio y workflow.
- [ ] La identidad del emisor verifica el token OIDC de GitHub: repositorio, workflow, checkout SHA, `run_id`, `run_attempt`, audiencia y vigencia.
- [ ] La reserva firmada incluye el SHA exacto del candidato, destino privado `video-b-private`, alcance de admisión y el identificador de la corrida.
- [ ] La firma usa la clave pública/issuer configurados fuera del repositorio; el job solo verifica, nunca fabrica, la reserva.

## 3. Acceso mínimo requerido

- [ ] Secreto de solo lectura para el paquete privado de custodia de Video B, limitado al inventario/manifiesto y a los 30 originales exactos.
- [ ] Variables/secretos de verificación del emisor: URL de reserva, issuer, audience y clave pública.
- [ ] Identidad separada para el ledger privado, con escritura atómica por SHA y sin acceso a originales, YouTube ni cambios de permisos.
- [ ] No se concede acceso administrativo general, `drive.readonly`, publicación de YouTube ni facturación.

## Criterio de cierre

El administrador solo debe marcar la lista completa cuando pueda demostrar una reserva firmada válida para un run real. El flujo debe seguir cerrado si falta cualquiera de los tres bloques. No abrir el WAV, no contar segundos y no ejecutar el lote antes de esa comprobación.

