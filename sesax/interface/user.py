from __future__ import annotations

import asyncio
from datetime import datetime
from fnmatch import fnmatchcase
from typing import Iterable

import discord
from discord.ext import commands
import io


def _local_tz():
    return datetime.now().astimezone().tzinfo


def _parse_time_local(value: str) -> datetime:
    # "YYYY-MM-DD HH:MM:SS" (문서 규격)
    dt = datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
    return dt.replace(tzinfo=_local_tz())


async def _resolve_member(guild: discord.Guild, token: str) -> discord.Member:
    try:
        member_id = int(token.strip("<@!>"))
    except ValueError:
        raise commands.BadArgument("유저는 @mention 또는 user_id 여야 합니다.")
    member = guild.get_member(member_id)
    if member is not None:
        return member
    return await guild.fetch_member(member_id)


async def _confirm_yes(ctx: commands.Context, prompt: str, timeout: int = 30) -> bool:
    await ctx.reply(prompt)

    def check(msg: discord.Message) -> bool:
        return (
            msg.author == ctx.author
            and msg.channel == ctx.channel
            and msg.content.strip().lower() == "yes"
        )

    try:
        await ctx.bot.wait_for("message", check=check, timeout=timeout)
        return True
    except asyncio.TimeoutError:
        return False


def _is_admin(member: discord.Member) -> bool:
    if member.guild.owner_id == member.id:
        return True
    return member.guild_permissions.administrator


def _match_members(members: Iterable[discord.Member], pattern: str) -> list[discord.Member]:
    if pattern == "*":
        return [m for m in members if not _is_admin(m)]
    normalized = pattern.lower()
    result = []
    for m in members:
        if _is_admin(m):
            continue
        if fnmatchcase((m.display_name or "").lower(), normalized) or fnmatchcase(
            (m.name or "").lower(), normalized
        ):
            result.append(m)
    return result


class UserCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.command(name="kick")
    async def kick(self, ctx: commands.Context, user: str, *, reason: str | None = None) -> None:
        if ctx.guild is None:
            await ctx.reply("서버에서만 사용 가능합니다.")
            return
        member = await _resolve_member(ctx.guild, user)
        await member.kick(reason=reason)
        await ctx.reply(f"kick: {member} (id={member.id})")
        trigger = getattr(self.bot, "trigger_resync", None)
        if callable(trigger):
            trigger(ctx.guild.id)

    @commands.command(name="ban")
    async def ban(self, ctx: commands.Context, user: str, *, reason: str | None = None) -> None:
        if ctx.guild is None:
            await ctx.reply("서버에서만 사용 가능합니다.")
            return
        try:
            user_id = int(user.strip("<@!>"))
        except ValueError:
            raise commands.BadArgument("유저는 @mention 또는 user_id 여야 합니다.")
        await ctx.guild.ban(discord.Object(id=user_id), reason=reason)
        await ctx.reply(f"ban: id={user_id}")
        trigger = getattr(self.bot, "trigger_resync", None)
        if callable(trigger):
            trigger(ctx.guild.id)

    @commands.command(name="user")
    async def user_list(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            await ctx.reply("서버에서만 사용 가능합니다.")
            return
        members = list(ctx.guild.members)
        members.sort(key=lambda m: (m.joined_at or datetime.min.replace(tzinfo=_local_tz()), m.id))
        lines = [f"{m.id}\t{m.display_name} (@{m.name})" for m in members]
        text = "\n".join(lines) or "(empty)"
        if len(text) <= 1800:
            await ctx.reply(f"```\n{text}\n```")
        else:
            await ctx.reply(
                "유저 목록이 길어 파일로 첨부합니다.",
                file=discord.File(fp=io.BytesIO(text.encode("utf-8")), filename="users.txt"),
            )

    @commands.command(name="ruser")
    async def ruser(self, ctx: commands.Context, user: str, mode: str, role: discord.Role) -> None:
        if ctx.guild is None:
            await ctx.reply("서버에서만 사용 가능합니다.")
            return
        member = await _resolve_member(ctx.guild, user)
        mode_norm = mode.strip().lower()
        if mode_norm == "enable":
            await member.add_roles(role, reason="ruser enable")
            await ctx.reply(f"ruser enable: {member.id} + role {role.id}")
        elif mode_norm == "disable":
            await member.remove_roles(role, reason="ruser disable")
            await ctx.reply(f"ruser disable: {member.id} - role {role.id}")
        else:
            raise commands.BadArgument("mode는 enable 또는 disable 이어야 합니다.")
        trigger = getattr(self.bot, "trigger_resync", None)
        if callable(trigger):
            trigger(ctx.guild.id)

    @commands.command(name="xkick")
    async def xkick(self, ctx: commands.Context, pattern: str, *args: str) -> None:
        await self._x_action(ctx, action="kick", pattern=pattern, args=list(args))

    @commands.command(name="xban")
    async def xban(self, ctx: commands.Context, pattern: str, *args: str) -> None:
        await self._x_action(ctx, action="ban", pattern=pattern, args=list(args))

    async def _x_action(self, ctx: commands.Context, action: str, pattern: str, args: list[str]) -> None:
        if ctx.guild is None:
            await ctx.reply("서버에서만 사용 가능합니다.")
            return

        joined_after: datetime | None = None
        reason_parts: list[str] = []

        i = 0
        while i < len(args):
            if args[i] == "-t":
                if i + 2 >= len(args):
                    raise commands.BadArgument('"-t" 뒤에 날짜와 시간이 필요합니다. 예: -t 2025-10-05 12:00:00')
                joined_after = _parse_time_local(f"{args[i+1]} {args[i+2]}").astimezone(datetime.now().astimezone().tzinfo)
                i += 3
            else:
                reason_parts.append(args[i])
                i += 1

        members = _match_members(ctx.guild.members, pattern)
        if joined_after is not None:
            members = [m for m in members if m.joined_at is not None and m.joined_at >= joined_after.astimezone(m.joined_at.tzinfo)]

        threshold = getattr(getattr(self.bot, "config", None), "danger_threshold", 5)
        if pattern == "*" or len(members) > threshold:
            ok = await _confirm_yes(
                ctx,
                f"대상 {len(members)}명입니다. 계속하려면 30초 안에 `yes`를 입력하세요.",
            )
            if not ok:
                await ctx.reply("취소됨.")
                return

        reason = " ".join(reason_parts).strip() or None

        if action == "kick":
            for m in members:
                await m.kick(reason=reason)
        else:
            for m in members:
                await ctx.guild.ban(m, reason=reason)

        await ctx.reply(f"{action} 완료: {len(members)}명")
        trigger = getattr(self.bot, "trigger_resync", None)
        if callable(trigger):
            trigger(ctx.guild.id)
