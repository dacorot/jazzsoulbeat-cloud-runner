# Corrección del manifiesto staged — metadata-only

Fecha: 2026-11-30

## Builder identificado

El manifiesto defectuoso del run `46269889926` fue generado por el job `catalog` del workflow `.github/workflows/validate-agent-pr10.yml`, en el ref `correction/jazzsoulbeats-mix-gates-20261128`, SHA `38980c0549fedd98906c455e1c7215514051f15a`.

El bloque inline original recorría todo `output/music-catalog-20261129/audio`, añadía cualquier archivo a `audio_files`, calculaba SHA leyendo bytes y usaba `mutagen`. Por eso los dos receipts JSON se contaban como pistas.

## Corrección reusable

`scripts/catalog_manifest_builder.py` define el contrato corregido:

- allowlist estricta por extensión y MIME declarado;
- JSON, CSV, README, sidecars y extensiones desconocidas van a `metadata_receipts`;
- contradicciones extensión/MIME se rechazan;
- `audio_files` contiene únicamente formatos admitidos;
- duración y conteo se derivan solo de metadatos declarados;
- no abre, decodifica ni hashea audio;
- `audio_sha256_scope` queda explícitamente `NOT_CALCULATED_NO_AUDIO_BYTES_READ`;
- elegibilidad permanece en cero y producción bloqueada;
- la validación falla ante contaminación, conteo o suma de duración inconsistentes.

## Seguridad de ejecución

El workflow histórico no se ejecutó durante esta corrección. Su caller original todavía contiene la fase de intake oficial que descarga y procesa audio; por eso no se considera una ruta segura para esta validación. La integración de producción de ese workflow queda `BLOCKED` hasta migrar el caller completo al contrato metadata-only en una revisión separada y autorizada.

La validación cloud de esta rama usa únicamente `tests/test_catalog_manifest_builder.py` mediante `agent-readiness.yml`. No se accedió a Drive, YouTube, secretos ni audio.
