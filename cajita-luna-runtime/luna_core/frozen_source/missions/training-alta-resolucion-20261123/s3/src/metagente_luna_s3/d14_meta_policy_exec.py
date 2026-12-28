"""Deterministic, source-bound D14 meta-policy executors INF-0671..0680."""
from __future__ import annotations
import math, random, statistics

def _reject(case_id,variant,reason): return {"case_id":case_id,"variant":variant,"rejected":True,"reason":reason}
def _identity(case_id,variant,expected):
 if case_id!=expected: raise ValueError(f"case identity mismatch: expected {expected}")
 if variant not in {"normal","negative","boundary"}: raise ValueError("variant invalid")
def _num(x): return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)

def d14_0671(case_id,variant,fixture):
 _identity(case_id,variant,"MGL5-INF-0671")
 if not isinstance(fixture,dict) or fixture.get("test_used_for_fit") is True:return _reject(case_id,variant,"test-set-selection-leakage")
 rates,vals,tests=fixture.get("learning_rates"),fixture.get("validation_losses"),fixture.get("test_losses")
 if not isinstance(rates,list) or not rates or not isinstance(vals,dict) or not isinstance(tests,dict) or any(not _num(x) or x<=0 for x in rates):return _reject(case_id,variant,"learning-rate-validation-fixture-invalid")
 if any(str(x) not in vals or str(x) not in tests or not _num(vals[str(x)]) or not _num(tests[str(x)]) for x in rates):return _reject(case_id,variant,"learning-rate-loss-map-invalid")
 selected=min(rates,key=lambda x:(vals[str(x)],x))
 return {"case_id":case_id,"variant":variant,"rejected":False,"selected_learning_rate":selected,"validation_loss":vals[str(selected)],"test_loss":tests[str(selected)],"selection_basis":"VALIDATION","test_used_for_fit":False}

def d14_0672(case_id,variant,fixture):
 _identity(case_id,variant,"MGL5-INF-0672")
 if not isinstance(fixture,dict):return _reject(case_id,variant,"exploration-fixture-invalid")
 seed,budget,candidates=fixture.get("seed"),fixture.get("budget"),fixture.get("candidates")
 if not isinstance(seed,int) or not isinstance(budget,int) or budget<1 or not isinstance(candidates,list) or not candidates or budget>len(candidates):return _reject(case_id,variant,"exploration-budget-or-candidates-invalid")
 if any(not isinstance(x,dict) or not isinstance(x.get("candidate_id"),str) or not _num(x.get("prior_score")) or not _num(x.get("reward")) or not _num(x.get("evaluation_cost_ms")) or x["evaluation_cost_ms"]<0 for x in candidates):return _reject(case_id,variant,"exploration-candidate-invalid")
 rng=random.Random(seed); shuffled=[x["candidate_id"] for x in candidates]; rng.shuffle(shuffled)
 directed=[x["candidate_id"] for x in sorted(candidates,key=lambda x:(-x["prior_score"],x["candidate_id"]))]
 by={x["candidate_id"]:x for x in candidates}
 def measure(order):
  chosen=order[:budget]; return {"selected":chosen,"mean_reward":statistics.fmean(by[x]["reward"] for x in chosen),"cost_per_evaluation_ms":statistics.fmean(by[x]["evaluation_cost_ms"] for x in chosen)}
 random_result=measure(shuffled); directed_result=measure(directed)
 rng2=random.Random(seed); replay=[x["candidate_id"] for x in candidates]; rng2.shuffle(replay)
 return {"case_id":case_id,"variant":variant,"rejected":False,"seed":seed,"budget":budget,"random":random_result,"directed":directed_result,"seed_reproduced":shuffled==replay,"quality_and_cost_reported":True}

def d14_0673(case_id,variant,fixture):
 _identity(case_id,variant,"MGL5-INF-0673")
 if not isinstance(fixture,dict):return _reject(case_id,variant,"exploitation-fixture-invalid")
 rows,beta=fixture.get("candidates"),fixture.get("uncertainty_penalty")
 if not isinstance(rows,list) or not rows or not _num(beta) or beta<0:return _reject(case_id,variant,"exploitation-fixture-invalid")
 if any(not isinstance(x,dict) or not isinstance(x.get("candidate_id"),str) or any(not _num(x.get(k)) for k in ("estimated_mean","uncertainty","realized_reward")) or x["uncertainty"]<0 for x in rows):return _reject(case_id,variant,"exploitation-candidate-invalid")
 scored=[{"candidate_id":x["candidate_id"],"score":x["estimated_mean"]-beta*x["uncertainty"],"realized_reward":x["realized_reward"],"uncertainty":x["uncertainty"]} for x in rows]
 scored.sort(key=lambda x:(-x["score"],x["candidate_id"])); best=max(x["realized_reward"] for x in rows); chosen=scored[0]
 return {"case_id":case_id,"variant":variant,"rejected":False,"ranking":scored,"selected":chosen["candidate_id"],"uncertainty_used":True,"regret":best-chosen["realized_reward"],"oracle_best_realized_reward":best}

