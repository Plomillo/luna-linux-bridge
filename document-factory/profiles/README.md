# UNIACC assignment profiles — 2026

These profiles extend Document Factory without replacing the existing course profiles or workspaces.

| Profile | Course | Moodle assignment | Maximum rubric | Candidate |
|---|---|---:|---:|---|
| uniacc-epistemologia-u4-2026.json | Epistemología 387 | 580696 | 49/49 | factory-runs/uniacc-epistemologia-u4-20261202/workspace |
| uniacc-psicologia-social-u2-2026.json | Psicología Social 388 | 621989 | 33.25/33.25 | factory-runs/uniacc-psicologia-social-u2-20261202/workspace |

## Maximum-score policy

Both profiles use a MAXIMUM_ONLY gate: every rubric criterion must reach EXCELENTE and its full point value. A partial score is not accepted as a target. The gate is a production constraint, not a promise of the instructor's grade. The official score belongs exclusively to the instructor.

## Evidence chain

Each profile points to:
- its Moodle instruction capture in raw/;
- its exact Moodle rubric DOM capture in raw/;
- a separate source ledger and reading notes;
- a criterion-by-criterion rubric coverage map;
- source/citation validation, formatting and page-count audits;
- a first-order factory validation, metacognitive self-audit, checkpoint and frozen candidate digest.

The two workspaces are independently validated. The factory checks DOCX/PPTX/XLSX OOXML integrity, PDF existence, source-ledger coverage, citation-to-source traceability and maximum-score rubric coverage.

## Current limitations — deliberately fail-closed

- Epistemología: the relevant portions of Kemmis & McTaggart (1988) and Wodak & Meyer (2009) were reviewed, but the remaining assigned pages still require review.
- Psicología Social: the mandatory Baron & Byrne (2005) and Martín-Baró (2018) readings require a separate Biblioteca UNIACC login and remain unreviewed.
- The teacher's name is verified separately for each course from the authenticated Moodle participants list. Student/group names are intentionally deferred by explicit user instruction.
- Human disciplinary review (G23), certification (G24), actual submission and official grade are not claimed or automatically propagated.

No copyrighted library/course PDFs are copied into the repository. Their metadata, hashes, references and review states are recorded instead.