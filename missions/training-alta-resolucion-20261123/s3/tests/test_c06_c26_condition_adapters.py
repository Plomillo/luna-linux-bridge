from __future__ import annotations
import subprocess
import hashlib, json
from pathlib import Path
import pytest
import condition_adapters_c06_c26 as adapters
from condition_adapters_c06_c26 import SPECS, EXECUTORS, VALIDATORS, _inventory, _adjudicate_condition


def test_all_c06_c26_conditions_have_distinct_callable_executor_and_validator():
    expected={f'C{i:02d}' for i in range(6,27)}
    assert set(SPECS)==expected
    assert set(EXECUTORS)==expected
    assert set(VALIDATORS)==expected
    for cid in expected:
        assert callable(EXECUTORS[cid])
        assert callable(VALIDATORS[cid])
        assert EXECUTORS[cid].__name__ != VALIDATORS[cid].__name__


def test_each_condition_has_its_own_contract_title_test_suite_and_deliverables():
    for cid,spec in SPECS.items():
        assert spec['title']
        assert spec['tests'] and len(spec['tests'])==len(set(spec['tests']))
        assert spec['required'] and len(spec['required'])==len(set(spec['required']))
        assert spec['claims'] and len(spec['claims'])==len(set(spec['claims']))


def test_c06_executor_cannot_pass_without_fifth_order_evidence(tmp_path, monkeypatch):
    # Build a transcript-shaped fixture without running the suite; the independent
    # adjudicator must still HOLD because the M0/M1/M2 proof artifact is absent.
    spec=SPECS['C06']
    monkeypatch.setattr(adapters,'REPORTS',tmp_path/'isolated-reports')
    report={'condition_id':'C06','executor_id':'CUSTOSZ_V12_C06_EXECUTOR_V1',
            'status':'PASS','test_results':[{'test_file':x,'status':'PASS'} for x in spec['tests']],
            'missing_required_deliverables':[x for x in spec['required'] if not adapters._deliverable_path(x).exists()],
            'evidence_inventory':[]}
    (tmp_path/'executor-report.json').write_text(json.dumps(report))
    receipt=_adjudicate_condition('C06',tmp_path)
    assert receipt['verdict']=='HOLD'
    assert receipt['criteria_coverage_complete'] is False
    assert receipt['semantic_verdict']=='HOLD'
    assert receipt['semantic_reason']=='SEMANTIC_EVIDENCE_MISSING'


def test_evidence_inventory_is_content_addressed_and_rejects_symlinks(tmp_path):
    item=tmp_path/'artifact.txt'; item.write_text('original')
    before=_inventory(tmp_path)
    assert before[0]['sha256']==hashlib.sha256(b'original').hexdigest()
    item.write_text('tampered')
    after=_inventory(tmp_path)
    assert before[0]['sha256'] != after[0]['sha256']
    link=tmp_path/'link'; link.symlink_to(item)
    with pytest.raises(ValueError,match='EVIDENCE_SYMLINK_FORBIDDEN'):
        _inventory(tmp_path)


def test_c18_live_report_missing_is_an_explicit_hold(tmp_path,monkeypatch):
    monkeypatch.setattr(adapters,'REPORTS',tmp_path)
    result=adapters._validate_live_condition_report('C18')
    assert result['verdict']=='HOLD'
    assert result['reason']=='LIVE_CONDITION_REPORT_MISSING'
    assert result['missing_report']=='C18_WEBHOOKS_BRIDGE_VALIDATION.json'


def test_c18_live_report_rejects_unbound_source_hashes(tmp_path,monkeypatch):
    monkeypatch.setattr(adapters,'REPORTS',tmp_path)
    report={'condition_id':'C18','status':'PASS','webhook_signature_verified_by_receiver':True,
      'delivery_id_idempotency_pass':True,'actions_workflow_run_id':42,
      'workflow_logs_sha256':'a'*64,'artifacts_inventory_sha256':'b'*64,
      'remote_local_reconciliation_pass':True,'source_commit':'e8683182b6b72d03c87246ec4f34fcd2f91ed6c7','source_sha256':{}}
    (tmp_path/'C18_WEBHOOKS_BRIDGE_VALIDATION.json').write_text(json.dumps(report))
    result=adapters._validate_live_condition_report('C18')
    assert result['verdict']=='HOLD'
    assert result['reason']=='C18_SOURCE_HASH_BINDING_MISMATCH'


