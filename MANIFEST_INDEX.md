# Jazz Soul Beat — índice de manifiestos

Este es el punto de entrada para recuperar los manifiestos después de un
apagado o una nueva conversación.

## Manifiestos principales

| Archivo | Función | Estado relevante |
|---|---|---|
| `music-production/approval_ledger.json` | Registro hash-bound de decisiones automáticas de calidad musical y decisiones autorizadas de derechos/video. | Fuente de verdad de aprobaciones; no editar a mano. |
| `music-production/generated/video-01-autumn-coffee.private-upload-approval.json` | Autoriza la subida privada de un MP4 exacto. | Actualmente corresponde al hash de `private-review`, no al `crossfade-review`. |
| `music-production/generated/video-01-autumn-coffee.metadata.json` | Título, descripción, playlist y perfil visual. | La descripción actual no contiene el tracklist completo. |
| `music-production/visual-review/*.review.json` | QA técnico de videos de revisión. | No equivale por sí solo a autorización de publicación. |
| `music-production/STABLE_AUDIO3_RIGHTS_REVIEW.json` | Revisión de derechos de los masters Stable Audio 3. | Aplica a esos masters, no automáticamente al audio Incompetech del crossfade. |
| `../jazzsoulbeat-agent-master/tracks/review/ci-run-44165388139/rights-audit.json` | Auditoría de candidatos Incompetech descargados para revisión. | Las pistas del crossfade siguen `rights_verified: false` / `REVIEW_REQUIRED`. |
| `../jazzsoulbeat-agent-master/tracks/review/ci-run-44165388139/audio-review/review-download-manifest.json` | Identidad, artista, licencia, fuente y atribución candidata por pista. | Evidencia de revisión; no es aprobación legal. |

## Video actualizado

- `music-production/generated/jazz-soul-beat-video-01-autumn-coffee-crossfade-review.mp4`
- SHA-256: `2d42f45698356482b8ebe38052478ae6c711fce2ea3a836de9e8f51727c8bb01`
- Duración: 3600 segundos.
- El manifiesto de subida existente no coincide con este hash.

## Regla

No subir un video hasta que el agente genere metadata completa, el audio tenga
derechos verificados, la aprobación corresponda al SHA-256 exacto y el gate de
YouTube confirme privacidad `private`.

