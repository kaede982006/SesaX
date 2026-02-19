from __future__ import annotations
from pathlib import Path
import secrets
import traceback
from typing import Any

import discord

from sesax.config import Config
from sesax.permissions_aliases import PERMISSION_ALIASES
from sesax.rootnode.io import read_json, write_json_atomic
from sesax.sprintd.types import RequestV1


def _normalize_perm_key(key: str) -> str:
    return PERMISSION_ALIASES.get(key, key)


def _parse_tri(value: Any) -> bool | None:
    if value is True or value is False or value is None:
        return value
    if isinstance(value, str):
        v = value.strip().lower()
        if v in {"true", "1", "yes", "y"}:
            return True
        if v in {"false", "0", "no", "n"}:
            return False
        if v in {"null", "none"}:
            return None
    raise ValueError("value must be true/false/null")


async def _get_member(guild: discord.Guild, user_id: int) -> discord.Member:
    m = guild.get_member(user_id)
    if m is not None:
        return m
    return await guild.fetch_member(user_id)


def _dangerous_targets(target_count: int, pattern: str, threshold: int) -> bool:
    return pattern == "*" or target_count > threshold


def _require_confirm(req: RequestV1, reason: str) -> RequestV1:
    code = secrets.token_urlsafe(8)
    req["confirm_required"] = True
    req["confirm_code"] = code
    req["confirm_reason"] = reason
    return req


def _confirm_ok(req: RequestV1) -> bool:
    if not req.get("confirm_required"):
        return True
    return bool(req.get("confirm")) and req.get("confirm") == req.get("confirm_code")


