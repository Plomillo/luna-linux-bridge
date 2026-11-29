# M07 — Live isolated tool execution acceptance

Status: **FUNCTIONAL ACCEPTANCE PASS — NOT CERTIFIED**

## CI witness

- Workflow: [UF specification validation run #1258](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46275971696)
- Branch head: `9a4628f9110857a9c7869cf1791666acaf1d73e3`
- Full specification suite: **298/298 tests passed**
- M07 live execution step: **PASS**
- Evidence artifact: `uf-m07-isolated-tool-acceptance`
- GitHub Actions artifact SHA-256: `0421f7dcfc5c77990466550aebcc49d15cbd072c073c13fbdc8ec8090d3a8776`

## Demonstrated behavior

M07 now exposes `EXECUTE_REGISTERED_TOOL` for the fixed registry entry `PYTHON_UNITTEST_DISCOVERY`. The acceptance witness invokes that tool through `UF-DOCKER-ACCEPTANCE-V1` using the CI-provisioned immutable image:

`python:3.12.16-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`

The CI witness executed two real Python unit tests inside the container and verified exit code zero, the configured image digest, the runner identity and the isolation policy. It also attempted `UNREGISTERED_SHELL` and verified that M07 denied it before execution.

Enforced container controls include no network, read-only root filesystem, read-only workspace mount, UID/GID 65534, all Linux capabilities dropped, no-new-privileges, bounded PIDs, memory and CPU, bounded no-exec temporary filesystem, closed stdin and no environment forwarding.

## Scope limits

- Only the registered Python unittest-discovery tool is implemented by this witness; this does not establish arbitrary external tool support.
- Docker isolation is a constrained execution boundary, not proof against Docker daemon, runtime or host-kernel compromise.
- This is one positive and one denied-tool witness, not complete positive/negative/boundary/integration/regression acceptance for every M07 contract.
- The CI evidence is not independent organizational attestation.
- Certification remains **NOT_CERTIFIED**. No certification state is propagated automatically.
