from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path
import time
from typing import Any
import traceback

import discord

from sesax.config import Config
from sesax.rootnode.layout import ensure_base_layout, guild_paths
from sesax.rootnode.snapshot import write_guild_snapshot
from sesax.sprintd.requests import process_request_file


@dataclass(slots=True)
class _QueueCounts:
    pending: int
    needs_confirm: int
    applied: int
    failed: int


class GuildDaemon:
    def __init__(self, *, bot: Any, guild_id: int, config: Config) -> None:
        self.bot = bot
        self.guild_id = guild_id
        self.config = config
        self._task: asyncio.Task | None = None
        self._resync_event = asyncio.Event()
        self._closed = False
        self._last_snapshot = 0.0

    def start(self) -> None:
        if self._task is not None:
            return
        self._task = asyncio.create_task(self._run(), name=f"sprintd:{self.guild_id}")

    def close(self) -> None:
        self._closed = True
        self._resync_event.set()
        if self._task is not None:
            self._task.cancel()

    def trigger_resync(self) -> None:
        self._resync_event.set()

    def request_queue_counts(self) -> dict[str, int]:
        paths = guild_paths(self.config.root_dir, self.guild_id)
        ensure_base_layout(paths)
        return {
            "pending": _count(paths.requests / "pending"),
            "needs_confirm": _count(paths.requests / "needs_confirm"),
            "applied": _count(paths.requests / "applied"),
            "failed": _count(paths.requests / "failed"),
        }

    async def _run(self) -> None:
        paths = guild_paths(self.config.root_dir, self.guild_id)
        ensure_base_layout(paths)
        await self._snapshot_if_possible(paths)

        debounce_seconds = 2.0
        periodic_seconds = 600.0

        while not self._closed:
            guild = self.bot.get_guild(self.guild_id)
            if guild is None:
                await asyncio.sleep(5)
                continue

            # 1) pending 요청 처리(여러 개)
            await self._process_pending(guild, paths)

            # 2) resync 이벤트 디바운스
            if self._resync_event.is_set():
                self._resync_event.clear()
                await asyncio.sleep(debounce_seconds)
                await self._snapshot_if_possible(paths)
                continue

            # 3) 주기적 reconcile
            if time.time() - self._last_snapshot >= periodic_seconds:
                await self._snapshot_if_possible(paths)
                continue

            await asyncio.sleep(self.config.request_poll_seconds)

    async def _process_pending(self, guild: discord.Guild, paths) -> None:
        pending_dir = paths.requests / "pending"
        needs_confirm_dir = paths.requests / "needs_confirm"
        applied_dir = paths.requests / "applied"
        failed_dir = paths.requests / "failed"
        files = sorted([p for p in pending_dir.glob("*.json") if p.is_file()])
        for file_path in files[:10]:
            await process_request_file(
                bot=self.bot,
                guild=guild,
                config=self.config,
                file_path=file_path,
                pending_dir=pending_dir,
                needs_confirm_dir=needs_confirm_dir,
                applied_dir=applied_dir,
                failed_dir=failed_dir,
            )
            # 요청 적용 후 정합성 확보를 위해 resync
            self.trigger_resync()

    async def _snapshot_if_possible(self, paths) -> None:
        guild = self.bot.get_guild(self.guild_id)
        if guild is None:
            return
        try:
            await write_guild_snapshot(guild, paths)
            self._last_snapshot = time.time()
        except Exception as exc:
            # snapshot 실패는 데몬을 죽이지 않음 (진단을 위해 에러를 파일로 남김)
            try:
                err_path = paths.sprintd / "last_snapshot_error.txt"
                err_path.parent.mkdir(parents=True, exist_ok=True)
                err_path.write_text(
                    f"type={type(exc).__name__}\nmessage={exc}\n\n{traceback.format_exc(limit=50)}\n",
                    encoding="utf-8",
                )
            except Exception:
                pass
            return


def _count(dir_path: Path) -> int:
    if not dir_path.exists():
        return 0
    return sum(1 for p in dir_path.iterdir() if p.is_file() and p.suffix == ".json")
