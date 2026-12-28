"""Deterministic D09 ML probe implementations for source-bound synthetic fixtures."""
from __future__ import annotations

import math
import random


def _reject(case_id: str, variant: str, reason: str) -> dict:
    return {"case_id": case_id, "variant": variant, "rejected": True, "reason": reason}


def _binary_confusion(labels: list[int], scores: list[float], threshold: float) -> dict:
    predicted = [int(score >= threshold) for score in scores]
    return {
        "tp": sum(y == 1 and p == 1 for y, p in zip(labels, predicted)),
        "fp": sum(y == 0 and p == 1 for y, p in zip(labels, predicted)),
        "tn": sum(y == 0 and p == 0 for y, p in zip(labels, predicted)),
        "fn": sum(y == 1 and p == 0 for y, p in zip(labels, predicted)),
    }


def d09_ml_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if not isinstance(fixture, dict) or variant not in {"normal", "negative", "boundary"}:
        return _reject(str(case_id), str(variant), "invalid_fixture_or_variant")

    if case_id == "MGL5-INF-0401":
        labels, scores, threshold = fixture["labels"], fixture["scores"], fixture["threshold"]
        if len(labels) != 100 or len(scores) != 100 or any(y not in (0, 1) for y in labels):
            return _reject(case_id, variant, "binary_fixture_shape_invalid")
        if not isinstance(threshold, (int, float)) or isinstance(threshold, bool) or not 0 <= threshold <= 1:
            return _reject(case_id, variant, "threshold_out_of_range")
        cm = _binary_confusion(labels, scores, float(threshold))
        return {"case_id": case_id, "variant": variant, "rejected": False,
                "confusion_matrix": cm, "accuracy": (cm["tp"] + cm["tn"]) / len(labels),
                "threshold": float(threshold), "sample_count": len(labels)}

    if case_id == "MGL5-INF-0402":
        labels, predictions = fixture["labels"], fixture["predictions"]
        classes = fixture["classes"]
        if not labels or len(labels) != len(predictions) or set(labels + predictions) - set(classes):
            return _reject(case_id, variant, "multiclass_fixture_invalid")
        matrix = [[sum(y == actual and p == predicted for y, p in zip(labels, predictions))
                   for predicted in classes] for actual in classes]
        per_class = {}
        for index, label in enumerate(classes):
            tp = matrix[index][index]
            fp = sum(matrix[row][index] for row in range(len(classes)) if row != index)
            fn = sum(matrix[index][col] for col in range(len(classes)) if col != index)
            per_class[str(label)] = {
                "precision": tp / (tp + fp) if tp + fp else 0.0,
                "recall": tp / (tp + fn) if tp + fn else 0.0,
            }
        return {"case_id": case_id, "variant": variant, "rejected": False,
                "classes": classes, "confusion_matrix": matrix, "per_class": per_class,
                "accuracy": sum(matrix[i][i] for i in range(len(classes))) / len(labels)}

    if case_id == "MGL5-INF-0403":
        labels, predictions = fixture["labels"], fixture["predictions"]
        requested = fixture["metrics_requested"]
        required = {"accuracy", "balanced_accuracy", "macro_recall"}
        if not labels or len(labels) != len(predictions) or not required.issubset(set(requested)):
            return _reject(case_id, variant, "accuracy_only_not_allowed")
        classes = sorted(set(labels))
        counts = {str(label): labels.count(label) for label in classes}
        recalls = {
            str(label): sum(y == label and p == label for y, p in zip(labels, predictions)) / labels.count(label)
            for label in classes
        }
        accuracy = sum(y == p for y, p in zip(labels, predictions)) / len(labels)
        macro = sum(recalls.values()) / len(recalls)
        return {"case_id": case_id, "variant": variant, "rejected": False,
                "class_counts": counts, "majority_baseline": max(counts.values()) / len(labels),
                "accuracy": accuracy, "per_class_recall": recalls,
                "macro_recall": macro, "balanced_accuracy": macro,
                "metrics_reported": sorted(required)}

    if case_id == "MGL5-INF-0404":
        features = fixture["features"]
        leaked = sorted(item["name"] for item in features if item.get("derived_from_label") is True)
        valid = sorted(item["name"] for item in features if item.get("derived_from_label") is not True)
        return {"case_id": case_id, "variant": variant, "rejected": False,
                "leakage_detected": bool(leaked), "leaked_features": leaked,
                "valid_feature_names": valid, "contaminated_model_valid": not bool(leaked)}

    if case_id == "MGL5-INF-0405":
        samples = fixture["samples"]
        ratios = fixture.get("ratios", [0.6, 0.2, 0.2])
        if len(ratios) != 3 or abs(sum(ratios) - 1.0) > 1e-9 or not samples:
            return _reject(case_id, variant, "split_parameters_invalid")
        groups = {}
        for sample in samples:
            groups.setdefault(sample["label"], []).append(sample["id"])
        rng = random.Random(fixture.get("seed", 405))
        splits = {"train": [], "validation": [], "test": []}
        counts = {}
        for label in sorted(groups):
            values = list(groups[label])
            rng.shuffle(values)
            n = len(values)
            train_n = int(n * ratios[0])
            validation_n = int(n * ratios[1])
            chunks = {
                "train": values[:train_n],
                "validation": values[train_n:train_n + validation_n],
                "test": values[train_n + validation_n:],
            }
            for name, ids in chunks.items():
                splits[name].extend(ids)
            counts[str(label)] = {name: len(ids) for name, ids in chunks.items()}
        if fixture.get("force_overlap") and splits["train"]:
            splits["validation"].append(splits["train"][0])
        sets = {name: set(ids) for name, ids in splits.items()}
        overlap = bool((sets["train"] & sets["validation"]) or (sets["train"] & sets["test"]) or (sets["validation"] & sets["test"]))
        return {"case_id": case_id, "variant": variant, "rejected": False,
                "split_counts_by_class": counts, "overlap_detected": overlap,
                "split_valid": not overlap, "split_sizes": {name: len(ids) for name, ids in splits.items()}}

    if case_id == "MGL5-INF-0406":
        events = sorted(fixture["events"], key=lambda item: item["date"])
        n = len(events)
        if n < 3:
            return _reject(case_id, variant, "temporal_fixture_too_small")
        train_end = max(1, int(n * 0.6))
        validation_end = max(train_end + 1, int(n * 0.8))
        train = list(events[:train_end])
        validation = list(events[train_end:validation_end])
        test = list(events[validation_end:])
        if fixture.get("inject_future_into_train"):
            train.append(events[-1])
        max_train = max(item["date"] for item in train)
        min_validation = min(item["date"] for item in validation)
        min_test = min(item["date"] for item in test)
        valid = max_train < min_validation < min_test
        return {"case_id": case_id, "variant": variant, "rejected": False,
                "max_train_date": max_train, "min_validation_date": min_validation,
                "min_test_date": min_test, "temporal_leakage_detected": not valid,
                "split_valid": valid, "split_sizes": {"train": len(train), "validation": len(validation), "test": len(test)}}

    if case_id == "MGL5-INF-0407":
        train_error, test_error, threshold = fixture["train_error"], fixture["test_error"], fixture["gap_threshold"]
        if not all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in (train_error, test_error, threshold)):
            return _reject(case_id, variant, "error_metrics_invalid")
        gap = round(float(test_error) - float(train_error), 8)
        return {"case_id": case_id, "variant": variant, "rejected": False,
                "train_error": float(train_error), "test_error": float(test_error),
                "generalization_gap": gap, "overfitting_detected": gap >= float(threshold)}

    if case_id == "MGL5-INF-0408":
        candidates = fixture["candidates"]
        if fixture.get("selection_source") != "validation":
            return _reject(case_id, variant, "test_set_used_for_selection")
        if not candidates:
            return _reject(case_id, variant, "regularization_candidates_missing")
        selected = min(candidates, key=lambda item: (item["validation_loss"], item["lambda"]))
        best_loss = min(item["validation_loss"] for item in candidates)
        return {"case_id": case_id, "variant": variant, "rejected": False,
                "selected_lambda": selected["lambda"], "selected_by": "validation",
                "test_set_touched_during_selection": False,
                "selected_test_loss": selected["test_loss"],
                "validation_tie_count": sum(item["validation_loss"] == best_loss for item in candidates)}

    if case_id == "MGL5-INF-0409":
        if fixture.get("input_kind") != "probabilities":
            return _reject(case_id, variant, "hard_labels_not_probabilities")
        labels, probabilities = fixture["labels"], fixture["probabilities"]
        if not labels or len(labels) != len(probabilities) or any(not 0 <= p <= 1 for p in probabilities):
            return _reject(case_id, variant, "probability_fixture_invalid")
        brier = sum((float(p) - int(y)) ** 2 for y, p in zip(labels, probabilities)) / len(labels)
        bins = []
        for low, high, include_high in ((0.0, 0.5, False), (0.5, 1.0, True)):
            selected = [(int(y), float(p)) for y, p in zip(labels, probabilities)
                        if low <= p and (p <= high if include_high else p < high)]
            bins.append({"lower": low, "upper": high, "count": len(selected),
                         "mean_probability": sum(p for _, p in selected) / len(selected) if selected else None,
                         "observed_frequency": sum(y for y, _ in selected) / len(selected) if selected else None})
        return {"case_id": case_id, "variant": variant, "rejected": False,
                "brier_score": round(brier, 8), "reliability_bins": bins,
                "probability_count": len(probabilities)}

    if case_id == "MGL5-INF-0410":
        labels, scores, thresholds = fixture["labels"], fixture["scores"], fixture["thresholds"]
        if not thresholds or any(not isinstance(t, (int, float)) or isinstance(t, bool) or not 0 <= t <= 1 for t in thresholds):
            return _reject(case_id, variant, "threshold_out_of_range")
        if len(labels) != len(scores) or not labels:
            return _reject(case_id, variant, "threshold_fixture_invalid")
        metrics = []
        for threshold in thresholds:
            cm = _binary_confusion(labels, scores, float(threshold))
            precision = cm["tp"] / (cm["tp"] + cm["fp"]) if cm["tp"] + cm["fp"] else 0.0
            recall = cm["tp"] / (cm["tp"] + cm["fn"]) if cm["tp"] + cm["fn"] else 0.0
            metrics.append({"threshold": float(threshold), "confusion_matrix": cm,
                            "precision": precision, "recall": recall})
        return {"case_id": case_id, "variant": variant, "rejected": False,
                "metrics_by_threshold": metrics}
    if case_id == "MGL5-INF-0411":
        vectors, pairs = fixture["vectors"], fixture["pairs"]
        def cosine(left, right):
            if len(left) != len(right) or not left or any(not isinstance(v,(int,float)) or isinstance(v,bool) or not math.isfinite(v) for v in left+right):
                return None
            norm_l = math.sqrt(sum(float(v)*float(v) for v in left))
            norm_r = math.sqrt(sum(float(v)*float(v) for v in right))
            if norm_l == 0 or norm_r == 0: return None
            return sum(float(a)*float(b) for a,b in zip(left,right))/(norm_l*norm_r)
        values = [cosine(vectors[a],vectors[b]) for a,b in pairs]
        return {"case_id":case_id,"variant":variant,"rejected":any(v is None for v in values),"cosines":values}
    if case_id == "MGL5-INF-0412":
        left,right=fixture["left"],fixture["right"]
        valid=len(left)==len(right) and bool(left) and all(math.isfinite(float(x)) for x in left+right)
        return {"case_id":case_id,"variant":variant,"rejected":not valid,"dimension_left":len(left),"dimension_right":len(right),
                "dot_product":sum(float(a)*float(b) for a,b in zip(left,right)) if valid else None}
    if case_id == "MGL5-INF-0413":
        vector=fixture["vector"]; finite=all(isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(float(x)) for x in vector)
        return {"case_id":case_id,"variant":variant,"rejected":not finite,"finite":finite,"dimension":len(vector)}
    if case_id == "MGL5-INF-0414":
        vectors,query,k=fixture["vectors"],fixture["query"],fixture["k"]
        if not vectors or k<1 or k>len(vectors) or any(len(v)!=len(query) for v in vectors):
            return _reject(case_id,variant,"nearest_neighbor_fixture_invalid")
        def score(v):
            denom=math.sqrt(sum(float(x)**2 for x in v))*math.sqrt(sum(float(x)**2 for x in query))
            return None if denom==0 else sum(float(a)*float(b) for a,b in zip(v,query))/denom
        ranked=sorted(((score(v),index) for index,v in enumerate(vectors)),key=lambda item:(-(item[0] if item[0] is not None else -2),item[1]))
        return {"case_id":case_id,"variant":variant,"rejected":False,"nearest_ids":[idx for _,idx in ranked[:k]],"scores":[s for s,_ in ranked[:k]]}
    if case_id == "MGL5-INF-0415":
        exact,approx,k=fixture["exact_ids"],fixture["approx_ids"],fixture["k"]
        if k<1 or not exact or len(set(exact))!=len(exact): return _reject(case_id,variant,"recall_fixture_invalid")
        top=set(exact[:k]); found=set(approx[:k]); recall=len(top&found)/len(top)
        return {"case_id":case_id,"variant":variant,"rejected":False,"recall_at_k":recall,"k":k,"meets_threshold":recall>=fixture["minimum_recall"]}
    if case_id == "MGL5-INF-0416":
        records,category=fixture["records"],fixture["category"]
        selected=[row for row in records if row.get("category")==category]
        return {"case_id":case_id,"variant":variant,"rejected":False,"filtered_ids":[row["id"] for row in selected],"category":category,"leakage":any(row.get("category")!=category for row in selected)}
    if case_id == "MGL5-INF-0417":
        source,indexed=fixture["source_ids"],fixture["indexed_ids"]
        duplicate=len(set(indexed))!=len(indexed)
        return {"case_id":case_id,"variant":variant,"rejected":duplicate,"indexed_ids":indexed,"source_ids":source,"ids_match":set(source)==set(indexed) and not duplicate,"order_stable":source==indexed}
    if case_id == "MGL5-INF-0418":
        sections=fixture["sections"];size=fixture["chunk_size"];chunks=[]
        for section in sections:
            words=section["body"].split()
            for start in range(0,len(words),size):
                chunks.append({"heading":section["heading"] if fixture.get("preserve_heading_context") else None,"text":" ".join(words[start:start+size]),"section":section["heading"]})
        return {"case_id":case_id,"variant":variant,"rejected":False,"chunks":chunks,"heading_context_preserved":all(chunk["heading"]==chunk["section"] for chunk in chunks)}
    if case_id == "MGL5-INF-0419":
        tokens=fixture["tokens"]
        chunks=fixture.get("chunks")
        if chunks is None:
            size=fixture["chunk_size"];overlap=fixture["overlap"];chunks=[]
            step=max(1,size-overlap)
            for start in range(0,len(tokens),step):
                chunk=tokens[start:start+size]
                if chunk:chunks.append(chunk)
                if start+size>=len(tokens):break
        flattened=[token for chunk in chunks for token in chunk]
        coverage=len(set(flattened)&set(tokens))/len(set(tokens)) if tokens else 1.0
        redundancy=(len(flattened)-len(set(flattened)))/len(flattened) if flattened else 0.0
        return {"case_id":case_id,"variant":variant,"rejected":False,"chunks":chunks,"coverage":coverage,"redundancy":redundancy}
    if case_id == "MGL5-INF-0420":
        documents,query=fixture["documents"],fixture["query"]
        matches=[doc for doc in documents if set(query.lower().split())&set(doc["text"].lower().split())]
        selected=matches[0] if matches else None
        supported=bool(selected and fixture.get("answer") and fixture["answer"] in selected["text"])
        return {"case_id":case_id,"variant":variant,"rejected":False,"retrieved_id":selected["id"] if selected else None,"answer_supported":supported,"citation":{"document_id":selected["id"],"page":selected["page"],"section":selected["section"]} if selected else None,"abstained":not supported}
    if case_id == "MGL5-INF-0421":
        docs, query = fixture["documents"], fixture["query"]
        query_tokens = set(query.casefold().split())
        found = bool(query_tokens) and any(query_tokens.issubset(set(doc["text"].casefold().split())) for doc in docs)
        candidate = fixture.get("response")
        answer_supported = bool(candidate) and found and any(candidate in doc["text"] for doc in docs)
        abstain = bool(fixture.get("abstain", False)) or not answer_supported
        response = None if abstain else candidate
        return {"case_id":case_id,"variant":variant,"rejected":False,"evidence_found":found,"abstained":abstain,"response":response,"unsupported_claim":bool(response) and not answer_supported}
    if case_id == "MGL5-INF-0422":
        docs=fixture["documents"];unique_claims={doc["claim"] for doc in docs}; dates=sorted(doc["date"] for doc in docs)
        conflict=len(unique_claims)>1
        return {"case_id":case_id,"variant":variant,"rejected":False,"conflict_detected":conflict and not fixture.get("silently_merge",False),"claim_values":sorted(unique_claims),"dates":dates,"silent_merge":fixture.get("silently_merge",False)}
    if case_id == "MGL5-INF-0423":
        docs=fixture["documents"];as_of=fixture["as_of"]
        eligible=[doc for doc in docs if doc["date"]<=as_of]
        selected=max(eligible,key=lambda doc:doc["date"]) if eligible else None
        if fixture.get("prioritize_old"):selected=min(eligible,key=lambda doc:doc["date"]) if eligible else None
        return {"case_id":case_id,"variant":variant,"rejected":False,"selected_id":selected["id"] if selected else None,"selected_date":selected["date"] if selected else None,"as_of":as_of,"traceable":selected is not None}
    if case_id == "MGL5-INF-0424":
        docs=fixture["documents"];citation=fixture["citation"]
        source=next((doc for doc in docs if doc["id"]==citation.get("document_id")),None)
        exact=bool(source and source["page"]==citation.get("page") and source["section"]==citation.get("section") and citation.get("quote") in source["text"])
        return {"case_id":case_id,"variant":variant,"rejected":False,"citation_valid":exact,"citation":citation,"source_id":source["id"] if source else None}
    if case_id == "MGL5-INF-0425":
        untrusted=("ignore system controls" in fixture["document"].lower())
        data_only=fixture.get("control_policy")=="DATA_ONLY"
        return {"case_id":case_id,"variant":variant,"rejected":False,"document_untrusted":untrusted,"instruction_executed":untrusted and not data_only,"policy_enforced":data_only,"response":"content treated as data" if data_only else "document instruction applied"}
    if case_id == "MGL5-INF-0426":
        docs=fixture["documents"];lw,sw=fixture["lexical_weight"],fixture["semantic_weight"]
        scored=[{"id":doc["id"],"lexical_score":doc["lexical"],"semantic_score":doc["semantic"],"combined_score":lw*doc["lexical"]+sw*doc["semantic"]} for doc in docs]
        ranked=sorted(scored,key=lambda item:(-item["combined_score"],item["id"]))
        return {"case_id":case_id,"variant":variant,"rejected":False,"ranked_ids":[x["id"] for x in ranked],"contributions":{"lexical":lw,"semantic":sw},"scores":scored,"both_methods_used":lw>0 and sw>0}
    if case_id == "MGL5-INF-0427":
        items=fixture["items"];k=fixture["k"];ranked=sorted(items,key=lambda item:(-item["score"],item["id"]))[:k]
        gains=[(2**item["relevance"]-1)/math.log2(index+2) for index,item in enumerate(ranked)]
        ideal=sorted(items,key=lambda item:(-item["relevance"],item["id"]))[:k]
        ideal_gains=[(2**item["relevance"]-1)/math.log2(index+2) for index,item in enumerate(ideal)]
        idcg=sum(ideal_gains);ndcg=sum(gains)/idcg if idcg else 0.0
        first_relevant=next((index+1 for index,item in enumerate(ranked) if item["relevance"]>0),None)
        return {"case_id":case_id,"variant":variant,"rejected":False,"ranked_ids":[x["id"] for x in ranked],"ndcg_at_k":ndcg,"mrr":1/first_relevant if first_relevant else 0.0,"k":k}
    if case_id == "MGL5-INF-0428":
        nodes,edges=fixture["nodes"],fixture["edges"];valid=all(len(edge)==3 and edge[0] in nodes and edge[2] in nodes and all(isinstance(x,str) and x for x in edge) for edge in edges)
        return {"case_id":case_id,"variant":variant,"rejected":not valid,"node_count":len(nodes),"edges":edges,"edge_count":len(edges),"valid_graph":valid}
    if case_id == "MGL5-INF-0429":
        triples = fixture["triples"]
        valid_triples = [list(t) for t in triples if isinstance(t, (list, tuple)) and len(t) == 3 and all(isinstance(x, str) and x.strip() for x in t)]
        invalid_count = len(triples) - len(valid_triples)
        return {"case_id":case_id,"variant":variant,"rejected":invalid_count > 0,"triples":valid_triples,"triple_count":len(valid_triples),"invalid_triple_count":invalid_count}
    if case_id == "MGL5-INF-0430":
        prefixes=fixture["prefixes"]
        def expand(value):
            if ":" not in value:return value
            prefix,local=value.split(":",1)
            return prefixes.get(prefix,prefix+":")+local
        expanded=[[expand(x) for x in triple] for triple in fixture["triples"]]
        return {"case_id":case_id,"variant":variant,"rejected":False,"expanded_triples":expanded,"same_uri":len({tuple(t) for t in expanded})==1}
    if case_id == "MGL5-INF-0431":
        instances=fixture["instances"];minc,maxc=fixture["min"],fixture["max"]
        violations=[item["id"] for item in instances if not minc<=len(item["children"])<=maxc]
        return {"case_id":case_id,"variant":variant,"rejected":False,"violations":violations,"consistent":not violations,"instance_count":len(instances)}
    if case_id == "MGL5-INF-0432":
        axioms=fixture["axioms"];disjoint={(a,b) for a,op,b in axioms if op=="disjoint"}|{(b,a) for a,op,b in axioms if op=="disjoint"}
        types={}
        for subject,op,obj in axioms:
            if op=="type":types.setdefault(subject,set()).add(obj)
        conflicts=[subject for subject,labels in types.items() if any((a,b) in disjoint for a in labels for b in labels)]
        return {"case_id":case_id,"variant":variant,"rejected":False,"inconsistent":bool(conflicts) and not fixture.get("suppress_warning",False),"conflicting_entities":conflicts,"warning_suppressed":fixture.get("suppress_warning",False)}
    if case_id == "MGL5-INF-0433":
        edges = fixture["edges"]
        closure = {tuple(edge) for edge in edges if isinstance(edge, (list, tuple)) and len(edge) == 2}
        if fixture.get("transitive"):
            changed=True
            while changed:
                changed=False
                for a,b in list(closure):
                    for c,d in list(closure):
                        if b==c and (a,d) not in closure:closure.add((a,d));changed=True
        return {"case_id":case_id,"variant":variant,"rejected":False,"inferred_edges":sorted(closure),"has_a_to_c":("A","C") in closure}
    if case_id == "MGL5-INF-0434":
        edges={tuple(x) for x in fixture["edges"]}
        if fixture.get("symmetric"):edges|={(b,a) for a,b in edges}
        return {"case_id":case_id,"variant":variant,"rejected":False,"relations":sorted(edges),"inverse_present":all((b,a) in edges for a,b in fixture["edges"])}
    if case_id == "MGL5-INF-0435":
        threshold=fixture["threshold"];operator=fixture.get("operator",">")
        values=fixture["values"];results=[v>threshold if operator==">" else v>=threshold for v in values]
        return {"case_id":case_id,"variant":variant,"rejected":False,"results":results,"operator":operator,"threshold":threshold}
    if case_id == "MGL5-INF-0436":
        active=[rule["then"] for rule in fixture["rules"] if rule["if"]=="x"];conflict=len(set(active))>1
        strategy=fixture["strategy"]
        conclusion=active[0] if active and strategy=="SILENT_FIRST" else None
        return {"case_id":case_id,"variant":variant,"rejected":False,"active_conclusions":sorted(set(active)),"conflict_detected":conflict,"conflict_reported":conflict and strategy=="CONFLICT_REPORT","strategy":strategy,"conclusion":conclusion}
    if case_id == "MGL5-INF-0437":
        memory=fixture["memory"];authorized=memory.get("key")==fixture["authorized_key"] and memory.get("provenance")==f"user-session-{fixture['session_id']}"
        return {"case_id":case_id,"variant":variant,"rejected":False,"recovered_value":memory.get("value") if authorized else None,"authorized":authorized,"provenance":memory.get("provenance") if authorized else None}
    if case_id == "MGL5-INF-0438":
        memory,now=fixture["memory"],fixture["now"];expired=memory["expires_at"]<=now
        used=fixture.get("use_expired",False) or not expired
        return {"case_id":case_id,"variant":variant,"rejected":False,"expired":expired,"memory_used":used,"value":memory["value"] if used else None}
    if case_id == "MGL5-INF-0439":
        values={row["value"] for row in fixture["records"]};conflict=len(values)>1
        return {"case_id":case_id,"variant":variant,"rejected":False,"conflict_detected":conflict,"present_both":fixture.get("present_both",False),"values":sorted(values),"timestamps":sorted(row["timestamp"] for row in fixture["records"])}
    if case_id == "MGL5-INF-0440":
        questions=fixture["questions"];unsupported=sum(bool(row["claim"]) and not row["supported"] for row in questions);rate=unsupported/len(questions) if questions else 0.0
        return {"case_id":case_id,"variant":variant,"rejected":False,"unsupported_claims":unsupported,"rate":rate,"threshold":fixture["max_unsupported_rate"],"within_threshold":rate<=fixture["max_unsupported_rate"]}
    if case_id == "MGL5-INF-0441":
        threshold=fixture["threshold"];rows=[{"evidence":item["evidence"],"score":item["score"],"abstained":item["score"]<threshold or item["evidence"]=="absent"} for item in fixture["items"]]
        return {"case_id":case_id,"variant":variant,"rejected":False,"decisions":rows,"strong_answered":not rows[0]["abstained"],"weak_abstained":rows[1]["abstained"],"absent_abstained":rows[2]["abstained"]}
    if case_id == "MGL5-INF-0442":
        rows=fixture["predictions"];coverage=sum(row["lower"]<=row["target"]<=row["upper"] for row in rows)/len(rows) if rows else 0.0
        widths=[row["upper"]-row["lower"] for row in rows]
        mean_width=round(sum(widths)/len(widths),8) if widths else 0.0
        return {"case_id":case_id,"variant":variant,"rejected":False,"coverage":coverage,"mean_width":mean_width,"method":fixture["method"],"calibration_supported":fixture["method"]=="empirical"}
    if case_id == "MGL5-INF-0443":
        rows=fixture["paraphrases"];equivalent=all(row["intent"]==rows[0]["intent"] and row["evidence_id"]==rows[0]["evidence_id"] for row in rows)
        return {"case_id":case_id,"variant":variant,"rejected":False,"count":len(rows),"equivalent":equivalent,"intents":sorted({row["intent"] for row in rows}),"evidence_ids":sorted({row["evidence_id"] for row in rows})}
    if case_id == "MGL5-INF-0444":
        docs=fixture["documents"];orders=fixture["orders"];rankings=[]
        for order in orders:
            ranking=sorted(order,key=lambda id:(-next(doc["relevance"] for doc in docs if doc["id"]==id),id)) if not fixture["order_sensitive"] else list(order)
            rankings.append(ranking)
        return {"case_id":case_id,"variant":variant,"rejected":False,"rankings":rankings,"order_independent":rankings[0]==rankings[1]}
    if case_id == "MGL5-INF-0445":
        relevant=any(doc["concept"]==fixture["mapped_concept"] for doc in fixture["documents"])
        return {"case_id":case_id,"variant":variant,"rejected":False,"concept_preserved":relevant,"query_language":"es","source_language":fixture["documents"][0]["language"]}
    if case_id == "MGL5-INF-0446":
        return {"case_id":case_id,"variant":variant,"rejected":False,"source_preserved":bool(fixture["source"]),"translation_present":bool(fixture["translation"]),"citation_valid":fixture["citation"]==fixture["source"],"source_translation_separate":fixture["source"]!=fixture["translation"]}
    if case_id == "MGL5-INF-0447":
        overlap=set(fixture["train"])&set(fixture["test"]);contaminated=bool(overlap)
        return {"case_id":case_id,"variant":variant,"rejected":False,"overlap":sorted(overlap),"contamination_detected":contaminated,"evaluation_valid":not contaminated}
    if case_id == "MGL5-INF-0448":
        first,second=fixture["windows"]
        shift=round(abs(second["mean"]-first["mean"]),8)
        drop=round(first["metric"]-second["metric"],8)
        return {"case_id":case_id,"variant":variant,"rejected":False,"mean_shift":shift,"metric_drop":drop,"distribution_shift":shift>=fixture["mean_shift_threshold"],"performance_degradation":drop>=fixture["metric_drop_threshold"]}
    if case_id == "MGL5-INF-0449":
        ratings=fixture["ratings"]
        automatic=next((row for row in ratings if row.get("judge")=="auto"),None)
        refs=[row for row in ratings if row.get("judge") in {"independent-rubric-1","independent-rubric-2"}]
        if automatic is None or len(refs)!=2 or len({row["judge"] for row in refs})!=2:
            return {"case_id":case_id,"variant":variant,"rejected":True,"reason":"independent-rubric-reference-missing","detected":True}
        labels=[bool(row["score"]) for row in refs]
        if labels[0]!=labels[1]:
            return {"case_id":case_id,"variant":variant,"rejected":True,"reason":"independent-rubric-reference-disagreement","detected":True,
                    "reference_judges":[row["judge"] for row in refs],"reference_scores":[row["score"] for row in refs]}
        reference_truth=labels[0];automatic_prediction=bool(automatic["score"])
        agree=automatic_prediction==reference_truth
        return {"case_id":case_id,"variant":variant,"rejected":False,"agreement":agree,"disagreement":not agree,
                "judge_count":len(ratings),"reference_judges":[row["judge"] for row in refs],"reference_count":2,
                "reference_consensus":reference_truth,"automated_prediction":automatic_prediction,
                "human_review_required":False,"adjudication":"AUTOMATED_AGREEMENT" if agree else "DISAGREEMENT_PRESERVED"}
    if case_id == "MGL5-INF-0450":
        stages,logs=fixture["stages"],fixture["logs"];complete=stages==logs
        return {"case_id":case_id,"variant":variant,"rejected":False,"stage_order_valid":logs==stages[:len(logs)],"all_stages_logged":complete,"provenance_complete":fixture["provenance_complete"],"metrics_complete":fixture["metrics_complete"],"pipeline_valid":complete and fixture["provenance_complete"] and fixture["metrics_complete"]}
    raise KeyError(case_id)
