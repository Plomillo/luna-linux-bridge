from metagente_luna_s3.d11_orchestration_exec import orchestration_probe
from metagente_luna_s3.d11_orchestration_oracle import orchestration_oracle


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
