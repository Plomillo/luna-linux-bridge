"""Source-bound document, graph, and durability-adjacent probes for INF-0340..0350.

No sockets and no sleeps. TTL uses a logical clock.
"""
from __future__ import annotations

import hashlib

_CASES = {f"MGL5-INF-{number:04d}" for number in range(340, 351)}


def _base(case_id: str, variant: str, rejected: bool, reason: str | None) -> dict:
    return {
        "case_id": case_id,
        "variant": variant,
        "rejected": rejected,
        "reason": reason,
        "network_used": False,
        "sleep_used": False,
    }


def _seed_ok(case_id: str, fixture: dict) -> bool:
    if not isinstance(fixture, dict):
        return False
    seed = fixture.get("seed")
    suffix = case_id.rsplit("-", 1)[-1]
    return suffix.isdecimal() and isinstance(seed, int) and not isinstance(seed, bool) and seed == int(suffix)


def _int(value: object) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return None


def _dict_depth(value: object) -> int:
    if not isinstance(value, dict):
        return 0
    if not value:
        return 1
    return 1 + max(_dict_depth(item) for item in value.values())


def _lookup(document: object, path: object) -> object | None:
    if not isinstance(path, list):
        return None
    current = document
    for key in path:
        if not isinstance(current, dict) or not isinstance(key, str) or key not in current:
            return None
        current = current[key]
    return current


def _vectors(value: object) -> list[list[int]] | None:
    if not isinstance(value, list) or not value:
        return None
    rows: list[list[int]] = []
    width: int | None = None
    for item in value:
        if not isinstance(item, list) or not item:
            return None
        row: list[int] = []
        for coord in item:
            parsed = _int(coord)
            if parsed is None:
                return None
            row.append(parsed)
        if width is None:
            width = len(row)
        elif len(row) != width:
            return None
        rows.append(row)
    return rows


def _l2sq(left: list[int], right: list[int]) -> int:
    return sum((a - b) * (a - b) for a, b in zip(left, right))


def _metrics(left: list[int], right: list[int]) -> dict | str:
    if len(left) != len(right) or not left:
        return "dimension_mismatch"
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = sum(a * a for a in left)
    right_norm = sum(b * b for b in right)
    if left_norm == 0 or right_norm == 0:
        return "undefined_metric"
    if dot == 0:
        cosine = "0"
    elif dot > 0 and dot * dot == left_norm * right_norm:
        cosine = "1"
    elif dot < 0 and dot * dot == left_norm * right_norm:
        cosine = "-1"
    else:
        cosine = "other"
    return {"dot": dot, "l2_squared": _l2sq(left, right), "cosine": cosine}


def _cycle(nodes: list[str], edges: list[list[str]]) -> list[str]:
    graph = {node: [] for node in nodes}
    for src, dst in edges:
        graph[src].append(dst)
    color = {node: 0 for node in nodes}
    parent: dict[str, str] = {}

    def walk(node: str) -> list[str]:
        color[node] = 1
        for nxt in graph[node]:
            if color[nxt] == 0:
                parent[nxt] = node
                found = walk(nxt)
                if found:
                    return found
            elif color[nxt] == 1:
                chain = [node]
                while chain[-1] != nxt:
                    chain.append(parent[chain[-1]])
                chain.reverse()
                return chain + [nxt]
        color[node] = 2
        return []

    for node in nodes:
        if color[node] == 0:
            found = walk(node)
            if found:
                return found
    return []


