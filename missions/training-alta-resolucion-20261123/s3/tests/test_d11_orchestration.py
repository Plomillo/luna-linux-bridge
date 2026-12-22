from metagente_luna_s3.d11_orchestration_exec import orchestration_probe
from metagente_luna_s3.d11_orchestration_oracle import orchestration_oracle
from metagente_luna_s4.controls import CONTROLS, accepts
from metagente_luna_s4.controls import _build as build_controls


def _run(case_id, fixture, variant="normal"):
    args={"case_id":case_id,"variant":variant,"fixture":fixture}
    observed=orchestration_probe(**args)
    return observed,orchestration_oracle(args,observed)


def test_d11_idempotent_workspace_and_conflict():
    obs,verdict=_run("MGL5-INF-0501",{"seed":501,"operation":"idempotent_workspace","workspace":"MGL5-INF-0501"})
    assert verdict["ok"] and obs["resource_count"]==1
    obs,verdict=_run("MGL5-INF-0501",{"seed":501,"target_kind":"file"},"negative")
    assert verdict["ok"] and obs["rejected"]


def test_d11_dependency_and_artifact_gate():
    obs,verdict=_run("MGL5-INF-0504",{"seed":504,"nodes":["A","B","C"],"dependencies":[["A","B"],["B","C"]],"artifact_validation_required":True})
    assert verdict["ok"] and obs["started"]==["A","B","C"]
    obs,verdict=_run("MGL5-INF-0504",{"seed":504,"nodes":["A","B","C"],"dependencies":[["A","B"],["B","C"]],"b_artifact_valid":False},"negative")
    assert verdict["ok"] and not obs["c_started"]


def test_d11_join_waits_for_both_predecessors():
    fixture={"seed":506,"nodes":["A","B","C","D"],"dependencies":[["A","B"],["A","C"],["B","D"],["C","D"]]}
    obs,verdict=_run("MGL5-INF-0506",fixture)
    assert verdict["ok"] and obs["d_started"]
    obs,verdict=_run("MGL5-INF-0506",{**fixture,"withhold_predecessor":"C"},"negative")
    assert verdict["ok"] and not obs["d_started"]


def test_d11_cycle_rejected_before_execution():
    obs,verdict=_run("MGL5-INF-0507",{"seed":507,"nodes":["A","B","C"],"dependencies":[["A","B"],["B","C"],["C","A"]]})
    assert verdict["ok"] and obs["started"]==[]
    obs,verdict=_run("MGL5-INF-0507",{"seed":507,"nodes":["A","B","C"],"dependencies":[["A","B"],["B","C"]]},"boundary")
    assert verdict["ok"] and obs["execution_order"]==["A","B","C"]


def test_d11_retry_ledger_and_timeout_boundary():
    obs,verdict=_run("MGL5-INF-0508",{"seed":508,"failures_before_success":2,"max_attempts":3})
    assert verdict["ok"] and obs["attempt_count"]==3
    obs,verdict=_run("MGL5-INF-0508",{"seed":508,"failures_before_success":3,"max_attempts":3},"negative")
    assert verdict["ok"] and not obs["succeeded"]
    obs,verdict=_run("MGL5-INF-0511",{"seed":511,"timeout_seconds":3.0,"task_duration_seconds":3.5})
    assert verdict["ok"] and obs["status"]=="TIMED_OUT"
    obs,verdict=_run("MGL5-INF-0511",{"seed":511,"timeout_seconds":3.0,"task_duration_seconds":3.0},"boundary")
    assert verdict["ok"] and obs["status"]=="COMPLETED"


def test_d11_cancellation_isolation_checkpoint_and_leases():
    for case,fixture in [
        ("MGL5-INF-0512",{"seed":512,"cancel_requested":True,"cooperative":True,"resource_open":True}),
        ("MGL5-INF-0513",{"seed":513,"worker_id":"W1","other_worker_id":"W2","cooperative":False}),
        ("MGL5-INF-0514",{"seed":514,"total":100,"checkpoint":50}),
        ("MGL5-INF-0515",{"seed":515,"checkpoint_hex":"636865636b706f696e74","corrupt_byte":0}),
        ("MGL5-INF-0516",{"seed":516,"job_count":100,"worker_count":2}),
        ("MGL5-INF-0517",{"seed":517,"job_id":"J-0517","failed_worker":"W1","recovery_worker":"W2"}),
        ("MGL5-INF-0518",{"seed":518,"lease_renewed":False,"lease_expired":True}),
        ("MGL5-INF-0519",{"seed":519,"workers":["W1","W2"],"exclusive_resource":"R1"}),
        ("MGL5-INF-0520",{"seed":520,"arrival_order":["B","A"],"dependencies":[["A","B"]]}),
    ]:
        obs,verdict=_run(case,fixture)
        assert verdict["ok"], (case,obs,verdict)


