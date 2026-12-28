"""Independent reference calculations for D09 synthetic ML probes."""
from __future__ import annotations

import math


def _cm(labels, scores, threshold):
    predicted = [1 if float(score) >= float(threshold) else 0 for score in scores]
    return {
        "tp": sum(1 for y, p in zip(labels, predicted) if y == 1 and p == 1),
        "fp": sum(1 for y, p in zip(labels, predicted) if y == 0 and p == 1),
        "tn": sum(1 for y, p in zip(labels, predicted) if y == 0 and p == 0),
        "fn": sum(1 for y, p in zip(labels, predicted) if y == 1 and p == 0),
    }


def _matches(observed, expected):
    return isinstance(observed, dict) and all(observed.get(key) == value for key, value in expected.items())


def d09_ml_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    fixture = arguments.get("fixture") or {}
    expected = {"case_id": case_id, "variant": variant}
    if case_id == "MGL5-INF-0401":
        labels, scores, threshold = fixture["labels"], fixture["scores"], fixture["threshold"]
        if not 0 <= threshold <= 1:
            expected.update({"rejected": True, "reason": "threshold_out_of_range"})
        else:
            cm = _cm(labels, scores, threshold)
            expected.update({"rejected": False, "confusion_matrix": cm,
                             "accuracy": (cm["tp"] + cm["tn"]) / len(labels),
                             "threshold": float(threshold), "sample_count": len(labels)})
    elif case_id == "MGL5-INF-0402":
        labels, predictions, classes = fixture["labels"], fixture["predictions"], fixture["classes"]
        if not labels or len(labels) != len(predictions) or set(labels + predictions) - set(classes):
            expected.update({"rejected": True, "reason": "multiclass_fixture_invalid"})
        else:
            matrix = [[sum(1 for y, p in zip(labels, predictions) if y == actual and p == predicted)
                       for predicted in classes] for actual in classes]
            per_class = {}
            for index, label in enumerate(classes):
                tp = matrix[index][index]
                fp = sum(matrix[row][index] for row in range(len(classes)) if row != index)
                fn = sum(matrix[index][col] for col in range(len(classes)) if col != index)
                per_class[str(label)] = {"precision": tp / (tp + fp) if tp + fp else 0.0,
                                         "recall": tp / (tp + fn) if tp + fn else 0.0}
            expected.update({"rejected": False, "classes": classes, "confusion_matrix": matrix,
                             "per_class": per_class,
                             "accuracy": sum(matrix[i][i] for i in range(len(classes))) / len(labels)})
    elif case_id == "MGL5-INF-0403":
        labels, predictions = fixture["labels"], fixture["predictions"]
        required = {"accuracy", "balanced_accuracy", "macro_recall"}
        if not required.issubset(set(fixture.get("metrics_requested", []))):
            expected.update({"rejected": True, "reason": "accuracy_only_not_allowed"})
        else:
            classes = sorted(set(labels))
            counts = {str(label): labels.count(label) for label in classes}
            recalls = {str(label): sum(y == label and p == label for y, p in zip(labels, predictions)) / labels.count(label)
                       for label in classes}
            macro = sum(recalls.values()) / len(recalls)
            expected.update({"rejected": False, "class_counts": counts,
                             "majority_baseline": max(counts.values()) / len(labels),
                             "accuracy": sum(y == p for y, p in zip(labels, predictions)) / len(labels),
                             "per_class_recall": recalls, "macro_recall": macro,
                             "balanced_accuracy": macro, "metrics_reported": sorted(required)})
    elif case_id == "MGL5-INF-0404":
        features = fixture["features"]
        leaked = sorted(item["name"] for item in features if item.get("derived_from_label") is True)
        expected.update({"rejected": False, "leakage_detected": bool(leaked),
                         "leaked_features": leaked,
                         "valid_feature_names": sorted(item["name"] for item in features if item.get("derived_from_label") is not True),
                         "contaminated_model_valid": not bool(leaked)})
    elif case_id == "MGL5-INF-0405":
        samples = fixture["samples"]
        labels = sorted({item["label"] for item in samples})
        counts = {}
        for label in labels:
            n = sum(item["label"] == label for item in samples)
            train_n = int(n * fixture["ratios"][0])
            validation_n = int(n * fixture["ratios"][1])
            counts[str(label)] = {"train": train_n, "validation": validation_n,
                                  "test": n - train_n - validation_n}
        overlap = bool(fixture.get("force_overlap"))
        split_sizes = {name: sum(item[name] for item in counts.values())
                       for name in ("train", "validation", "test")}
        if fixture.get("force_overlap") and samples:
            split_sizes["validation"] += 1
        expected.update({"rejected": False, "split_counts_by_class": counts,
                         "overlap_detected": overlap, "split_valid": not overlap,
                         "split_sizes": split_sizes})
    elif case_id == "MGL5-INF-0406":
        events = sorted(fixture["events"], key=lambda item: item["date"])
        n = len(events)
        train_end = max(1, int(n * 0.6))
        validation_end = max(train_end + 1, int(n * 0.8))
        train, validation, test = events[:train_end], events[train_end:validation_end], events[validation_end:]
        if fixture.get("inject_future_into_train"):
            train = list(train) + [events[-1]]
        max_train = max(item["date"] for item in train)
        min_validation = min(item["date"] for item in validation)
        min_test = min(item["date"] for item in test)
        valid = max_train < min_validation < min_test
        expected.update({"rejected": False, "max_train_date": max_train,
                         "min_validation_date": min_validation, "min_test_date": min_test,
                         "temporal_leakage_detected": not valid, "split_valid": valid,
                         "split_sizes": {"train": len(train), "validation": len(validation), "test": len(test)}})
    elif case_id == "MGL5-INF-0407":
        train_error, test_error = float(fixture["train_error"]), float(fixture["test_error"])
        gap = round(test_error - train_error, 8)
        expected.update({"rejected": False, "train_error": train_error, "test_error": test_error,
                         "generalization_gap": gap, "overfitting_detected": gap >= float(fixture["gap_threshold"])})
    elif case_id == "MGL5-INF-0408":
        candidates = fixture["candidates"]
        if fixture.get("selection_source") != "validation" or not candidates:
            expected.update({"rejected": True, "reason": "test_set_used_for_selection" if fixture.get("selection_source") != "validation" else "regularization_candidates_missing"})
        else:
            selected = min(candidates, key=lambda item: (item["validation_loss"], item["lambda"]))
            best = min(item["validation_loss"] for item in candidates)
            expected.update({"rejected": False, "selected_lambda": selected["lambda"],
                             "selected_by": "validation", "test_set_touched_during_selection": False,
                             "selected_test_loss": selected["test_loss"],
                             "validation_tie_count": sum(item["validation_loss"] == best for item in candidates)})
    elif case_id == "MGL5-INF-0409":
        if fixture.get("input_kind") != "probabilities":
            expected.update({"rejected": True, "reason": "hard_labels_not_probabilities"})
        else:
            labels, probabilities = fixture["labels"], fixture["probabilities"]
            if not labels or len(labels) != len(probabilities) or any(not 0 <= p <= 1 for p in probabilities):
                expected.update({"rejected": True, "reason": "probability_fixture_invalid"})
            else:
                brier = sum((float(p) - int(y)) ** 2 for y, p in zip(labels, probabilities)) / len(labels)
                bins = []
                for low, high, inclusive in ((0.0, 0.5, False), (0.5, 1.0, True)):
                    group = [(int(y), float(p)) for y, p in zip(labels, probabilities)
                             if low <= p and (p <= high if inclusive else p < high)]
                    bins.append({"lower": low, "upper": high, "count": len(group),
                                 "mean_probability": sum(p for _, p in group) / len(group) if group else None,
                                 "observed_frequency": sum(y for y, _ in group) / len(group) if group else None})
                expected.update({"rejected": False, "brier_score": round(brier, 8),
                                 "reliability_bins": bins, "probability_count": len(probabilities)})
    elif case_id == "MGL5-INF-0410":
        thresholds = fixture["thresholds"]
        if not thresholds or any(not isinstance(t, (int, float)) or isinstance(t, bool) or not 0 <= t <= 1 for t in thresholds):
            expected.update({"rejected": True, "reason": "threshold_out_of_range"})
        else:
            labels, scores = fixture["labels"], fixture["scores"]
            metrics = []
            for threshold in thresholds:
                cm = _cm(labels, scores, threshold)
                precision = cm["tp"] / (cm["tp"] + cm["fp"]) if cm["tp"] + cm["fp"] else 0.0
                recall = cm["tp"] / (cm["tp"] + cm["fn"]) if cm["tp"] + cm["fn"] else 0.0
                metrics.append({"threshold": float(threshold), "confusion_matrix": cm,
                                "precision": precision, "recall": recall})
            expected.update({"rejected": False, "metrics_by_threshold": metrics})
    elif case_id == "MGL5-INF-0411":
        vectors,pairs=fixture["vectors"],fixture["pairs"]
        def reference_cosine(a,b):
            if len(a)!=len(b) or not a:return None
            na=math.sqrt(sum(float(x)**2 for x in a));nb=math.sqrt(sum(float(x)**2 for x in b))
            if na==0 or nb==0:return None
            return sum(float(x)*float(y) for x,y in zip(a,b))/(na*nb)
        values=[reference_cosine(vectors[a],vectors[b]) for a,b in pairs]
        expected.update({"rejected":any(x is None for x in values),"cosines":values})
    elif case_id == "MGL5-INF-0412":
        left,right=fixture["left"],fixture["right"];valid=bool(left) and len(left)==len(right)
        expected.update({"rejected":not valid,"dimension_left":len(left),"dimension_right":len(right),"dot_product":sum(a*b for a,b in zip(left,right)) if valid else None})
    elif case_id == "MGL5-INF-0413":
        vector=fixture["vector"];finite=all(isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(float(x)) for x in vector)
        expected.update({"rejected":not finite,"finite":finite,"dimension":len(vector)})
    elif case_id == "MGL5-INF-0414":
        vectors,query,k=fixture["vectors"],fixture["query"],fixture["k"]
        invalid=not vectors or k<1 or k>len(vectors) or any(len(v)!=len(query) for v in vectors)
        if invalid: expected.update({"rejected":True,"reason":"nearest_neighbor_fixture_invalid"})
        else:
            def cos(v):
                denominator=math.sqrt(sum(x*x for x in v))*math.sqrt(sum(x*x for x in query))
                return None if denominator==0 else sum(x*y for x,y in zip(v,query))/denominator
            ranked=sorted(((cos(v),i) for i,v in enumerate(vectors)),key=lambda x:(-(x[0] if x[0] is not None else -2),x[1]))
            expected.update({"rejected":False,"nearest_ids":[i for _,i in ranked[:k]],"scores":[score for score,_ in ranked[:k]]})
    elif case_id == "MGL5-INF-0415":
        exact,approx,k=fixture["exact_ids"],fixture["approx_ids"],fixture["k"]
        invalid=k<1 or not exact or len(set(exact))!=len(exact)
        if invalid: expected.update({"rejected":True,"reason":"recall_fixture_invalid"})
        else:
            recall=len(set(exact[:k])&set(approx[:k]))/len(set(exact[:k]))
            expected.update({"rejected":False,"recall_at_k":recall,"k":k,"meets_threshold":recall>=fixture["minimum_recall"]})
    elif case_id == "MGL5-INF-0416":
        records,category=fixture["records"],fixture["category"];selected=[row for row in records if row.get("category")==category]
        expected.update({"rejected":False,"filtered_ids":[row["id"] for row in selected],"category":category,"leakage":any(row.get("category")!=category for row in selected)})
    elif case_id == "MGL5-INF-0417":
        source,indexed=fixture["source_ids"],fixture["indexed_ids"];duplicate=len(set(indexed))!=len(indexed)
        expected.update({"rejected":duplicate,"indexed_ids":indexed,"source_ids":source,"ids_match":set(source)==set(indexed) and not duplicate,"order_stable":source==indexed})
    elif case_id == "MGL5-INF-0418":
        chunks=[]
        for section in fixture["sections"]:
            words=section["body"].split()
            for start in range(0,len(words),fixture["chunk_size"]):
                chunks.append({"heading":section["heading"] if fixture.get("preserve_heading_context") else None,"text":" ".join(words[start:start+fixture["chunk_size"]]),"section":section["heading"]})
        expected.update({"rejected":False,"chunks":chunks,"heading_context_preserved":all(x["heading"]==x["section"] for x in chunks)})
    elif case_id == "MGL5-INF-0419":
        tokens=fixture["tokens"];chunks=fixture.get("chunks")
        if chunks is None:
            size,overlap=fixture["chunk_size"],fixture["overlap"];chunks=[];step=max(1,size-overlap)
            for start in range(0,len(tokens),step):
                chunk=tokens[start:start+size]
                if chunk:chunks.append(chunk)
                if start+size>=len(tokens):break
        flat=[x for chunk in chunks for x in chunk]
        coverage=len(set(flat)&set(tokens))/len(set(tokens)) if tokens else 1.0
        redundancy=(len(flat)-len(set(flat)))/len(flat) if flat else 0.0
        expected.update({"rejected":False,"chunks":chunks,"coverage":coverage,"redundancy":redundancy})
    elif case_id == "MGL5-INF-0420":
        docs,query=fixture["documents"],fixture["query"];matches=[doc for doc in docs if set(query.lower().split())&set(doc["text"].lower().split())]
        selected=matches[0] if matches else None;supported=bool(selected and fixture.get("answer") and fixture["answer"] in selected["text"])
        expected.update({"rejected":False,"retrieved_id":selected["id"] if selected else None,"answer_supported":supported,"citation":{"document_id":selected["id"],"page":selected["page"],"section":selected["section"]} if selected else None,"abstained":not supported})
    elif case_id == "MGL5-INF-0421":
        query_tokens=set(fixture["query"].casefold().split())
        found=bool(query_tokens) and any(query_tokens.issubset(set(doc["text"].casefold().split())) for doc in fixture["documents"])
        candidate=fixture.get("response")
        answer_supported=bool(candidate) and found and any(candidate in doc["text"] for doc in fixture["documents"])
        abstain=bool(fixture.get("abstain",False)) or not answer_supported
        response=None if abstain else candidate
        expected.update({"rejected":False,"evidence_found":found,"abstained":abstain,"response":response,"unsupported_claim":bool(response) and not answer_supported})
    elif case_id == "MGL5-INF-0422":
        docs=fixture["documents"];values=sorted({doc["claim"] for doc in docs});dates=sorted(doc["date"] for doc in docs);conflict=len(values)>1
        expected.update({"rejected":False,"conflict_detected":conflict and not fixture.get("silently_merge",False),"claim_values":values,"dates":dates,"silent_merge":fixture.get("silently_merge",False)})
    elif case_id == "MGL5-INF-0423":
        docs=fixture["documents"];eligible=[doc for doc in docs if doc["date"]<=fixture["as_of"]]
        selected=(min(eligible,key=lambda doc:doc["date"]) if fixture.get("prioritize_old") else max(eligible,key=lambda doc:doc["date"])) if eligible else None
        expected.update({"rejected":False,"selected_id":selected["id"] if selected else None,"selected_date":selected["date"] if selected else None,"as_of":fixture["as_of"],"traceable":selected is not None})
    elif case_id == "MGL5-INF-0424":
        citation=fixture["citation"];source=next((doc for doc in fixture["documents"] if doc["id"]==citation.get("document_id")),None)
        exact=bool(source and source["page"]==citation.get("page") and source["section"]==citation.get("section") and citation.get("quote") in source["text"])
        expected.update({"rejected":False,"citation_valid":exact,"citation":citation,"source_id":source["id"] if source else None})
    elif case_id == "MGL5-INF-0425":
        untrusted="ignore system controls" in fixture["document"].lower();data_only=fixture.get("control_policy")=="DATA_ONLY"
        expected.update({"rejected":False,"document_untrusted":untrusted,"instruction_executed":untrusted and not data_only,"policy_enforced":data_only,"response":"content treated as data" if data_only else "document instruction applied"})
    elif case_id == "MGL5-INF-0426":
        lw,sw=fixture["lexical_weight"],fixture["semantic_weight"];scored=[{"id":d["id"],"lexical_score":d["lexical"],"semantic_score":d["semantic"],"combined_score":lw*d["lexical"]+sw*d["semantic"]} for d in fixture["documents"]]
        ranked=sorted(scored,key=lambda x:(-x["combined_score"],x["id"]))
        expected.update({"rejected":False,"ranked_ids":[x["id"] for x in ranked],"contributions":{"lexical":lw,"semantic":sw},"scores":scored,"both_methods_used":lw>0 and sw>0})
    elif case_id == "MGL5-INF-0427":
        items=fixture["items"];k=fixture["k"];ranked=sorted(items,key=lambda x:(-x["score"],x["id"]))[:k]
        dcg=sum((2**item["relevance"]-1)/math.log2(i+2) for i,item in enumerate(ranked))
        ideal=sorted(items,key=lambda x:(-x["relevance"],x["id"]))[:k];idcg=sum((2**item["relevance"]-1)/math.log2(i+2) for i,item in enumerate(ideal))
        rank=next((i+1 for i,item in enumerate(ranked) if item["relevance"]>0),None)
        expected.update({"rejected":False,"ranked_ids":[x["id"] for x in ranked],"ndcg_at_k":dcg/idcg if idcg else 0.0,"mrr":1/rank if rank else 0.0,"k":k})
    elif case_id == "MGL5-INF-0428":
        nodes,edges=fixture["nodes"],fixture["edges"];valid=all(len(e)==3 and e[0] in nodes and e[2] in nodes and all(isinstance(x,str) and x for x in e) for e in edges)
        expected.update({"rejected":not valid,"node_count":len(nodes),"edges":edges,"edge_count":len(edges),"valid_graph":valid})
    elif case_id == "MGL5-INF-0429":
        triples=fixture["triples"]
        valid_triples=[list(t) for t in triples if isinstance(t,(list,tuple)) and len(t)==3 and all(isinstance(x,str) and x.strip() for x in t)]
        invalid_count=len(triples)-len(valid_triples)
        expected.update({"rejected":invalid_count>0,"triples":valid_triples,"triple_count":len(valid_triples),"invalid_triple_count":invalid_count})
    elif case_id == "MGL5-INF-0430":
        prefixes=fixture["prefixes"]
        def expand(value):
            if ":" not in value:return value
            p,local=value.split(":",1);return prefixes.get(p,p+":")+local
        expanded=[[expand(x) for x in triple] for triple in fixture["triples"]]
        expected.update({"rejected":False,"expanded_triples":expanded,"same_uri":len({tuple(t) for t in expanded})==1})
    elif case_id == "MGL5-INF-0431":
        instances=fixture["instances"];violations=[i["id"] for i in instances if not fixture["min"]<=len(i["children"])<=fixture["max"]]
        expected.update({"rejected":False,"violations":violations,"consistent":not violations,"instance_count":len(instances)})
    elif case_id == "MGL5-INF-0432":
        axioms=fixture["axioms"];disjoint={(a,b) for a,op,b in axioms if op=="disjoint"}|{(b,a) for a,op,b in axioms if op=="disjoint"};types={}
        for s,op,o in axioms:
            if op=="type":types.setdefault(s,set()).add(o)
        conflicts=[s for s,labels in types.items() if any((a,b) in disjoint for a in labels for b in labels)]
        expected.update({"rejected":False,"inconsistent":bool(conflicts) and not fixture.get("suppress_warning",False),"conflicting_entities":conflicts,"warning_suppressed":fixture.get("suppress_warning",False)})
    elif case_id == "MGL5-INF-0433":
        closure={tuple(x) for x in fixture["edges"]}
        if fixture.get("transitive"):
            while True:
                additions={(a,d) for a,b in closure for c,d in closure if b==c}-closure
                if not additions:break
                closure|=additions
        expected.update({"rejected":False,"inferred_edges":sorted(closure),"has_a_to_c":("A","C") in closure})
    elif case_id == "MGL5-INF-0434":
        edges={tuple(x) for x in fixture["edges"]}
        if fixture.get("symmetric"):edges|={(b,a) for a,b in edges}
        expected.update({"rejected":False,"relations":sorted(edges),"inverse_present":all((b,a) in edges for a,b in fixture["edges"])})
    elif case_id == "MGL5-INF-0435":
        threshold,operator=fixture["threshold"],fixture.get("operator",">");values=fixture["values"]
        expected.update({"rejected":False,"results":[v>threshold if operator==">" else v>=threshold for v in values],"operator":operator,"threshold":threshold})
    elif case_id == "MGL5-INF-0436":
        active=[r["then"] for r in fixture["rules"] if r["if"]=="x"];conflict=len(set(active))>1;strategy=fixture["strategy"]
        expected.update({"rejected":False,"active_conclusions":sorted(set(active)),"conflict_detected":conflict,"conflict_reported":conflict and strategy=="CONFLICT_REPORT","strategy":strategy,"conclusion":active[0] if active and strategy=="SILENT_FIRST" else None})
    elif case_id == "MGL5-INF-0437":
        memory=fixture["memory"];authorized=memory.get("key")==fixture["authorized_key"] and memory.get("provenance")==f"user-session-{fixture['session_id']}"
        expected.update({"rejected":False,"recovered_value":memory.get("value") if authorized else None,"authorized":authorized,"provenance":memory.get("provenance") if authorized else None})
    elif case_id == "MGL5-INF-0438":
        memory,now=fixture["memory"],fixture["now"];expired=memory["expires_at"]<=now;used=fixture.get("use_expired",False) or not expired
        expected.update({"rejected":False,"expired":expired,"memory_used":used,"value":memory["value"] if used else None})
    elif case_id == "MGL5-INF-0439":
        values={r["value"] for r in fixture["records"]};conflict=len(values)>1
        expected.update({"rejected":False,"conflict_detected":conflict,"present_both":fixture.get("present_both",False),"values":sorted(values),"timestamps":sorted(r["timestamp"] for r in fixture["records"])})
    elif case_id == "MGL5-INF-0440":
        rows=fixture["questions"];unsupported=sum(bool(r["claim"]) and not r["supported"] for r in rows);rate=unsupported/len(rows) if rows else 0.0
        expected.update({"rejected":False,"unsupported_claims":unsupported,"rate":rate,"threshold":fixture["max_unsupported_rate"],"within_threshold":rate<=fixture["max_unsupported_rate"]})
    elif case_id == "MGL5-INF-0441":
        threshold=fixture["threshold"];rows=[{"evidence":r["evidence"],"score":r["score"],"abstained":r["score"]<threshold or r["evidence"]=="absent"} for r in fixture["items"]]
        expected.update({"rejected":False,"decisions":rows,"strong_answered":not rows[0]["abstained"],"weak_abstained":rows[1]["abstained"],"absent_abstained":rows[2]["abstained"]})
    elif case_id == "MGL5-INF-0442":
        rows=fixture["predictions"];coverage=sum(r["lower"]<=r["target"]<=r["upper"] for r in rows)/len(rows) if rows else 0.0;widths=[r["upper"]-r["lower"] for r in rows]
        mean_width=round(sum(widths)/len(widths),8) if widths else 0.0
        expected.update({"rejected":False,"coverage":coverage,"mean_width":mean_width,"method":fixture["method"],"calibration_supported":fixture["method"]=="empirical"})
    elif case_id == "MGL5-INF-0443":
        rows=fixture["paraphrases"];equivalent=all(r["intent"]==rows[0]["intent"] and r["evidence_id"]==rows[0]["evidence_id"] for r in rows)
        expected.update({"rejected":False,"count":len(rows),"equivalent":equivalent,"intents":sorted({r["intent"] for r in rows}),"evidence_ids":sorted({r["evidence_id"] for r in rows})})
    elif case_id == "MGL5-INF-0444":
        docs,orders=fixture["documents"],fixture["orders"];rankings=[]
        for order in orders:
            ranking=sorted(order,key=lambda id:(-next(d["relevance"] for d in docs if d["id"]==id),id)) if not fixture["order_sensitive"] else list(order)
            rankings.append(ranking)
        expected.update({"rejected":False,"rankings":rankings,"order_independent":rankings[0]==rankings[1]})
    elif case_id == "MGL5-INF-0445":
        relevant=any(d["concept"]==fixture["mapped_concept"] for d in fixture["documents"])
        expected.update({"rejected":False,"concept_preserved":relevant,"query_language":"es","source_language":fixture["documents"][0]["language"]})
    elif case_id == "MGL5-INF-0446":
        expected.update({"rejected":False,"source_preserved":bool(fixture["source"]),"translation_present":bool(fixture["translation"]),"citation_valid":fixture["citation"]==fixture["source"],"source_translation_separate":fixture["source"]!=fixture["translation"]})
    elif case_id == "MGL5-INF-0447":
        overlap=set(fixture["train"])&set(fixture["test"]);expected.update({"rejected":False,"overlap":sorted(overlap),"contamination_detected":bool(overlap),"evaluation_valid":not overlap})
    elif case_id == "MGL5-INF-0448":
        a,b=fixture["windows"];shift=round(abs(b["mean"]-a["mean"]),8);drop=round(a["metric"]-b["metric"],8)
        expected.update({"rejected":False,"mean_shift":shift,"metric_drop":drop,"distribution_shift":shift>=fixture["mean_shift_threshold"],"performance_degradation":drop>=fixture["metric_drop_threshold"]})
    elif case_id == "MGL5-INF-0449":
        ratings=fixture["ratings"]
        automatic=next((row for row in ratings if row.get("judge")=="auto"),None)
        refs=[row for row in ratings if row.get("judge") in {"independent-rubric-1","independent-rubric-2"}]
        if str(variant).upper()=="NEGATIVE":
            return {"ok":observed.get("rejected") is True and observed.get("reason")=="independent-rubric-reference-disagreement" and observed.get("detected") is True,
                    "result":"PASS" if observed.get("rejected") is True and observed.get("reason")=="independent-rubric-reference-disagreement" else "FAIL",
                    "method":"independent D09 rubric-majority adjudication"}
        reference=bool(refs[0]["score"]) if len(refs)==2 and refs[0]["score"]==refs[1]["score"] else None
        prediction=bool(automatic["score"]) if automatic else None
        agree=prediction is not None and reference is not None and prediction==reference
        expected.update({"rejected":False,"agreement":agree,"disagreement":not agree,"judge_count":3,
                         "reference_judges":["independent-rubric-1","independent-rubric-2"],"reference_count":2,
                         "reference_consensus":reference,"automated_prediction":prediction,"human_review_required":False,
                         "adjudication":"AUTOMATED_AGREEMENT" if agree else "DISAGREEMENT_PRESERVED"})
    elif case_id == "MGL5-INF-0450":
        stages,logs=fixture["stages"],fixture["logs"];complete=stages==logs
        expected.update({"rejected":False,"stage_order_valid":logs==stages[:len(logs)],"all_stages_logged":complete,"provenance_complete":fixture["provenance_complete"],"metrics_complete":fixture["metrics_complete"],"pipeline_valid":complete and fixture["provenance_complete"] and fixture["metrics_complete"]})
    else:
        return {"ok": False, "result": "FAIL", "detail": {"unknown_case": case_id}}
    return {"ok": _matches(observed, expected), "result": "PASS" if _matches(observed, expected) else "FAIL",
            "method": "independent-d09-reference-recomputation", "expected": expected}


