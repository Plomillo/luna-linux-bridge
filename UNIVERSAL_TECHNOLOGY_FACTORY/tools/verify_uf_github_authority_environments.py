from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


AUTHORITY_ENVIRONMENTS = {
    "G23": "uf-g23-authority",
    "G24": "uf-g24-authority",
}


class EnvironmentPolicyError(RuntimeError):
    pass


def validate_authority_environments(
    g23: dict[str, Any], g24: dict[str, Any]
) -> dict[str, Any]:
    expected = AUTHORITY_ENVIRONMENTS
    for authority, environment in (("G23", g23), ("G24", g24)):
        actual_name = environment.get("name")
        if actual_name != expected[authority]:
            raise EnvironmentPolicyError(
                f"{authority}: expected environment {expected[authority]!r}, got {actual_name!r}"
            )
    if expected["G23"] == expected["G24"]:
        raise EnvironmentPolicyError("G23 and G24 must use distinct GitHub environments")
    return {
        "schema_version": 2,
        "status": "PASS",
        "authorities": {
            "G23": {"environment": expected["G23"], "authority": "G23"},
            "G24": {"environment": expected["G24"], "authority": "G24"},
        },
        "authority_environments_distinct": True,
        "manual_human_reviewers_required": False,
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
        description="Verify distinct UF G23 and G24 GitHub authority environments."
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    api_url = os.environ.get("GITHUB_API_URL", "https://api.github.com")
    if not token or not repository or "/" not in repository:
        result = {"schema_version": 2, "status": "BLOCKED",
                  "errors": ["GH_TOKEN and GITHUB_REPOSITORY are required"]}
        status = 2
    else:
        try:
            g23 = _get_environment(api_url, repository, AUTHORITY_ENVIRONMENTS["G23"], token)
            g24 = _get_environment(api_url, repository, AUTHORITY_ENVIRONMENTS["G24"], token)
            result = validate_authority_environments(g23, g24)
            status = 0
        except EnvironmentPolicyError as exc:
            result = {"schema_version": 2, "status": "BLOCKED",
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
