from __future__ import annotations

from typing import Literal, TypedDict, Any


RequestType = Literal[
    "kick",
    "ban",
    "xkick",
    "xban",
    "ruser_enable",
    "ruser_disable",
    "role_add",
    "role_del",
    "rrole_set",
    "cat_add",
    "cat_del",
    "acat_set",
    "chn_add",
    "chn_del",
    "mchn_set",
    "achn_set",
]


class RequestV1(TypedDict, total=False):
    version: int
    type: RequestType
    guild_id: str
    created_at: str
    secret: str
    payload: dict[str, Any]
    confirm: str
    confirm_code: str
    confirm_required: bool
    confirm_reason: str
    result: dict[str, Any]
    error: dict[str, Any]

