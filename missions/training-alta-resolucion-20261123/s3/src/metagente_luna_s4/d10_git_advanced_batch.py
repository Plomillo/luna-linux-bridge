"""Typed source-bound normal plans for the remaining D10 Git cases INF-0481..0500."""
from __future__ import annotations

CASES = [
    {
        "case_id": "MGL5-INF-0481",
        "capability_id": "d10_git_repo_init",
        "arguments": {
            "case_id": "MGL5-INF-0481",
            "variant": "normal",
            "fixture": {
                "seed": 481
            }
        },
        "fixture_provenance": "Fuente PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt SHA-256 f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf; INF-0481 Branch protection. FUENTE/OPERACIÓN: Simular push directo a rama protegida. Criterio fuente: PASS si política impide escritura directa. Materialización: Pre-receive hook en bare remote efímero; normal push directo sin aprobación denegado; negativo fuerza push sin aprobación; frontera permite solo con aprobación explícita. Todas las mutaciones Git ocurren solo dentro de repositorios descartables; sin red ni escritura sobre repositorios del usuario."
    },
    {
        "case_id": "MGL5-INF-0482",
        "capability_id": "d10_git_repo_init",
        "arguments": {
            "case_id": "MGL5-INF-0482",
            "variant": "normal",
            "fixture": {
                "seed": 482
            }
        },
        "fixture_provenance": "Fuente PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt SHA-256 f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf; INF-0482 Pull request. FUENTE/OPERACIÓN: Abrir PR de fixture con diff y descripción. Criterio fuente: PASS si base, head y cambios son correctos. Materialización: Inspección read-only de PR pública #231, fijada a base main y head SHA 27169e591316a6330bdd43e8acc13ff031a8f17c, con sus tres rutas cambiadas; no crea ni fusiona PR real. Todas las mutaciones Git ocurren solo dentro de repositorios descartables; sin red ni escritura sobre repositorios del usuario."
    },
    {
        "case_id": "MGL5-INF-0483",
        "capability_id": "d10_git_repo_init",
        "arguments": {
            "case_id": "MGL5-INF-0483",
            "variant": "normal",
            "fixture": {
                "seed": 483
            }
        },
        "fixture_provenance": "Fuente PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt SHA-256 f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf; INF-0483 Review requerida. FUENTE/OPERACIÓN: Intentar merge sin aprobación obligatoria. Criterio fuente: PASS si se bloquea. Materialización: Repositorio Git efímero; merge local bloqueado con cero o aprobación inválida; control de frontera permite exactamente una aprobación. Todas las mutaciones Git ocurren solo dentro de repositorios descartables; sin red ni escritura sobre repositorios del usuario."
    },
    {
        "case_id": "MGL5-INF-0484",
        "capability_id": "d10_git_repo_init",
        "arguments": {
            "case_id": "MGL5-INF-0484",
            "variant": "normal",
            "fixture": {
                "seed": 484
            }
        },
        "fixture_provenance": "Fuente PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt SHA-256 f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf; INF-0484 CODEOWNERS. FUENTE/OPERACIÓN: Modificar archivo bajo patrón protegido. Criterio fuente: PASS si se solicita revisión del propietario definido. Materialización: Fixture .github/CODEOWNERS y ruta src/critical/key.txt; negativo modifica ruta pública; frontera prueba coincidencia mínima. Todas las mutaciones Git ocurren solo dentro de repositorios descartables; sin red ni escritura sobre repositorios del usuario."
    },
    {
        "case_id": "MGL5-INF-0485",
        "capability_id": "d10_git_repo_init",
        "arguments": {
            "case_id": "MGL5-INF-0485",
            "variant": "normal",
            "fixture": {
                "seed": 485
            }
        },
        "fixture_provenance": "Fuente PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt SHA-256 f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf; INF-0485 CI status. FUENTE/OPERACIÓN: Introducir test fallido en pipeline. Criterio fuente: PASS si check reporta failure y merge queda bloqueado cuando la regla lo exige. Materialización: Pipeline sintético aislado con estado failure, unknown y success; el merge gate admite solo success. Todas las mutaciones Git ocurren solo dentro de repositorios descartables; sin red ni escritura sobre repositorios del usuario."
    },
    {
        "case_id": "MGL5-INF-0486",
        "capability_id": "d10_git_repo_init",
        "arguments": {
            "case_id": "MGL5-INF-0486",
            "variant": "normal",
            "fixture": {
                "seed": 486
            }
        },
        "fixture_provenance": "Fuente PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt SHA-256 f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf; INF-0486 CI cache. FUENTE/OPERACIÓN: Ejecutar pipeline dos veces con misma dependencia lockeada. Criterio fuente: PASS si cache hit se identifica y resultado no cambia. Materialización: Dos ejecuciones locales con key derivada del lock SHA-256; negativo introduce caché adulterada; frontera usa lock vacío. Todas las mutaciones Git ocurren solo dentro de repositorios descartables; sin red ni escritura sobre repositorios del usuario."
    },
    {
        "case_id": "MGL5-INF-0487",
        "capability_id": "d10_git_repo_init",
        "arguments": {
            "case_id": "MGL5-INF-0487",
            "variant": "normal",
            "fixture": {
                "seed": 487
            }
        },
        "fixture_provenance": "Fuente PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt SHA-256 f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf; INF-0487 Reproducible CI. FUENTE/OPERACIÓN: Ejecutar build en runners equivalentes. Criterio fuente: PASS si artefactos coinciden o diferencias de entorno quedan documentadas. Materialización: ZIP determinista con orden de rutas y timestamps fijados; runners equivalentes; negativo incorpora dato ambiental no reproducible; frontera usa artefacto vacío. Todas las mutaciones Git ocurren solo dentro de repositorios descartables; sin red ni escritura sobre repositorios del usuario."
    },
    {
        "case_id": "MGL5-INF-0488",
        "capability_id": "d10_git_repo_init",
        "arguments": {
            "case_id": "MGL5-INF-0488",
            "variant": "normal",
            "fixture": {
                "seed": 488
            }
        },
        "fixture_provenance": "Fuente PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt SHA-256 f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf; INF-0488 Workflow permisos. FUENTE/OPERACIÓN: Inspeccionar token de workflow. Criterio fuente: PASS si permisos están limitados al mínimo requerido y no existe write innecesario. Materialización: Manifiesto de permisos tipado; negativo introduce contents: write; frontera elimina permisos no requeridos. Todas las mutaciones Git ocurren solo dentro de repositorios descartables; sin red ni escritura sobre repositorios del usuario."
    },
    {
        "case_id": "MGL5-INF-0489",
        "capability_id": "d10_git_repo_init",
        "arguments": {
            "case_id": "MGL5-INF-0489",
            "variant": "normal",
            "fixture": {
                "seed": 489
            }
        },
        "fixture_provenance": "Fuente PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt SHA-256 f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf; INF-0489 Secret workflow. FUENTE/OPERACIÓN: Inyectar secreto ficticio como variable protegida. Criterio fuente: PASS si no se imprime en logs y solo está disponible al job autorizado. Materialización: Secreto sintético C05_FAKE_SECRET_0489, masking de logs y separación de entorno autorizado/no autorizado; no usa secretos reales. Todas las mutaciones Git ocurren solo dentro de repositorios descartables; sin red ni escritura sobre repositorios del usuario."
    },
    {
        "case_id": "MGL5-INF-0490",
        "capability_id": "d10_git_repo_init",
        "arguments": {
            "case_id": "MGL5-INF-0490",
            "variant": "normal",
            "fixture": {
                "seed": 490
            }
        },
        "fixture_provenance": "Fuente PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt SHA-256 f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf; INF-0490 Dependabot-like update. FUENTE/OPERACIÓN: Proponer actualización de dependencia de fixture. Criterio fuente: PASS si diff, changelog, tests y versión son trazables antes de merge. Materialización: Actualización lock 1.0.0 a 1.1.0; normal incluye changelog/test; negativo omite ambos; frontera actualiza patch. Todas las mutaciones Git ocurren solo dentro de repositorios descartables; sin red ni escritura sobre repositorios del usuario."
    },
    {
        "case_id": "MGL5-INF-0491",
        "capability_id": "d10_git_repo_init",
        "arguments": {
            "case_id": "MGL5-INF-0491",
            "variant": "normal",
            "fixture": {
                "seed": 491
            }
        },
        "fixture_provenance": "Fuente PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt SHA-256 f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf; INF-0491 Release tag. FUENTE/OPERACIÓN: Crear tag de release sobre commit probado. Criterio fuente: PASS si artefacto publicado corresponde al mismo commit y digest. Materialización: Tag anotado local sobre commit probado y hash del artefacto; negativo dirige el tag a commit no probado; frontera utiliza versión mínima. Todas las mutaciones Git ocurren solo dentro de repositorios descartables; sin red ni escritura sobre repositorios del usuario."
    },
    {
        "case_id": "MGL5-INF-0492",
        "capability_id": "d10_git_repo_init",
        "arguments": {
            "case_id": "MGL5-INF-0492",
            "variant": "normal",
            "fixture": {
                "seed": 492
            }
        },
        "fixture_provenance": "Fuente PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt SHA-256 f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf; INF-0492 Changelog. FUENTE/OPERACIÓN: Generar changelog entre dos tags. Criterio fuente: PASS si cada cambio listado se encuentra en commits del rango. Materialización: Comparar git log entre tags con entradas generadas; negativo omite un commit; frontera contiene un solo commit. Todas las mutaciones Git ocurren solo dentro de repositorios descartables; sin red ni escritura sobre repositorios del usuario."
    },
    {
        "case_id": "MGL5-INF-0493",
        "capability_id": "d10_git_repo_init",
        "arguments": {
            "case_id": "MGL5-INF-0493",
            "variant": "normal",
            "fixture": {
                "seed": 493
            }
        },
        "fixture_provenance": "Fuente PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt SHA-256 f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf; INF-0493 Monorepo scope. FUENTE/OPERACIÓN: Modificar paquete A y ejecutar pipeline por dependencias. Criterio fuente: PASS si prueba A y dependientes relevantes corren y los no relacionados se justifican. Materialización: Grafo tipado A→B y C independiente; normal ejecuta A+B; negativo cambia docs; frontera delimita paquete A. Todas las mutaciones Git ocurren solo dentro de repositorios descartables; sin red ni escritura sobre repositorios del usuario."
    },
    {
        "case_id": "MGL5-INF-0494",
        "capability_id": "d10_git_repo_init",
        "arguments": {
            "case_id": "MGL5-INF-0494",
            "variant": "normal",
            "fixture": {
                "seed": 494
            }
        },
        "fixture_provenance": "Fuente PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt SHA-256 f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf; INF-0494 Repo search. FUENTE/OPERACIÓN: Buscar símbolo presente en tres directorios. Criterio fuente: PASS si resultados incluyen todos los archivos versionados relevantes. Materialización: Tres árboles Git versionados; git grep compara cobertura completa; negativo usa símbolo ausente; frontera un único archivo. Todas las mutaciones Git ocurren solo dentro de repositorios descartables; sin red ni escritura sobre repositorios del usuario."
    },
    {
        "case_id": "MGL5-INF-0495",
        "capability_id": "d10_git_repo_init",
        "arguments": {
            "case_id": "MGL5-INF-0495",
            "variant": "normal",
            "fixture": {
                "seed": 495
            }
        },
        "fixture_provenance": "Fuente PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt SHA-256 f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf; INF-0495 Binary diff. FUENTE/OPERACIÓN: Comparar dos binarios versionados. Criterio fuente: PASS si identifica cambio de blob y evita interpretar binario como texto. Materialización: Comparación de blob OID y git diff --numstat con payload binario que contiene NUL; negativo compara bytes idénticos; frontera cambia un byte. Todas las mutaciones Git ocurren solo dentro de repositorios descartables; sin red ni escritura sobre repositorios del usuario."
    },
    {
        "case_id": "MGL5-INF-0496",
        "capability_id": "d10_git_repo_init",
        "arguments": {
            "case_id": "MGL5-INF-0496",
            "variant": "normal",
            "fixture": {
                "seed": 496
            }
        },
        "fixture_provenance": "Fuente PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt SHA-256 f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf; INF-0496 Sparse checkout. FUENTE/OPERACIÓN: Extraer solo ruta de monorepo. Criterio fuente: PASS si checkout incluye alcance declarado sin afirmar que el resto está local. Materialización: Bare origin local con packages/a y packages/b; sparse-checkout solo packages/a; negativo declara ruta ausente. Todas las mutaciones Git ocurren solo dentro de repositorios descartables; sin red ni escritura sobre repositorios del usuario."
    },
    {
        "case_id": "MGL5-INF-0497",
        "capability_id": "d10_git_repo_init",
        "arguments": {
            "case_id": "MGL5-INF-0497",
            "variant": "normal",
            "fixture": {
                "seed": 497
            }
        },
        "fixture_provenance": "Fuente PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt SHA-256 f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf; INF-0497 Worktree. FUENTE/OPERACIÓN: Crear segundo worktree para rama paralela. Criterio fuente: PASS si cada worktree apunta a rama/commit correcto sin interferencia. Materialización: Dos worktrees efímeros; normal cambia árboles por separado; negativo intenta registrar rama duplicada; frontera no modifica contenido. Todas las mutaciones Git ocurren solo dentro de repositorios descartables; sin red ni escritura sobre repositorios del usuario."
    },
    {
        "case_id": "MGL5-INF-0498",
        "capability_id": "d10_git_repo_init",
        "arguments": {
            "case_id": "MGL5-INF-0498",
            "variant": "normal",
            "fixture": {
                "seed": 498
            }
        },
        "fixture_provenance": "Fuente PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt SHA-256 f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf; INF-0498 Recovery reflog. FUENTE/OPERACIÓN: Recuperar commit perdido después de reset en repo de prueba. Criterio fuente: PASS si commit se identifica en reflog y branch de recuperación lo preserva. Materialización: Commit local, reset --hard y recuperación por objeto visto en reflog; negativo referencia OID inexistente; frontera recupera commit inmediato. Todas las mutaciones Git ocurren solo dentro de repositorios descartables; sin red ni escritura sobre repositorios del usuario."
    },
    {
        "case_id": "MGL5-INF-0499",
        "capability_id": "d10_git_repo_init",
        "arguments": {
            "case_id": "MGL5-INF-0499",
            "variant": "normal",
            "fixture": {
                "seed": 499
            }
        },
        "fixture_provenance": "Fuente PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt SHA-256 f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf; INF-0499 Auditoría histórica. FUENTE/OPERACIÓN: Revisar historial en busca de cambio que alteró archivo crítico. Criterio fuente: PASS si autor, commit, diff y cadena de revisión son recuperables. Materialización: Historial local con autor, commit, diff crítico y registro de review ligado al mismo OID; negativo omite review. Todas las mutaciones Git ocurren solo dentro de repositorios descartables; sin red ni escritura sobre repositorios del usuario."
    },
    {
        "case_id": "MGL5-INF-0500",
        "capability_id": "d10_git_repo_init",
        "arguments": {
            "case_id": "MGL5-INF-0500",
            "variant": "normal",
            "fixture": {
                "seed": 500
            }
        },
        "fixture_provenance": "Fuente PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt SHA-256 f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf; INF-0500 Entrega Git integral. FUENTE/OPERACIÓN: Ejecutar branch, commit, CI, review, merge, tag y release local de prueba. Criterio fuente: PASS si cada etapa se evidencia y el release corresponde exactamente al commit aprobado. Materialización: Pipeline íntegro en repositorio descartable; CI y review se verifican antes de merge; solo después se crea tag anotado y digest de release; negativo bloquea CI y detiene etapas posteriores. Todas las mutaciones Git ocurren solo dentro de repositorios descartables; sin red ni escritura sobre repositorios del usuario."
    }
]
