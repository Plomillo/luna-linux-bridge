"""Independent document oracle for INF-0340..0350. Does not import the executor."""
from __future__ import annotations

import hashlib


def _identity(arguments: dict, observed: dict) -> bool:
    return (
        isinstance(observed, dict)
        and observed.get("case_id") == arguments.get("case_id")
        and observed.get("variant") == arguments.get("variant")
        and observed.get("network_used") is False
        and observed.get("sleep_used") is False
    )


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


def document_probe_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    fixture = arguments.get("fixture") if isinstance(arguments.get("fixture"), dict) else {}
    method = "independent replay of documents, vectors, graphs, references, and restart"
    ok = False
    if not _identity(arguments, observed):
        return {"ok": False, "method": method}
    if case_id == "MGL5-INF-0340":
        document = fixture.get("document")
        path = fixture.get("path")
        if _dict_depth(document) < 3 or not isinstance(path, list) or len(path) != 3:
            ok = observed.get("rejected") is True and observed.get("reason") == "insufficient_depth" and observed.get("found") is False
        else:
            found = _lookup(document, path)
            if not isinstance(found, str):
                ok = observed.get("rejected") is True and observed.get("reason") == "missing_field" and observed.get("found") is False
            else:
                ok = observed.get("rejected") is False and observed.get("found") is True and observed.get("value") == found and observed.get("depth") == 3
    elif case_id == "MGL5-INF-0341":
        docs = fixture.get("documents")
        query = fixture.get("query")
        mode = fixture.get("index_mode")
        field = query.get("field") if isinstance(query, dict) else None
        equals = query.get("equals") if isinstance(query, dict) else None
        valid = isinstance(docs, list) and bool(docs) and isinstance(field, str) and isinstance(equals, str) and mode in {"consistent", "drop_last"}
        scan: list[str] = []
        if valid:
            for doc in docs:
                if not isinstance(doc, dict) or not isinstance(doc.get("id"), str) or not isinstance(doc.get(field), str):
                    valid = False
                    break
                if doc[field] == equals:
                    scan.append(doc["id"])
        if not valid:
            ok = observed.get("rejected") is True and observed.get("reason") == "invalid_query" and observed.get("same") is False
        else:
            same = mode == "consistent" or scan[:-1] == scan
            if same:
                ok = (
                    observed.get("rejected") is False
                    and observed.get("same") is True
                    and observed.get("ids") == scan
                    and observed.get("match_count") == len(scan)
                    and observed.get("plan_difference") == ["index_lookup", "collection_scan"]
                )
            else:
                ok = (
                    observed.get("rejected") is True
                    and observed.get("reason") == "result_diverged"
                    and observed.get("same") is False
                    and observed.get("ids") == []
                    and observed.get("plan_difference") == ["index_lookup", "collection_scan"]
                )
    elif case_id == "MGL5-INF-0342":
        ttl = _int(fixture.get("ttl_s"))
        read_at = _int(fixture.get("read_at_s"))
        claims = fixture.get("claims_expired")
        if ttl != 2 or read_at is None or read_at < 0 or not isinstance(claims, bool):
            ok = observed.get("rejected") is True and observed.get("reason") == "invalid_ttl"
        elif claims and read_at < ttl:
            ok = observed.get("rejected") is True and observed.get("reason") == "premature_expiry" and observed.get("expired") is False and observed.get("present") is True
        else:
            expired = read_at >= ttl
            ok = (
                observed.get("rejected") is False
                and observed.get("expired") is expired
                and observed.get("present") is (not expired)
                and observed.get("at_deadline") is (read_at == ttl)
            )
    elif case_id == "MGL5-INF-0343":
        source = _int(fixture.get("source_version"))
        cached = _int(fixture.get("cached_version"))
        invalidate = fixture.get("invalidate")
        if source is None or cached is None or not isinstance(invalidate, bool):
            ok = observed.get("rejected") is True and observed.get("reason") == "invalid_cache" and observed.get("stale") is True
        elif not invalidate and cached != source:
            ok = observed.get("rejected") is True and observed.get("reason") == "stale_served" and observed.get("served_version") is None and observed.get("stale") is True
        else:
            ok = observed.get("rejected") is False and observed.get("served_version") == source and observed.get("stale") is False
    elif case_id == "MGL5-INF-0344":
        vectors = _vectors(fixture.get("vectors"))
        query = fixture.get("query")
        parsed = _vectors([query]) if isinstance(query, list) else None
        if vectors is None or len(vectors) != 5 or parsed is None or len(parsed[0]) != len(vectors[0]):
            ok = observed.get("rejected") is True and observed.get("reason") == "dimension_mismatch" and observed.get("tie") is False and observed.get("metric") == "l2_squared"
        else:
            distances = [_l2sq(vector, parsed[0]) for vector in vectors]
            best = min(distances)
            winners = [index for index, distance in enumerate(distances) if distance == best]
            ok = (
                observed.get("rejected") is False
                and observed.get("nearest_index") == winners[0]
                and observed.get("distance") == best
                and observed.get("tie") is (len(winners) > 1)
                and observed.get("metric") == "l2_squared"
            )
    elif case_id == "MGL5-INF-0345":
        left = _vectors([fixture.get("left")]) if isinstance(fixture.get("left"), list) else None
        right = _vectors([fixture.get("right")]) if isinstance(fixture.get("right"), list) else None
        if left is None or right is None or len(left[0]) != len(right[0]):
            ok = observed.get("rejected") is True and observed.get("reason") == "dimension_mismatch"
        else:
            dot = sum(a * b for a, b in zip(left[0], right[0]))
            left_norm = sum(a * a for a in left[0])
            right_norm = sum(b * b for b in right[0])
            if left_norm == 0 or right_norm == 0:
                ok = observed.get("rejected") is True and observed.get("reason") == "undefined_metric" and observed.get("cosine") is None
            else:
                if dot == 0:
                    cosine = "0"
                elif dot * dot == left_norm * right_norm:
                    cosine = "1" if dot > 0 else "-1"
                else:
                    cosine = "other"
                ok = (
                    observed.get("rejected") is False
                    and observed.get("dot") == dot
                    and observed.get("l2_squared") == _l2sq(left[0], right[0])
                    and observed.get("cosine") == cosine
                )
    elif case_id == "MGL5-INF-0346":
        nodes = fixture.get("nodes")
        edges = fixture.get("edges")
        nodes_ok = isinstance(nodes, list) and len(nodes) == 5 and len(set(nodes)) == 5 and all(isinstance(node, str) and node for node in nodes)
        if not nodes_ok or not isinstance(edges, list):
            ok = observed.get("rejected") is True and observed.get("reason") == "invalid_graph" and observed.get("node_count") == 0
        else:
            adjacency = {node: [] for node in nodes}
            bad = False
            for edge in edges:
                if not isinstance(edge, list) or len(edge) != 2 or edge[0] not in adjacency or edge[1] not in adjacency:
                    bad = True
                    break
                adjacency[edge[0]].append(edge[1])
                adjacency[edge[1]].append(edge[0])
            if bad:
                ok = observed.get("rejected") is True and observed.get("reason") == "unknown_node" and observed.get("node_count") == 0 and observed.get("edge_count") == 0
            else:
                expected = [[node, sorted(adjacency[node])] for node in nodes]
                ok = (
                    observed.get("rejected") is False
                    and observed.get("node_count") == 5
                    and observed.get("edge_count") == len(edges)
                    and observed.get("adjacency") == expected
                )
    elif case_id == "MGL5-INF-0347":
        nodes = fixture.get("nodes")
        edges = fixture.get("edges")
        nodes_ok = isinstance(nodes, list) and len(nodes) == 4 and len(set(nodes)) == 4 and all(isinstance(node, str) and node for node in nodes)
        clean: list[list[str]] = []
        bad = not nodes_ok or not isinstance(edges, list)
        if not bad:
            for edge in edges:
                if not isinstance(edge, list) or len(edge) != 2 or edge[0] not in nodes or edge[1] not in nodes:
                    bad = True
                    break
                clean.append([edge[0], edge[1]])
        if bad:
            ok = observed.get("rejected") is True and observed.get("reason") == "invalid_graph" and observed.get("has_cycle") is False and observed.get("witness") == []
        else:
            witness = _cycle(list(nodes), clean)
            ok = observed.get("rejected") is False and observed.get("has_cycle") is bool(witness) and observed.get("witness") == witness
    elif case_id == "MGL5-INF-0348":
        parent = fixture.get("parent")
        children = fixture.get("children")
        cascade = fixture.get("cascade")
        children_ok = isinstance(children, list) and all(isinstance(child, str) and child for child in children)
        if not isinstance(parent, str) or not parent or not children_ok or not isinstance(cascade, bool):
            ok = observed.get("rejected") is True and observed.get("reason") == "invalid_reference" and observed.get("deleted") is False
        elif cascade:
            ok = observed.get("rejected") is True and observed.get("reason") == "cascade_forbidden" and observed.get("deleted") is False and observed.get("child_count") == len(children)
        elif children:
            ok = observed.get("rejected") is True and observed.get("reason") == "parent_referenced" and observed.get("deleted") is False and observed.get("child_count") == len(children)
        else:
            ok = observed.get("rejected") is False and observed.get("deleted") is True and observed.get("child_count") == 0
    elif case_id == "MGL5-INF-0349":
        requests = _int(fixture.get("requests"))
        pool_max = _int(fixture.get("pool_max"))
        leak = fixture.get("leak")
        if requests is None or requests < 1 or pool_max is None or pool_max < 1 or not isinstance(leak, bool):
            ok = observed.get("rejected") is True and observed.get("reason") == "invalid_pool" and observed.get("orphans") == 0
        else:
            peak = min(pool_max, requests)
            if leak:
                ok = observed.get("rejected") is True and observed.get("reason") == "orphans_left" and observed.get("orphans") == 1 and observed.get("peak_active") == peak and observed.get("completed") == requests
            else:
                ok = observed.get("rejected") is False and observed.get("orphans") == 0 and observed.get("peak_active") == peak and observed.get("completed") == requests
    elif case_id == "MGL5-INF-0350":
        count = _int(fixture.get("count"))
        truncate = fixture.get("truncate")
        if count != 100 or not isinstance(truncate, bool):
            ok = observed.get("rejected") is True and observed.get("reason") == "invalid_count" and observed.get("hash_matches") is False
        elif truncate:
            ok = (
                observed.get("rejected") is True
                and observed.get("reason") == "short_read"
                and observed.get("recovered_count") == 99
                and observed.get("hash_matches") is False
                and observed.get("log") == ["write", "close", "restart", "read"]
            )
        else:
            payload = "\n".join(f"r-{index}" for index in range(count))
            digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
            ok = (
                observed.get("rejected") is False
                and observed.get("recovered_count") == 100
                and observed.get("hash_matches") is True
                and observed.get("logical_hash") == digest
                and observed.get("first") == "r-0"
                and observed.get("last") == "r-99"
                and observed.get("log") == ["write", "close", "restart", "read"]
            )
    return {"ok": bool(ok), "method": method}
