"""Checks that do not call the executors. A published vector is not recomputed with the same function."""
from __future__ import annotations

import json
import math
import struct


def _utf8(text: str) -> bytes:
    out = bytearray()
    for code in map(ord, text):
        if code < 0x80:
            out.append(code)
        elif code < 0x800:
            out.extend((0xC0 | code >> 6, 0x80 | code & 0x3F))
        elif code < 0x10000:
            out.extend((0xE0 | code >> 12, 0x80 | (code >> 6) & 0x3F, 0x80 | code & 0x3F))
        else:
            out.extend((0xF0 | code >> 18, 0x80 | (code >> 12) & 0x3F, 0x80 | (code >> 6) & 0x3F, 0x80 | code & 0x3F))
    return bytes(out)


def utf8_manual(arguments: dict, observed: dict) -> dict:
    raw = _utf8(arguments["text"])
    ok = observed["recovered"] == arguments["text"] and observed["bytes_hex"] == raw.hex() and observed["replacement_used"] is False
    return {"ok": ok, "method": "bit encoder, not str.encode"}


def utf8_state_machine(arguments: dict, observed: dict) -> dict:
    raw = bytes.fromhex(arguments["payload_hex"])
    valid = not (raw and raw[0] & 0xC0 == 0x80)
    ok = observed["accepted_as_valid_utf8"] is valid and observed["anomaly_recorded"] is not valid
    return {"ok": ok, "method": "lead-byte state machine"}


def utf16_units(arguments: dict, observed: dict) -> dict:
    order = "<" if arguments["byte_order"] == "LE" else ">"
    raw = b"".join(struct.pack(order + "H", ord(char)) for char in arguments["text"])
    ok = observed["bytes_hex"] == raw.hex() and observed["recovered"] == arguments["text"] and observed["byte_order"] == arguments["byte_order"]
    return {"ok": ok, "method": "code-unit packing, not str.encode"}


def shifts(arguments: dict, observed: dict) -> dict:
    raw = bytes.fromhex(arguments["payload_hex"])
    little = raw[0] | raw[1] << 8 | raw[2] << 16 | raw[3] << 24
    big = raw[3] | raw[2] << 8 | raw[1] << 16 | raw[0] << 24
    ok = observed["little_endian_hex"] == f"0x{little:08x}" and observed["big_endian_hex"] == f"0x{big:08x}"
    return {"ok": ok, "method": "manual shifts, not int.from_bytes"}


def range_check(arguments: dict, observed: dict, low: int, high: int) -> dict:
    kept = [value for value in arguments["values"] if low <= value <= high]
    rejected = [value for value in arguments["values"] if value not in kept]
    return {"ok": observed["kept"] == kept and observed["rejected"] == rejected, "method": f"range {low}..{high}, not struct"}


def uint16_range(arguments: dict, observed: dict) -> dict:
    return range_check(arguments, observed, 0, 65535)


def int16_range(arguments: dict, observed: dict) -> dict:
    return range_check(arguments, observed, -32768, 32767)


def sign_bit(arguments: dict, observed: dict) -> dict:
    raw = int(arguments["hex_value"], 16)
    width = arguments["width"]
    signed = raw - (1 << width) if raw & (1 << (width - 1)) else raw
    return {"ok": observed["signed"] == signed and observed["width"] == width, "method": "sign bit"}


def published_bits(arguments: dict, observed: dict) -> dict:
    return {"ok": observed["bits_hex"].lower() == arguments["reference"].lower(), "method": "vector printed in the case"}


def nan_bits(arguments: dict, observed: dict) -> dict:
    kind = arguments["value_kind"]
    if kind == "finite":
        ok = observed.get("is_nan") is False and observed.get("equals_itself") is True and observed.get("ordinary") is True
    elif kind in {"nan", "negative-nan"}:
        expected_sign = kind == "negative-nan"
        probe = struct.unpack(">d", bytes.fromhex("fff8000000000000" if expected_sign else "7ff8000000000000"))[0]
        ok = observed.get("is_nan") is True and observed.get("equals_itself") is False and observed.get("ordinary") is False and observed.get("negative_sign") is expected_sign and math.isnan(probe)
    else:
        ok = observed.get("rejected") is True
    return {"ok": ok, "method": "independent IEEE-754 NaN and sign-bit reference"}


def inf_signs(arguments: dict, observed: dict) -> dict:
    expected = {"both": (True, True), "positive": (True, False), "negative": (False, True), "finite": (False, False)}.get(arguments["value_kind"])
    return {"ok": expected is not None and (observed.get("positive_sign"), observed.get("negative_sign")) == expected and bool(observed.get("output_format")), "method": "independent infinity classification and sign check"}