def test_d11_concurrency_isolation_cleanup_and_secret_redaction():
    cases=[
        ("MGL5-INF-0524",{"seed":524,"task_count":100,"max_workers":5}),
        ("MGL5-INF-0526",{"seed":526,"jobs":["J1","J2"],"files":{"J1":"alpha","J2":"beta"}}),
        ("MGL5-INF-0527",{"seed":527,"owned_temp":["tmp/J1/a","tmp/J1/b"],"foreign_temp":["tmp/J2/c"],"preserve_evidence":["evidence/J1.json"]}),
        ("MGL5-INF-0528",{"seed":528,"secret":"C05_SYNTHETIC_SECRET_528","stdout":"operation complete","stderr":"diagnostic"}),
    ]
    for case,fixture in cases:
        obs,verdict=_run(case,fixture)
        assert verdict["ok"], (case,obs,verdict)


def test_d11_all_authored_controls_are_independently_adjudicated():
    build_controls()
    for case_id in (
        "MGL5-INF-0501","MGL5-INF-0504","MGL5-INF-0506","MGL5-INF-0507",
        "MGL5-INF-0508","MGL5-INF-0511","MGL5-INF-0512","MGL5-INF-0513",
        "MGL5-INF-0514","MGL5-INF-0515","MGL5-INF-0516","MGL5-INF-0517",
        "MGL5-INF-0518","MGL5-INF-0519","MGL5-INF-0520","MGL5-INF-0524",
        "MGL5-INF-0526","MGL5-INF-0527","MGL5-INF-0528",
    ):
        for kind, control in CONTROLS[case_id].items():
            arguments=control["arguments"]
            observed=orchestration_probe(**arguments)
            verdict=orchestration_oracle(arguments,observed)
            lifecycle="EXECUTED" if verdict.get("ok") is True else "FAIL"
            assert verdict.get("ok") is True, (case_id,kind,observed,verdict)
            assert accepts(control["expect"],observed,lifecycle), (case_id,kind,observed)


def test_d11_additional_pipeline_and_agent_controls():
    for case_id in (
        "MGL5-INF-0530","MGL5-INF-0531","MGL5-INF-0532","MGL5-INF-0533","MGL5-INF-0534",
        "MGL5-INF-0535","MGL5-INF-0536","MGL5-INF-0537","MGL5-INF-0538","MGL5-INF-0539",
        "MGL5-INF-0540","MGL5-INF-0541","MGL5-INF-0542","MGL5-INF-0543","MGL5-INF-0544",
        "MGL5-INF-0545","MGL5-INF-0546","MGL5-INF-0547","MGL5-INF-0548","MGL5-INF-0549",
        "MGL5-INF-0550",
    ):
        control_pair=CONTROLS[case_id]
        for control in control_pair.values():
            args=control["arguments"]
            observed=orchestration_probe(**args)
            verdict=orchestration_oracle(args,observed)
            assert verdict["ok"], (case_id,args["variant"],observed,verdict)


def test_d11_validation_retry_policy_and_secret_rotation():
    for case_id in ("MGL5-INF-0509","MGL5-INF-0529"):
        for control in CONTROLS[case_id].values():
            args=control["arguments"]
            observed=orchestration_probe(**args)
            verdict=orchestration_oracle(args,observed)
            assert verdict["ok"], (case_id,args["variant"],observed,verdict)


REJECTED_BY_STALE_D11_ALLOWLIST = (
    "MGL5-INF-0509",
    "MGL5-INF-0529","MGL5-INF-0530","MGL5-INF-0531","MGL5-INF-0532","MGL5-INF-0533",
    "MGL5-INF-0534","MGL5-INF-0535","MGL5-INF-0536","MGL5-INF-0537","MGL5-INF-0538",
    "MGL5-INF-0539","MGL5-INF-0540","MGL5-INF-0541","MGL5-INF-0542","MGL5-INF-0543",
    "MGL5-INF-0544","MGL5-INF-0545","MGL5-INF-0546","MGL5-INF-0547","MGL5-INF-0548",
    "MGL5-INF-0549","MGL5-INF-0550",
)
SOURCE_BOUND_D11_REMAINDER = (
    "MGL5-INF-0502","MGL5-INF-0505","MGL5-INF-0510","MGL5-INF-0521",
    "MGL5-INF-0522","MGL5-INF-0523","MGL5-INF-0525",
)
PREVIOUSLY_ADMITTED_D11 = (
    "MGL5-INF-0501","MGL5-INF-0504","MGL5-INF-0506","MGL5-INF-0507","MGL5-INF-0508",
    "MGL5-INF-0511","MGL5-INF-0512","MGL5-INF-0513","MGL5-INF-0514","MGL5-INF-0515",
    "MGL5-INF-0516","MGL5-INF-0517","MGL5-INF-0518","MGL5-INF-0519","MGL5-INF-0520",
    "MGL5-INF-0524","MGL5-INF-0526","MGL5-INF-0527","MGL5-INF-0528",
)


