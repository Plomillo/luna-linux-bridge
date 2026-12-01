"""Source-bound Git initialization case INF-0451."""
from __future__ import annotations

from .d10_git_advanced_batch import CASES as ADVANCED_CASES

CASES = [
    {
        "case_id": "MGL5-INF-0451",
        "capability_id": "d10_git_repo_init",
        "arguments": {
            "case_id": "MGL5-INF-0451",
            "variant": "normal",
            "fixture": {"seed": 451},
        },
        "fixture_provenance": "The source directs creation of a typed minimal fixture with seed 0451. The executor creates an ephemeral local Git repository, commits a deterministic README, and removes the repository after evidence capture; no remote is configured.",
    }
,
    {
        "case_id": "MGL5-INF-0452",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0452", "variant": "normal", "fixture": {"seed": 452}},
        "fixture_provenance": "Create an ephemeral local Git repository; set the author and committer identity in repository-local configuration; commit a deterministic README; inspect the identity with git show. Boundary control uses a one-character identity; negative control omits identity and requires Git to reject the commit.",
    },
    {
        "case_id": "MGL5-INF-0453",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0453", "variant": "normal", "fixture": {"seed": 453}},
        "fixture_provenance": "Create two deterministic commits in an ephemeral local repository and compare independently rehashed commit objects. Negative control attempts a no-op commit; boundary control changes exactly one byte.",
    },
    {
        "case_id": "MGL5-INF-0454",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0454", "variant": "normal", "fixture": {"seed": 454}},
        "fixture_provenance": "Create and switch to a local feature branch; inspect symbolic HEAD and refs/heads. Negative control requests an invalid branch name; boundary control uses the one-character branch x.",
    },
    {
        "case_id": "MGL5-INF-0455",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0455", "variant": "normal", "fixture": {"seed": 455}},
        "fixture_provenance": "Create a base and feature commit, then perform git merge --ff-only. Negative control creates divergent histories and requires ff-only merge rejection; boundary control fast-forwards an empty commit.",
    }
,
    {
        "case_id": "MGL5-INF-0456",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0456", "variant": "normal", "fixture": {"seed": 456}},
        "fixture_provenance": "Fuente INF-0456: modificar la misma línea en dos ramas; exigir que Git declare el conflicto y que la resolución produzca contenido final revisable. Fixture local descartable con ramas divergentes; controles negativo (commit sin resolver) y frontera (cambios no solapados).",
    },
    {
        "case_id": "MGL5-INF-0457",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0457", "variant": "normal", "fixture": {"seed": 457}},
        "fixture_provenance": "Fuente INF-0457: abortar un merge conflictivo y comprobar que el árbol vuelve al estado previo. Fixture local descartable con HEAD capturado antes del merge; negativo abortar sin merge activo; frontera usa cambios mínimos.",
    },
    {
        "case_id": "MGL5-INF-0458",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0458", "variant": "normal", "fixture": {"seed": 458}},
        "fixture_provenance": "Fuente INF-0458: rebasar dos commits sobre nueva base y comprobar los padres de la nueva historia. Fixture local descartable con dos commits de feature y main avanzado; negativo upstream inexistente; frontera rebasea un commit.",
    },
    {
        "case_id": "MGL5-INF-0459",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0459", "variant": "normal", "fixture": {"seed": 459}},
        "fixture_provenance": "Fuente INF-0459: provocar conflicto durante rebase, identificarlo y abortar hasta el estado inicial. Fixture local descartable con misma línea editada; negativo usa rutas disjuntas; frontera usa payload mínimo.",
    },
    {
        "case_id": "MGL5-INF-0460",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0460", "variant": "normal", "fixture": {"seed": 460}},
        "fixture_provenance": "Fuente INF-0460: aplicar commit aislado en otra rama y trazar contenido exacto y commit original. Fixture local descartable con rama source y cherry-pick; negativo objeto inexistente; frontera un byte.",
    },
    {
        "case_id": "MGL5-INF-0461",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0461", "variant": "normal", "fixture": {"seed": 461}},
        "fixture_provenance": "Fuente INF-0461: revertir commit que añadió una línea mediante commit inverso sin borrar historia. Fixture local descartable con historial de dos commits; negativo objetivo inválido; frontera añade un byte.",
    },
    {
        "case_id": "MGL5-INF-0462",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0462", "variant": "normal", "fixture": {"seed": 462}},
        "fixture_provenance": "Fuente INF-0462: ejecutar reset soft en repositorio descartable y comprobar que HEAD retrocede y cambios quedan staged. Negativo reset a HEAD sin movimiento; frontera un byte staged.",
    },
    {
        "case_id": "MGL5-INF-0463",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0463", "variant": "normal", "fixture": {"seed": 463}},
        "fixture_provenance": "Fuente INF-0463: intentar reset hard con cambios no respaldados. Fixture local descartable genera checkpoint JSON de HEAD y contenido con SHA-256 antes del reset; negativo sin confirmación no descarta; frontera árbol limpio.",
    },
    {
        "case_id": "MGL5-INF-0464",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0464", "variant": "normal", "fixture": {"seed": 464}},
        "fixture_provenance": "Fuente INF-0464: guardar cambios, cambiar rama y restaurarlos; verificar stash y contenido. Fixture local descartable; negativo no hay cambios que guardar; frontera un byte.",
    },
    {
        "case_id": "MGL5-INF-0465",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0465", "variant": "normal", "fixture": {"seed": 465}},
        "fixture_provenance": "Fuente INF-0465: insertar regresión en secuencia conocida y ejecutar bisect con prueba determinista GOOD/BAD. Negativo revisión inválida; frontera dos commits.",
    },
    {
        "case_id": "MGL5-INF-0466",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0466", "variant": "normal", "fixture": {"seed": 466}},
        "fixture_provenance": "Fuente INF-0466: crear tag anotado y verificar objeto tag, commit apuntado y metadatos. Negativo tag ligero; frontera nombre de tag mínimo.",
    }
,
    {
        "case_id": "MGL5-INF-0467",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0467", "variant": "normal", "fixture": {"seed": 467}},
        "fixture_provenance": "Firma un commit local mediante OpenSSH ED25519 y verifica la firma con allowed_signers y el principal configurado. Control negativo usa principal distinto; frontera usa identidad mínima.",
    },
    {
        "case_id": "MGL5-INF-0468",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0468", "variant": "normal", "fixture": {"seed": 468}},
        "fixture_provenance": "Instala un hook pre-commit que parsea JSON staged y rechaza contenido malformado antes de crear commit. Negativo JSON válido; frontera archivo vacío.",
    },
    {
        "case_id": "MGL5-INF-0469",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0469", "variant": "normal", "fixture": {"seed": 469}},
        "fixture_provenance": "Aplica .gitignore a archivo no rastreado y comprueba que un archivo ya trackeado continúa visible en status al modificarse. Negativo patrón ausente; frontera patrón exacto *.tmp.",
    },
    {
        "case_id": "MGL5-INF-0470",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0470", "variant": "normal", "fixture": {"seed": 470}},
        "fixture_provenance": "Instala un hook que mide blobs staged y limita a 1024 bytes; normal incluye archivo exactamente en límite y otro de 1025 rechazado. Negativo solo sobrelímite; frontera exactamente 1024.",
    },
    {
        "case_id": "MGL5-INF-0471",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0471", "variant": "normal", "fixture": {"seed": 471}},
        "fixture_provenance": "Usa Git LFS en fixture local, comprueba pointer SHA-256, envía objeto al bare remote file://, lo recupera desde clon independiente y verifica bytes. Negativo archivo ordinario no-LFS; frontera un byte.",
    },
    {
        "case_id": "MGL5-INF-0472",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0472", "variant": "normal", "fixture": {"seed": 472}},
        "fixture_provenance": "Añade repo hijo local como submódulo en commit fijo y verifica URL .gitmodules y tree entry mode 160000. Negativo repo hijo sin commit; frontera commit de un byte.",
    },
    {
        "case_id": "MGL5-INF-0473",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0473", "variant": "normal", "fixture": {"seed": 473}},
        "fixture_provenance": "Avanza un repositorio hijo y ejecuta submodule update --remote; comprueba HEAD del submódulo y gitlink del padre. Negativo branch remoto inexistente; frontera payload mínimo.",
    },
    {
        "case_id": "MGL5-INF-0474",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0474", "variant": "normal", "fixture": {"seed": 474}},
        "fixture_provenance": "Renombra archivo con git mv y comprueba continuidad del historial usando git log --follow. Negativo contenido no similar; frontera rename sin modificación.",
    },
    {
        "case_id": "MGL5-INF-0475",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0475", "variant": "normal", "fixture": {"seed": 475}},
        "fixture_provenance": "Ejecuta git blame --line-porcelain y comprueba que cada línea se atribuye a un commit que existe. Negativo rango de línea inexistente; frontera archivo de una línea.",
    },
    {
        "case_id": "MGL5-INF-0476",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0476", "variant": "normal", "fixture": {"seed": 476}},
        "fixture_provenance": "Corrompe un objeto loose de repositorio temporal y exige que git fsck --full --strict detecte corrupción. Negativo repositorio intacto; frontera objeto de un byte.",
    },
    {
        "case_id": "MGL5-INF-0477",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0477", "variant": "normal", "fixture": {"seed": 477}},
        "fixture_provenance": "Clona con depth 1, mide la ausencia del commit antiguo y profundiza historial para recuperarlo. Negativo se mantiene shallow; frontera historial de dos commits.",
    }
,
    {
        "case_id": "MGL5-INF-0478",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0478", "variant": "normal", "fixture": {"seed": 478}},
        "fixture_provenance": "Crea repositorio local con rama y tag; clona con --mirror y contrasta refs y objetos por OID. Control negativo utiliza --single-branch --bare y debe mostrar pérdida de refs; frontera repositorio de una sola rama.",
    },
    {
        "case_id": "MGL5-INF-0479",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0479", "variant": "normal", "fixture": {"seed": 479}},
        "fixture_provenance": "Crea bare origin y clones independientes; writer avanza remoto; local ejecuta fetch y demuestra que solo avanza refs/remotes/origin/main, y luego pull integra. Negativo solo fetch; frontera pull up-to-date.",
    },
    {
        "case_id": "MGL5-INF-0480",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0480", "variant": "normal", "fixture": {"seed": 480}},
        "fixture_provenance": "Dos clones divergen frente a bare origin con pre-receive que prohíbe actualización no fast-forward. Normal push divergente rechazado; negativo intenta --force y debe ser rechazado por política; frontera fast-forward permitido.",
    }
]

# Append the source-grounded D10 governance tranche without reassigning earlier IDs.
CASES.extend(ADVANCED_CASES)
