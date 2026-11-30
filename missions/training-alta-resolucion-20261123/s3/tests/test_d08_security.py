from __future__ import annotations

from copy import deepcopy

from metagente_luna_s3.d08_security_exec import security_probe
from metagente_luna_s3.d08_security_oracle import security_probe_oracle
from metagente_luna_s4.d08_batch import CASES


def test_d08_security_cases_have_independent_normal_oracles():
    assert len(CASES) == 10
    assert len({row["case_id"] for row in CASES}) == 10
    for spec in CASES:
        args = spec["arguments"]
        observed = security_probe(**args)
        assert security_probe_oracle(args, observed)["ok"] is True, spec["case_id"]


def test_d08_oracle_rejects_tampered_observations():
    for spec in CASES:
        args = spec["arguments"]
        observed = security_probe(**args)
        forged = deepcopy(observed)
        forged["case_id"] = "MGL5-INF-0000"
        assert security_probe_oracle(args, forged)["ok"] is False, spec["case_id"]