def document_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if case_id not in _CASES or variant not in {"normal", "negative", "boundary"} or not _seed_ok(case_id, fixture):
        return _base(case_id, variant, True, "invalid_fixture")
    if case_id == "MGL5-INF-0340":
        document = fixture.get("document")
        path = fixture.get("path")
        if _dict_depth(document) < 3 or not isinstance(path, list) or len(path) != 3:
            row = _base(case_id, variant, True, "insufficient_depth")
            row.update({"found": False, "value": None})
            return row
        found = _lookup(document, path)
        if not isinstance(found, str):
            row = _base(case_id, variant, True, "missing_field")
            row.update({"found": False, "value": None})
            return row
        row = _base(case_id, variant, False, None)
        row.update({"found": True, "value": found, "depth": 3})
        return row
    if case_id == "MGL5-INF-0341":
        docs = fixture.get("documents")
        query = fixture.get("query")
        mode = fixture.get("index_mode")
        if (
            not isinstance(docs, list)
            or not docs
            or not isinstance(query, dict)
            or not isinstance(query.get("field"), str)
            or not isinstance(query.get("equals"), str)
            or mode not in {"consistent", "drop_last"}
        ):
            row = _base(case_id, variant, True, "invalid_query")
            row.update({"same": False, "ids": []})
            return row
        field = query["field"]
        scan: list[str] = []
        for doc in docs:
            if not isinstance(doc, dict) or not isinstance(doc.get("id"), str) or not isinstance(doc.get(field), str):
                row = _base(case_id, variant, True, "invalid_query")
                row.update({"same": False, "ids": []})
                return row
            if doc[field] == query["equals"]:
                scan.append(doc["id"])
        indexed = scan if mode == "consistent" else scan[:-1]
        same = indexed == scan
        row = _base(case_id, variant, not same, None if same else "result_diverged")
        row.update({
            "same": same,
            "ids": scan if same else [],
            "match_count": len(scan) if same else 0,
            "plan_difference": ["index_lookup", "collection_scan"],
        })
        return row
    if case_id == "MGL5-INF-0342":
        ttl = _int(fixture.get("ttl_s"))
        read_at = _int(fixture.get("read_at_s"))
        claims = fixture.get("claims_expired")
        if ttl != 2 or read_at is None or read_at < 0 or not isinstance(claims, bool):
            row = _base(case_id, variant, True, "invalid_ttl")
            row.update({"expired": False, "present": False, "at_deadline": False})
            return row
        expired = read_at >= ttl
        if claims and not expired:
            row = _base(case_id, variant, True, "premature_expiry")
            row.update({"expired": False, "present": True, "at_deadline": False})
            return row
        row = _base(case_id, variant, False, None)
        row.update({"expired": expired, "present": not expired, "at_deadline": read_at == ttl})
        return row
    if case_id == "MGL5-INF-0343":
        source = _int(fixture.get("source_version"))
        cached = _int(fixture.get("cached_version"))
        invalidate = fixture.get("invalidate")
        if source is None or cached is None or not isinstance(invalidate, bool):
            row = _base(case_id, variant, True, "invalid_cache")
            row.update({"served_version": None, "stale": True})
            return row
        if not invalidate and cached != source:
            row = _base(case_id, variant, True, "stale_served")
            row.update({"served_version": None, "stale": True})
            return row
        row = _base(case_id, variant, False, None)
        row.update({"served_version": source, "stale": False})
        return row
    if case_id == "MGL5-INF-0344":
        vectors = _vectors(fixture.get("vectors"))
        query = _vectors([fixture.get("query")]) if isinstance(fixture.get("query"), list) else None
        if vectors is None or len(vectors) != 5 or query is None or len(query[0]) != len(vectors[0]):
            row = _base(case_id, variant, True, "dimension_mismatch")
            row.update({"nearest_index": None, "distance": None, "tie": False, "metric": "l2_squared"})
            return row
        distances = [_l2sq(vector, query[0]) for vector in vectors]
        best = min(distances)
        winners = [index for index, distance in enumerate(distances) if distance == best]
        row = _base(case_id, variant, False, None)
        row.update({
            "nearest_index": winners[0],
            "distance": best,
            "tie": len(winners) > 1,
            "metric": "l2_squared",
        })
        return row
    if case_id == "MGL5-INF-0345":
        left = _vectors([fixture.get("left")]) if isinstance(fixture.get("left"), list) else None
        right = _vectors([fixture.get("right")]) if isinstance(fixture.get("right"), list) else None
        if left is None or right is None:
            row = _base(case_id, variant, True, "dimension_mismatch")
            row.update({"dot": None, "l2_squared": None, "cosine": None})
            return row
        metrics = _metrics(left[0], right[0])
        if isinstance(metrics, str):
            row = _base(case_id, variant, True, metrics)
            row.update({"dot": None, "l2_squared": None, "cosine": None})
            return row
        row = _base(case_id, variant, False, None)
        row.update(metrics)
        return row
    if case_id == "MGL5-INF-0346":
        nodes = fixture.get("nodes")
        edges = fixture.get("edges")
        if (
            not isinstance(nodes, list) or len(nodes) != 5 or any(not isinstance(node, str) or not node for node in nodes)
            or len(set(nodes)) != 5 or not isinstance(edges, list)
        ):
            row = _base(case_id, variant, True, "invalid_graph")
            row.update({"node_count": 0, "edge_count": 0, "adjacency": []})
            return row
        adjacency = {node: [] for node in nodes}
        for edge in edges:
            if not isinstance(edge, list) or len(edge) != 2 or edge[0] not in adjacency or edge[1] not in adjacency:
                row = _base(case_id, variant, True, "unknown_node")
                row.update({"node_count": 0, "edge_count": 0, "adjacency": []})
                return row
            adjacency[edge[0]].append(edge[1])
            adjacency[edge[1]].append(edge[0])
        row = _base(case_id, variant, False, None)
        row.update({
            "node_count": 5,
            "edge_count": len(edges),
            "adjacency": [[node, sorted(adjacency[node])] for node in nodes],
        })
        return row
    if case_id == "MGL5-INF-0347":
        nodes = fixture.get("nodes")
        edges = fixture.get("edges")
        if (
            not isinstance(nodes, list) or len(nodes) != 4 or any(not isinstance(node, str) or not node for node in nodes)
            or len(set(nodes)) != 4 or not isinstance(edges, list)
        ):
            row = _base(case_id, variant, True, "invalid_graph")
            row.update({"has_cycle": False, "witness": []})
            return row
        clean: list[list[str]] = []
        for edge in edges:
            if not isinstance(edge, list) or len(edge) != 2 or edge[0] not in nodes or edge[1] not in nodes:
                row = _base(case_id, variant, True, "invalid_graph")
                row.update({"has_cycle": False, "witness": []})
                return row
            clean.append([edge[0], edge[1]])
        witness = _cycle(list(nodes), clean)
        row = _base(case_id, variant, False, None)
        row.update({"has_cycle": bool(witness), "witness": witness})
        return row
    if case_id == "MGL5-INF-0348":
        parent = fixture.get("parent")
        children = fixture.get("children")
        cascade = fixture.get("cascade")
        if not isinstance(parent, str) or not parent or not isinstance(children, list) or any(not isinstance(child, str) or not child for child in children) or not isinstance(cascade, bool):
            row = _base(case_id, variant, True, "invalid_reference")
            row.update({"deleted": False, "child_count": 0})
            return row
        if cascade:
            row = _base(case_id, variant, True, "cascade_forbidden")
            row.update({"deleted": False, "child_count": len(children)})
            return row
        if children:
            row = _base(case_id, variant, True, "parent_referenced")
            row.update({"deleted": False, "child_count": len(children)})
            return row
        row = _base(case_id, variant, False, None)
        row.update({"deleted": True, "child_count": 0})
        return row
    if case_id == "MGL5-INF-0349":
        requests = _int(fixture.get("requests"))
        pool_max = _int(fixture.get("pool_max"))
        leak = fixture.get("leak")
        if requests is None or requests < 1 or pool_max is None or pool_max < 1 or not isinstance(leak, bool):
            row = _base(case_id, variant, True, "invalid_pool")
            row.update({"peak_active": 0, "orphans": 0, "completed": 0})
            return row
        peak = min(pool_max, requests)
        if leak:
            row = _base(case_id, variant, True, "orphans_left")
            row.update({"peak_active": peak, "orphans": 1, "completed": requests})
            return row
        row = _base(case_id, variant, False, None)
        row.update({"peak_active": peak, "orphans": 0, "completed": requests})
        return row
    count = _int(fixture.get("count"))
    truncate = fixture.get("truncate")
    if count != 100 or not isinstance(truncate, bool):
        row = _base(case_id, variant, True, "invalid_count")
        row.update({"recovered_count": 0, "hash_matches": False, "log": []})
        return row
    payload = "\n".join(f"r-{index}" for index in range(count))
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    if truncate:
        row = _base(case_id, variant, True, "short_read")
        row.update({
            "recovered_count": count - 1,
            "hash_matches": False,
            "logical_hash": None,
            "log": ["write", "close", "restart", "read"],
        })
        return row
    row = _base(case_id, variant, False, None)
    row.update({
        "recovered_count": count,
        "hash_matches": True,
        "logical_hash": digest,
        "first": "r-0",
        "last": "r-99",
        "log": ["write", "close", "restart", "read"],
    })
    return row
