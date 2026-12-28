"""Bounded read-only GraphQL queries through the authenticated GitHub App client."""
from __future__ import annotations
from typing import Any
import re
from github_rest import GitHubRESTClient

class GitHubGraphQLClient:
    def __init__(self, rest: GitHubRESTClient):
        self.rest = rest

    def query(self, query: str, *, variables: dict[str, Any] | None = None, operation_id: str) -> dict[str, Any]:
        if not isinstance(query, str) or not query.strip() or not operation_id:
            raise ValueError("GITHUB_GRAPHQL_QUERY_REQUIRED")
        uncommented = re.sub(r"(?m)#.*$", "", query)
        for line in uncommented.splitlines():
            statement = line.strip()
            if any(statement.startswith(op) and
                   (len(statement) == len(op) or not (statement[len(op)].isalnum() or statement[len(op)] == "_"))
                   for op in ("mutation", "subscription")):
                raise RuntimeError("GITHUB_GRAPHQL_MUTATION_NOT_ENABLED_IN_READ_CLIENT")
        response = self.rest.request("POST", "/graphql", operation_id=operation_id,
            scope="READ", json_body={"query": query, "variables": variables or {}}, safe_to_retry=True)
        payload = response.json()
        if payload.get("errors"):
            raise RuntimeError("GITHUB_GRAPHQL_QUERY_REJECTED:" + str(len(payload["errors"])))
        if not isinstance(payload.get("data"), dict):
            raise RuntimeError("GITHUB_GRAPHQL_RESPONSE_INVALID")
        return payload["data"]

    def paginate_connection(self, query_template: str, *, connection_path: tuple[str, ...],
                            variables: dict[str, Any], operation_id: str, page_size: int = 100,
                            max_pages: int = 100) -> list[dict[str, Any]]:
        if not 1 <= page_size <= 100 or not 1 <= max_pages <= 1000:
            raise ValueError("GITHUB_GRAPHQL_PAGINATION_BOUND_INVALID")
        cursor = None
        results: list[dict[str, Any]] = []
        for page in range(max_pages):
            args = dict(variables, first=page_size, after=cursor)
            data = self.query(query_template, variables=args, operation_id=f"{operation_id}:page:{page+1}")
            node: Any = data
            for key in connection_path:
                node = node[key]
            edges, page_info = node.get("edges"), node.get("pageInfo")
            if not isinstance(edges, list) or not isinstance(page_info, dict):
                raise RuntimeError("GITHUB_GRAPHQL_CONNECTION_INVALID")
            results.extend(edge["node"] for edge in edges)
            if not page_info.get("hasNextPage"):
                return results
            cursor = page_info.get("endCursor")
            if not cursor:
                raise RuntimeError("GITHUB_GRAPHQL_CURSOR_MISSING")
        raise RuntimeError("GITHUB_GRAPHQL_PAGE_LIMIT_EXCEEDED")
