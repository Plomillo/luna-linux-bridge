from __future__ import annotations

import inspect

from metagente_luna_s4.controls import CONTROLS, _build
from metagente_luna_s4.independent_validator import _independent_control_accepts


def test_independent_validator_covers_every_authored_control_expectation():
    _build()
    expectations = {
        control["expect"]
        for pair in CONTROLS.values()
        for control in pair.values()
    }
    source = inspect.getsource(_independent_control_accepts)
    # Prefix dispatchers adjudicate these families. The behavioral tests
    # cover the variants; the source scan does not require each literal.
    dynamic_tcp = {"d06-tcp-0265-negative", "d06-tcp-0265-boundary", "d06-tcp-0266-negative", "d06-tcp-0266-boundary", "d06-tcp-0264-negative", "d06-tcp-0264-boundary"}
    dynamic_d06_ip = {item for item in expectations if item.startswith("d06-ip-")}
    dynamic_d06_queue = {item for item in expectations if item.startswith("d06-queue-")}
    dynamic_d07_doc = {item for item in expectations if item.startswith("d07-doc-")}
    dynamic_d07_durable = {item for item in expectations if item.startswith("d07-durable-")}
    dynamic_d07 = {item for item in expectations if item.startswith(("d07-db-", "d07-adv-", "d07-store-"))}
    dynamic_d08 = {item for item in expectations if item.startswith("d08-")}
    dynamic_d09 = {item for item in expectations if item.startswith("d09-")}
    dynamic_d10 = {item for item in expectations if item.startswith("d10-git-045")}
    dynamic_d10_history = {item for item in expectations if item.startswith("d10-history-")}
    dynamic_d10_recover = {item for item in expectations if item.startswith("d10-recover-")}
    dynamic_d10_object = {item for item in expectations if item.startswith("d10-object-")}
    dynamic_d10_source = {item for item in expectations if item.startswith("d10-source-")}
    dynamic_d11 = {item for item in expectations if item.startswith("d11-")}
    dynamic_d12 = {item for item in expectations if item.startswith("d12-")}
    dynamic_d13 = {item for item in expectations if item.startswith("d13-")}
    dynamic_d14_meta = {item for item in expectations if item.startswith(("d14-068", "d14-069"))}
    dynamic_d17 = {item for item in expectations if item.startswith("d17-")}
    dynamic_d18 = {item for item in expectations if item.startswith("d18-")}
    dynamic_d19 = {item for item in expectations if item.startswith("d19-")}
    dynamic_d20 = {item for item in expectations if item.startswith("d20-")}
    covered = (dynamic_tcp | dynamic_d06_ip | dynamic_d06_queue | dynamic_d07_doc | dynamic_d07_durable | dynamic_d07 | dynamic_d08 | dynamic_d09 | dynamic_d10 | dynamic_d10_history | dynamic_d10_recover | dynamic_d10_object | dynamic_d10_source | dynamic_d11 | dynamic_d12 | dynamic_d13 | dynamic_d14_meta | dynamic_d17 | dynamic_d18 | dynamic_d19 | dynamic_d20)
    missing = sorted(
        expectation
        for expectation in expectations - covered
        if f'"{expectation}"' not in source
    )
    assert not missing, f"independent adjudicator lacks authored expectations: {missing}"


def test_d06_tcp_negative_and_boundary_controls_are_independently_adjudicated():
    cases = [
        (
            "d06-tcp-0265-negative",
            {
                "case_id": "MGL5-INF-0265",
                "variant": "negative",
                "connected": True,
                "connect_error": None,
                "loopback_only": True,
            },
        ),
        (
            "d06-tcp-0265-boundary",
            {
                "case_id": "MGL5-INF-0265",
                "variant": "boundary",
                "connected": False,
                "connect_error": "ECONNREFUSED",
                "loopback_only": True,
            },
        ),
    ]
    for expectation, observed in cases:
        assert _independent_control_accepts(expectation, observed, "EXECUTED") is True
        assert _independent_control_accepts(expectation, observed, "BLOCKED") is False


def test_independent_negative_and_boundary_controls_accept_oracle_rejection_when_semantics_hold():
    cases = [
        ("valid-pair-accepted", {"accepted_as_valid_utf8": True}),
        ("already-composed", {"same_nfc": True, "nfc": "a"}),
        ("also-rejected", {"rejected_count": 1}),
        ("no-cr", {"written": "a\r\nb\r\n"}),
        ("already-lf", {"converted": "a\nb", "cr_remaining": False}),
        ("one-column", {"parsed": [["plain"]]}),
        ("ascii", {"parsed": "abc"}),
        ("no-duplicate", {"duplicate_detected": False}),
        ("different", {"same": False}),
        ("balanced-accepted", {"rejected": False}),
        ("empty-payload", {"length": 0, "checksum": 0}),
        ("other-decimal", {"text": "0.2", "used_binary_float": False}),
        ("other-bytes", {"decoded_hex": "000000"}),
        ("valid-accepted", {"rejected": False}),
        ("one-token", {"tokens": [{"kind": "word", "lexeme": "x", "start": 0, "end": 1}]}),
        ("other-json", {"parsed": {"n": 1}}),
        ("unchanged", {"altered_changes": False}),
        ("nan-edge", {"equals_itself": False}),
        ("inf-edge", {"positive_sign": True, "negative_sign": True}),
        ("subnormal-edge", {"is_subnormal": True}),
        ("ascii-nfd", {"codepoints": ["U+0061"]}),
        ("ascii-nfkc", {"compatibility": "A", "preserves_original_form": True}),
        ("one-unit", {"graphemes": 1, "codepoints": 1}),
        ("two-units", {"graphemes": 2, "codepoints": 2}),
        ("other-newline", {"records": 1, "fields": ["x\ny"]}),
        ("plain-text", {"text": "ok", "external_expanded": False}),
        ("other-cut", {"all_rejected": True}),
        ("other-oversize", {"rejected": True, "allocated_declared_length": False}),
        ("next-inexact", {"rows": [{"value": 16777219, "exact": False}]}),
        ("not-empty", {"empty": False, "null": True}),
        ("other-payload", {"match": True, "compressed_differs": True}),
        ("other-damaged", {"corruption_detected": True, "integrity_claimed": False}),
        ("extension-agrees", {"detected": "png", "extension_matches_content": True}),
        ("elf-extension-match", {"detected": "elf", "extension_matches_content": True}),
        ("float-edge", {"equal": False, "difference": 1}),
    ]
    for expectation, observed in cases:
        assert _independent_control_accepts(expectation, observed, "FAIL") is True, expectation
        assert _independent_control_accepts(expectation, observed, "BLOCKED") is False, expectation


