#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
JSON Schemas of the answers, for models that can be held to one (json_schema in models.toml).

Only what every strict mode knows is used: types, enums, all fields required and no others. How
many entries a list has or how long a text is stays with the prompt and the checks of each step.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List

Schema = Dict[str, Any]

TEXT: Schema = {"type": "string"}
INTEGER: Schema = {"type": "integer"}
NUMBER: Schema = {"type": "number"}
BOOLEAN: Schema = {"type": "boolean"}

PYTHON_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict}


def record(fields: Dict[str, Schema]) -> Schema:
    """An object with exactly these fields, written in this order."""
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def rows(item: Schema) -> Schema:
    return {"type": "array", "items": item}


def one_of(values: Iterable[str]) -> Schema:
    return {"type": "string", "enum": list(values)}


def mismatches(value: Any, schema: Schema, where: str = "") -> List[str]:
    """Where a value differs from its schema: not every provider enforces it to the letter."""
    kind = schema["type"]
    if not isinstance(value, PYTHON_TYPES[kind]) or (isinstance(value, bool) and kind != "boolean"):
        return [f"{where or '回答'} 的类型不对"]
    if "enum" in schema and value not in schema["enum"]:
        return [f"{where} 要从 {'、'.join(schema['enum'])} 里选"]
    if kind == "array":
        return [x for n, v in enumerate(value, 1) for x in mismatches(v, schema["items"], f"{where} 第 {n} 项")]
    if kind == "object":
        fields, prefix = schema["properties"], f"{where} 的 " if where else ""
        out = [f"缺少 {prefix}{k}" for k in fields if k not in value]
        out += [f"多了 {prefix}{k}" for k in value if k not in fields]
        return out + [x for k, s in fields.items() if k in value for x in mismatches(value[k], s, f"{prefix}{k}")]
    return []