async def apply_request(
    *,
    bot: Any,
    guild: discord.Guild,
    config: Config,
    req_path: Path,
    req: RequestV1,
) -> tuple[str, RequestV1]:
    # returns (queue_name, updated_req)
    if req.get("version") != 1:
        raise ValueError("version must be 1")
    if req.get("secret") != config.request_secret:
        raise PermissionError("secret mismatch")
    if str(guild.id) != str(req.get("guild_id")):
        raise ValueError("guild_id mismatch")

    req_type = req.get("type")
    payload = req.get("payload") or {}

    # --- User moderation ---
    if req_type in {"kick", "ban"}:
        user_id = int(payload["user_id"])
        reason = payload.get("reason")
        if req_type == "kick":
            m = await _get_member(guild, user_id)
            await m.kick(reason=reason)
            req["result"] = {"kicked_user_id": str(user_id)}
        else:
            await guild.ban(discord.Object(id=user_id), reason=reason)
            req["result"] = {"banned_user_id": str(user_id)}
        return "applied", req

    if req_type in {"xkick", "xban"}:
        pattern = str(payload["pattern"])
        joined_after = payload.get("joined_after")  # ISO8601 or None
        reason = payload.get("reason")

        members = [m for m in guild.members if not (m.id == guild.owner_id or m.guild_permissions.administrator)]
        if pattern != "*":
            pat = pattern.lower()
            import fnmatch

            members = [
                m
                for m in members
                if fnmatch.fnmatchcase((m.display_name or "").lower(), pat)
                or fnmatch.fnmatchcase((m.name or "").lower(), pat)
            ]

        if joined_after:
            from datetime import datetime

            dt = datetime.fromisoformat(str(joined_after))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=datetime.now().astimezone().tzinfo)
            members = [
                m for m in members if m.joined_at is not None and m.joined_at >= dt.astimezone(m.joined_at.tzinfo)
            ]

        if _dangerous_targets(len(members), pattern, config.danger_threshold):
            if not req.get("confirm_required"):
                return "needs_confirm", _require_confirm(
                    req,
                    reason=f"targets={len(members)} pattern={pattern!r} threshold={config.danger_threshold}",
                )
            if not _confirm_ok(req):
                return "needs_confirm", req

        if req_type == "xkick":
            for m in members:
                await m.kick(reason=reason)
        else:
            for m in members:
                await guild.ban(m, reason=reason)
        req["result"] = {"targets": [str(m.id) for m in members], "count": len(members)}
        return "applied", req

    # --- ruser ---
    if req_type in {"ruser_enable", "ruser_disable"}:
        user_id = int(payload["user_id"])
        role_id = int(payload["role_id"])
        m = await _get_member(guild, user_id)
        role = guild.get_role(role_id) or await guild.fetch_role(role_id)
        if req_type == "ruser_enable":
            await m.add_roles(role, reason="request:ruser_enable")
        else:
            await m.remove_roles(role, reason="request:ruser_disable")
        req["result"] = {"user_id": str(user_id), "role_id": str(role_id), "mode": req_type}
        return "applied", req

    # --- role ---
    if req_type == "role_add":
        name = str(payload["name"])
        role = await guild.create_role(name=name, reason="request:role_add")
        req["result"] = {"role_id": str(role.id), "name": role.name}
        return "applied", req
    if req_type == "role_del":
        role_id = int(payload["role_id"])
        role = guild.get_role(role_id) or await guild.fetch_role(role_id)
        await role.delete(reason="request:role_del")
        req["result"] = {"role_id": str(role_id)}
        return "applied", req
    if req_type == "rrole_set":
        role_id = int(payload["role_id"])
        perm_name = _normalize_perm_key(str(payload["perm_key"]))
        value = bool(payload["value"])
        role = guild.get_role(role_id) or await guild.fetch_role(role_id)
        perms = role.permissions
        if not hasattr(perms, perm_name):
            raise ValueError(f"unknown permission: {perm_name}")
        setattr(perms, perm_name, value)
        await role.edit(permissions=perms, reason="request:rrole_set")
        req["result"] = {"role_id": str(role_id), "perm": perm_name, "value": value}
        return "applied", req

    # --- category ---
    if req_type == "cat_add":
        name = str(payload["name"])
        cat = await guild.create_category(name=name, reason="request:cat_add")
        req["result"] = {"category_id": str(cat.id), "name": cat.name}
        return "applied", req
    if req_type == "cat_del":
        category_id = int(payload["category_id"])
        ch = guild.get_channel(category_id) or await guild.fetch_channel(category_id)
        if not isinstance(ch, discord.CategoryChannel):
            raise ValueError("not a category")
        await ch.delete(reason="request:cat_del")
        req["result"] = {"category_id": str(category_id)}
        return "applied", req
    if req_type == "acat_set":
        category_id = int(payload["category_id"])
        role_id = int(payload["role_id"])
        perm_name = _normalize_perm_key(str(payload["perm_key"]))
        tri = _parse_tri(payload.get("value"))

        cat = guild.get_channel(category_id) or await guild.fetch_channel(category_id)
        if not isinstance(cat, discord.CategoryChannel):
            raise ValueError("not a category")
        role = guild.get_role(role_id) or await guild.fetch_role(role_id)
        overwrite = cat.overwrites_for(role)
        if not hasattr(overwrite, perm_name):
            raise ValueError(f"unknown permission: {perm_name}")
        setattr(overwrite, perm_name, tri)
        await cat.set_permissions(role, overwrite=overwrite, reason="request:acat_set")
        req["result"] = {"category_id": str(category_id), "role_id": str(role_id), "perm": perm_name, "value": tri}
        return "applied", req

    # --- channel ---
    if req_type == "chn_add":
        name = str(payload["name"])
        channel_type = str(payload.get("channel_type", "text")).strip().lower()
        category_id = payload.get("category_id")
        category = None
        if category_id is not None:
            cid = int(category_id)
            c = guild.get_channel(cid) or await guild.fetch_channel(cid)
            if not isinstance(c, discord.CategoryChannel):
                raise ValueError("category_id invalid")
            category = c
        if channel_type == "text":
            ch = await guild.create_text_channel(name=name, category=category, reason="request:chn_add")
        elif channel_type == "voice":
            ch = await guild.create_voice_channel(name=name, category=category, reason="request:chn_add")
        elif channel_type == "stage":
            ch = await guild.create_stage_channel(name=name, category=category, reason="request:chn_add")
        else:
            raise ValueError("channel_type must be one of: text, voice, stage")
        req["result"] = {"channel_id": str(ch.id), "name": ch.name, "channel_type": channel_type}
        return "applied", req
    if req_type == "chn_del":
        channel_id = int(payload["channel_id"])
        ch = guild.get_channel(channel_id) or await guild.fetch_channel(channel_id)
        if isinstance(ch, discord.CategoryChannel):
            raise ValueError("cannot delete category via chn_del")
        await ch.delete(reason="request:chn_del")
        req["result"] = {"channel_id": str(channel_id)}
        return "applied", req
    if req_type == "mchn_set":
        channel_id = int(payload["channel_id"])
        category_id = payload.get("category_id")
        ch = guild.get_channel(channel_id) or await guild.fetch_channel(channel_id)
        if isinstance(ch, discord.CategoryChannel) or isinstance(ch, discord.Thread):
            raise ValueError("invalid channel type")
        if category_id is None:
            await ch.edit(category=None, reason="request:mchn_set")
        else:
            cid = int(category_id)
            c = guild.get_channel(cid) or await guild.fetch_channel(cid)
            if not isinstance(c, discord.CategoryChannel):
                raise ValueError("category_id invalid")
            await ch.edit(category=c, reason="request:mchn_set")
        req["result"] = {"channel_id": str(channel_id), "category_id": (str(category_id) if category_id else None)}
        return "applied", req
    if req_type == "achn_set":
        channel_id = int(payload["channel_id"])
        role_id = int(payload["role_id"])
        perm_name = _normalize_perm_key(str(payload["perm_key"]))
        tri = _parse_tri(payload.get("value"))

        ch = guild.get_channel(channel_id) or await guild.fetch_channel(channel_id)
        if isinstance(ch, discord.CategoryChannel) or isinstance(ch, discord.Thread):
            raise ValueError("invalid channel type")
        role = guild.get_role(role_id) or await guild.fetch_role(role_id)
        overwrite = ch.overwrites_for(role)
        if not hasattr(overwrite, perm_name):
            raise ValueError(f"unknown permission: {perm_name}")
        setattr(overwrite, perm_name, tri)
        await ch.set_permissions(role, overwrite=overwrite, reason="request:achn_set")
        req["result"] = {"channel_id": str(channel_id), "role_id": str(role_id), "perm": perm_name, "value": tri}
        return "applied", req

    raise ValueError(f"unknown request type: {req_type}")


