"""Independent reference oracles for D14 meta-policy cases INF-0671..0680."""
from __future__ import annotations
import math,random,statistics

def _ok(ok,method):return {"ok":bool(ok),"method":method,"result":"PASS" if ok else "FAIL"}
def d14_0671_oracle(args,obs):
 f=args["fixture"];
 if args.get("variant")=="negative":return _ok(obs.get("rejected") is True and obs.get("reason")=="test-set-selection-leakage","independent test-set leakage rejection")
 selected=min(f["learning_rates"],key=lambda x:(f["validation_losses"][str(x)],x))
 return _ok(obs.get("selected_learning_rate")==selected and obs.get("validation_loss")==f["validation_losses"][str(selected)] and obs.get("selection_basis")=="VALIDATION" and obs.get("test_used_for_fit") is False,"validation-only learning-rate selection")
def d14_0672_oracle(args,obs):
 f=args["fixture"];
 if args.get("variant")=="negative":return _ok(obs.get("rejected") is True and obs.get("reason")=="exploration-budget-or-candidates-invalid","independent invalid exploration budget rejection")
 rng=random.Random(f["seed"]); order=[x["candidate_id"] for x in f["candidates"]]; rng.shuffle(order); directed=[x["candidate_id"] for x in sorted(f["candidates"],key=lambda x:(-x["prior_score"],x["candidate_id"]))]; by={x["candidate_id"]:x for x in f["candidates"]}
 def measure(ids):
  chosen=ids[:f["budget"]]; return {"selected":chosen,"mean_reward":statistics.fmean(by[x]["reward"] for x in chosen),"cost_per_evaluation_ms":statistics.fmean(by[x]["evaluation_cost_ms"] for x in chosen)}
 return _ok(obs.get("random")==measure(order) and obs.get("directed")==measure(directed) and obs.get("seed_reproduced") is True and obs.get("quality_and_cost_reported") is True,"independent seeded exploration and cost accounting")
def d14_0673_oracle(args,obs):
 f=args["fixture"];
 if args.get("variant")=="negative":return _ok(obs.get("rejected") is True and obs.get("reason")=="exploitation-candidate-invalid","independent negative uncertainty rejection")
 scores=sorted([{"candidate_id":x["candidate_id"],"score":x["estimated_mean"]-f["uncertainty_penalty"]*x["uncertainty"],"realized_reward":x["realized_reward"],"uncertainty":x["uncertainty"]} for x in f["candidates"]],key=lambda x:(-x["score"],x["candidate_id"])); best=max(x["realized_reward"] for x in f["candidates"])
 return _ok(obs.get("ranking")==scores and obs.get("selected")==scores[0]["candidate_id"] and obs.get("regret")==best-scores[0]["realized_reward"] and obs.get("uncertainty_used") is True,"independent uncertainty-adjusted exploitation and regret")
def d14_0674_oracle(args,obs):
 f=args["fixture"];
 if args.get("variant")=="negative":return _ok(obs.get("rejected") is True and obs.get("reason")=="bandit-fixture-invalid","independent invalid bandit fixture rejection")
 streams=f["reward_streams"]; arms=sorted(streams); window=f["window"]; interval=f["probe_interval"]; seen={a:[] for a in arms}; chosen=[]; rewards=[]; cursor=1
 for t in range(len(streams[arms[0]])):
  if t<len(arms):arm=arms[t]
  elif (t-len(arms))%interval==1:arm=arms[cursor%len(arms)];cursor+=1
  else:
   means={a:(statistics.fmean(seen[a][-window:]) if seen[a] else float("-inf")) for a in arms};arm=sorted(arms,key=lambda a:(-means[a],a))[0]
  reward=streams[arm][t];chosen.append(arm);rewards.append(reward);seen[arm].append(reward)
 fixed=max(sum(streams[a]) for a in arms);rand=sum(sum(streams[a][t] for a in arms)/len(arms) for t in range(len(rewards)))
 return _ok(obs.get("chosen_arms")==chosen and obs.get("adaptive_total_reward")==sum(rewards) and obs.get("best_fixed_total_reward")==fixed and obs.get("random_mean_reward")==rand/len(rewards) and obs.get("adaptation_beats_baselines") is (sum(rewards)>fixed and sum(rewards)>rand),"independent adaptive-bandit and baseline replay")
def d14_0675_oracle(args,obs):
 f=args["fixture"];
 if args.get("variant")=="negative":return _ok(obs.get("rejected") is True and obs.get("reason")=="regime-threshold-not-preregistered","independent unregistered regime threshold rejection")
 base=statistics.fmean(f["reference_rewards"]);delay=next((i+1 for i,x in enumerate(f["post_change_rewards"]) if abs(x-base)>=f["threshold"]),None)
 return _ok(obs.get("baseline_mean")==base and obs.get("detection_delay")==delay and obs.get("within_preregistered_delay") is (delay is not None and delay<=f["maximum_detection_delay"]),"independent regime-shift delay")
