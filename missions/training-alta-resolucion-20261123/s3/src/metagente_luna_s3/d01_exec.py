"""Executors for the encoding cases whose inputs are written in the program."""
from __future__ import annotations

import hashlib
import json
import math
import re
import struct
import unicodedata

import yaml


def utf8_roundtrip(text: str) -> dict:
    raw = text.encode("utf-8")
    recovered = raw.decode("utf-8")
    print(raw.hex())
    return {"recovered": recovered, "bytes_hex": raw.hex(), "replacement_used": "\ufffd" in recovered}


def utf8_reject_invalid(payload_hex: str) -> dict:
    raw = bytes.fromhex(payload_hex)
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        print(f"rejected at {exc.start}")
        return {"accepted_as_valid_utf8": False, "anomaly_recorded": True, "policy": "REJECT"}
    return {"accepted_as_valid_utf8": True, "anomaly_recorded": False, "policy": "REJECT"}


def utf16_encode(text: str, byte_order: str) -> dict:
    codec = {"LE": "utf-16-le", "BE": "utf-16-be"}[byte_order]
    raw = text.encode(codec)
    print(raw.hex())
    return {"recovered": raw.decode(codec), "bytes_hex": raw.hex(), "byte_order": byte_order}


def u32_endian(payload_hex: str) -> dict:
    raw = bytes.fromhex(payload_hex)
    little = int.from_bytes(raw, "little")
    big = int.from_bytes(raw, "big")
    print(f"{little:08x} {big:08x}")
    return {"little_endian_hex": f"0x{little:08x}", "big_endian_hex": f"0x{big:08x}"}


def uint16_bounds(values: list[int]) -> dict:
    kept, rejected = [], []
    for value in values:
        try:
            struct.pack(">H", value)
        except struct.error:
            rejected.append(value)
        else:
            kept.append(value)
    print(kept, rejected)
    return {"kept": kept, "rejected": rejected}


def int16_values(values: list[int]) -> dict:
    kept, rejected = [], []
    for value in values:
        try:
            struct.pack(">h", value)
        except struct.error:
            rejected.append(value)
        else:
            kept.append(value)
    print(kept, rejected)
    return {"kept": kept, "rejected": rejected}


def twos_complement_16(hex_value: str, width: int) -> dict:
    raw = int(hex_value, 16)
    signed = raw - (1 << width) if raw >> (width - 1) else raw
    print(signed)
    return {"signed": signed, "width": width}


def float_bits(value: float, kind: str) -> dict:
    fmt = {32: ">f", 64: ">d"}[kind]
    raw = struct.pack(fmt, value)
    print(raw.hex())
    return {"bits_hex": "0x" + raw.hex()}


def nan_policy(value_kind: str) -> dict:
    if value_kind == "nan":
        value = float("nan")
    elif value_kind == "negative-nan":
        value = struct.unpack(">d", bytes.fromhex("fff8000000000000"))[0]
    elif value_kind == "finite":
        value = 1.0
    else:
        return {"rejected": True, "reason": "unsupported NaN fixture"}
    print(value_kind)
    return {"is_nan": math.isnan(value), "equals_itself": bool(value == value), "ordinary": math.isfinite(value), "negative_sign": math.copysign(1.0, value) < 0}  # noqa: PLR0124


def inf_policy(value_kind: str) -> dict:
    values = {"both": (math.inf, -math.inf), "positive": (math.inf, 0.0), "negative": (0.0, -math.inf), "finite": (1.0, -1.0)}
    if value_kind not in values:
        return {"rejected": True, "reason": "unsupported infinity fixture"}
    positive, negative = values[value_kind]
    print(value_kind)
    return {
        "positive_sign": math.isinf(positive) and math.copysign(1.0, positive) > 0,
        "negative_sign": math.isinf(negative) and math.copysign(1.0, negative) < 0,
        "output_format": f"{positive} {negative}",
    }


