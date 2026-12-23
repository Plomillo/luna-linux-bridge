# Objetivo persistente OpenCode + Qwen4: C05–C26

Continúa el plan contractual LOUKSNA desde el checkpoint vigente hasta C26, en orden y sin volver a pedir autorización para el alcance ya aprobado por el usuario.

Workspace contractual: `luna-linux-bridge-c05-c26`, rama `openhands/c05-c26-run`. Workspace técnico separado: `luna-linux-bridge-c05-source-fix`, rama `openhands/c05-source-fix`, checkpoint `af12fc0f83c310286e8e06b4232ef8c68e8838ec`.

Lee `Louksna.md`, `PROTODEFINITIVO.txt` y los registros contractuales. El estado real es COUNTER 4/26; C01–C04 PASS; C05 IN_PROGRESS; CP-C05: 14 PASS, 2 BLOCKED, 984 NOT_RUN. La cola y tareas persistentes están vacías. Conserva el registro histórico de aprobación pendiente y añade un registro nuevo de la autorización actual del usuario.

C05 contiene 1.000 casos contractuales. Reconcilia los 521 planes normales ejecutables, 479 bloqueados y 16 candidatos de intérprete del workspace técnico con esos 1.000 IDs. No confundas planificación con ejecución. El checkpoint técnico tiene 252 pruebas aprobadas y certificación NOT_PASSED; no lo conviertas en PASS de población.

Implementa una cola persistente C05–C26 con dependencias, IDs estables, reanudación idempotente, checkpoints por caso/lote, hashes, logs, procedencia y auditoría. Ejecuta C05 caso por caso; no avances a C06 hasta cumplir y validar independientemente todos los criterios de C05. Después continúa C06, C07…C26 estrictamente en orden. G23 y G24 son obligatorios.

Usa solo OpenCode con Qwen4 local, una sesión y una inferencia a la vez. No uses subagentes ni otros modelos. Continúa automáticamente mientras no exista un bloqueo real. Ante un bloqueo, registra evidencia y detente sin saltar la condición. No declares PASS ni certificación sin artefactos verificables y validación independiente.

## Contrato de continuidad persistente

Crea en la raíz del workspace `C05_C26_EXECUTION_STATE.json` y `C05_C26_TASK_QUEUE.jsonl`. El estado debe registrar `status` (active, blocked o completed), condición actual, última condición completada, siguiente caso, checkpoint, fecha de progreso, evidencias y hashes. Actualízalo después de cada caso/lote y conserva el historial append-only. `completed` solo cuando C26 y G23/G24 tengan evidencia y validación independiente; `blocked` debe incluir causa y evidencia exacta.

## Actualización de ejecución (2026-12-23)

El modelo operativo real de esta ejecución es OpenCode CLI 2.6.7 con `opencode/deepseek-v4.1-flash-free`; la mención previa a Qwen4 queda superada por la instrucción posterior del usuario. No se usan subagentes ni otros modelos. Se preserva el historial de autorización y se añade esta constancia.

Estado verificado al reanudar: rama `openhands/c05-c26-run`, HEAD `94c589fe`, COUNTER 4/26, CP-C05 con 14 PASS / 2 BLOCKED / 984 NOT_RUN. Los dos BLOCKED históricos son `MGL5-INF-0009` y `MGL5-INF-0016`. La reconciliación de los 1.000 IDs con el snapshot técnico `af12fc0f` confirma 521 planes ejecutables y 479 casos sin plan normal/controles (bloqueados); 16 candidatos de intérprete están dentro de los 521 planes. La planificación no equivale a ejecución y C05 continúa IN_PROGRESS.

Los artefactos de reconciliación, el diario append-only, la cola y la ejecución local en modo `LOCAL_SUBPROCESS_TEST_ONLY` están bajo `missions/LOUKSNA_METAGENTE_FIRST_20261123/C05_RUN_20261223/`. Cualquier evidencia local declara `sandbox=false` y no se presenta como evidencia Docker ni como certificación C05.