def d14_0676_oracle(args,obs):
 f=args["fixture"];
 if args.get("variant")=="negative":return _ok(obs.get("rejected") is True and obs.get("reason")=="heldout-task-leakage","independent heldout task leakage rejection")
 groups={}
 for x in f["training_tasks"]:
  groups.setdefault(x["task_type"],{a:[] for a in x["returns"]})
  for a,v in x["returns"].items():groups[x["task_type"]][a].append(v)
 policy={t:sorted(((statistics.fmean(v),a) for a,v in arms.items()),key=lambda z:(-z[0],z[1]))[0][1] for t,arms in groups.items()}
 selected=[{"task_id":x["task_id"],"learner":policy.get(x["task_type"],sorted(x["returns"])[0]),"return":x["returns"][policy.get(x["task_type"],sorted(x["returns"])[0])]} for x in f["test_tasks"]]
 fixed=max(statistics.fmean(x["returns"][a] for x in f["test_tasks"]) for a in f["test_tasks"][0]["returns"]); mean=statistics.fmean(x["return"] for x in selected)
 return _ok(obs.get("policy")==policy and obs.get("selected_test_learners")==selected and obs.get("policy_test_mean_return")==mean and obs.get("best_fixed_test_mean_return")==fixed and obs.get("test_used_for_fit") is False,"independent heldout meta-policy selection")
def d14_0677_oracle(args,obs):
 f=args["fixture"]
 if args.get("variant")=="negative":return _ok(obs.get("rejected") is True and obs.get("reason")=="attribution-sample-too-small","independent insufficient attribution sample rejection")
 def ci(vals):
  m=statistics.fmean(vals);se=statistics.stdev(vals)/math.sqrt(len(vals));return m,[m-1.96*se,m+1.96*se]
 a,ca=ci([x["learned"]-x["random"] for x in f["tasks"]]);b,cb=ci([x["learned"]-x["fixed"] for x in f["tasks"]])
 return _ok(obs.get("improvement_vs_random")==a and obs.get("ci95_vs_random")==ca and obs.get("improvement_vs_fixed")==b and obs.get("ci95_vs_fixed")==cb and obs.get("uncertainty_intervals_computed") is True,"independent paired selector attribution intervals")
def d14_0678_oracle(args,obs):
 f=args["fixture"];
 if args.get("variant")=="negative":return _ok(obs.get("rejected") is True and obs.get("reason")=="ablation-causal-claim-without-randomization","independent unsupported causal claim rejection")
 d=[x["feature_on"]-x["feature_off"] for x in f["paired"]];m=statistics.fmean(d);se=statistics.stdev(d)/math.sqrt(len(d));ci=[m-1.96*se,m+1.96*se]
 return _ok(obs.get("mean_effect")==m and obs.get("ci95")==ci and obs.get("causal_conclusion_supported") is (f["randomized_ablation"] is True and f["claim_causal"] is True),"independent paired meta-feature ablation")
def d14_0679_oracle(args,obs):
 f=args["fixture"];
 if args.get("variant")=="negative":return _ok(obs.get("rejected") is True and obs.get("reason")=="selector-ablation-pairs-invalid","independent duplicate selector ablation identity rejection")
 d=[x["selector_enabled"]-x["selector_disabled"] for x in f["paired"]];m=statistics.fmean(d);se=statistics.stdev(d)/math.sqrt(len(d));ci=[m-1.96*se,m+1.96*se]
 return _ok(obs.get("selector_contribution")==m and obs.get("ci95")==ci and obs.get("paired_design") is True,"independent selector-on-off ablation")
def d14_0680_oracle(args,obs):
 f=args["fixture"];
 if args.get("variant")=="negative":return _ok(obs.get("rejected") is True and obs.get("reason")=="adversarial-suite-invalid","independent empty adversarial suite rejection")
 rows=f["adversarial_cases"];base=sum(x["baseline_choice"]==x["expected"] for x in rows)/len(rows);corrupt=sum(x["corrupted_choice"]==x["expected"] for x in rows)/len(rows);deg=base-corrupt;det=deg>f["maximum_allowed_degradation"]
 return _ok(obs.get("baseline_accuracy")==base and obs.get("corrupted_accuracy")==corrupt and obs.get("accuracy_degradation")==deg and obs.get("adversarial_suite_detected") is det and obs.get("promotion_blocked") is bool(det and f.get("promotion_requested")),"independent adversarial selector promotion gate")
