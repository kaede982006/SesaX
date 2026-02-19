from __future__ import annotations

import discord
from discord.ext import commands

from sesax.permissions_aliases import PERMISSION_ALIASES


def _normalize_perm_key(key: str) -> str:
    if key in PERMISSION_ALIASES:
        return PERMISSION_ALIASES[key]
    return key


def _parse_tri(value: str) -> bool | None:
    v = value.strip().lower()
    if v in {"true", "1", "yes", "y"}:
        return True
    if v in {"false", "0", "no", "n"}:
        return False
    if v in {"null", "none"}:
        return None
    raise commands.BadArgument("값은 true/false/null 이어야 합니다.")


class ChannelCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.command(name="chn")
    async def chn(self, ctx: commands.Context, *args: str) -> None:
        if ctx.guild is None:
            await ctx.reply("서버에서만 사용 가능합니다.")
            return
        if not args:
            chans = [c for c in ctx.guild.channels if not isinstance(c, discord.CategoryChannel)]
            chans.sort(key=lambda c: (c.category_id or 0, c.position))
            lines = []
            for c in chans:
                cat = f"{c.category_id}" if c.category_id else "-"
                lines.append(f"{c.id}\t{c.name}\tcat={cat}\ttype={getattr(c.type, 'name', str(c.type))}")
            await ctx.reply(f"```\n{'\n'.join(lines)}\n```")
            return

        if args[0] == "-a":
            # chn -a <name> [-c <category_id>] [-t text|voice|stage]
            if len(args) < 2:
                raise commands.BadArgument("chn -a <name> [-c <category_id>] [-t text|voice|stage]")
            name_parts: list[str] = []
            category: discord.CategoryChannel | None = None
            channel_type = "text"
            i = 1
            while i < len(args):
                if args[i] == "-c":
                    if i + 1 >= len(args):
                        raise commands.BadArgument("chn -a <name> [-c <category_id>] [-t text|voice|stage]")
                    try:
                        cid = int(args[i + 1])
                    except ValueError:
                        raise commands.BadArgument("category_id가 올바르지 않습니다.")
                    ch = ctx.guild.get_channel(cid)
                    if not isinstance(ch, discord.CategoryChannel):
                        fetched = await ctx.guild.fetch_channel(cid)
                        if not isinstance(fetched, discord.CategoryChannel):
                            raise commands.BadArgument("category_id가 올바르지 않습니다.")
                        ch = fetched
                    category = ch
                    i += 2
                elif args[i] == "-t":
                    if i + 1 >= len(args):
                        raise commands.BadArgument("chn -a <name> [-c <category_id>] [-t text|voice|stage]")
                    channel_type = args[i + 1].strip().lower()
                    i += 2
                else:
                    name_parts.append(args[i])
                    i += 1
            name = " ".join(name_parts).strip()
            if not name:
                raise commands.BadArgument("chn -a <name> [-c <category_id>] [-t text|voice|stage]")

            if channel_type == "text":
                chn = await ctx.guild.create_text_channel(name=name, category=category, reason="chn -a")
            elif channel_type == "voice":
                chn = await ctx.guild.create_voice_channel(name=name, category=category, reason="chn -a")
            elif channel_type == "stage":
                chn = await ctx.guild.create_stage_channel(name=name, category=category, reason="chn -a")
            else:
                raise commands.BadArgument("채널 타입은 text|voice|stage 중 하나여야 합니다.")

            await ctx.reply(
                f"channel created: {chn.name} (id={chn.id}, type={getattr(chn.type, 'name', str(chn.type))})"
            )
        elif args[0] == "-d":
            if len(args) < 2:
                raise commands.BadArgument("chn -d <#channel|channel_id>")
            try:
                ch_id = int(args[1].strip("<#>"))
            except ValueError:
                raise commands.BadArgument("chn -d <#channel|channel_id>")
            ch = ctx.guild.get_channel(ch_id)
            if ch is None:
                ch = await ctx.guild.fetch_channel(ch_id)
            if not isinstance(ch, discord.abc.GuildChannel) or isinstance(ch, discord.CategoryChannel):
                raise commands.BadArgument("채널 ID가 올바르지 않습니다.")
            await ch.delete(reason="chn -d")
            await ctx.reply(f"channel deleted: id={ch_id}")
        else:
            raise commands.BadArgument("chn [ -a <name> [-c <category_id>] | -d <channel> ]")

        trigger = getattr(self.bot, "trigger_resync", None)
        if callable(trigger) and ctx.guild:
            trigger(ctx.guild.id)

    @commands.command(name="mchn")
    async def mchn(self, ctx: commands.Context, channel: str, category: str) -> None:
        if ctx.guild is None:
            await ctx.reply("서버에서만 사용 가능합니다.")
            return
        guild_channel = await _resolve_channel(ctx.guild, channel)
        category_norm = category.strip().lower()
        if category_norm in {"none", "null"}:
            await guild_channel.edit(category=None, reason="mchn")
            await ctx.reply(f"mchn: channel={guild_channel.id} category=none")
        else:
            try:
                cid = int(category)
            except ValueError:
                raise commands.BadArgument("category_id 또는 none 이어야 합니다.")
            ch = ctx.guild.get_channel(cid)
            if not isinstance(ch, discord.CategoryChannel):
                fetched = await ctx.guild.fetch_channel(cid)
                if not isinstance(fetched, discord.CategoryChannel):
                    raise commands.BadArgument("category_id가 올바르지 않습니다.")
                ch = fetched
            await guild_channel.edit(category=ch, reason="mchn")
            await ctx.reply(f"mchn: channel={guild_channel.id} category={ch.id}")

        trigger = getattr(self.bot, "trigger_resync", None)
        if callable(trigger):
            trigger(ctx.guild.id)

    @commands.command(name="achn")
    async def achn(
        self,
        ctx: commands.Context,
        channel: str,
        role: discord.Role,
        perm_key: str,
        value: str,
    ) -> None:
        if ctx.guild is None:
            await ctx.reply("서버에서만 사용 가능합니다.")
            return
        ch = await _resolve_channel(ctx.guild, channel)
        perm_name = _normalize_perm_key(perm_key)
        tri_value = _parse_tri(value)

        overwrite = ch.overwrites_for(role)
        if not hasattr(overwrite, perm_name):
            raise commands.BadArgument(f"알 수 없는 permission: {perm_key} (-> {perm_name})")
        setattr(overwrite, perm_name, tri_value)
        await ch.set_permissions(role, overwrite=overwrite, reason="achn")
        await ctx.reply(f"achn: channel={ch.id} role={role.id} {perm_name}={tri_value}")
        trigger = getattr(self.bot, "trigger_resync", None)
        if callable(trigger):
            trigger(ctx.guild.id)


async def _resolve_channel(guild: discord.Guild, token: str) -> discord.abc.GuildChannel:
    try:
        ch_id = int(token.strip("<#>"))
    except ValueError:
        raise commands.BadArgument("채널은 #mention 또는 channel_id 여야 합니다.")
    ch = guild.get_channel(ch_id)
    if ch is not None:
        if isinstance(ch, discord.Thread):
            raise commands.BadArgument("스레드(thread)는 지원하지 않습니다.")
        if isinstance(ch, discord.CategoryChannel):
            raise commands.BadArgument("카테고리는 채널로 취급되지 않습니다.")
        return ch
    fetched = await guild.fetch_channel(ch_id)
    if not isinstance(fetched, discord.abc.GuildChannel):
        raise commands.BadArgument("채널 ID가 올바르지 않습니다.")
    if isinstance(fetched, discord.CategoryChannel):
        raise commands.BadArgument("카테고리는 채널로 취급되지 않습니다.")
    return fetched
