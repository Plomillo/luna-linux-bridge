"""Independent D14 meta-dataset and objective references for INF-0661–0670."""
from __future__ import annotations

import math


def verify(case_id: str, args: dict, observed: dict) -> dict:
    f = args.get("fixture", {})
    if not isinstance(observed, dict) or observed.get("case_id") != case_id or observed.get("variant") != args.get("variant") or observed.get("rejected") is True:
        return {"ok": False, "method": "independent-binding-or-rejection"}
    try:
        if case_id == "MGL5-INF-0661":
            rows=f["records"]; ids={r["task_id"] for r in rows}; train={r["task_id"] for r in rows if r["split"]=="train"}; test={r["task_id"] for r in rows if r["split"]=="test"}
            ok=observed.get("count")==len(rows) and observed.get("task_ids")==sorted(ids) and observed.get("train_ids")==sorted(train) and observed.get("test_ids")==sorted(test) and observed.get("provenance_complete") is True and not train&test
        elif case_id == "MGL5-INF-0662":
            v=f["vectors"]; n=len(v); d=len(v[0]); values=[x for row in v for x in row]; zero=sum(x==0 for x in values)/len(values); means=[sum(row[j] for row in v)/n for j in range(d)]; var=[sum((row[j]-means[j])**2 for row in v)/n for j in range(d)]
            ok=observed.get("n")==n and observed.get("d")==d and observed.get("sparsity")==zero and observed.get("means")==means and observed.get("variances")==var
        elif case_id == "MGL5-INF-0663":
            rows=f["tasks"]; counts={k:sum(r["difficulty"]==k for r in rows) for k in ("easy","medium","hard")}; missing=[k for k in f["difficulty_levels"] if counts[k]==0]
            ok=observed.get("counts")==counts and observed.get("missing_levels")==missing and observed.get("generalization")==("LIMITED" if missing else "COVERED") and observed.get("bias_detected")==bool(missing)
        elif case_id == "MGL5-INF-0664":
            train,test=f["train"],f["test"]; a=sum(r["accuracy"] for r in train)/len(train); b=sum(r["accuracy"] for r in test)/len(test); gap=a-b
            ok=observed.get("train_accuracy")==a and observed.get("test_accuracy")==b and observed.get("generalization_gap")==gap and observed.get("overfit_flag")== (gap>f.get("max_gap",0.1)) and observed.get("family_disjoint") is True
        elif case_id == "MGL5-INF-0665":
            ok=observed.get("example_count")==5 and observed.get("baseline_accuracy")==f["baseline_accuracy"] and observed.get("adapted_accuracy")==f["adapted_accuracy"] and observed.get("improvement")==f["adapted_accuracy"]-f["baseline_accuracy"] and observed.get("improved")== (f["adapted_accuracy"]>f["baseline_accuracy"]) and observed.get("test_disjoint") is True
        elif case_id == "MGL5-INF-0666":
            samples=f["unlabeled_samples"]; names=sorted(set().union(*(s.keys() for s in samples))); means={k:sum(s[k] for s in samples)/len(samples) for k in names}
            ok=observed.get("means")==means and observed.get("labels_used") is False and observed.get("assumptions")==f["assumptions"]
        elif case_id == "MGL5-INF-0667":
            train=f["train_vectors"]; sample=f["sample"]; center=[sum(v[i] for v in train)/len(train) for i in range(len(sample))]; distance=math.sqrt(sum((sample[i]-center[i])**2 for i in range(len(sample))))
            ok=observed.get("distance")==distance and observed.get("ood")== (distance>f["threshold"]) and observed.get("confidence")==("REDUCED" if distance>f["threshold"] else "IN_DISTRIBUTION")
        elif case_id == "MGL5-INF-0668":
            methods=f["methods"]; key="latency" if f["objective"]=="speed" else "memory_mb"; ordered=sorted(methods,key=lambda m:(m[key],m["name"]))
            ok=observed.get("objective")==f["objective"] and observed.get("selected")==ordered[0]["name"] and observed.get("ranking")==[m["name"] for m in ordered]
        elif case_id == "MGL5-INF-0669":
            rows=f["methods"]; frontier=[]
            for c in rows:
                dominated=any(o is not c and o["latency"]<=c["latency"] and o["memory_mb"]<=c["memory_mb"] and o["accuracy"]>=c["accuracy"] and (o["latency"]<c["latency"] or o["memory_mb"]<c["memory_mb"] or o["accuracy"]>c["accuracy"]) for o in rows)
                if not dominated: frontier.append(c["name"])
            ok=observed.get("frontier")==sorted(frontier) and observed.get("candidate_count")==len(rows)
        elif case_id == "MGL5-INF-0670":
            rows=f["candidates"]; feasible=[c for c in rows if c["memory_mb"]<=f["memory_limit_mb"]]; best=max(feasible,key=lambda c:(c["score"],-c["memory_mb"],c["name"]))
            ok=observed.get("selected")==best["name"] and observed.get("feasible")==sorted(c["name"] for c in feasible) and observed.get("limit_mb")==f["memory_limit_mb"] and observed.get("memory_mb")<=f["memory_limit_mb"]
        else: ok=False
    except (KeyError,TypeError,ValueError,ZeroDivisionError,OverflowError): ok=False
    return {"ok":bool(ok),"method":f"independent-D14-meta-reference-{case_id[-4:]}","result":"PASS" if ok else "FAIL"}


def _wrap(expected_case_id: str):
    def oracle(args: dict, observed: dict) -> dict:
        return verify(expected_case_id,args,observed)
    oracle.__name__=f"d14_oracle_{expected_case_id[-4:]}"
    return oracle

ORACLES={f"d14_oracle_{n:04d}":_wrap(f"MGL5-INF-{n:04d}") for n in range(661,671)}
