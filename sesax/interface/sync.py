from __future__ import annotations

from discord.ext import commands


class SyncCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.command(name="sync")
    async def sync(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            await ctx.reply("서버에서만 사용 가능합니다.")
            return
        # 즉시 resync 트리거
        trigger = getattr(self.bot, "trigger_resync", None)
        if callable(trigger):
            trigger(ctx.guild.id)

        daemon = getattr(self.bot, "_daemons", {}).get(ctx.guild.id)
        counts = None
        if daemon is not None:
            counts = daemon.request_queue_counts()

        if counts:
            await ctx.reply(
                f"resync 요청됨. 요청 큐: pending={counts['pending']}, needs_confirm={counts['needs_confirm']}, "
                f"applied={counts['applied']}, failed={counts['failed']}"
            )
        else:
            await ctx.reply("resync 요청됨.")

