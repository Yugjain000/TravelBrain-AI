"""
Dataclass <-> plain-dict conversion.

The LangGraph checkpointer stores state, so state holds only JSON-friendly
values. These helpers turn the typed dataclasses into such dicts and back.
"""

from __future__ import annotations

import types
from dataclasses import fields, is_dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal, Union, get_args, get_origin, get_type_hints


def to_dict(obj: Any) -> Any:
    if is_dataclass(obj) and not isinstance(obj, type):
        return {f.name: to_dict(getattr(obj, f.name)) for f in fields(obj)}

    if isinstance(obj, (list, tuple)):
        return [to_dict(item) for item in obj]

    if isinstance(obj, dict):
        return {str(key): to_dict(value) for key, value in obj.items()}

    if isinstance(obj, Decimal):
        return str(obj)

    # datetime is a subclass of date, so it must be checked first.
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()

    return obj


def from_dict(tp: Any, data: Any) -> Any:
    if data is None:
        return None

    if tp is Any:
        return data

    origin = get_origin(tp)

    if origin is Union or origin is types.UnionType:
        options = [arg for arg in get_args(tp) if arg is not type(None)]

        if len(options) == 1:
            return from_dict(options[0], data)

        raise TypeError(f"Unsupported union type: {tp}")

    if origin is Literal:
        return data

    if origin in (list, tuple):
        (item_type,) = get_args(tp)[:1]
        return [from_dict(item_type, item) for item in data]

    if origin is dict:
        _, value_type = get_args(tp)
        return {key: from_dict(value_type, value) for key, value in data.items()}

    if tp is Decimal:
        return Decimal(str(data))

    if tp is datetime:
        return datetime.fromisoformat(data)

    if tp is date:
        return date.fromisoformat(data)

    if isinstance(tp, type) and is_dataclass(tp):
        hints = get_type_hints(tp)

        kwargs = {
            f.name: from_dict(hints[f.name], data[f.name])
            for f in fields(tp)
            if f.name in data
        }

        return tp(**kwargs)

    return data
