from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import discord

from sesax.rootnode.io import ensure_symlink, safe_unlink, write_json_atomic
from sesax.rootnode.layout import GuildPaths, ensure_base_layout


def _dt_iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.isoformat()


def _cleanup_id_dirs(parent: Path, keep_ids: set[str]) -> None:
    if not parent.exists():
        return
    for child in parent.iterdir():
        if not child.is_dir():
            continue
        if child.name not in keep_ids and child.name.isdigit():
            safe_unlink(child)


def _reset_links(parent: Path, keep_files: set[str]) -> None:
    if not parent.exists():
        return
    for child in parent.iterdir():
        if child.name in keep_files:
            continue
        safe_unlink(child)


def _permissions_to_dict(perms: discord.Permissions) -> dict[str, bool]:
    # discord.py 2.6.x: Permissions is iterable of (name, bool)
    return {name: bool(value) for name, value in perms}


def _overwrite_to_dict(ow: discord.PermissionOverwrite) -> dict[str, bool]:
    # Store only explicit overwrites (value is True/False).
    return {name: bool(value) for name, value in ow if value is not None}


async def write_guild_snapshot(guild: discord.Guild, paths: GuildPaths) -> None:
    ensure_base_layout(paths)

    if guild.large:
        # 멤버 캐시 보강
        try:
            await guild.chunk(cache=True)
        except Exception:
            pass

    # --- Users ---
    user_ids: set[str] = set()
    admin_user_ids: set[str] = set()
    for m in guild.members:
        uid = str(m.id)
        user_ids.add(uid)
        if m.id == guild.owner_id or m.guild_permissions.administrator:
            admin_user_ids.add(uid)
        user_dir = paths.users / uid
        user_dir.mkdir(parents=True, exist_ok=True)
        meta = {
            "id": str(m.id),
            "name": m.name,
            "display_name": m.display_name,
            "joined_at": _dt_iso(m.joined_at),
            "roles": [str(r.id) for r in m.roles],
            "is_bot": bool(m.bot),
            "is_admin": uid in admin_user_ids,
        }
        write_json_atomic(user_dir / "meta.json", meta)
    _cleanup_id_dirs(paths.users, user_ids)

    # Roots: admin symlinks
    _reset_links(paths.roots, keep_files=set())
    for uid in sorted(admin_user_ids):
        ensure_symlink(paths.roots / uid, Path("..") / "Users" / uid)

    # --- Roles ---
    role_ids: set[str] = set()
    for role in guild.roles:
        rid = str(role.id)
        role_ids.add(rid)
        role_dir = paths.roles / rid
        role_dir.mkdir(parents=True, exist_ok=True)
        write_json_atomic(
            role_dir / "meta.json",
            {
                "id": rid,
                "name": role.name,
                "position": role.position,
                "color": role.color.value,
                "hoist": role.hoist,
                "mentionable": role.mentionable,
                "permissions": _permissions_to_dict(role.permissions),
            },
        )
        # role dir 내 symlink 재작성(meta.json 유지)
        _reset_links(role_dir, keep_files={"meta.json"})
    _cleanup_id_dirs(paths.roles, role_ids)

    # role membership symlinks
    for m in guild.members:
        uid = str(m.id)
        for r in m.roles:
            rid = str(r.id)
            role_dir = paths.roles / rid
            if role_dir.exists():
                ensure_symlink(role_dir / uid, Path("..") / ".." / "Users" / uid)

    # --- Categories ---
    category_ids: set[str] = set()
    for cat in guild.categories:
        cid = str(cat.id)
        category_ids.add(cid)
        cat_dir = paths.categories / cid
        cat_dir.mkdir(parents=True, exist_ok=True)
        write_json_atomic(
            cat_dir / "meta.json",
            {"id": cid, "name": cat.name, "position": cat.position},
        )
        _reset_links(cat_dir, keep_files={"meta.json"})

        # OverridedRole snapshot (category overwrites for roles)
        override_dir = paths.overridden_role / cid
        override_dir.mkdir(parents=True, exist_ok=True)
        keep_role_files: set[str] = set()
        for target, overwrite in cat.overwrites.items():
            if isinstance(target, discord.Role):
                rid = str(target.id)
                keep_role_files.add(f"{rid}.json")
                write_json_atomic(override_dir / f"{rid}.json", _overwrite_to_dict(overwrite))
        for child in override_dir.iterdir():
            if child.is_file() and child.name.endswith(".json") and child.name not in keep_role_files:
                safe_unlink(child)
    # OverridedRole은 사용자/요청 큐가 쓰는 데이터이므로 삭제하지 않음
    _cleanup_id_dirs(paths.categories, category_ids | {"OverridedRole"})

    # OverridedRole 아래 category cleanup
    _cleanup_id_dirs(paths.overridden_role, category_ids)

    # --- Channels ---
    channel_ids: set[str] = set()
    for ch in guild.channels:
        if isinstance(ch, discord.CategoryChannel):
            continue
        cid = str(ch.id)
        channel_ids.add(cid)
        ch_dir = paths.channels / cid
        ch_dir.mkdir(parents=True, exist_ok=True)
        write_json_atomic(
            ch_dir / "meta.json",
            {
                "id": cid,
                "name": ch.name,
                "type": getattr(ch.type, "name", str(ch.type)),
                "category_id": str(ch.category_id) if ch.category_id else None,
                "position": ch.position,
                "topic": getattr(ch, "topic", None),
            },
        )

        overwrites: dict[str, Any] = {"roles": {}}
        for target, overwrite in ch.overwrites.items():
            if isinstance(target, discord.Role):
                overwrites["roles"][str(target.id)] = _overwrite_to_dict(overwrite)
        write_json_atomic(ch_dir / "permissions.json", overwrites)
    _cleanup_id_dirs(paths.channels, channel_ids)

    # category membership symlinks
    for cat in guild.categories:
        cat_dir = paths.categories / str(cat.id)
        for ch in cat.channels:
            ensure_symlink(cat_dir / str(ch.id), Path("..") / ".." / "Channels" / str(ch.id))