def _write_error(req: RequestV1, exc: BaseException) -> RequestV1:
    req["error"] = {
        "type": type(exc).__name__,
        "message": str(exc),
        "traceback": traceback.format_exc(limit=20),
    }
    return req


async def process_request_file(
    *,
    bot: Any,
    guild: discord.Guild,
    config: Config,
    file_path: Path,
    pending_dir: Path,
    needs_confirm_dir: Path,
    applied_dir: Path,
    failed_dir: Path,
) -> None:
    try:
        req_raw = read_json(file_path)
        req: RequestV1 = req_raw
        queue, updated = await apply_request(bot=bot, guild=guild, config=config, req_path=file_path, req=req)
        if queue == "needs_confirm":
            dest = needs_confirm_dir / file_path.name
            write_json_atomic(dest, updated)
            # 안내용 sidecar
            (needs_confirm_dir / f"{file_path.name}.confirm.txt").write_text(
                f"confirm_required=true\nconfirm_code={updated.get('confirm_code')}\nconfirm_reason={updated.get('confirm_reason')}\n",
                encoding="utf-8",
            )
            file_path.unlink(missing_ok=True)
            return
        dest = applied_dir / file_path.name
        write_json_atomic(dest, updated)
        file_path.unlink(missing_ok=True)
    except Exception as exc:
        try:
            req_raw = read_json(file_path)
        except Exception:
            req_raw = {"version": 1, "type": "unknown", "guild_id": str(guild.id), "payload": {}}
        req: RequestV1 = req_raw
        updated = _write_error(req, exc)
        dest = failed_dir / file_path.name
        write_json_atomic(dest, updated)
        file_path.unlink(missing_ok=True)
