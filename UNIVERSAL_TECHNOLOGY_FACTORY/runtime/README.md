# UF runtime V1 — mission planner

This is the first executable control-plane slice of the Universal Technology Factory. It validates a mission request, selects relevant engines/domains/contracts and emits a content-hashed plan. It does **not** execute arbitrary project code or claim product certification.

## Requirements

- Python 3.10+
- Standard library only

## Generate a plan

From the repository root:

\`\`\`bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py plan \\
  UNIVERSAL_TECHNOLOGY_FACTORY/examples/multimedia_mission.json \\
  --out build/uf-plan.json
\`\`\`

Verify integrity and the execution lock:

\`\`\`bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py verify build/uf-plan.json
\`\`\`

## Mission contract

Required fields: \`mission_id\` (UF-PROJ-NNNN), \`title\`, \`objective\`, \`operation\`, \`product_families\`, \`knowledge_domains\`, and non-empty \`acceptance_criteria\`. Repair, optimize, refine and integrate additionally require a versioned \`source_artifact\`.

## Safety properties

- Unknown IDs, missing requirements and malformed input fail closed.
- Engine selection is deterministic for the same mission.
- Plans are SHA-256 integrity checked.
- Planning never grants execution authority.
- Certification remains \`NOT_APPLICABLE\` until later evidence and independent validation stages exist.

## Current boundary

This runtime implements mission validation and planning, not the 27 engine implementations. It is the initial operational control plane; execution adapters, resource scheduling, isolated workspaces, checkpoint/rollback and independent certification are subsequent implementation milestones.
