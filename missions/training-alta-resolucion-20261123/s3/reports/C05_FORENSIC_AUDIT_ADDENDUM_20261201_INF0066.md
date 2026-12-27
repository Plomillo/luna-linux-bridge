# C05 forensic addendum — 2026-12-01 — INF-0066

## Scope and provenance

Repository: `Plomillo/luna-linux-bridge`. Source commit inspected: main `871963958bdbac915650b5629bc7f1c5b7a04d37`; APK PR #205 exact head `8699a6f7c887483914f566aebe913e398c1f8d31`. Source record INF-0066 is “APK firma” and requires valid, invalid, and absent signature distinction.

## Verified counts and evidence

- Exact-head matrix artifact 15455930018: 404 ready, 596 blocked, 404 normal specs, 404 negative controls, 404 boundary controls, zero duplicate IDs.
- Exact-head automated validation runs 46581638771 and 46581630557: success; unit job 224 passed, Ruff passed. No restricted-container execution on this head was found.
- Prior restricted run 46214657814 on commit 5dfb603: 286 cases / 1,430 runs; 714 NOT_RUN. Artifact 15291741431 has SHA-256 75b12790269a84ad867f3cb299e2a4f7b95620b2f82873329e0ffa07dfc1bfab; 18,590 SHA manifest entries verified with zero missing or mismatched files. This prior-head result does not transfer to head 8699a6f.

## Finding and repair

INF-0066's independent oracle previously trusted `signature_mode` to derive the expected status and did not parse the archive emitted by the executor. The primary and independent control adjudicators also accepted the executor's status flags without re-verifying the signature bytes. This admitted forged observations. ZIP timestamps were not fixed, so the raw archive digest was not deterministic. The new implementation parses the captured ZIP, reconciles member bytes with the input fixture, recomputes HMAC independently, validates the envelope, checks archive and input digests, and uses deterministic ZIP metadata. Controls now inspect archive bytes. Tests reject forged status and member-tampered archives.

## Remaining limitation

The signature envelope is a deliberately scoped test-only HMAC format. It is **not** Android APK signing (v1/v2/v3/v4). The case cannot be represented as real Android APK signature verification until a valid APK signing scheme and independent verifier are implemented. The plan/readiness inventory is unchanged and this commit receives no execution credit.

## Next action

Run exact-head automated validation and restricted population; review the independent validator evidence, then implement an actual APK signing scheme or formally keep this test-fixture capability as limited-scope evidence. In parallel repair the four current D10/D11/D12 CI failures in existing PR #232.
