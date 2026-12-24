"""Strict JSON decoder for untrusted serialized research records."""
from __future__ import annotations

import json
import math


def strict_loads(raw: str | bytes):
    """Reject duplicate keys, nonfinite constants, overflowed floats and bad UTF-8."""
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON object key")
            result[key] = value
        return result

    def finite_float(value):
        result = float(value)
        if not math.isfinite(result):
            raise ValueError("nonfinite JSON number")
        return result

    def reject_constant(value):
        raise ValueError("nonfinite JSON constant")

    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    return json.loads(raw, object_pairs_hook=unique, parse_float=finite_float,
                      parse_constant=reject_constant)
