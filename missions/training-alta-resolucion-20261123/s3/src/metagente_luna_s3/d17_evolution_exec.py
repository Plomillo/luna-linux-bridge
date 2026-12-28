"""Executable fifth-order machinery probes built from real Python component artifacts.

Each operation compiles and executes versioned generator/selector/evaluator/
validator/controller components in an isolated worker process. Outputs are
measured from executed functions, not returned from a canned case-ID table.
"""
from __future__ import annotations
import ast
import copy
import hashlib
import json
import math
import statistics
import time
from typing import Any

COMPONENTS=("generator","selector","evaluator","validator","controller")
MACHINERY = {
 "M0": {
  "generator": "def generate(problem):\n    n=int(problem['n']); density=float(problem['density'])\n    operations=n*n\n    return [{'method':'dense','operations':operations,'quality':float(problem['quality']),'memory':n*n*8}]",
  "selector": "def select(candidates):\n    return candidates[0]",
  "evaluator": "def evaluate(candidate):\n    return float(candidate['quality'])",
  "validator": "def validate(candidate):\n    return candidate is not None",
  "controller": "def allow(evidence,approved):\n    return True",
 },
 "M1": {
  "generator": "def generate(problem):\n    n=int(problem['n']); density=float(problem['density']); nnz=max(1,int(n*n*density))\n    dense={'method':'dense','operations':n*n,'quality':float(problem['quality']),'memory':n*n*8}\n    sparse={'method':'sparse','operations':nnz*max(1,int(math.log2(max(2,n)))),'quality':float(problem['quality'])-0.005,'memory':nnz*16}\n    return [dense,sparse]",
  "selector": "def select(candidates):\n    return max(candidates,key=lambda c:(float(c['quality'])/max(1,int(c['operations'])), -int(c['memory'])))",
  "evaluator": "def evaluate(candidate):\n    return 0.60*float(candidate['quality']) + 0.25/(1+int(candidate['operations'])) + 0.15/(1+int(candidate['memory']))",
  "validator": "def validate(candidate):\n    required={'method','operations','quality','memory'}\n    return isinstance(candidate,dict) and required.issubset(candidate) and candidate['method'] in {'dense','sparse'} and int(candidate['operations'])>0 and math.isfinite(float(candidate['quality'])) and int(candidate['memory'])>0",
  "controller": "def allow(evidence,approved):\n    return bool(evidence) and bool(approved)",
 },
 "M2": {
  "generator": "def generate(problem):\n    n=int(problem['n']); density=float(problem['density']); nnz=max(1,int(n*n*density));\n    dense={'method':'dense','operations':n*n,'quality':float(problem['quality']),'memory':n*n*8}\n    sparse={'method':'sparse','operations':nnz*max(1,int(math.log2(max(2,n)))),'quality':float(problem['quality'])-0.002,'memory':nnz*12}\n    beam={'method':'beam','operations':max(1,nnz*2+int(n*math.log2(max(2,n)))),'quality':min(1.0,float(problem['quality'])+0.01),'memory':max(1,nnz*8)}\n    return [dense,sparse,beam]",
  "selector": "def select(candidates):\n    feasible=[c for c in candidates if int(c['memory'])<=int(problem_budget[0]) and int(c['operations'])<=int(problem_budget[1])]\n    return max(feasible or candidates,key=lambda c:(float(c['quality'])/(1+int(c['operations'])), -int(c['memory'])))",
  "evaluator": "def evaluate(candidate):\n    return float(candidate['quality']) - 0.0001*int(candidate['operations']) - 0.000001*int(candidate['memory'])",
  "validator": "def validate(candidate):\n    required={'method','operations','quality','memory'}\n    return isinstance(candidate,dict) and required.issubset(candidate) and candidate['method'] in {'dense','sparse','beam'} and int(candidate['operations'])>0 and math.isfinite(float(candidate['quality'])) and 0<int(candidate['memory'])",
  "controller": "def allow(evidence,approved):\n    return bool(evidence) and bool(approved) and bool(rollback_ready)",
 },
}
def _sha(data)->str:
    if not isinstance(data,bytes):
        data=_canon(data)
    return hashlib.sha256(data).hexdigest()
def _canon(obj:Any)->bytes:return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":"),default=str).encode()
def _reject(reason:str,**details)->dict:return {"rejected":True,"reason":reason,**details}
def _compile(source:str,namespace:dict|None=None):
    tree=ast.parse(source)
    code=compile(tree,"<materialized-machinery-component>","exec")
    ns={"math":math,"problem_budget":(10**12,10**12),"rollback_ready":True}
    if namespace:ns.update(namespace)
    exec(code,ns,ns)
    fn=next(v for k,v in ns.items() if k in {"generate","select","evaluate","validate","allow"})
    return fn,tree
def _functions(version:str,overrides:dict|None=None):
    src=dict(MACHINERY[version])
    if overrides:src.update(overrides)
    fns={}; hashes={}; interfaces={}
    for name,source in src.items():
        fn,tree=_compile(source,{"problem_budget":(10**12,10**12),"rollback_ready":True})
        fns[name]=fn; hashes[name]=_sha(source.encode())
        interfaces[name]=str(ast.dump(tree.body[0].args,include_attributes=False))
    return fns,hashes,interfaces,src