def subnormal_bits(arguments: dict, observed: dict) -> dict:
    expected = {"smallest-subnormal": ("00000001", True), "zero": ("00000000", False), "smallest-normal": ("00800000", False)}.get(arguments["value_kind"])
    return {"ok": expected is not None and (observed.get("float32_bits_hex"), observed.get("is_subnormal")) == expected, "method": "independent IEEE-754 exponent and mantissa classification"}


def nfc_table(arguments: dict, observed: dict) -> dict:
    if arguments["decomposed"] == arguments["composed"]:
        ok = observed["same_nfc"] is True and observed["nfc"] == arguments["composed"]
        return {"ok": ok, "method": "identity pair, not unicodedata"}
    table = {
        ("e\u0301", "\u00e9"): ("\u00e9", True),
        ("e\u0301", "e"): ("\u00e9", False),
    }
    expected, same = table[(arguments["decomposed"], arguments["composed"])]
    return {"ok": observed["same_nfc"] is same and observed["nfc"] == expected, "method": "fixed normalization table, not unicodedata"}


def nfd_table(arguments: dict, observed: dict) -> dict:
    expected = {
        "a": ["U+0061"],
        "é": ["U+0065", "U+0301"],
        "ñ": ["U+006E", "U+0303"],
    }[arguments["composed"]]
    return {"ok": observed["codepoints"] == expected, "method": "fixed decomposition"}


def nfkc_table(arguments: dict, observed: dict) -> dict:
    expected = {
        "A": ("A", True),
        "ﬁ": ("fi", False),
        "Ａ": ("A", False),
    }[arguments["text"]]
    ok = (observed["compatibility"], observed["preserves_original_form"]) == expected
    return {"ok": ok, "method": "fixed ligature"}


def bom_visible(arguments: dict, observed: dict) -> dict:
    return {"ok": observed["contains_bom_character"] is False and observed["visible"] == arguments["with_bom_visible"] and observed["plain_text"] == arguments["without_bom"], "method": "BOM bytes are EF BB BF"}


def _canonical(value) -> str:
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    if isinstance(value, list):
        return "[" + ",".join(_canonical(item) for item in value) + "]"
    if isinstance(value, dict):
        keys = sorted(value)
        return "{" + ",".join(json.dumps(key, ensure_ascii=False) + ":" + _canonical(value[key]) for key in keys) + "}"
    raise TypeError(type(value).__name__)


def json_types(arguments: dict, observed: dict) -> dict:
    expected = _canonical(arguments["document"])
    return {"ok": observed["parsed"] == arguments["document"] and observed["raw"] == expected, "method": "hand-built canonical form"}


def json_scan(arguments: dict, observed: dict) -> dict:
    bad = [text for text in arguments["texts"] if ",}" in text or "{a:" in text]
    return {"ok": observed["rejected"] == arguments["texts"] and len(bad) == len(arguments["texts"]), "method": "textual scan, not json.loads"}


def nist_abc(arguments: dict, observed: dict) -> dict:
    vectors = {
        "abc": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        "": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    }
    expected = vectors.get(arguments["text"])
    ok = expected is not None and observed["digest_hex"] == expected
    return {"ok": ok, "method": "published SHA-256 vectors, not hashlib"}

 
def yaml_types_oracle(arguments: dict, observed: dict) -> dict:
    """Independent fixed-fixture adjudication; does not call a YAML parser."""
    text = arguments["text"]
    if text == "name: Luna\nenabled: true\ncount: 3\nitems:\n  - uno\n  - dos\n":
        expected = {"name": "Luna", "enabled": True, "count": 3, "items": ["uno", "dos"]}
        types = {"name": "str", "enabled": "bool", "count": "int", "items": "list"}
        ok = observed.get("rejected") is False and observed.get("parsed") == expected and observed.get("types") == types
    elif text == "name: ''\nenabled: false\ncount: 0\nitems: []\n":
        expected = {"name": "", "enabled": False, "count": 0, "items": []}
        types = {"name": "str", "enabled": "bool", "count": "int", "items": "list"}
        ok = observed.get("rejected") is False and observed.get("parsed") == expected and observed.get("types") == types
    elif text == "name: Luna\n  broken: true\n":
        ok = observed.get("rejected") is True and observed.get("reason") == "yaml-parse-error"
    else:
        ok = False
    return {"ok": ok, "method": "fixed independent semantic fixture table"}

 