def test_c18_live_report_requires_both_signed_event_deliveries(tmp_path,monkeypatch):
    monkeypatch.setattr(adapters,'REPORTS',tmp_path)
    source_files={
      'runtime/custoszv12/c18_live_executor.py':adapters.S3/'runtime/custoszv12/c18_live_executor.py',
      'runtime/custoszv12/c06_c26_campaign_worker.py':adapters.S3/'runtime/custoszv12/c06_c26_campaign_worker.py',
      'runtime/louksna-agent/webhook_receiver.py':adapters.S3/'runtime/louksna-agent/webhook_receiver.py',
      'runtime/louksna-agent/webhook_server.py':adapters.S3/'runtime/louksna-agent/webhook_server.py',
      'runtime/louksna-agent/actions_bridge.py':adapters.S3/'runtime/louksna-agent/actions_bridge.py',
      'runtime/custoszv12/condition_adapters_c06_c26.py':adapters.S3/'runtime/custoszv12/condition_adapters_c06_c26.py',
      '.github/workflows/c18-webhook-bridge.yml':adapters.ROOT/'.github/workflows/c18-webhook-bridge.yml'}
    report={'condition_id':'C18','status':'PASS','webhook_signature_verified_by_receiver':True,
      'delivery_id_idempotency_pass':True,'actions_workflow_run_id':42,
      'workflow_logs_sha256':'a'*64,'artifacts_inventory_sha256':'b'*64,
      'remote_local_reconciliation_pass':True,'source_commit':'e8683182b6b72d03c87246ec4f34fcd2f91ed6c7',
      'source_sha256':{k:hashlib.sha256(subprocess.check_output([
            'git','-C',str(adapters.ROOT),'show',
            f"e8683182b6b72d03c87246ec4f34fcd2f91ed6c7:{v.relative_to(adapters.ROOT).as_posix()}"
          ])).hexdigest() for k,v in source_files.items()},
      'operations':{'task_id':'task-c18','plan_id':'plan-c18','plan_sha256':'c'*64,
        'all_events_in_v11_outbox':True,'no_secret_material_in_evidence':True},
      'webhook_active':True,'app_events':['push','pull_request','issues','workflow_run','check_suite','create','delete'],
      'deliveries':[{'event':'workflow_run','remote_status_code':202}],
      'github_audit_event_delta':2,'github_audit_outbox_delta':2}
    (tmp_path/'C18_WEBHOOKS_BRIDGE_VALIDATION.json').write_text(json.dumps(report))
    result=adapters._validate_live_condition_report('C18')
    assert result['verdict']=='HOLD'
    assert result['reason']=='C18_REMOTE_DELIVERY_RECONCILIATION_INCOMPLETE'
    report['deliveries']=[{'event':'push','remote_status_code':202},
      {'event':'workflow_run','remote_status_code':202},
      {'event':'check_suite','remote_status_code':202}]
    (tmp_path/'C18_WEBHOOKS_BRIDGE_VALIDATION.json').write_text(json.dumps(report))
    accepted=adapters._validate_live_condition_report('C18')
    assert accepted['verdict']=='PASS'
    assert accepted['validated_fields']==['webhook_signature_verified_by_receiver','delivery_id_idempotency_pass',
      'actions_workflow_run_id','workflow_logs_sha256','artifacts_inventory_sha256','remote_local_reconciliation_pass']

def test_v12_worker_binds_adapter_deliverable_inventory_to_live_report_root(tmp_path, monkeypatch):
    import sys
    runtime = Path(__file__).resolve().parents[1] / "runtime" / "custoszv12"
    sys.path.insert(0, str(runtime))
    import c06_c26_campaign_worker as worker

    stale = tmp_path / "stale"
    monkeypatch.setattr(worker, "OUT", tmp_path / "live")
    monkeypatch.setattr(worker.adapters, "REPORTS", stale)
    worker.bind_condition_report_root()
    assert worker.adapters.REPORTS == tmp_path / "live"

def test_generic_executor_inventory_uses_same_deliverable_resolver_as_validator():
    import pathlib
    adapter = pathlib.Path(__file__).resolve().parents[1] / "runtime" / "custoszv12" / "condition_adapters_c06_c26.py"
    source = adapter.read_text()
    assert "p=_deliverable_path(rel)" in source
    assert "else (S3/rel)" not in source

def test_v12_worker_dispatches_c26_live_vm_executor_and_skips_external_report_wait():
    import pathlib
    worker = pathlib.Path(__file__).resolve().parents[1] / "runtime" / "custoszv12" / "c06_c26_campaign_worker.py"
    source = worker.read_text()
    assert 'elif cid=="C26":' in source
    assert 'c26_live_executor.py' in source
    assert '"C26"} and not (OUT/LIVE_REPORTS[cid]).is_file()' in source