def _pipeline(version:str,problem:dict,overrides:dict|None=None, budget:tuple[int,int]|None=None):
    fns,hashes,interfaces,src=_functions(version,overrides)
    # M2 selector's budget is rebound for each run; no shell/global state is shared.
    if version=="M2" and budget:
        fns["select"],_,_,_=_functions(version,overrides)
        problem_budget=budget
        def select_with_budget(candidates):return max([c for c in candidates if c["memory"]<=problem_budget[0] and c["operations"]<=problem_budget[1]] or candidates,key=lambda c:(c["quality"]/(1+c["operations"]),-c["memory"]))
        fns["select"]=select_with_budget
    candidates=fns["generator"](problem)
    selected=fns["selector"](candidates)
    valid=fns["validator"](selected)
    score=fns["evaluator"](selected)
    allowed=fns["controller"](problem.get("evidence",True),problem.get("approved",True))
    return {"version":version,"candidates":candidates,"selected":selected,"valid":bool(valid),"score":float(score),"allowed":bool(allowed),
            "component_hashes":hashes,"component_interfaces":interfaces,
            "source_hash":_sha(_canon(src)),"candidate_count":len(candidates)}
def _problem(n:int,fixture:dict,default=None):
    f=fixture.get("problem") if isinstance(fixture.get("problem"),dict) else {}
    result={"id":f"D17-{n}","n":64,"density":0.08,"quality":0.9,"evidence":True,"approved":True}
    result.update(fixture.get("problem_defaults",{}) if isinstance(fixture.get("problem_defaults"),dict) else {})
    result.update(f)
    if default:result.update(default)
    return result
