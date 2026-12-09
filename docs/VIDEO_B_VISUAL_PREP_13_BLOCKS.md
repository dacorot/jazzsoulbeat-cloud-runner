# Video B — preparación visual sobre mezcla existente

Estado: preparado para consumir la mezcla privada existente de 28 pistas y su línea de tiempo de 13 bloques. Este documento no descarga, recorta, mezcla ni modifica audio.

## Fuentes y límites

- Fuente de audio: mezcla privada existente de 28 pistas; el máster y su línea de tiempo son la única fuente de duración.
- Fuente de procedencia: manifiesto privado de los 30 originales FLAC. Los 18 WAV de la segunda lista permanecen separados y no se incorporan aquí.
- No se usan MP3 de escucha como máster.
- No se inventan títulos, SHA, timestamps ni derechos en el repositorio. La reconciliación final debe leerlos desde custodia privada y conservarlos fuera de logs y artefactos públicos.

## Registro de procedencia a completar desde custodia

Para cada uno de los 30 originales, el consumidor debe enlazar:

`track_index → source_reference → source_sha256 → original_format=FLAC → pcm_derivation_receipt → derived_wav_sha256 (si existe) → rights_scope → destination=video-b-private → status`

Estados permitidos: `PENDING`, `VERIFIED_SOURCE`, `DERIVED_WAV_VERIFIED`, `BLOCKED_RIGHTS`, `BLOCKED_HASH`, `REJECTED`. Ningún estado de procedencia suma minutos ni autoriza el montaje por sí solo.

## Mapa visual de 13 bloques

La escena se asigna al intervalo ya existente en la línea de tiempo privada. Los nombres son identificadores de bloque, no títulos de pista.

| Bloque | Familia visual | Movimiento multicapa | Rótulo | Capítulo |
|---:|---|---|---|---|
| 01 | winter city window | nieve en primer plano / luces lejanas | título + `01/13` | inicio del bloque |
| 02 | snowy reading room | vapor / nieve exterior / lámpara | título + progreso | inicio del bloque |
| 03 | fireplace lounge | fuego / brasas / sombras | título + `03/13` | inicio del bloque |
| 04 | winter city window | parallax de ventana / bokeh | título + progreso | inicio del bloque |
| 05 | snowy reading room | páginas / polvo de luz / nieve | título + `05/13` | inicio del bloque |
| 06 | fireplace lounge | glow / humo / reflejos | título + progreso | inicio del bloque |
| 07 | winter city window | cristales / tránsito lejano / nieve | título + `07/13` | inicio del bloque |
| 08 | snowy reading room | cortina / vapor / luz cálida | título + progreso | inicio del bloque |
| 09 | fireplace lounge | fuego / sombras / partículas | título + `09/13` | inicio del bloque |
| 10 | winter city window | parallax de edificios / luces | título + progreso | inicio del bloque |
| 11 | snowy reading room | nieve / lámpara / páginas | título + `11/13` | inicio del bloque |
| 12 | fireplace lounge | brasas / humo / reflejo | título + progreso | inicio del bloque |
| 13 | winter city window | amanecer / nieve / bokeh final | título + `13/13` | inicio del bloque |

## Reglas de ensamblaje

1. El consumidor lee los inicios y finales de los 13 bloques desde la línea de tiempo privada; no los estima por número de pistas.
2. Cada bloque cambia composición, iluminación o profundidad; no se repite una imagen plana como video completo.
3. Rótulos y barra de progreso se derivan de la misma línea de tiempo y no alteran el audio.
4. Los capítulos se generan de esos mismos timestamps y se verifican contra el render.
5. El montaje queda en `PENDING` hasta que cada WAV tenga procedencia, derechos para `video-b-private`, QC y admisión válidos.