def d14_0674(case_id,variant,fixture):
 _identity(case_id,variant,"MGL5-INF-0674")
 if not isinstance(fixture,dict):return _reject(case_id,variant,"bandit-fixture-invalid")
 streams=fixture.get("reward_streams"); interval=fixture.get("probe_interval"); window=fixture.get("window")
 if not isinstance(streams,dict) or len(streams)!=3 or not isinstance(interval,int) or interval<1 or not isinstance(window,int) or window<1:return _reject(case_id,variant,"bandit-fixture-invalid")
 arms=sorted(streams)
 if any(not isinstance(streams[a],list) or not streams[a] or any(not _num(x) for x in streams[a]) for a in arms) or len({len(streams[a]) for a in arms})!=1:return _reject(case_id,variant,"bandit-reward-stream-invalid")
 rounds=len(streams[arms[0]]); observed={a:[] for a in arms}; chosen=[]; rewards=[]; probe_cursor=1
 for t in range(rounds):
  if t<len(arms): arm=arms[t]
  elif (t-len(arms))%interval==1:
   arm=arms[probe_cursor%len(arms)]; probe_cursor+=1
  else:
   means={a:(statistics.fmean(observed[a][-window:]) if observed[a] else float("-inf")) for a in arms}
   arm=sorted(arms,key=lambda a:(-means[a],a))[0]
  reward=streams[arm][t]; chosen.append(arm); rewards.append(reward); observed[arm].append(reward)
 total=sum(rewards); fixed=max(sum(streams[a]) for a in arms); random_total=sum(sum(streams[a][t] for a in arms)/len(arms) for t in range(rounds))
 return {"case_id":case_id,"variant":variant,"rejected":False,"chosen_arms":chosen,"adaptive_total_reward":total,"adaptive_mean_reward":total/rounds,"best_fixed_total_reward":fixed,"best_fixed_mean_reward":fixed/rounds,"random_mean_reward":random_total/rounds,"allocation_counts":{a:chosen.count(a) for a in arms},"adaptation_beats_baselines":total>fixed and total>random_total}

def d14_0675(case_id,variant,fixture):
 _identity(case_id,variant,"MGL5-INF-0675")
 if not isinstance(fixture,dict) or fixture.get("preregistered") is not True:return _reject(case_id,variant,"regime-threshold-not-preregistered")
 ref,post,threshold,delay=fixture.get("reference_rewards"),fixture.get("post_change_rewards"),fixture.get("threshold"),fixture.get("maximum_detection_delay")
 if not isinstance(ref,list) or not ref or not isinstance(post,list) or not post or any(not _num(x) for x in ref+post) or not _num(threshold) or threshold<=0 or not isinstance(delay,int) or delay<1:return _reject(case_id,variant,"regime-change-fixture-invalid")
 baseline=statistics.fmean(ref); detection=next((i+1 for i,x in enumerate(post) if abs(x-baseline)>=threshold),None)
 return {"case_id":case_id,"variant":variant,"rejected":False,"baseline_mean":baseline,"threshold":threshold,"detection_delay":detection,"regime_change_detected":detection is not None,"within_preregistered_delay":detection is not None and detection<=delay,"preregistered":True}

def d14_0676(case_id,variant,fixture):
 _identity(case_id,variant,"MGL5-INF-0676")
 if not isinstance(fixture,dict):return _reject(case_id,variant,"meta-policy-fixture-invalid")
 train,test=fixture.get("training_tasks"),fixture.get("test_tasks")
 if not isinstance(train,list) or not train or not isinstance(test,list) or not test:return _reject(case_id,variant,"meta-policy-task-split-invalid")
 train_ids={x.get("task_id") for x in train if isinstance(x,dict)}; test_ids={x.get("task_id") for x in test if isinstance(x,dict)}
 if len(train_ids)!=len(train) or len(test_ids)!=len(test) or train_ids&test_ids or test_ids&set(fixture.get("test_seen_during_training",[])):return _reject(case_id,variant,"heldout-task-leakage")
 learners=set(train[0].get("returns",{}))
 if len(learners)<2 or any(not isinstance(x,dict) or set(x.get("returns",{}))!=learners or not isinstance(x.get("task_type"),str) or any(not _num(v) for v in x["returns"].values()) for x in train+test):return _reject(case_id,variant,"meta-policy-return-fixture-invalid")
 by_type={}
 for task in train:
  by_type.setdefault(task["task_type"],{a:[] for a in learners})
  for a,v in task["returns"].items():by_type[task["task_type"]][a].append(v)
 policy={t:sorted(((statistics.fmean(v),a) for a,v in arms.items()),key=lambda x:(-x[0],x[1]))[0][1] for t,arms in by_type.items()}
 selected=[{"task_id":x["task_id"],"learner":policy.get(x["task_type"],sorted(learners)[0]),"return":x["returns"][policy.get(x["task_type"],sorted(learners)[0])]} for x in test]
 policy_mean=statistics.fmean(x["return"] for x in selected)
 fixed=max(statistics.fmean(x["returns"][a] for x in test) for a in learners)
 return {"case_id":case_id,"variant":variant,"rejected":False,"policy":policy,"selected_test_learners":selected,"policy_test_mean_return":policy_mean,"best_fixed_test_mean_return":fixed,"policy_improved":policy_mean>fixed,"test_used_for_fit":False}