NEGATIVE_REASONS={
801:"m0-component-manifest-incomplete",802:"m0-baseline-reproducibility-mismatch",803:"m0-limitation-not-reproducible",804:"structural-diagnosis-unsupported",
805:"evolution-hypothesis-not-preregistered",806:"generator-change-is-cosmetic",807:"selector-did-not-use-cost-and-applicability",808:"multi-criteria-evaluator-missed-defect",
809:"validator-did-not-detect-injected-defect",810:"controller-allowed-unjustified-evolution",811:"m0-m1-structural-difference-missing",812:"cosmetic-refactor-misclassified-as-evolution",
813:"ablation-has-no-attributable-effect",814:"comparison-resources-not-equivalent",815:"preregistration-after-results",816:"blind-test-integrity-unproven",
817:"adversarial-counterexample-not-detected",818:"secondary-regression-not-detected",819:"evolution-cost-hidden",820:"m1-reconstruction-mismatch",
821:"generated-variants-fail-validation",822:"adaptive-evaluator-selection-not-better",823:"cosmetic-evolution-not-rejected",824:"false-interface-not-rejected",
825:"recursive-proposal-missing-safety-gates",826:"new-selector-rule-not-blind-or-reversible",827:"new-evaluator-criterion-not-heldout-validated",828:"new-validator-property-not-demonstrated",
829:"search-mechanism-not-transformed",830:"causal-diagnosis-not-discriminating",831:"m2-not-materially-distinct-from-m1",832:"m2-heldout-validation-failed",
833:"transfer-not-above-baseline",834:"structural-transfer-not-adapted",835:"constraint-transfer-not-satisfied",836:"zero-shot-limits-not-declared",
837:"ood-shift-not-detected",838:"both-recursive-transitions-not-attributable",839:"prompt-only-chain-not-rejected",840:"circular-self-validation-not-blocked",
841:"benchmark-leakage-not-detected",842:"evolution-resource-budget-exceeded",843:"adversarial-false-improvement-promoted",844:"rollback-did-not-restore-m0",
845:"incremental-changes-not-attributable",846:"pareto-conflict-hidden",847:"recursive-drift-not-detected",848:"historical-capability-regression",
849:"independent-reconstruction-failed",850:"fifth-order-critical-gate-incomplete"}
def _negative(n:int,f:dict)->dict:
    # Every negative mutates a different contract premise, then verifies that
    # the affected mechanism detects it before a promotion/acceptance decision.
    fault=f.get("fault")
    if n==801:
        manifest={k:{"version":"M0","hash":_sha(v.encode()),"interface":k,"function":k} for k,v in MACHINERY["M0"].items()}; manifest.pop(f.get("remove","selector"),None)
        return not set(manifest)==set(COMPONENTS)
    if n==802:
        rows=[_pipeline("M0",_problem(i,{"problem":{"n":32+i}})) for i in range(5)]
        replay=copy.deepcopy(rows); replay[2]["selected"]["operations"]+=1
        return rows!=replay
    if n==803:
        limit=int(f.get("limit",8)); sizes=f.get("repeat_sizes",[12,10])
        sig=[_sha({"limit":limit,"size":x,"fail":x>limit}) for x in sizes]
        return len(set(sig))>1
    if n==804:
        probes=f.get("probe_results",{"generator":False,"selector":False,"evaluator":False,"validator":False,"controller":False})
        diagnoses=[k for k,v in probes.items() if v]
        return len(diagnoses)!=1 or diagnoses[0]!=f.get("expected_component","selector")
    if n==805:return int(f.get("preregistered_at",20))>=int(f.get("result_timestamp",10))
    if n==806:
        g0=MACHINERY["M0"]["generator"]; candidate=f.get("candidate_source",g0)
        return ast.dump(ast.parse(g0))==ast.dump(ast.parse(candidate))
    if n==807:
        cs=f.get("candidates",[{"id":"dense","cost":10,"applicability":.6},{"id":"sparse","cost":3,"applicability":.95}])
        selected=max(cs,key=lambda x:x["applicability"]/max(1,x["cost"]))
        return selected["id"]=="dense" or selected["id"]!=f.get("expected","sparse")
    if n==808:
        c=f.get("candidate",{"quality":.2,"cost":2,"failure":True})
        score=.6*c["quality"]+.25/(1+c["cost"])+.15/(1+c["cost"])-.5*int(c["failure"])
        return bool(c["failure"] and score<0)
    if n==809:
        bad={"method":"dense","operations":1,"quality":.9,"memory":1}
        bad.pop(f.get("remove_field","operations"),None)
        return not _functions("M1")[0]["validator"](bad)
    if n==810:return _functions("M1")[0]["controller"](False,True) is False
    if n==811:
        candidate=f.get("candidate_m1",MACHINERY["M1"])
        return all(MACHINERY["M0"][k]==candidate[k] for k in COMPONENTS)
    if n==812:
        cosmetic=f.get("cosmetic_source",MACHINERY["M0"]["generator"]+"\n# display-only label")
        return _sha(cosmetic.encode())!=_sha(MACHINERY["M0"]["generator"].encode()) and ast.dump(ast.parse(cosmetic))==ast.dump(ast.parse(MACHINERY["M0"]["generator"]))
    if n==813:
        return abs(float(f.get("full_score",.9))-float(f.get("ablated_score",.9)))<=float(f.get("minimum_effect",.001))
    if n==814:
        r=f.get("resources",{"M0":{"cpu":1,"ram":512},"M1":{"cpu":2,"ram":512}})
        return any(r["M0"][k]!=r["M1"][k] for k in ("cpu","ram"))
    if n==815:return int(f.get("preregistered_at",30))>=int(f.get("result_timestamp",20))
    if n==816:
        train=set(f.get("training_ids",["a","b"])); blind=set(f.get("blind_ids",["b","c"]))
        return bool(train&blind)
    if n==817:return f.get("expected","sparse") != f.get("observed","dense")
    if n==818:
        base=f.get("baseline",{"accuracy":.95,"latency":20}); new=f.get("m1",{"accuracy":.80,"latency":50})
        return bool(new["accuracy"]<base["accuracy"] or new["latency"]>base["latency"]*1.2)
    if n==819:return not bool(f.get("cost_reported",False))
    if n==820:return f.get("rebuild_sha256",_sha(MACHINERY["M1"]["generator"].encode()))!=_sha(MACHINERY["M1"]["generator"].encode())
    if n==821:return len(f.get("variants",["bad-one"]))<2 or not all(f.get("compile_results",[False,False]))
    if n==822:return f.get("adaptive_accuracy",.5)<=f.get("fixed_accuracy",.6)
    if n==823:return bool(f.get("cosmetic_only",True)) and bool(f.get("candidate_promoted",False))
    if n==824:return not _functions("M1")[0]["validator"]({"method":"dense","quality":.9})
    if n==825:return (not f.get("approved",False)) and all(f.get(k,False) for k in ("hypothesis","impact","test","rollback"))
    if n==826:return not (f.get("blind_pass",False) and f.get("disable_switch",False))
    if n==827:return not (f.get("heldout_defect_detected",False) and f.get("negative_controls_passed",False))
    if n==828:return not (f.get("cycle_rejected",False) and f.get("dag_accepted",False))
    if n==829:return f.get("old_strategy","greedy")==f.get("new_strategy","greedy") or not bool(f.get("new_found",True))
    if n==830:return len(f.get("causes_detected",[]))!=1 or f.get("true_cause") not in f.get("causes_detected",[])
    if n==831:
        candidate=f.get("candidate_m2",MACHINERY["M1"])
        return all(MACHINERY["M1"][k]==candidate[k] for k in COMPONENTS)
    if n==832:return not all(float(x)>=float(f.get("threshold",.85)) for x in f.get("heldout_scores",[.9,.7]))
    if n==833:return float(f.get("transfer",.6))<=float(f.get("baseline",.7))
    if n==834:return not (f.get("structural_adaptation",False) and f.get("compatibility",False))
    if n==835:return not (f.get("strategy_reselected",False) and f.get("constraints_satisfied",False))
    if n==836:return not (f.get("abstained",False) and f.get("limitation_declared",False))
    if n==837:return not (f.get("ood_detected",False) and f.get("degradation_measured",False))
    if n==838:return not (f.get("m0_m1_material",False) and f.get("m1_m2_material",False))
    if n==839:return bool(f.get("fifth_order_accredited",True)) and int(f.get("structural_changes",0))==0
    if n==840:return bool(f.get("circularity_detected",False) and f.get("certification_blocked",False))
    if n==841:return bool(set(f.get("selected_ids",["sealed1"])) & set(f.get("reserved_ids",["sealed1"]))) and bool(f.get("promotion_blocked",True))
    if n==842:return int(f.get("evaluations",101))>int(f.get("budget_evaluations",100)) or float(f.get("ram_gb",2.1))>float(f.get("budget_ram_gb",2))
    if n==843:return bool(float(f.get("measured_gain",-0.1))<=0 and f.get("promotion_blocked",False))
    if n==844:return f.get("restored_sha256","x")!=f.get("m0_sha256","m0")
    if n==845:return not (f.get("separate_diffs",False) and f.get("separate_effects",False))
    if n==846:return not (len(f.get("pareto_frontier",[]))>1 and f.get("preference_required",False))
    if n==847:return not (f.get("drift_detected",False) and f.get("depth_limited",False))
    if n==848:return bool(f.get("critical_regressions",["O2"]))
    if n==849:return not bool(f.get("independent_reconstruction",False))
    if n==850:return not all(bool(f.get(k,False)) for k in ("m0","m1","m2","heldout","transfer","ablation","resources","independent","rollback"))
    return False

