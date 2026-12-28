"""Independent queue oracle for INF-0295..0299. Does not import the executor."""
from __future__ import annotations


def _identity(arguments: dict, observed: dict) -> bool:
    return (
        isinstance(observed, dict)
        and observed.get("case_id") == arguments.get("case_id")
        and observed.get("variant") == arguments.get("variant")
        and observed.get("network_used") is False
        and observed.get("sleep_used") is False
    )


def queue_probe_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    fixture = arguments.get("fixture") if isinstance(arguments.get("fixture"), dict) else {}
    ok = False
    if not _identity(arguments, observed):
        return {"ok": False, "method": "independent queue identity without network or sleep"}
    if case_id == "MGL5-INF-0295":
        messages = fixture.get("messages")
        if not isinstance(messages, list) or any(not isinstance(item, dict) or not item.get("id") for item in messages):
            ok = observed.get("rejected") is True and observed.get("applied_effects") == 0 and observed.get("reason") == "empty_message_id"
        else:
            seen: set[str] = set()
            suppressed = 0
            for item in messages:
                if item["id"] in seen:
                    suppressed += 1
                else:
                    seen.add(item["id"])
            ok = (
                observed.get("rejected") is False
                and observed.get("applied_effects") == len(seen)
                and observed.get("duplicate_suppressed") == suppressed
                and observed.get("deliveries") == len(messages)
            )
    elif case_id == "MGL5-INF-0296":
        sequence = fixture.get("sequence")
        if not isinstance(sequence, list) or not sequence or any(not isinstance(item, int) or isinstance(item, bool) for item in sequence):
            ok = observed.get("rejected") is True and observed.get("reason") == "invalid_sequence"
        else:
            ordered = sequence == sorted(sequence)
            ok = (
                observed.get("ordered") is ordered
                and observed.get("order_guarantee") == "single_partition_fifo"
                and observed.get("rejected") is (not ordered)
                and observed.get("sequence") == sequence
            )
    elif case_id == "MGL5-INF-0297":
        capacity = fixture.get("capacity")
        messages = fixture.get("messages")
        if not isinstance(capacity, int) or isinstance(capacity, bool) or capacity < 1:
            ok = (
                observed.get("rejected") is True
                and observed.get("reason") == "invalid_capacity"
                and observed.get("accepted") == []
                and observed.get("silent_loss") is False
            )
        elif isinstance(messages, list):
            ok = (
                observed.get("rejected") is False
                and observed.get("accepted") == messages[:capacity]
                and observed.get("rejected_messages") == messages[capacity:]
                and observed.get("silent_loss") is False
                and observed.get("backpressure") is (len(messages) > capacity)
            )
    elif case_id == "MGL5-INF-0298":
        failures = fixture.get("failures_before_success")
        max_attempts = fixture.get("max_attempts")
        if (
            isinstance(failures, int) and not isinstance(failures, bool) and failures >= 0
            and isinstance(max_attempts, int) and not isinstance(max_attempts, bool) and max_attempts >= 1
        ):
            attempts = 0
            remaining = failures
            succeeded = False
            backoff: list[int] = []
            while attempts < max_attempts:
                attempts += 1
                if remaining > 0:
                    remaining -= 1
                    if attempts < max_attempts:
                        backoff.append(100 * (2 ** len(backoff)))
                    continue
                succeeded = True
                break
            ok = (
                observed.get("attempts") == attempts
                and observed.get("retries") == attempts - 1
                and observed.get("backoff_ms") == backoff
                and observed.get("succeeded") is succeeded
                and observed.get("rejected") is (not succeeded)
                and observed.get("sleep_used") is False
            )
    elif case_id == "MGL5-INF-0299":
        operations = fixture.get("operations")
        if isinstance(operations, list) and operations:
            confirmed: dict[str, str] = {}
            clients: set[str] = set()
            valid = True
            for item in operations:
                if not isinstance(item, dict) or not item.get("key") or not item.get("client") or not item.get("effect"):
                    valid = False
                    break
                clients.add(item["client"])
                confirmed.setdefault(item["key"], item["effect"])
            ok = valid and observed.get("rejected") is False and observed.get("confirmed_effects") == len(confirmed) and observed.get("clients_observed") == len(clients)
        else:
            ok = observed.get("rejected") is True and observed.get("reason") == "invalid_operations"
    return {"ok": bool(ok), "method": "independent replay of idempotency, order, capacity, retries, and keys"}