def _mean_ci(values):
 mean=statistics.fmean(values)
 if len(values)<2:return mean,[mean,mean]
 se=statistics.stdev(values)/math.sqrt(len(values))
 return mean,[mean-1.96*se,mean+1.96*se]

def d14_0677(case_id,variant,fixture):
 _identity(case_id,variant,"MGL5-INF-0677")
 tasks=fixture.get("tasks") if isinstance(fixture,dict) else None
 if not isinstance(tasks,list) or len(tasks)<3:return _reject(case_id,variant,"attribution-sample-too-small")
 if any(not isinstance(x,dict) or any(not _num(x.get(k)) for k in ("learned","random","fixed")) for x in tasks):return _reject(case_id,variant,"attribution-task-metrics-invalid")
 a,cia=_mean_ci([x["learned"]-x["random"] for x in tasks]); b,cib=_mean_ci([x["learned"]-x["fixed"] for x in tasks])
 return {"case_id":case_id,"variant":variant,"rejected":False,"improvement_vs_random":a,"ci95_vs_random":cia,"improvement_vs_fixed":b,"ci95_vs_fixed":cib,"task_count":len(tasks),"uncertainty_intervals_computed":True}

def d14_0678(case_id,variant,fixture):
 _identity(case_id,variant,"MGL5-INF-0678")
 if not isinstance(fixture,dict):return _reject(case_id,variant,"feature-ablation-fixture-invalid")
 paired=fixture.get("paired")
 if not isinstance(paired,list) or len(paired)<3:return _reject(case_id,variant,"feature-ablation-sample-too-small")
 ids=[x.get("task_id") for x in paired if isinstance(x,dict)]
 if len(ids)!=len(paired) or len(set(ids))!=len(ids) or any(not _num(x.get(k)) for x in paired for k in ("feature_on","feature_off")):return _reject(case_id,variant,"feature-ablation-pairs-invalid")
 if fixture.get("claim_causal") is True and fixture.get("randomized_ablation") is not True:return _reject(case_id,variant,"ablation-causal-claim-without-randomization")
 deltas=[x["feature_on"]-x["feature_off"] for x in paired]; mean,ci=_mean_ci(deltas)
 return {"case_id":case_id,"variant":variant,"rejected":False,"mean_effect":mean,"ci95":ci,"task_count":len(paired),"randomized_ablation":fixture.get("randomized_ablation") is True,"causal_conclusion_supported":fixture.get("randomized_ablation") is True and fixture.get("claim_causal") is True}

def d14_0679(case_id,variant,fixture):
 _identity(case_id,variant,"MGL5-INF-0679")
 tasks=fixture.get("paired") if isinstance(fixture,dict) else None
 if not isinstance(tasks,list) or len(tasks)<3:return _reject(case_id,variant,"selector-ablation-sample-too-small")
 ids=[x.get("task_id") for x in tasks if isinstance(x,dict)]
 if len(ids)!=len(tasks) or len(set(ids))!=len(ids) or any(not _num(x.get(k)) for x in tasks for k in ("selector_enabled","selector_disabled")):return _reject(case_id,variant,"selector-ablation-pairs-invalid")
 effect,ci=_mean_ci([x["selector_enabled"]-x["selector_disabled"] for x in tasks])
 return {"case_id":case_id,"variant":variant,"rejected":False,"selector_contribution":effect,"ci95":ci,"task_count":len(tasks),"paired_design":True}

def d14_0680(case_id,variant,fixture):
 _identity(case_id,variant,"MGL5-INF-0680")
 if not isinstance(fixture,dict):return _reject(case_id,variant,"corrupted-selector-fixture-invalid")
 rows=fixture.get("adversarial_cases"); threshold=fixture.get("maximum_allowed_degradation")
 if not isinstance(rows,list) or not rows or not _num(threshold) or threshold<0:return _reject(case_id,variant,"adversarial-suite-invalid")
 if any(not isinstance(x,dict) or any(not isinstance(x.get(k),str) for k in ("expected","baseline_choice","corrupted_choice")) for x in rows):return _reject(case_id,variant,"adversarial-case-invalid")
 baseline=sum(x["baseline_choice"]==x["expected"] for x in rows)/len(rows)
 corrupted=sum(x["corrupted_choice"]==x["expected"] for x in rows)/len(rows)
 degradation=baseline-corrupted; detected=degradation>threshold
 return {"case_id":case_id,"variant":variant,"rejected":False,"baseline_accuracy":baseline,"corrupted_accuracy":corrupted,"accuracy_degradation":degradation,"adversarial_suite_detected":detected,"promotion_blocked":bool(detected and fixture.get("promotion_requested")),"promotion_requested":bool(fixture.get("promotion_requested"))}
