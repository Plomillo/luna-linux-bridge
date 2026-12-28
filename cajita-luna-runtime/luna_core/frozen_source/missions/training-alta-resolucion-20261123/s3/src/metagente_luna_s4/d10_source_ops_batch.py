"""Source-bound D10 local Git fixtures and acceptance controls for INF-0470..0500 gaps."""
from __future__ import annotations
def _a(n,variant): return {"case_id":f"MGL5-INF-{n:04d}","variant":variant,"fixture":{"seed":n}}
def _case(n,provenance):
 return {"case_id":f"MGL5-INF-{n:04d}","capability_id":"d10_source_ops","arguments":_a(n,"normal"),"fixture_provenance":provenance,"negative_fixture":_a(n,"negative"),"boundary_fixture":_a(n,"boundary"),"negative_expect":f"d10-source-{n:04d}-negative","boundary_expect":f"d10-source-{n:04d}-boundary"}
CASES=[
_case(470,"SOURCE_0470_LARGE_FILE_THRESHOLD_AND_GIT_LFS_POLICY"),
_case(471,"SOURCE_0471_GIT_LFS_POINTER_OID_OBJECT_LINK_AND_RECOVERY"),
_case(479,"SOURCE_0479_FETCH_OBJECTS_SEPARATE_FROM_LOCAL_BRANCH_INTEGRATION"),
_case(480,"SOURCE_0480_NON_FAST_FORWARD_PUSH_REJECTED_WITHOUT_FORCE"),
_case(481,"SOURCE_0481_PRE_RECEIVE_BRANCH_PROTECTION_AND_FEATURE_BRANCH_ALLOW"),
_case(482,"SOURCE_0482_PULL_REQUEST_BASE_HEAD_DIFF_AND_DESCRIPTION_FIXTURE"),
_case(483,"SOURCE_0483_REQUIRED_REVIEW_GATE_BEFORE_MERGE"),
_case(484,"SOURCE_0484_CODEOWNERS_PATH_MATCH_AND_REVIEW_REQUEST"),
_case(485,"SOURCE_0485_FAILED_CI_CHECK_BLOCKS_MERGE"),
_case(486,"SOURCE_0486_LOCKFILE_CONTENT_ADDRESSED_CI_CACHE_REUSE"),
_case(487,"SOURCE_0487_REPRODUCIBLE_BUILD_ARTIFACT_DIGEST_COMPARISON"),
_case(488,"SOURCE_0488_WORKFLOW_TOKEN_MINIMUM_READ_ONLY_PERMISSIONS"),
_case(489,"SOURCE_0489_SYNTHETIC_WORKFLOW_SECRET_REDACTION_BEFORE_LOG_PERSISTENCE"),
_case(490,"SOURCE_0490_DEPENDENCY_UPDATE_DIFF_CHANGELOG_TEST_AND_VERSION_TRACE"),
_case(491,"SOURCE_0491_RELEASE_TAG_TESTED_COMMIT_AND_ARTIFACT_DIGEST_BINDING"),
_case(492,"SOURCE_0492_CHANGELOG_EXACT_GIT_TAG_RANGE_SUBJECTS"),
_case(493,"SOURCE_0493_MONOREPO_DEPENDENCY_AWARE_PIPELINE_SCOPE"),
_case(494,"SOURCE_0494_VERSIONED_REPOSITORY_SEARCH_ALL_MATCHES"),
_case(495,"SOURCE_0495_BINARY_BLOB_DIFF_WITHOUT_TEXT_INTERPRETATION"),
_case(496,"SOURCE_0496_SPARSE_CHECKOUT_SELECTED_PATH_SCOPE_DISCLOSURE"),
_case(497,"SOURCE_0497_PARALLEL_GIT_WORKTREE_BRANCH_AND_HEAD_ISOLATION"),
_case(498,"SOURCE_0498_REFLOG_COMMIT_RECOVERY_AND_PRESERVATION"),
_case(499,"SOURCE_0499_CRITICAL_FILE_HISTORICAL_AUTHOR_COMMIT_DIFF_REVIEW_TRACE"),
_case(500,"SOURCE_0500_END_TO_END_BRANCH_COMMIT_CI_REVIEW_MERGE_TAG_RELEASE_FIXTURE"),
]
NEGATIVE_REASONS={
470:"oversize-file-not-routed-to-lfs",471:"lfs-pointer-object-integrity-mismatch",479:"fetch-integrated-without-explicit-pull",480:"non-fast-forward-overwrite-rejected",
481:"branch-protection-enforced",482:"pull-request-base-not-found",483:"required-review-missing-merge-blocked",484:"protected-owner-review-omitted",
485:"failed-ci-check-blocks-merge",486:"cache-key-changed-after-lockfile-modification",487:"reproducible-build-digest-mismatch-detected",488:"workflow-write-permission-excessive",489:"synthetic-secret-leaked-to-log",
490:"dependency-change-not-traceable",491:"release-tag-or-digest-does-not-match-tested-commit",492:"changelog-includes-commit-outside-range",
493:"dependent-package-pipeline-missing",494:"versioned-search-omitted-match",495:"binary-blob-change-not-identified-as-binary",496:"sparse-checkout-scope-misrepresented",
497:"worktree-branch-or-head-interference",498:"reflog-recovery-failed",499:"historical-attribution-or-review-chain-incomplete",500:"integrated-release-without-required-review-or-ci"}
CONTROL_EXPECTATIONS={}
for n,reason in NEGATIVE_REASONS.items():
 CONTROL_EXPECTATIONS[f"d10-source-{n:04d}-negative"]={"rejected":True,"reason":reason}
 CONTROL_EXPECTATIONS[f"d10-source-{n:04d}-boundary"]={"rejected":False,"git_used":True}