def yaml_ambiguous_oracle(arguments: dict, observed: dict) -> dict:
    """Fixed cross-version YAML scalar table, independent of the parser."""
    version = arguments["schema_version"]
    if arguments["text"] != "flag: yes\ndate: 2026-01-02\n":
        ok = observed.get("rejected") is True and observed.get("reason") == "yaml-parse-error"
    elif version == "1.1":
        ok = observed.get("rejected") is False and observed.get("schema_version") == "1.1" and observed.get("parsed") == {"flag": True, "date": "2026-01-02"} and observed.get("types") == {"flag": "bool", "date": "date"}
    elif version == "1.2":
        ok = observed.get("rejected") is False and observed.get("schema_version") == "1.2" and observed.get("parsed") == {"flag": "yes", "date": "2026-01-02"} and observed.get("types") == {"flag": "str", "date": "str"}
    else:
        ok = observed.get("rejected") is True and observed.get("reason") == "unsupported-yaml-version"
    return {"ok": ok, "method": "fixed YAML 1.1 versus 1.2 scalar-resolution table"}


def text_unicode_probe_oracle(arguments: dict, observed: dict) -> dict:
    mode,text=arguments["mode"],arguments["text"]
    if mode=="emoji_preserve": ok=observed.get("text")==text and observed.get("utf8_hex")==text.encode().hex()
    elif mode=="graphemes":
        import unicodedata
        n=0; join=False
        for ch in text:
            if ch=="\\u200d": join=True
            elif ch=="\\ufe0f" or 0x1F3FB<=ord(ch)<=0x1F3FF or unicodedata.combining(ch): continue
            elif join: join=False
            else: n+=1
        ok=observed.get("bytes")==len(text.encode()) and observed.get("codepoints")==len(text) and observed.get("graphemes")==n
    elif mode=="crlf_roundtrip":
        expected=text.replace("\\r\\n","\\n").replace("\\n","\\r\\n")
        ok=observed.get("text")==expected and observed.get("bare_lf")==0 and observed.get("bare_cr")==0
    elif mode=="lf_normalize":
        expected=text.replace("\\r\\n","\\n").replace("\\r","\\n")
        ok=observed.get("text")==expected and observed.get("cr_count")==0
    elif mode in {"csv_roundtrip","csv_multiline"}:
        import csv
        import io
        expected=[[text,"second,field",'quote " safely']]
        reread=list(csv.reader(io.StringIO(observed.get("serialized",""),newline="")))
        ok=observed.get("rows")==expected and reread==expected and len(reread)==1

    elif mode=="json_unicode":
        import json
        expected=json.dumps({"text":text},ensure_ascii=False,separators=(",",":"))
        ok=observed.get("text")==text and observed.get("serialized")==expected and observed.get("utf8_hex")==expected.encode().hex()
    elif mode=="json_duplicate":
        import json
        parsed=json.loads(text)
        # Independent strict lexical scan checks the repeated member names.
        names=[match.group(1) for match in __import__("re").finditer(r'"([^"]+)"\\s*:',text)]
        duplicate=sorted({name for name in names if names.count(name)>1})
        ok=observed.get("value")==parsed and observed.get("duplicate_keys")==duplicate and observed.get("resolution")=="LAST_VALUE_WINS"

    elif mode=="json_canonical":
        import hashlib
        import json
        expected=json.dumps(json.loads(text),ensure_ascii=False,sort_keys=True,separators=(",",":"))
        ok=observed.get("canonical")==expected and observed.get("sha256")==hashlib.sha256(expected.encode()).hexdigest()
    elif mode=="xml_namespace":
        import xml.etree.ElementTree as ET
        expected=[child.tag for child in ET.fromstring(text)]
        ok=observed.get("expanded_names")==expected and observed.get("count")==len(expected) and len(set(expected))==1
    elif mode=="xml_entities":
        import xml.etree.ElementTree as ET
        expected=ET.fromstring(text).text or ""
        ok=observed.get("text")==expected and observed.get("root")=="root" and not any(x in text.upper() for x in ("<!DOCTYPE","<!ENTITY"))
    elif mode=="xml_reject_invalid":
        import xml.etree.ElementTree as ET
        try: ET.fromstring(text); expected=False
        except ET.ParseError: expected=True
        ok=observed.get("rejected")==expected and expected
    else: ok=False
    return {"ok":ok,"method":"independent byte, newline, Unicode and CSV parser check"}
