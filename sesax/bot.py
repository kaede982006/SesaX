from __future__ import annotations

import asyncio
from typing import Any

import discord
from discord.ext import commands

from sesax.config import Config
from sesax.interface.user import UserCog
from sesax.interface.role import RoleCog
from sesax.interface.category import CategoryCog
from sesax.interface.channel import ChannelCog
from sesax.interface.sync import SyncCog
from sesax.sprintd.daemon import GuildDaemon


async def admin_only_check(ctx: commands.Context) -> bool:
    if ctx.guild is None:
        raise commands.NoPrivateMessage()
    if ctx.author is None:
        return False

    if ctx.author.id == ctx.guild.owner_id:
        return True
    perms = getattr(ctx.author, "guild_permissions", None)
    if perms and perms.administrator:
        return True
    raise commands.CheckFailure("관리자 전용 명령입니다.")


class SesaxBot(commands.Bot):
    def __init__(self, config: Config) -> None:
        intents = discord.Intents.default()
        intents.guilds = True
        intents.members = True
        intents.message_content = True

        super().__init__(command_prefix="$", intents=intents)
        self.config = config
        self._daemons: dict[int, GuildDaemon] = {}
        self._ready_once = asyncio.Event()

    async def setup_hook(self) -> None:
        # 전역 관리자 체크 (명령 누락 방지)
        self.add_check(admin_only_check)

        # Cogs 등록
        await self.add_cog(UserCog(self))
        await self.add_cog(RoleCog(self))
        await self.add_cog(CategoryCog(self))
        await self.add_cog(ChannelCog(self))
        await self.add_cog(SyncCog(self))

    async def on_ready(self) -> None:
        # discord.py는 reconnect 시 on_ready가 여러 번 호출될 수 있음
        if not self._ready_once.is_set():
            self._ready_once.set()
            for guild in self.guilds:
                self._ensure_daemon(guild.id)
        print(f"Logged on as {self.user}!")

    def _ensure_daemon(self, guild_id: int) -> GuildDaemon:
        daemon = self._daemons.get(guild_id)
        if daemon is not None:
            return daemon
        daemon = GuildDaemon(bot=self, guild_id=guild_id, config=self.config)
        self._daemons[guild_id] = daemon
        daemon.start()
        return daemon

    def trigger_resync(self, guild_id: int) -> None:
        self._ensure_daemon(guild_id).trigger_resync()

    # --- 이벤트 기반 resync 트리거 ---
    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel) -> None:
        self.trigger_resync(channel.guild.id)

    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        self.trigger_resync(channel.guild.id)

    async def on_guild_channel_update(
        self, before: discord.abc.GuildChannel, after: discord.abc.GuildChannel
    ) -> None:
        self.trigger_resync(after.guild.id)

    async def on_guild_role_create(self, role: discord.Role) -> None:
        self.trigger_resync(role.guild.id)

    async def on_guild_role_delete(self, role: discord.Role) -> None:
        self.trigger_resync(role.guild.id)

    async def on_guild_role_update(self, before: discord.Role, after: discord.Role) -> None:
        self.trigger_resync(after.guild.id)

    async def on_member_join(self, member: discord.Member) -> None:
        self.trigger_resync(member.guild.id)

    async def on_member_remove(self, member: discord.Member) -> None:
        self.trigger_resync(member.guild.id)

    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        self.trigger_resync(after.guild.id)


def run(config: Config) -> None:
    bot = SesaxBot(config)

    @bot.event
    async def on_command_error(ctx: commands.Context, error: commands.CommandError) -> None:
        if isinstance(error, commands.NoPrivateMessage):
            await ctx.reply("서버에서만 사용 가능합니다.")
            return
        if isinstance(error, commands.CheckFailure):
            await ctx.reply("관리자 전용 명령입니다.")
            return
        if isinstance(error, commands.BadArgument) or isinstance(error, commands.MissingRequiredArgument):
            await ctx.reply(f"인자 오류: {error}")
            return
        await ctx.reply(f"오류: {error}")

    bot.run(config.discord_token)
