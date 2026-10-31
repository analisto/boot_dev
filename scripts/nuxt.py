"""
Nuxt payload decoding
=====================
Boot.dev pages are rendered by Nuxt, which embeds the data a page was built
from in <script id="__NUXT_DATA__">. The payload is a flat JSON array in the
"devalue" format: objects and arrays refer to other entries by index, and
tagged arrays such as ["Reactive", 5] wrap values.
"""

import json
import re
from typing import Any

_NUXT_DATA = re.compile(r'<script[^>]*id="__NUXT_DATA__"[^>]*>(.*?)</script>', re.S)

# Negative indexes stand for values JSON cannot express.
_SPECIAL = {-1: None, -2: None, -3: float("nan"), -4: float("inf"), -5: float("-inf"), -6: -0.0}


def extract_payload(html: str) -> str | None:
    """Return the raw __NUXT_DATA__ JSON text of a page, or None if absent."""
    m = _NUXT_DATA.search(html)
    return m.group(1) if m else None


def decode(raw: str) -> Any:
    """Rebuild the value graph from a raw devalue payload."""
    flat = json.loads(raw)
    if not isinstance(flat, list) or not flat:
        raise ValueError("payload is not a non-empty array")
    done: dict[int, Any] = {}

    def at(ref: Any) -> Any:
        if not isinstance(ref, int) or isinstance(ref, bool):
            return None
        if ref < 0:
            return _SPECIAL.get(ref)
        if ref >= len(flat):
            return None
        if ref in done:
            return done[ref]
        v = flat[ref]
        if isinstance(v, dict):
            out: dict[str, Any] = {}
            done[ref] = out
            for k, r in v.items():
                out[k] = at(r)
            return out
        if isinstance(v, list):
            if v and isinstance(v[0], str):
                out = _untag(v[0], v[1:], at)
                done[ref] = out
                return out
            out_list: list[Any] = []
            done[ref] = out_list
            out_list.extend(at(r) for r in v)
            return out_list
        done[ref] = v
        return v

    return at(0)


def _untag(tag: str, args: list, at) -> Any:
    if tag == "Set":
        return [at(r) for r in args]
    if tag in ("Map", "null"):
        out = {}
        for i in range(0, len(args) - 1, 2):
            key = at(args[i]) if tag == "Map" else args[i]
            out[str(key)] = at(args[i + 1])
        return out
    if tag in ("Date", "RegExp", "BigInt", "Object"):
        return args[0] if args else None
    if tag in ("EmptyRef", "EmptyShallowRef"):
        return None
    # Nuxt's own wrappers: Reactive, ShallowReactive, Ref, ShallowRef, NuxtError, ...
    return at(args[0]) if args else None


def dig(value: Any, *keys: str) -> Any:
    """Follow nested dict keys, returning None as soon as one is missing."""
    for k in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(k)
    return value