def subnormal_f32(value_kind: str) -> dict:
    encodings = {"smallest-subnormal": "00000001", "zero": "00000000", "smallest-normal": "00800000"}
    if value_kind not in encodings:
        return {"rejected": True, "reason": "unsupported float32 fixture"}
    value = struct.unpack(">f", bytes.fromhex(encodings[value_kind]))[0]
    bits = struct.pack(">f", value).hex()
    widened = struct.pack(">d", float(value)).hex()
    exponent = (int(bits, 16) >> 23) & 0xFF
    mantissa_nonzero = int(bits, 16) & 0x7FFFFF != 0
    is_subnormal = exponent == 0 and mantissa_nonzero
    print(bits)
    return {"is_subnormal": is_subnormal, "float32_bits_hex": bits, "float64_bits_hex": widened, "precision_loss_on_widening": False}


def nfc_compare(decomposed: str, composed: str) -> dict:
    left = unicodedata.normalize("NFC", decomposed)
    right = unicodedata.normalize("NFC", composed)
    print(left == right)
    return {"same_nfc": left == right, "nfc": left}


def nfd_decompose(composed: str) -> dict:
    decomposed = unicodedata.normalize("NFD", composed)
    print(" ".join(f"U+{ord(ch):04X}" for ch in decomposed))
    return {"codepoints": [f"U+{ord(ch):04X}" for ch in decomposed]}


def nfkc_compat(text: str) -> dict:
    converted = unicodedata.normalize("NFKC", text)
    print(converted)
    return {"compatibility": converted, "preserves_original_form": converted == text}


def bom_policy(without_bom: str, with_bom_visible: str) -> dict:
    plain = without_bom.encode("utf-8")
    marked = b"\xef\xbb\xbf" + with_bom_visible.encode("utf-8")
    visible = marked.decode("utf-8-sig")
    print(visible)
    return {"visible": visible, "contains_bom_character": "\ufeff" in visible, "plain_text": plain.decode("utf-8")}


def json_roundtrip(document: dict) -> dict:
    raw = json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    parsed = json.loads(raw)
    print(raw)
    return {"parsed": parsed, "raw": raw}


def json_reject(texts: list[str]) -> dict:
    rejected = []
    for text in texts:
        try:
            json.loads(text)
        except json.JSONDecodeError:
            rejected.append(text)
    print(len(rejected))
    return {"rejected": rejected, "rejected_count": len(rejected)}


def sha256_text(text: str) -> dict:
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    print(digest)
    return {"digest_hex": digest}

 

class _Yaml12SafeLoader(yaml.SafeLoader):
    pass