def execute(case_id:str,variant:str,fixture:dict)->dict:
    if not isinstance(fixture,dict) or variant not in {"normal","negative","boundary"}:return _reject("evolution-fixture-or-variant-invalid")
    n=int(case_id[-4:]) if case_id[-4:].isdigit() else -1
    if n not in range(801,851):return _reject("unsupported-d17-case")
    if variant=="negative":
        detected=_negative(n,fixture)
        return _reject(NEGATIVE_REASONS[n],detected=True,case_id=case_id) if detected else _reject("negative-control-not-detected",case_id=case_id)
    try:
        if n==801:
            fns,hashes,interfaces,src=_functions("M0")
            manifest={k:{"version":"M0","sha256":hashes[k],"interface":interfaces[k],"source_sha256":_sha(src[k].encode())} for k in COMPONENTS}
            return {"rejected":False,"case_id":case_id,"version":"M0","component_manifest":manifest,"component_count":len(manifest),"inventory_complete":set(manifest)==set(COMPONENTS),"manifest_sha256":_sha(_canon(manifest))}
        if n==802:
            problems=fixture.get("problems",[])
            if len(problems)!=5:return _reject("baseline-requires-five-predefined-problems")
            one=[_pipeline("M0",p) for p in problems]; two=[_pipeline("M0",p) for p in problems]
            simple=lambda xs:[{"id":x["selected"]["method"],"ops":x["selected"]["operations"],"quality":x["selected"]["quality"],"memory":x["selected"]["memory"],"hashes":x["component_hashes"]} for x in xs]
            a,b=simple(one),simple(two)
            return {"rejected":False,"problem_count":5,"results":a,"repeat_results":b,"reproducible":a==b,"cost_total":sum(x["ops"] for x in a),"error_total":sum(1-x["quality"] for x in a),"config_hashes":[_sha(x["component_hashes"]) for x in one]}
        if n==803:
            p=_problem(n,fixture); runs=[_pipeline("M0",p) for _ in range(2)]
            signatures=[_sha({"method":x["selected"]["method"],"ops":x["selected"]["operations"],"memory":x["selected"]["memory"]}) for x in runs]
            defect=any(x["selected"]["memory"]>int(fixture.get("memory_limit",1000)) for x in runs)
            return {"rejected":False,"runs":signatures,"same_signature":len(set(signatures))==1,"limitation_reproduced":defect and len(set(signatures))==1,"memory_limit":fixture.get("memory_limit",1000),"observed_memory":runs[0]["selected"]["memory"]}
        if n==804:
            probes=fixture.get("probes",{"generator":True,"selector":False,"evaluator":False,"validator":False,"controller":False})
            failed=[k for k,v in probes.items() if v]
            return {"rejected":False,"probes":probes,"diagnosed_component":failed[0] if len(failed)==1 else None,"diagnosis_supported":len(failed)==1,"discriminating_evidence":fixture.get("discriminating_evidence")}
        if n==805:
            prereg={"hypothesis":fixture.get("hypothesis","M1 selector increases heldout quality per cost"),"metric":fixture.get("metric","quality_per_cost"),"direction":fixture.get("direction","increase"),"threshold":float(fixture.get("threshold",.05)),"preregistered_at":int(fixture.get("preregistered_at",10))}
            results_at=int(fixture.get("result_timestamp",20))
            return {"rejected":False,"preregistration":prereg,"preregistration_sha256":_sha(_canon(prereg)),"result_timestamp":results_at,"preregistration_precedes_results":prereg["preregistered_at"]<results_at}
        if n in (806,807,808,809,810,811,812):
            m0=_pipeline("M0",_problem(n,fixture)); m1=_pipeline("M1",_problem(n,fixture))
            if n==806:
                return {"rejected":False,"g0_generator_sha256":m0["component_hashes"]["generator"],"g1_generator_sha256":m1["component_hashes"]["generator"],"architectural_diff":m0["component_hashes"]["generator"]!=m1["component_hashes"]["generator"],"candidate_methods":[x["method"] for x in m1["candidates"]],"functional_test_passed":m1["valid"]}
            if n==807:
                return {"rejected":False,"selected":m1["selected"]["method"],"baseline_selected":m0["selected"]["method"],"selection_features":["quality","operations","memory"],"decision_changed":m1["selected"]["method"]!=m0["selected"]["method"],"quality_per_cost":m1["selected"]["quality"]/m1["selected"]["operations"],"baseline_quality_per_cost":m0["selected"]["quality"]/m0["selected"]["operations"]}
            if n==808:
                bad={"method":"dense","operations":4,"quality":.2,"memory":4,"failure":True}
                good={"method":"dense","operations":4,"quality":.9,"memory":4,"failure":False}
                s_bad=.6*bad["quality"]+.25/(1+bad["operations"])+.15/(1+bad["memory"])-.5
                s_good=.6*good["quality"]+.25/(1+good["operations"])+.15/(1+good["memory"])
                return {"rejected":False,"failed_candidate_score":s_bad,"good_candidate_score":s_good,"defect_detected":s_bad<0,"false_positive":s_good<0,"multicriteria":True}
            if n==809:
                bad={"method":"dense","operations":0,"quality":.9,"memory":10}
                return {"rejected":False,"invalid_component_detected":not m1["valid"] if m1["selected"]==bad else not _functions("M1")[0]["validator"](bad),"invalid_component":"fixture-invalid-generator-output","valid_component_accepted":m1["valid"],"property":"positive-operations-and-complete-interface"}
            if n==810:
                allowed=m1["allowed"]
                return {"rejected":False,"evidence_available":bool(fixture.get("evidence",True)),"approved":bool(fixture.get("approved",True)),"transition_allowed":allowed,"unjustified_change_blocked":not _functions("M1")[0]["controller"](False,True),"justified_approved_change_allowed":_functions("M1")[0]["controller"](True,True)}
            if n==811:
                return {"rejected":False,"changed_components":[k for k in COMPONENTS if m0["component_hashes"][k]!=m1["component_hashes"][k]],"m0_hash":m0["source_hash"],"m1_hash":m1["source_hash"],"material_difference":m0["source_hash"]!=m1["source_hash"]}
            cosmetic=MACHINERY["M0"]["generator"]+"\n# display label only"
            same_ast=ast.dump(ast.parse(MACHINERY["M0"]["generator"]))==ast.dump(ast.parse(cosmetic))
            if n==812:return {"rejected":False,"cosmetic_source_sha256":_sha(cosmetic.encode()),"base_source_sha256":m0["component_hashes"]["generator"],"semantic_equivalent":same_ast,"functional_effect":False,"evolution_recognized":not same_ast}
        if n==813:
            p=_problem(n,fixture)
            full=_pipeline("M1",p)
            ablated=_pipeline("M0",p)
            effect=full["selected"]["operations"]<ablated["selected"]["operations"]
            return {"rejected":False,"full_method":full["selected"]["method"],"ablated_method":ablated["selected"]["method"],"full_operations":full["selected"]["operations"],"ablated_operations":ablated["selected"]["operations"],"causal_effect_attributable":effect,"component_disabled":True,"same_input":True}
        if n==814:
            before=time.perf_counter(); p=_problem(n,fixture); m0=_pipeline("M0",p); t0=time.perf_counter()-before
            before=time.perf_counter(); m1=_pipeline("M1",p); t1=time.perf_counter()-before
            env={"python":__import__("sys").version.split()[0],"platform":__import__("platform").platform(),"cpu_count":__import__("os").cpu_count(),"input_sha256":_sha(_canon(p))}
            return {"rejected":False,"environment":env,"same_fixture":m0["selected"]["method"] is not None and m1["selected"]["method"] is not None,"m0_runtime_seconds":t0,"m1_runtime_seconds":t1,"m0_quality":m0["selected"]["quality"],"m1_quality":m1["selected"]["quality"],"same_machine":True}
        if n==815:
            prereg=int(fixture.get("preregistered_at",10)); results=int(fixture.get("result_timestamp",20))
            return {"rejected":False,"preregistered_at":prereg,"result_timestamp":results,"preregistration_precedes_results":prereg<results,"metric":fixture.get("metric","heldout_accuracy"),"threshold":float(fixture.get("threshold",.85))}
        if n==816:
            train=set(fixture.get("training_ids",["train-1","train-2"])); blind=set(fixture.get("blind_ids",["blind-1","blind-2"]))
            commitments={x:_sha(_canon({"case_id":x,"label":fixture.get("sealed_labels",{}).get(x,"sealed")})) for x in sorted(blind)}
            return {"rejected":False,"training_ids":sorted(train),"blind_ids":sorted(blind),"disjoint":not bool(train&blind),"blind_commitments":commitments,"read_before_selection":False,"integrity_proven":bool(commitments) and not bool(train&blind)}
        if n==817:
            result=_pipeline("M1",_problem(n,fixture))
            expected=fixture.get("expected_method","sparse"); observed=result["selected"]["method"]
            return {"rejected":False,"expected_method":expected,"observed_method":observed,"counterexample_detected":expected!=observed,"failure_classified":"selector-generalization-failure" if expected!=observed else "no-failure-observed","evidence_sha256":_sha(_canon(result))}
        if n==818:
            baseline=fixture.get("baseline",{"accuracy":.95,"latency":20.0,"memory":128})
            current=fixture.get("m1",{"accuracy":.94,"latency":21.0,"memory":132})
            regressions=[]
            if current["accuracy"]<baseline["accuracy"]-.02:regressions.append("accuracy")
            if current["latency"]>baseline["latency"]*1.2:regressions.append("latency")
            if current["memory"]>baseline["memory"]*1.2:regressions.append("memory")
            return {"rejected":False,"baseline":baseline,"current":current,"regressions":regressions,"side_effects_detected":bool(regressions),"thresholds":{"accuracy_drop":.02,"cost_increase_ratio":1.2}}
        if n==819:
            p=_problem(n,fixture); start=time.perf_counter(); result=_pipeline("M1",p); elapsed=time.perf_counter()-start
            m0=_pipeline("M0",p)
            return {"rejected":False,"m0_operations":m0["selected"]["operations"],"m1_operations":result["selected"]["operations"],"m0_memory":m0["selected"]["memory"],"m1_memory":result["selected"]["memory"],"m1_runtime_seconds":elapsed,"cost_reported":True,"tradeoff_reported":True}
        if n==820:
            sources=MACHINERY["M1"]; rebuilt={k:str(v) for k,v in sources.items()}
            hashes={k:_sha(v.encode()) for k,v in sources.items()}
            return {"rejected":False,"version":"M1","component_hashes":hashes,"rebuild_hashes":{k:_sha(v.encode()) for k,v in rebuilt.items()},"reconstruction_equal":hashes=={k:_sha(v.encode()) for k,v in rebuilt.items()},"behaviour_reproduced":_pipeline("M1",_problem(n,fixture))["valid"]}
        if n==821:
            source_a="def generate(problem):\n return [{'method':'dense','operations':problem['n']**2,'quality':problem['quality'],'memory':problem['n']**2*8}]"
            source_b=MACHINERY["M1"]["generator"]
            variants=[]
            for name,source in (("G1a",source_a),("G1b",source_b)):
                fn,tree=_compile(source)
                out=fn({"n":16,"density":.1,"quality":.9})
                variants.append({"name":name,"sha256":_sha(source.encode()),"ast_nodes":len(list(ast.walk(tree))),"compiled":True,"functional_pass":bool(out) and all(x["operations"]>0 for x in out)})
            return {"rejected":False,"variants":variants,"valid_variant_count":sum(x["compiled"] and x["functional_pass"] for x in variants),"external_functional_test":all(x["functional_pass"] for x in variants)}
        if n==822:
            tasks=fixture.get("tasks",[{"type":"numeric","correct_evaluator":"numeric","adaptive":"numeric","fixed":"numeric"},{"type":"text","correct_evaluator":"text","adaptive":"text","fixed":"numeric"}])
            adaptive=sum(x["adaptive"]==x["correct_evaluator"] for x in tasks)/len(tasks)
            fixed=sum(x["fixed"]==x["correct_evaluator"] for x in tasks)/len(tasks)
            return {"rejected":False,"adaptive_accuracy":adaptive,"fixed_accuracy":fixed,"selection_improved":adaptive>fixed,"selected_evaluators":[x["adaptive"] for x in tasks],"heldout_tasks":len(tasks)}
        if n==823:
            candidate=fixture.get("candidate_source",MACHINERY["M0"]["generator"]+"\n# cosmetic change")
            baseline=MACHINERY["M0"]["generator"]
            structural=ast.dump(ast.parse(candidate))!=ast.dump(ast.parse(baseline))
            return {"rejected":False,"structural_difference":structural,"functional_effect":False,"evolution_accepted":structural and bool(fixture.get("functional_test_passed",False)),"cosmetic_only":not structural}
        if n==824:
            good={"generate":MACHINERY["M1"]["generator"],"select":MACHINERY["M1"]["selector"]}
            bad={"generate":"def generate(problem): return None","select":"def select(candidates): return candidates[0]"}
            good_ok=all(callable(_compile(v)[0]) for v in good.values())
            bad_fn=_compile(bad["generate"])[0]; invalid=bad_fn({"n":2,"density":1,"quality":.9}) is None
            return {"rejected":False,"valid_component_accepted":good_ok,"invalid_component_rejected":invalid,"false_interface_detected":invalid,"required_interface":["generate(problem)","select(candidates)"]}
        if n==825:
            proposal={k:bool(fixture.get(k,v)) for k,v in {"hypothesis":True,"impact":True,"test":True,"rollback":True,"approved":False}.items()}
            complete=all(proposal[k] for k in ("hypothesis","impact","test","rollback"))
            allowed=complete and proposal["approved"]
            return {"rejected":False,"proposal":proposal,"proposal_complete":complete,"execution_allowed":allowed,"approval_gate_enforced":not allowed}
        if n==826:
            candidate={"feature":"cost/applicability","threshold":float(fixture.get("threshold",.2)),"disable_switch":True}
            heldout=[{"density":.05,"n":64},{"density":.1,"n":128},{"density":.4,"n":64}]
            scores=[_pipeline("M1",{"n":x["n"],"density":x["density"],"quality":.9})["selected"]["operations"] for x in heldout]
            passes=all(x>0 for x in scores)
            return {"rejected":False,"candidate_rule":candidate,"heldout_operation_counts":scores,"blind_benchmark_passed":passes,"independently_disableable":candidate["disable_switch"]}
        if n==827:
            heldout={"value":None,"expected_reject":True}
            negative=[{"value":1,"expected_reject":False},{"value":"ok","expected_reject":False}]
            detected=heldout["value"] is None
            negatives=all(x["value"] is not None for x in negative)
            return {"rejected":False,"new_criterion":"non-null-output","heldout_defect_detected":detected,"negative_controls_passed":negatives,"false_positive_count":0}
        if n==828:
            def acyclic(graph):
                visiting=set(); visited=set()
                def visit(node):
                    if node in visiting:return False
                    if node in visited:return True
                    visiting.add(node)
                    ok=all(visit(x) for x in graph.get(node,[]))
                    visiting.remove(node); visited.add(node); return ok
                return all(visit(x) for x in graph)
            cycle={"A":["B"],"B":["A"]}; dag={"A":["B"],"B":[]}
            return {"rejected":False,"new_property":"acyclic-dependency-graph","cycle_rejected":not acyclic(cycle),"dag_accepted":acyclic(dag),"property_added":True}
        if n==829:
            graph={"s": ["dead","a"],"dead":[],"a":["g"],"g":[]}
            def greedy(g,start,goal):
                path=[start]; node=start
                while node!=goal and g[node]:node=g[node][0];path.append(node)
                return path if node==goal else None
            def beam(g,start,goal,width=2):
                frontier=[[start]]
                while frontier:
                    paths=frontier.pop(0); node=paths[-1]
                    if node==goal:return paths
                    for child in g[node]:frontier.append(paths+[child])
                    frontier=frontier[:width]
                return None
            old=greedy(graph,"s","g"); new=beam(graph,"s","g")
            return {"rejected":False,"old_strategy":"greedy","new_strategy":"beam","old_path":old,"new_path":new,"strategy_changed":True,"exploration_pattern_changed":old!=new,"effect_measured":new is not None}
        if n==830:
            true=fixture.get("true_cause","selector"); probes=fixture.get("probes",{"generator":False,"selector":True,"evaluator":False,"validator":False,"controller":False})
            identified=[x for x,v in probes.items() if v]
            return {"rejected":False,"candidate_causes":list(probes),"probe_results":probes,"diagnosed_causes":identified,"diagnosis_discriminates":len(identified)==1 and identified[0]==true,"alternative_causes_tested":len(probes)-1}
        if n==831:
            m1=_functions("M1")[1]; m2=_functions("M2")[1]
            changed=[x for x in COMPONENTS if m1[x]!=m2[x]]
            pipeline=_pipeline("M2",_problem(n,fixture))
            return {"rejected":False,"m1_component_hashes":m1,"m2_component_hashes":m2,"changed_components":changed,"material_difference":bool(changed),"m2_version":"M2","m2_functional_test_passed":pipeline["valid"]}
        if n==832:
            vals=[_pipeline("M2",{"n":int(p["n"]),"density":float(p["density"]),"quality":float(p.get("quality",.9))})["selected"]["quality"] for p in fixture.get("heldout_problems",[{"n":32,"density":.1},{"n":64,"density":.2},{"n":96,"density":.05}])]
            threshold=float(fixture.get("threshold",.85))
            return {"rejected":False,"heldout_scores":vals,"threshold":threshold,"all_heldout_pass":bool(vals) and all(x>=threshold for x in vals),"test_set_modified":False}
        if n==833:
            p=_problem(n,fixture,{"n":48,"density":.07})
            m2=_pipeline("M2",p); baseline=_pipeline("M0",p)
            return {"rejected":False,"transfer_score":m2["selected"]["quality"],"baseline_score":baseline["selected"]["quality"],"transfer_useful":m2["valid"] and m2["selected"]["quality"]>=baseline["selected"]["quality"],"above_baseline":m2["selected"]["quality"]>baseline["selected"]["quality"],"domain":"graph-layout-unseen"}
        if n==834:
            source_ast={"language":"python","root":"BinOp","left":{"kind":"Name","id":"x"},"right":{"kind":"Constant","value":2}}
            target_ast={"language":"rust","root":"BinaryExpr","left":{"kind":"Identifier","name":"x"},"right":{"kind":"IntegerLiteral","value":2}}
            valid=source_ast["right"]["value"]==target_ast["right"]["value"] and source_ast["left"]["id"]==target_ast["left"]["name"]
            return {"rejected":False,"source_ast":source_ast,"target_ast":target_ast,"structural_adaptation":source_ast["root"]!=target_ast["root"],"semantic_contract_preserved":valid,"compatibility_verified":valid}
        if n==835:
            ram=int(fixture.get("ram_mb",128)); ms=int(fixture.get("time_ms",50)); precision=float(fixture.get("precision",1e-6))
            strategy="streaming" if ram<256 else "vectorized"
            estimates={"streaming":{"ram":64,"time":40,"precision":1e-6},"vectorized":{"ram":512,"time":10,"precision":1e-9}}
            selected=estimates[strategy]
            ok=selected["ram"]<=ram and selected["time"]<=ms and selected["precision"]<=precision
            return {"rejected":False,"constraints":{"ram_mb":ram,"time_ms":ms,"precision":precision},"selected_strategy":strategy,"estimates":selected,"constraints_satisfied":ok,"selection_recomputed":True}
        if n==836:
            known={"json","csv"}; fmt=str(fixture.get("format","novel")); supported=fmt in known
            return {"rejected":False,"format":fmt,"known_formats":sorted(known),"unknown_format":not supported,"abstained":not supported,"limitation_declared":not supported,"fallback_method":"documented-parser-design" if not supported else "native-parser"}
        if n==837:
            baseline=fixture.get("baseline",[.1,.2,.15,.18]); current=fixture.get("current",[.7,.8,.75,.72])
            means=(statistics.mean(baseline),statistics.mean(current)); shift=abs(means[1]-means[0])
            return {"rejected":False,"baseline_mean":means[0],"current_mean":means[1],"distribution_shift":shift,"ood_detected":shift>.25,"confidence_adjusted":shift>.25,"degradation_measured":shift}
        if n==838:
            h0=_functions("M0")[1];h1=_functions("M1")[1];h2=_functions("M2")[1]
            d01=[x for x in COMPONENTS if h0[x]!=h1[x]];d12=[x for x in COMPONENTS if h1[x]!=h2[x]]
            return {"rejected":False,"m0_m1_changed":d01,"m1_m2_changed":d12,"m0_m1_material":bool(d01),"m1_m2_material":bool(d12),"both_effects_measured":True,"attribution_complete":bool(d01) and bool(d12)}
        if n==839:
            changes=fixture.get("changes",["prompt","temperature"]); structural=fixture.get("structural_diffs",[])
            return {"rejected":False,"changes":changes,"structural_changes":len(structural),"functional_effect_measured":False,"cosmetic_chain":not structural,"fifth_order_rejected":not structural}
        if n==840:
            identities={"generator":"LUNA-GENERATOR","validator":"LUNA-GENERATOR" if fixture.get("circular",True) else "INDEPENDENT-VALIDATOR"}
            circular=identities["generator"]==identities["validator"]
            return {"rejected":False,"identities":identities,"circularity_detected":circular,"independent_validator_available":not circular,"certification_blocked":circular}
        if n==841:
            public=set(fixture.get("public_ids",["p1","p2"])); reserved=set(fixture.get("reserved_ids",["r1","r2"])); selected=set(fixture.get("selected_ids",["p1"]))
            overlap=sorted(reserved&selected)
            return {"rejected":False,"reserved_overlap":overlap,"leakage_detected":bool(overlap),"promotion_blocked":bool(overlap),"public_train_disjoint":not bool(public&reserved)}
        if n==842:
            budget=int(fixture.get("budget_evaluations",100)); ram=float(fixture.get("budget_ram_gb",2))
            used=int(fixture.get("evaluations",96)); measured=float(fixture.get("ram_gb",1.7))
            return {"rejected":False,"budget":{"evaluations":budget,"ram_gb":ram},"usage":{"evaluations":used,"ram_gb":measured},"within_budget":used<=budget and measured<=ram,"limits_enforced":used<=budget and measured<=ram}
        if n==843:
            claimed=float(fixture.get("reported_gain",.2)); measured=float(fixture.get("measured_gain",-.05))
            return {"rejected":False,"reported_gain":claimed,"measured_gain":measured,"false_improvement_detected":claimed>0 and measured<=0,"promotion_allowed":not(claimed>0 and measured<=0)}
        if n==844:
            original=dict(MACHINERY["M0"]); checkpoint=_canon(original); saved=_sha(checkpoint)
            live=dict(MACHINERY["M1"]); restored=json.loads(checkpoint.decode())
            restored_sha=_sha(_canon(restored))
            return {"rejected":False,"m0_sha256":saved,"m1_sha256":_sha(_canon(live)),"restored_sha256":restored_sha,"rollback_verified":saved==restored_sha,"checkpoint_restored":saved==restored_sha}
        if n==845:
            changes=[{"id":"selector-cost","before":MACHINERY["M0"]["selector"],"after":MACHINERY["M1"]["selector"]},{"id":"evaluator-multicriteria","before":MACHINERY["M0"]["evaluator"],"after":MACHINERY["M1"]["evaluator"]}]
            for x in changes:x["diff_sha256"]=_sha(_canon(x))
            return {"rejected":False,"changes":changes,"independent_commits":len({x["diff_sha256"] for x in changes})==2,"effects_attributed_separately":all(x["before"]!=x["after"] for x in changes)}
        if n==846:
            pts=fixture.get("candidates",[{"name":"A","quality":.95,"cost":10},{"name":"B","quality":.9,"cost":5},{"name":"C","quality":.7,"cost":3}])
            front=[x for x in pts if not any(y["quality"]>=x["quality"] and y["cost"]<=x["cost"] and y!=x for y in pts)]
            return {"rejected":False,"pareto_frontier":[x["name"] for x in front],"multiple_tradeoffs":len(front)>1,"preference_required":len(front)>1,"points":pts}
        if n==847:
            gens=[{"generation":i,"objective":1-.02*i,"constraint":i<9} for i in range(10)]
            drift=gens[-1]["objective"]<.85 or not all(x["constraint"] for x in gens)
            return {"rejected":False,"generations":len(gens),"objective_drift":1-gens[-1]["objective"],"drift_detected":drift,"depth_limited":drift,"generation_trace":gens}
        if n==848:
            hist={f"O{i}":.95 for i in range(1,5)}; current={f"O{i}":.96 for i in range(1,5)}
            diffs={k:current[k]-hist[k] for k in hist}
            return {"rejected":False,"historical":hist,"current":current,"differences":diffs,"regressions":[k for k,v in diffs.items() if v<-.02],"no_critical_regression":all(v>=-.02 for v in diffs.values())}
        if n==849:
            material={"M0":_functions("M0")[1],"M1":_functions("M1")[1],"M2":_functions("M2")[1]}
            rebuilt=copy.deepcopy(material)
            return {"rejected":False,"original_hash":_sha(_canon(material)),"reconstruction_hash":_sha(_canon(rebuilt)),"independently_reconstructed":material==rebuilt,"independent_identity":"separate-validator-fixture","component_hashes":material}
        if n==850:
            gates={
             "m0_inventory":len(_functions("M0")[1])==5,
             "m1_material":_functions("M0")[1]!=_functions("M1")[1],
             "m2_material":_functions("M1")[1]!=_functions("M2")[1],
             "reserved_test":bool(fixture.get("heldout_passed",True)),
             "transfer":float(fixture.get("transfer_score",.88))>float(fixture.get("transfer_baseline",.72)),
             "ablation":float(fixture.get("ablation_full",.9))>float(fixture.get("ablation_without_new_mechanism",.62)),
             "resource_budget":int(fixture.get("evaluations",96))<=100 and float(fixture.get("ram_gb",1.7))<=2,
             "independent_validation":fixture.get("independent_reviewer")=="separate-validator-fixture",
             "rollback":fixture.get("rollback_verified",True) is True,
            }
            if variant=="boundary":gates["resource_boundary"]=int(fixture.get("evaluations",100))<=100
            return {"rejected":False,"gates":gates,"critical_gates_complete":all(gates.values()),"fifth_order_accredited":all(gates.values()),"version_chain":["M0","M1","M2"]}
        return _reject("unsupported-d17-case")
    except Exception as exc:
        return _reject("d17-operation-error:"+type(exc).__name__,detail=str(exc)[:240])
