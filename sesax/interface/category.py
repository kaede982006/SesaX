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


class CategoryCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.command(name="cat")
    async def cat(self, ctx: commands.Context, *args: str) -> None:
        if ctx.guild is None:
            await ctx.reply("서버에서만 사용 가능합니다.")
            return
        if not args:
            cats = list(ctx.guild.categories)
            cats.sort(key=lambda c: c.position)
            text = "\n".join(f"{c.id}\t{c.name}" for c in cats)
            await ctx.reply(f"```\n{text}\n```")
            return

        if args[0] == "-a":
            name = " ".join(args[1:]).strip()
            if not name:
                raise commands.BadArgument("cat -a <name>")
            c = await ctx.guild.create_category(name=name, reason="cat -a")
            await ctx.reply(f"category created: {c.name} (id={c.id})")
        elif args[0] == "-d":
            if len(args) < 2:
                raise commands.BadArgument("cat -d <category_id>")
            try:
                cid = int(args[1])
            except ValueError:
                raise commands.BadArgument("cat -d <category_id>")
            cat = ctx.guild.get_channel(cid)
            if not isinstance(cat, discord.CategoryChannel):
                cat = await ctx.guild.fetch_channel(cid)
            if not isinstance(cat, discord.CategoryChannel):
                raise commands.BadArgument("category_id가 올바르지 않습니다.")
            await cat.delete(reason="cat -d")
            await ctx.reply(f"category deleted: id={cid}")
        else:
            raise commands.BadArgument("cat [ -a <name> | -d <category_id> ]")

        trigger = getattr(self.bot, "trigger_resync", None)
        if callable(trigger):
            trigger(ctx.guild.id)

    @commands.command(name="acat")
    async def acat(
        self,
        ctx: commands.Context,
        category_id: int,
        role: discord.Role,
        perm_key: str,
        value: str,
    ) -> None:
        if ctx.guild is None:
            await ctx.reply("서버에서만 사용 가능합니다.")
            return
        ch = ctx.guild.get_channel(category_id)
        if not isinstance(ch, discord.CategoryChannel):
            fetched = await ctx.guild.fetch_channel(category_id)
            if not isinstance(fetched, discord.CategoryChannel):
                raise commands.BadArgument("category_id가 올바르지 않습니다.")
            ch = fetched

        perm_name = _normalize_perm_key(perm_key)
        tri_value = _parse_tri(value)

        overwrite = ch.overwrites_for(role)
        if not hasattr(overwrite, perm_name):
            raise commands.BadArgument(f"알 수 없는 permission: {perm_key} (-> {perm_name})")
        setattr(overwrite, perm_name, tri_value)
        await ch.set_permissions(role, overwrite=overwrite, reason="acat")
        await ctx.reply(f"acat: category={ch.id} role={role.id} {perm_name}={tri_value}")
        trigger = getattr(self.bot, "trigger_resync", None)
        if callable(trigger):
            trigger(ctx.guild.id)