_Yaml12SafeLoader.yaml_implicit_resolvers = {
    first: [
        (tag, pattern)
        for tag, pattern in resolvers
        if tag not in {"tag:yaml.org,2002:bool", "tag:yaml.org,2002:timestamp"}
    ]
    for first, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
_Yaml12SafeLoader.add_implicit_resolver(
    "tag:yaml.org,2002:bool",
    re.compile(r"^(?:true|false)$", re.IGNORECASE),
    list("tTfF"),
)


def yaml_ambiguous(text: str, schema_version: str) -> dict:
    """Parse ambiguous scalars under an explicitly selected YAML schema."""
    if schema_version not in {"1.1", "1.2"}:
        return {"rejected": True, "reason": "unsupported-yaml-version"}
    loader = yaml.SafeLoader if schema_version == "1.1" else _Yaml12SafeLoader
    try:
        value = yaml.load(text, Loader=loader)
    except yaml.YAMLError:
        return {"rejected": True, "reason": "yaml-parse-error"}
    if not isinstance(value, dict):
        return {"rejected": True, "reason": "root-must-be-mapping"}
    normalized = {}
    types = {}
    for key, item in value.items():
        types[key] = type(item).__name__
        normalized[key] = item.isoformat() if hasattr(item, "isoformat") else item
    print(schema_version, types)
    return {"rejected": False, "schema_version": schema_version, "parsed": normalized, "types": types}


def yaml_types(text: str) -> dict:
    """Parse a small YAML mapping and expose concrete value types."""
    try:
        value = yaml.safe_load(text)
    except yaml.YAMLError:
        return {"rejected": True, "reason": "yaml-parse-error"}
    if not isinstance(value, dict):
        return {"rejected": True, "reason": "root-must-be-mapping"}
    types = {key: type(item).__name__ for key, item in value.items()}
    print(types)
    return {"rejected": False, "parsed": value, "types": types}


def text_unicode_probe(mode: str, text: str) -> dict:
    """Text/CSV operation probes for source cases INF-0019..0024."""
    import csv
    import io
    import unicodedata
    if mode == "emoji_preserve":
        return {"text": text, "codepoints": len(text), "utf8_hex": text.encode().hex()}
    if mode == "graphemes":
        count=0; joined=False
        for ch in text:
            if ch == "\\u200d": joined=True
            elif ch == "\\ufe0f" or 0x1F3FB <= ord(ch) <= 0x1F3FF or unicodedata.combining(ch): continue
            elif joined: joined=False
            else: count+=1
        return {"bytes":len(text.encode()),"codepoints":len(text),"graphemes":count}
    if mode == "crlf_roundtrip":
        out=text.replace("\\r\\n","\\n").replace("\\n","\\r\\n")
        stripped=out.replace("\\r\\n","")
        return {"text":out,"crlf_count":out.count("\\r\\n"),"bare_lf":stripped.count("\\n"),"bare_cr":stripped.count("\\r")}
    if mode == "lf_normalize":
        out=text.replace("\\r\\n","\\n").replace("\\r","\\n")
        return {"text":out,"lf_count":out.count("\\n"),"cr_count":out.count("\\r")}
    if mode in {"csv_roundtrip","csv_multiline"}:
        stream=io.StringIO(newline=""); rows=[[text,"second,field",'quote " safely']]
        csv.writer(stream,lineterminator="\\r\\n").writerows(rows); encoded=stream.getvalue()
        decoded=list(csv.reader(io.StringIO(encoded,newline="")))
        return {"serialized":encoded,"rows":decoded,"row_count":len(decoded),"column_count":len(decoded[0]) if decoded else 0}

    if mode == "json_unicode":
        import json
        encoded=json.dumps({"text":text},ensure_ascii=False,separators=(",",":"))
        decoded=json.loads(encoded)
        return {"serialized":encoded,"text":decoded["text"],"utf8_hex":encoded.encode().hex()}
    if mode == "json_duplicate":
        import json
        pairs=[]; decoded=json.loads(text,object_pairs_hook=lambda items: pairs.append(items) or dict(items))
        duplicates=[key for key,value in pairs[-1] if sum(1 for k,_ in pairs[-1] if k==key)>1]
        return {"value":decoded,"pairs":pairs[-1],"duplicate_keys":sorted(set(duplicates)),"resolution":"LAST_VALUE_WINS"}

    if mode == "json_canonical":
        import json
        value=json.loads(text)
        canonical=json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"))
        return {"canonical":canonical,"sha256":__import__("hashlib").sha256(canonical.encode()).hexdigest()}
    if mode == "xml_namespace":
        import xml.etree.ElementTree as ET
        root=ET.fromstring(text)
        return {"expanded_names":[child.tag for child in root],"count":len(root)}
    if mode == "xml_entities":
        import xml.etree.ElementTree as ET
        if "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper(): raise ValueError("DTD/external entity declarations prohibited")
        root=ET.fromstring(text)
        return {"text":root.text or "","root":root.tag}
    if mode == "xml_reject_invalid":
        import xml.etree.ElementTree as ET
        try: ET.fromstring(text)
        except ET.ParseError as exc: return {"rejected":True,"diagnostic":str(exc)}
        return {"rejected":False,"diagnostic":"well-formed"}
    raise ValueError("unsupported text mode")
