from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ENVIRONMENTS = ("uf-g23-authority", "uf-g24-authority")


class EnvironmentPolicyError(RuntimeError):
    pass


def _reviewer_ids(environment: dict[str, Any], name: str) -> set[int]:
    rules = environment.get("protection_rules")
    if not isinstance(rules, list):
        raise EnvironmentPolicyError(f"{name}: protection_rules is missing or invalid")
    required = [rule for rule in rules if isinstance(rule, dict)
                and rule.get("type") == "required_reviewers"]
    if len(required) != 1:
        raise EnvironmentPolicyError(
            f"{name}: exactly one required_reviewers protection rule is required"
        )
    rule = required[0]
    if rule.get("prevent_self_review") is not True:
        raise EnvironmentPolicyError(f"{name}: prevent_self_review must be true")
    reviewers = rule.get("reviewers")
    if not isinstance(reviewers, list) or not reviewers:
        raise EnvironmentPolicyError(f"{name}: at least one direct user reviewer is required")

    identities: set[int] = set()
    for entry in reviewers:
        if not isinstance(entry, dict) or entry.get("type") != "User":
            raise EnvironmentPolicyError(
                f"{name}: reviewer entries must be direct GitHub users; team membership "
                "overlap cannot be independently established by this check"
            )
        reviewer = entry.get("reviewer")
        identity = reviewer.get("id") if isinstance(reviewer, dict) else None
        if not isinstance(identity, int) or identity <= 0:
            raise EnvironmentPolicyError(f"{name}: reviewer has no valid numeric user ID")
        if identity in identities:
            raise EnvironmentPolicyError(f"{name}: duplicate reviewer identity")
        identities.add(identity)
    return identities


def validate_environment_policies(
    g23: dict[str, Any], g24: dict[str, Any]
) -> dict[str, Any]:
    g23_ids = _reviewer_ids(g23, "uf-g23-authority")
    g24_ids = _reviewer_ids(g24, "uf-g24-authority")
    overlap = sorted(g23_ids & g24_ids)
    if overlap:
        raise EnvironmentPolicyError(
            "G23 and G24 reviewer sets overlap; distinct direct-user reviewers are required"
        )
    return {
        "schema_version": 1,
        "status": "PASS",
        "g23": {"environment": "uf-g23-authority",
                "reviewer_count": len(g23_ids),
                "reviewer_ids": sorted(g23_ids),
                "prevent_self_review": True},
        "g24": {"environment": "uf-g24-authority",
                "reviewer_count": len(g24_ids),
                "reviewer_ids": sorted(g24_ids),
                "prevent_self_review": True},
        "reviewer_sets_disjoint": True,
    }


def _get_environment(api_url: str, repository: str, name: str, token: str) -> dict[str, Any]:
    url = f"{api_url.rstrip('/')}/repos/{repository}/environments/{name}"
    request = Request(url, headers={
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    try:
        with urlopen(request, timeout=20) as response:
            value = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise EnvironmentPolicyError(
            f"{name}: GitHub environment API returned HTTP {exc.code}"
        ) from exc
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise EnvironmentPolicyError(
            f"{name}: GitHub environment API request failed ({type(exc).__name__})"
        ) from exc
    if not isinstance(value, dict):
        raise EnvironmentPolicyError(f"{name}: GitHub returned a non-object environment")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify distinct, non-self-approving UF G23/G24 environment reviewers."
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    api_url = os.environ.get("GITHUB_API_URL", "https://api.github.com")
    if not token or not repository or "/" not in repository:
        result = {"schema_version": 1, "status": "BLOCKED",
                  "errors": ["GH_TOKEN and GITHUB_REPOSITORY are required"]}
        status = 2
    else:
        try:
            g23 = _get_environment(api_url, repository, ENVIRONMENTS[0], token)
            g24 = _get_environment(api_url, repository, ENVIRONMENTS[1], token)
            result = validate_environment_policies(g23, g24)
            status = 0
        except EnvironmentPolicyError as exc:
            result = {"schema_version": 1, "status": "BLOCKED",
                      "errors": [str(exc)]}
            status = 2

    encoded = json.dumps(result, sort_keys=True, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded, encoding="utf-8")
    sys.stdout.write(encoded)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