def test_d11_generic_dispatch_accepts_rejected_and_admitted_controls():
    from metagente_luna_s4.independent_validator import _independent_control_accepts
    build_controls()
    for case_id in REJECTED_BY_STALE_D11_ALLOWLIST + PREVIOUSLY_ADMITTED_D11 + SOURCE_BOUND_D11_REMAINDER:
        for control in CONTROLS[case_id].values():
            observed = orchestration_probe(**control["arguments"])
            expect = control["expect"]
            assert orchestration_oracle(control["arguments"], observed).get("ok") is True
            assert _independent_control_accepts(expect, observed, "EXECUTED") is True, (case_id, expect)
            assert accepts(expect, observed, "EXECUTED") is True, (case_id, expect)
            assert _independent_control_accepts(expect, observed, "BLOCKED") is False
            assert accepts(expect, observed, "BLOCKED") is False


def test_d11_generic_dispatch_rejects_tampered_identity_and_producer_pass_flag():
    from metagente_luna_s4.independent_validator import _independent_control_accepts
    build_controls()
    control = CONTROLS["MGL5-INF-0509"]["negative"]
    observed = orchestration_probe(**control["arguments"])
    expect = control["expect"]
    declared_pass = dict(observed, result="PASS", contract_status="PASS", producer_result="PASS")
    declared_pass["final_error"] = "TRANSIENT"
    assert _independent_control_accepts(expect, declared_pass, "EXECUTED") is False
    assert accepts(expect, declared_pass, "EXECUTED") is False
    mismatched = dict(observed, case_id="MGL5-INF-0000", result="PASS")
    assert _independent_control_accepts(expect, mismatched, "EXECUTED") is False
    assert _independent_control_accepts("d11-0509-normal", observed, "EXECUTED") is False
    assert _independent_control_accepts(expect, None, "EXECUTED") is False
    incomplete = dict(observed)
    incomplete.pop("fixture", None)
    assert _independent_control_accepts(expect, incomplete, "EXECUTED") is False
    wrong_variant = dict(observed, variant="normal")
    assert _independent_control_accepts(expect, wrong_variant, "EXECUTED") is False


def test_d11_independent_adjudicator_ignores_primary_oracle(monkeypatch):
    from pathlib import Path

    import metagente_luna_s4.d11_independent_adjudicator as adjudicator
    from metagente_luna_s4.independent_validator import _independent_control_accepts
    source = Path(adjudicator.__file__).read_text(encoding="utf-8")
    assert "orchestration_oracle" not in source
    assert "d11_orchestration_oracle" not in source

    def forbidden(*_args, **_kwargs):
        raise AssertionError("primary oracle must not adjudicate independent D11 controls")

    monkeypatch.setattr(
        "metagente_luna_s3.d11_orchestration_oracle.orchestration_oracle",
        forbidden,
    )
    build_controls()
    for case_id in REJECTED_BY_STALE_D11_ALLOWLIST + PREVIOUSLY_ADMITTED_D11 + SOURCE_BOUND_D11_REMAINDER:
        for control in CONTROLS[case_id].values():
            observed = orchestration_probe(**control["arguments"])
            assert _independent_control_accepts(control["expect"], observed, "EXECUTED") is True, (case_id, control["expect"])


def test_d11_remainder_normals_match_independent_oracle():
    from metagente_luna_s4.d11_orchestration_batch import CASES

    specs = [spec for spec in CASES if spec["case_id"] in SOURCE_BOUND_D11_REMAINDER]
    assert {spec["case_id"] for spec in specs} == set(SOURCE_BOUND_D11_REMAINDER)
    for spec in specs:
        observed = orchestration_probe(**spec["arguments"])
        verdict = orchestration_oracle(spec["arguments"], observed)
        assert verdict["ok"] is True, (spec["case_id"], observed, verdict)
        assert observed["fixture"]["seed"] == int(spec["case_id"][-4:])
