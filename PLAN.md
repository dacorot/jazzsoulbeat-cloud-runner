# Plan de ejecución · Jazz Soul Beat Cloud Runner

Base auditada: `dacorot/jazzsoulbeat-cloud-runner` (`main` en `b641928`), rama `codex/modo-continuo`.

## Auditoría inicial
- Compilación y tests base en `main`: 73/73 pruebas unitarias pasan; 56 archivos `.github/workflows/*.yml` válidos en YAML.
- Fallos detectados en Actions:
  - `Private agent preflight (no upload)` (`48146918286`): falla al inicio con `jobs: []` porque `reusable-private-agent.yml` declaraba `concurrency` de nivel raíz con el mismo grupo que el caller `private-agent-preflight.yml` desde `988b9a5`.
  - PR `#74` (`fix/ace-step-genre-signature-qc-20261130`): `scripts/music_audio_qc.py` tenía `SyntaxError` (líneas 93 y 111) y desfase de estados con `tests/test_music_producer.py` y `tests/test_agent_readiness.py`.
  - `Autonomous project watchdog` (`48155070530`): falla en `Audit visual contract` por insuficiencia de activos en Drive (`VisualContractError: Production requires 48 independent scenes; found 4.`).

## Tareas por prioridad
- [x] **1.** Corregir `.github/workflows/reusable-private-agent.yml` removiendo `concurrency` de nivel raíz en `workflow_call` para que el caller (`private-agent-preflight.yml`) conserve el lock `jazz-soul-beat-shared-private-drive-state`.
- [x] **2.** Crear `tests/test_workflow_contracts.py` validando YAML de los 56 workflows y la regla de `concurrency` en `workflow_call`.
- [x] **3.** Integrar limpiamente desde PR #74: `GENRE_SIGNATURES` completas en `scripts/music_briefs.py`, verificación `ebur128` (LUFS y true peak) + rechazo de `genre_signature` en blanco en `scripts/music_audio_qc.py`, y `predict_with_free_capacity_retry` en `scripts/music_producer_agent.py` + `tests/test_music_producer_retry.py`, manteniendo compatibilidad con `PENDING_HUMAN_LISTENING`.
- [x] **4.** Verificar `python3 -m compileall -q .` y suite completa: **81/81** pruebas pasan (`FAIL=0, ERR=0, SKIP=0`).
- [ ] **5.** Push/PR a `main` y re-ejecución cloud de `Private agent preflight (no upload)` (requiere acceso de escritura/decisión de merge en GitHub del propietario).
- [ ] **6.** Provisión de 48 escenas independientes en Drive (o ajuste aprobado del contrato visual) para desbloquear `Autonomous project watchdog`.
