# C05 SOURCE-HEAD VALIDATION CHECKPOINT — 2026-12-01

This checkpoint is append-only and binds the source validation to the exact PR #205 HEAD.

- Repository: Plomillo/luna-linux-bridge
- Source PR: #205 (open, draft; no merge)
- Source branch: work/c05-animal-inf0065-apk-inventory-20261128
- Exact source HEAD: 90ee586dab5662e699c6a6707ad155cea729acb8
- Source program: PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt
- Source blob SHA-1: c259b6bca37fdfc9711ffda07b3e388e3b9774ff
- Source SHA-256: f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf
- Source workflow run: 46573865888 (completed SUCCESS)
- Unit/adversarial job: 142392654755 (SUCCESS)
- Test result: 222 passed, 9 warnings; compileall and Ruff passed.
- Coverage artifact: 15452416068; SHA-256 sha256:92a562d16d23f41f9db5e00e565aa5eb84c75050f4c68c14f599253c03027d22
- Backlog artifact: 15452525671; SHA-256 sha256:3a29cbc58d864b494e1676cd3043b1b3d5938379381f2573df817826fd876749
- TEO dossier artifact: 15452366458; SHA-256 sha256:ccf1e5952bce57a8fd91ef2e6fb0736bba9fee3fc5d9d9af4168a219ab80b102

Verified source population:
- 1,000 unique case IDs, 20 domains × 50, no source census defect.
- 366 complete normal typed specifications with negative and boundary controls, ready-for-execution inventory.
- 634 cases without normal plan and controls. These remain mandatory members of the program; they are not excluded, not duplicates, and not optional.
- TEO: 50 source-bound dossiers compiled, 50 BLOCKED / NOT_RUN; no TEO execution or human review was performed.

This run validates the source branch and census only. It does NOT execute or certify the 1,000 C05 population, and it does not authorize candidate-only promotion. The next UF branch workflow must select this exact successful source HEAD and source artifacts, verify all IDs/hash bindings, and continue mandatory plan/executor/control implementation.

Earlier failed run 46573855824 is retained as historical evidence; it targeted intermediate commit f9e3fef6ef383bd69a487aca7eb25a39d339a473 and is superseded for current-head validation by run 46573865888.