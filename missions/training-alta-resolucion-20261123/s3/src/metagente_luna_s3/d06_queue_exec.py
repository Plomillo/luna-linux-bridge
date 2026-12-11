"""Source-bound queue probes for INF-0295..0299. No sockets and no sleeps."""
from __future__ import annotations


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
    if not suffix.isdecimal():
        return False
    return isinstance(seed, int) and not isinstance(seed, bool) and seed == int(suffix)


def _messages(value: object) -> list[dict] | None:
    if not isinstance(value, list) or not value:
        return None
    rows: list[dict] = []
    for item in value:
        if not isinstance(item, dict):
            return None
        message_id = item.get("id")
        effect = item.get("effect")
        if not isinstance(message_id, str) or not isinstance(effect, str) or not effect:
            return None
        rows.append({"id": message_id, "effect": effect})
    return rows


def queue_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if variant not in {"normal", "negative", "boundary"} or not _seed_ok(case_id, fixture):
        return _base(case_id, variant, True, "invalid_fixture")
    if case_id == "MGL5-INF-0295":
        messages = _messages(fixture.get("messages"))
        if messages is None or any(not item["id"] for item in messages):
            row = _base(case_id, variant, True, "empty_message_id")
            row["applied_effects"] = 0
            return row
        seen: set[str] = set()
        applied = 0
        suppressed = 0
        for item in messages:
            if item["id"] in seen:
                suppressed += 1
                continue
            seen.add(item["id"])
            applied += 1
        row = _base(case_id, variant, False, None)
        row.update({
            "applied_effects": applied,
            "duplicate_suppressed": suppressed,
            "deliveries": len(messages),
        })
        return row
    if case_id == "MGL5-INF-0296":
        sequence = fixture.get("sequence")
        if (
            not isinstance(sequence, list)
            or not sequence
            or any(not isinstance(item, int) or isinstance(item, bool) for item in sequence)
        ):
            return _base(case_id, variant, True, "invalid_sequence")
        ordered = sequence == sorted(sequence)
        row = _base(case_id, variant, not ordered, None if ordered else "order_violation")
        row.update({
            "sequence": sequence,
            "ordered": ordered,
            "order_guarantee": "single_partition_fifo",
        })
        return row
    if case_id == "MGL5-INF-0297":
        capacity = fixture.get("capacity")
        messages = fixture.get("messages")
        if not isinstance(capacity, int) or isinstance(capacity, bool) or capacity < 1:
            row = _base(case_id, variant, True, "invalid_capacity")
            row.update({"accepted": [], "rejected_messages": [], "silent_loss": False})
            return row
        if not isinstance(messages, list) or any(not isinstance(item, str) or not item for item in messages):
            return _base(case_id, variant, True, "invalid_messages")
        accepted = messages[:capacity]
        rejected = messages[capacity:]
        row = _base(case_id, variant, False, None)
        row.update({
            "accepted": accepted,
            "rejected_messages": rejected,
            "backpressure": bool(rejected),
            "silent_loss": False,
        })
        return row
    if case_id == "MGL5-INF-0298":
        failures = fixture.get("failures_before_success")
        max_attempts = fixture.get("max_attempts")
        if (
            not isinstance(failures, int) or isinstance(failures, bool) or failures < 0
            or not isinstance(max_attempts, int) or isinstance(max_attempts, bool) or max_attempts < 1
        ):
            return _base(case_id, variant, True, "invalid_retry_budget")
        attempts = 0
        remaining = failures
        succeeded = False
        backoff: list[int] = []
        while attempts < max_attempts:
            attempts += 1
            if remaining > 0:
                remaining -= 1
                if attempts < max_attempts:
                    backoff.append(100 * (2 ** (len(backoff))))
                continue
            succeeded = True
            break
        row = _base(case_id, variant, not succeeded, None if succeeded else "retries_exhausted")
        row.update({
            "attempts": attempts,
            "retries": attempts - 1,
            "backoff_ms": backoff,
            "succeeded": succeeded,
        })
        return row
    if case_id == "MGL5-INF-0299":
        operations = fixture.get("operations")
        if not isinstance(operations, list) or len(operations) < 1:
            return _base(case_id, variant, True, "invalid_operations")
        confirmed: dict[str, str] = {}
        clients: set[str] = set()
        for item in operations:
            if not isinstance(item, dict):
                return _base(case_id, variant, True, "invalid_operations")
            key = item.get("key")
            client = item.get("client")
            effect = item.get("effect")
            if not isinstance(key, str) or not key or not isinstance(client, str) or not client or not isinstance(effect, str) or not effect:
                return _base(case_id, variant, True, "invalid_operations")
            clients.add(client)
            confirmed.setdefault(key, effect)
        row = _base(case_id, variant, False, None)
        row.update({
            "confirmed_effects": len(confirmed),
            "clients_observed": len(clients),
        })
        return row
    return _base(case_id, variant, True, "case_not_implemented")
