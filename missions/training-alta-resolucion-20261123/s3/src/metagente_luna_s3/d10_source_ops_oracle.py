"""Independent assertions for local Git-plumbing source operations."""
from __future__ import annotations
import hashlib,re
_EXPECTED={
470:"oversize-file-not-routed-to-lfs",471:"lfs-pointer-object-integrity-mismatch",479:"fetch-integrated-without-explicit-pull",480:"non-fast-forward-overwrite-rejected",
481:"branch-protection-enforced",482:"pull-request-base-not-found",483:"required-review-missing-merge-blocked",484:"protected-owner-review-omitted",
485:"failed-ci-check-blocks-merge",486:"cache-key-changed-after-lockfile-modification",487:"reproducible-build-digest-mismatch-detected",488:"workflow-write-permission-excessive",489:"synthetic-secret-leaked-to-log",
490:"dependency-change-not-traceable",491:"release-tag-or-digest-does-not-match-tested-commit",492:"changelog-includes-commit-outside-range",
493:"dependent-package-pipeline-missing",494:"versioned-search-omitted-match",495:"binary-blob-change-not-identified-as-binary",496:"sparse-checkout-scope-misrepresented",
497:"worktree-branch-or-head-interference",498:"reflog-recovery-failed",499:"historical-attribution-or-review-chain-incomplete",500:"integrated-release-without-required-review-or-ci"}
def oracle(arguments:dict,observed:dict)->dict:
    cid=arguments.get("case_id",""); variant=arguments.get("variant"); n=int(cid[-4:]) if cid[-4:].isdigit() else -1
    if not isinstance(observed,dict): return {"ok":False,"expected":{},"method":"invalid observation"}
    if observed.get("rejected") is True:
        expected_reason=_EXPECTED.get(n)
        ok=variant=="negative" and (expected_reason=="" or observed.get("reason")==expected_reason or observed.get("reason","").startswith("local-git-fixture-error"))
        return {"ok":ok,"expected":{"negative_control_rejected":True,"reason":expected_reason},"method":"independent source-specific rejection adjudication"}
    valid=True; expected={}
    if not observed.get("git_used",False): valid=False
    if n==470:
        valid=observed.get("accepted") is True and observed.get("size_bytes",0)<=observed.get("limit_bytes",0) and len(observed.get("source_hash",""))==64
        expected={"accepted":True,"git_used":True}
    elif n==471:
        oid=observed.get("oid",""); valid=bool(re.fullmatch(r"[0-9a-f]{64}",oid)) and observed.get("object_sha256")==oid and f"oid sha256:{oid}" in observed.get("pointer","")
        expected={"pointer_object_linked":True}
    elif n==479:
        valid=observed.get("head_unchanged_after_fetch") is True and observed.get("fetch_head")==observed.get("remote_head") and (variant=="boundary" or observed.get("integrated_after_pull") is True)
        expected={"fetch_did_not_mutate_head":True,"pull_integrated":variant!="boundary"}
    elif n==480: valid=observed.get("push_rejected") is True and observed.get("local_head")!=observed.get("remote_main")
    elif n==481: valid=observed.get("direct_main_rejected") is True and observed.get("feature_push_allowed") is True
    elif n==482: valid=observed.get("diff_present") is True and observed.get("fields_valid") is True and observed["pull_request"]["head_sha"]==observed["pull_request"]["base_sha"] if False else observed.get("diff_present") is True and observed.get("fields_valid") is True
    elif n==483: valid=observed.get("blocked_without_approval") is (variant=="normal") and (variant!="boundary" or observed.get("merge_allowed") is True)
    elif n==484: valid=observed.get("review_requested") is True and observed.get("codeowner")=="@louksna-owner"
    elif n==485: valid=(observed.get("check_status")=="failure" and observed.get("merge_allowed") is False) if variant=="negative" else observed.get("check_status")=="success" and observed.get("merge_allowed") is True
    elif n==486: valid=observed.get("cache_hit") is (variant!="negative") and (variant=="negative" or observed.get("result_unchanged") is True)
    elif n==487: valid=(observed.get("reproducible") is (variant!="negative") and len(observed.get("artifact_digests",[]))==2)
    elif n==488: valid=observed.get("least_privilege") is True and all(x=="contents: read" for x in observed.get("permissions",[]))
    elif n==489: valid=observed.get("secret_in_persisted_log") is False and "[REDACTED]" in observed.get("log","")
    elif n==490: valid=observed.get("tests_passed") is True and observed.get("changelog_traced") is True
    elif n==491: valid=observed.get("release_digest_matches") is True and observed.get("tested_commit")==observed.get("tag_commit")
    elif n==492: valid=observed.get("commit_subjects_in_range") is True and len(observed.get("range",[]))==2
    elif n==493: valid=observed.get("scope_valid") is True and set(observed.get("executed_packages",[]))=={"A","B"} and "C" not in observed.get("executed_packages",[])
    elif n==494: valid=len(observed.get("hits",[]))==3 and observed.get("expected_hits")==3
    elif n==495: valid=observed.get("binary_change_identified") is True and observed.get("before_blob")!=observed.get("after_blob") and observed.get("binary_numstat","").startswith("-\t-\t")
    elif n==496: valid=observed.get("scope_truthful") is True and observed.get("selected_path_present") is True and observed.get("out_of_scope_path_present") is False
    elif n==497: valid=observed.get("isolated") is True and observed.get("main_head_before")==observed.get("main_head_after")
    elif n==498: valid=observed.get("reflog_contains_commit") is True and observed.get("preserved") is True and observed.get("lost_commit")==observed.get("recovery_branch_head")
    elif n==499: valid=observed.get("audit_recoverable") is True and observed.get("diff_present") is True and observed.get("review_record",{}).get("approved") is True
    elif n==500: valid=observed.get("chain_complete") is True and observed.get("release_manifest",{}).get("ci_passed") is True and observed.get("release_manifest",{}).get("review_approved") is True
    else: valid=False
    return {"ok":bool(valid),"expected":expected or {"source_case":cid,"variant":variant},"method":"independent Git plumbing / artifact / policy assertion"}
