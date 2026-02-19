from __future__ import annotations

import discord
from discord.ext import commands

from sesax.permissions_aliases import PERMISSION_ALIASES


def _normalize_perm_key(key: str) -> str:
    if key in PERMISSION_ALIASES:
        return PERMISSION_ALIASES[key]
    return key


def _parse_bool(value: str) -> bool:
    v = value.strip().lower()
    if v in {"true", "1", "yes", "y"}:
        return True
    if v in {"false", "0", "no", "n"}:
        return False
    raise commands.BadArgument("값은 true/false 이어야 합니다.")


class RoleCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.command(name="role")
    async def role(self, ctx: commands.Context, *args: str) -> None:
        if ctx.guild is None:
            await ctx.reply("서버에서만 사용 가능합니다.")
            return

        if not args:
            roles = [r for r in ctx.guild.roles]
            roles.sort(key=lambda r: r.position)
            text = "\n".join(f"{r.id}\t{r.name}" for r in roles)
            await ctx.reply(f"```\n{text}\n```")
            return

        if args[0] == "-a":
            name = " ".join(args[1:]).strip()
            if not name:
                raise commands.BadArgument("role -a <name>")
            role = await ctx.guild.create_role(name=name, reason="role -a")
            await ctx.reply(f"role created: {role.name} (id={role.id})")
        elif args[0] == "-d":
            if len(args) < 2:
                raise commands.BadArgument("role -d <@role|role_id>")
            try:
                role_id = int(args[1].strip("<@&>"))
            except ValueError:
                raise commands.BadArgument("role -d <@role|role_id>")
            role = ctx.guild.get_role(role_id)
            if role is None:
                role = await ctx.guild.fetch_role(role_id)
            await role.delete(reason="role -d")
            await ctx.reply(f"role deleted: id={role_id}")
        else:
            raise commands.BadArgument("role [ -a <name> | -d <role> ]")

        trigger = getattr(self.bot, "trigger_resync", None)
        if callable(trigger):
            trigger(ctx.guild.id)

    @commands.command(name="rrole")
    async def rrole(self, ctx: commands.Context, role: discord.Role, perm_key: str, value: str) -> None:
        if ctx.guild is None:
            await ctx.reply("서버에서만 사용 가능합니다.")
            return
        perm_name = _normalize_perm_key(perm_key)
        bool_value = _parse_bool(value)
        perms = role.permissions
        if not hasattr(perms, perm_name):
            raise commands.BadArgument(f"알 수 없는 permission: {perm_key} (-> {perm_name})")
        setattr(perms, perm_name, bool_value)
        await role.edit(permissions=perms, reason="rrole")
        await ctx.reply(f"rrole: role={role.id} {perm_name}={bool_value}")
        trigger = getattr(self.bot, "trigger_resync", None)
        if callable(trigger):
            trigger(ctx.guild.id)