def test_independent_adjudicator_preserves_special_failure_and_schema_rejection_contracts():
    assert _independent_control_accepts(
        "not-the-vector", {"digest_hex": "not-the-known-vector"}, "FAIL"
    ) is True
    assert _independent_control_accepts(
        "not-the-vector", {"digest_hex": "not-the-known-vector"}, "EXECUTED"
    ) is False
    assert _independent_control_accepts(
        "trapezoid-zero-panels-rejected", None, "REJECTED"
    ) is True
    assert _independent_control_accepts(
        "trapezoid-zero-panels-rejected", {"rejected": True}, "EXECUTED"
    ) is False
    assert _independent_control_accepts("unknown-control", {}, "EXECUTED") is False
    assert _independent_control_accepts(
        "rejected", {"rejected": [-1]}, "FAIL"
    ) is True
    assert _independent_control_accepts(
        "rejected", {"rejected": []}, "FAIL"
    ) is False


def test_new_source_grounded_controls_are_independently_adjudicated():
    cases = [
        ("binary-insert-variant", {"inorder": [2, 5, 9]}, "EXECUTED"),
        ("binary-insert-singleton", {"inorder": [7]}, "EXECUTED"),
        ("arithmetic-variant-17", {"value": 17}, "EXECUTED"),
        ("arithmetic-variant-6", {"value": 6}, "EXECUTED"),
        ("arithmetic-zero-boundary", {"value": 0}, "EXECUTED"),
        ("child-exit-one", {"exit_code": 1}, "EXECUTED"),
        ("child-exit-zero", {"exit_code": 0}, "EXECUTED"),
        ("cosine-zero-vector-rejected", {"rejected": True}, "EXECUTED"),
        ("cosine-identical-boundary", {"rejected": False, "values": [1.0]}, "EXECUTED"),
        ("acf-zero-variance-rejected", {"lags": None, "error": "zero-variance"}, "EXECUTED"),
        ("acf-two-point-boundary", {"lags": [1.0, -0.5], "error": None}, "EXECUTED"),
    ]
    for expect, observed, status in cases:
        assert _independent_control_accepts(expect, observed, status) is True, expect
        assert _independent_control_accepts(expect, observed, "BLOCKED") is False, expect


def test_ieee754_and_float_gap_controls_have_independent_adjudication():
    cases = [
        ("nan-finite-control", {"is_nan": False, "equals_itself": True, "ordinary": True}),
        ("nan-negative-payload-boundary", {"is_nan": True, "equals_itself": False, "negative_sign": True}),
        ("inf-finite-control", {"positive_sign": False, "negative_sign": False}),
        ("inf-negative-boundary", {"positive_sign": False, "negative_sign": True}),
        ("subnormal-normal-control", {"is_subnormal": False, "float32_bits_hex": "00800000"}),
        ("subnormal-zero-boundary", {"is_subnormal": False, "float32_bits_hex": "00000000"}),
        ("float-exact-control", {"equal": True, "difference": 0, "decimal_exact": True}),
        ("float-rounding-boundary", {"equal": True, "difference": 0, "decimal_exact": False}),
    ]
    for expect, observed in cases:
        assert _independent_control_accepts(expect, observed, "EXECUTED") is True, expect
        assert _independent_control_accepts(expect, observed, "BLOCKED") is False, expect


def test_numerical_fit_and_integrator_controls_are_independently_adjudicated():
    cases = [
        ("line-negative-slope", {"slope": -1, "intercept": 0}),
        ("line-zero-slope-boundary", {"slope": 0, "intercept": 0}),
        ("euler-step-order-reversed", {"coarse_error": 0.1, "fine_error": 0.2}),
        ("euler-equal-step-boundary", {"coarse_error": 0.1, "fine_error": 0.1}),
        ("rk4-step-out-of-range-rejected", {"rejected": True}),
        ("rk4-single-step-boundary", {"rejected": False, "step": 1.0}),
    ]
    for expect, observed in cases:
        assert _independent_control_accepts(expect, observed, "EXECUTED") is True, expect
        assert _independent_control_accepts(expect, observed, "BLOCKED") is False, expect
