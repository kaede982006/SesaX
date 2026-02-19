from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class GuildPaths:
    base: Path  # ./data/RootNode/<guild_id>
    rootnode: Path  # ./data/RootNode/<guild_id>/RootNode
    sprintd: Path  # ./data/RootNode/<guild_id>/.sprintd
    requests: Path  # .../.sprintd/requests

    roots: Path
    roles: Path
    users: Path
    categories: Path
    overridden_role: Path
    channels: Path


def guild_paths(root_dir: Path, guild_id: int) -> GuildPaths:
    base = root_dir / str(guild_id)
    rootnode = base / "RootNode"
    sprintd = base / ".sprintd"
    requests = sprintd / "requests"

    roots = rootnode / "Roots"
    roles = rootnode / "Roles"
    users = rootnode / "Users"
    categories = rootnode / "Categories"
    overridden_role = categories / "OverridedRole"
    channels = rootnode / "Channels"

    return GuildPaths(
        base=base,
        rootnode=rootnode,
        sprintd=sprintd,
        requests=requests,
        roots=roots,
        roles=roles,
        users=users,
        categories=categories,
        overridden_role=overridden_role,
        channels=channels,
    )


def ensure_base_layout(paths: GuildPaths) -> None:
    paths.roots.mkdir(parents=True, exist_ok=True)
    paths.roles.mkdir(parents=True, exist_ok=True)
    paths.users.mkdir(parents=True, exist_ok=True)
    paths.categories.mkdir(parents=True, exist_ok=True)
    paths.overridden_role.mkdir(parents=True, exist_ok=True)
    paths.channels.mkdir(parents=True, exist_ok=True)

    (paths.requests / "pending").mkdir(parents=True, exist_ok=True)
    (paths.requests / "needs_confirm").mkdir(parents=True, exist_ok=True)
    (paths.requests / "applied").mkdir(parents=True, exist_ok=True)
    (paths.requests / "failed").mkdir(parents=True, exist_ok=True)

