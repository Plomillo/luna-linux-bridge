#!/usr/bin/env python3
import copy,json,pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[1]; REPO=ROOT.parent; sys.path.insert(0,str(ROOT/"src"))
from rubric_compiler import compile_rubric,validate_maximum_score_gate,validate_rubric_coverage
legacy=json.loads((ROOT/"profiles/uniacc-neuroplasticidad-u2.json").read_text(encoding="utf-8"))
compiled=compile_rubric(legacy)
assert compiled["criterion_count"]==10 and abs(compiled["declared_total_points"]-38.5)<1e-9
assert any(x["independent_or_human_required"] for x in compiled["obligations"])
assert all(x["claim_status"]=="UNKNOWN" for x in compiled["obligations"])
assert compiled["certification_authority"] is False
for filename,total,run in [
 ("uniacc-epistemologia-u4-2026.json",49.0,"uniacc-epistemologia-u4-20261202"),
 ("uniacc-psicologia-social-u2-2026.json",33.25,"uniacc-psicologia-social-u2-20261202")
]:
 profile=json.loads((ROOT/"profiles"/filename).read_text(encoding="utf-8"))
 assert validate_maximum_score_gate(profile)==[]
 assert profile.get("raw_rubric_ref") and (REPO/profile["raw_rubric_ref"]).is_file()
 result=compile_rubric(profile)
 assert result["maximum_score_gate"]["target_level"]=="EXCELENTE"
 assert result["maximum_score_gate"]["target_points"]==total
 assert result["maximum_score_gate"]["target_percentage"]==100.0
 assert all(x["minimum_acceptable_points"]==x["maximum_points"] for x in result["obligations"])
 coverage=json.loads((REPO/"factory-runs"/run/"workspace"/"evidence"/"rubric-coverage.json").read_text(encoding="utf-8"))
 assert validate_rubric_coverage(profile,coverage)["status"]=="PASS"
 bad=copy.deepcopy(profile); bad["rubric"]["maximum_score_gate"]["target_points"]=1
 assert "MAXIMUM_SCORE_TARGET_POINTS_MISMATCH" in validate_maximum_score_gate(bad)
 bad=copy.deepcopy(profile); bad["rubric"]["criteria"][0]["maximum_level"]="SATISFACTORIO"
 assert any(x.startswith("CRITERION_MAXIMUM_LEVEL_NOT_EXCELENTE") for x in validate_maximum_score_gate(bad))
 bad=copy.deepcopy(profile); bad["rubric"]["criteria"][0]["maximum_points"]=0.25
 assert any(x.startswith("CRITERION_MAXIMUM_POINTS_MISMATCH") for x in validate_maximum_score_gate(bad))
 badcov=copy.deepcopy(coverage); badcov["criteria"]=badcov["criteria"][:-1]
 assert validate_rubric_coverage(profile,badcov)["status"]=="FAIL"
print("RUBRIC_COMPILER_SELFTEST=PASS")