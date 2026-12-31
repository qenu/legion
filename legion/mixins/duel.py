"""Duel mixin: 決鬥 (ranked, works on offline players) and 切磋 (spar, by
invitation), both from the member context menu, plus the legion's ranking."""

from datetime import datetime, time, timezone

import discord
from loguru import logger as log

from maki.cogs.legion import render, strings
from maki.cogs.legion.calculator import rating_change
from maki.cogs.legion.constants import WeaponSlot
from maki.cogs.legion.mixins.base import LegionCogBase
from maki.cogs.legion.model.model import Legion, Player
from maki.cogs.legion.simulation import (
    DuelResult,
    build_player_state,
    fight_duel,
    loadout_weapon,
    make_duelist,
)
from maki.cogs.legion.utils import add_months
from maki.cogs.legion.views import DuelConfirmView, ResultView, SparView

# v2 text pings where embeds never did: player names must not.
NO_PINGS = discord.AllowedMentions.none()


class DuelMixin(LegionCogBase):
    # --- gates and the fight -------------------------------------------------

    async def _opponent(
        self, interaction: discord.Interaction, player: Player, discord_id: int
    ) -> Player | None:
        """The other side, if these two can fight at all. Being dead, hurt or
        away gathering doesn't matter: real HP is never touched."""
        if discord_id == player.discord_id:
            await self._notify(interaction, strings.DUEL_SELF)
            return None
        target = await self.players.get(discord_id)
        if target is None:  # bots included
            await self._notify(interaction, strings.PROFILE_TARGET_NOT_PLAYER)
            return None
        for who in (player, target):
            if await loadout_weapon(who, WeaponSlot.MAIN, duel=True) is None:
                await self._notify(interaction, strings.DUEL_NO_WEAPON)
                return None
        return target

    async def _ensure_duel_ready(
        self, interaction: discord.Interaction, player: Player, target: Player
    ) -> bool:
        ready_at = await self.duels.ready_at(player)
        if ready_at is not None:
            await self._notify(
                interaction, strings.DUEL_COOLDOWN.format(ts=int(ready_at.timestamp()))
            )
            return False
        if await self.duels.rematch_blocked(player, target):
            await self._notify(interaction, strings.DUEL_REMATCH)
            return False
        return True

    @staticmethod
    async def _fight(player: Player, target: Player) -> DuelResult:
        """Duel loadouts, no legion perks, no food or potions."""
        fighters = [
            make_duelist(await build_player_state(p, timed_buffs=False, duel=True))
            for p in (player, target)
        ]
        return fight_duel(*fighters)

    # --- 決鬥 ------------------------------------------------------------------

    async def duel_context(
        self, interaction: discord.Interaction, member: discord.Member
    ) -> None:
        log.debug("duel menu by user {} on {}", interaction.user.id, member.id)
        if interaction.guild is None:
            return
        await self._defer(interaction, ephemeral=True)
        player = await self.ensure_player(interaction)
        if player is None:
            return
        target = await self._opponent(interaction, player, member.id)
        if target is None or not await self._ensure_duel_ready(
            interaction, player, target
        ):
            return
        mine, theirs = await self.duels.score(player), await self.duels.score(target)
        view = DuelConfirmView(self, interaction.user.id, member.id)
        await interaction.edit_original_response(
            content=strings.DUEL_CONFIRM.format(
                name=target.username,
                mine=mine,
                theirs=theirs,
                win=rating_change(mine, theirs, 1),
                lose=rating_change(mine, theirs, 0),
            ),
            view=view,
        )
        view.message = await interaction.original_response()

    async def start_duel(
        self, interaction: discord.Interaction, target_discord_id: int
    ) -> None:
        """Fight, record, post. Every gate again: the preview may be old."""
        await self._defer(interaction)
        player = await self.ensure_player(interaction)
        if player is None:
            return
        target = await self._opponent(interaction, player, target_discord_id)
        if target is None or not await self._ensure_duel_ready(
            interaction, player, target
        ):
            return
        result = await self._fight(player, target)
        scores = await self.duels.settle(player, target, result.winner)
        if scores is None:  # a second press got there first
            await self._ensure_duel_ready(interaction, player, target)
            return
        embed = render.duel_result_embed(result, scores, self.bot.color)
        if await self._post_duel(interaction, embed, result) == interaction.channel_id:
            await interaction.delete_original_response()
        else:  # posted elsewhere: the challenger sees it here too
            await interaction.edit_original_response(
                content=None, view=ResultView([embed]), allowed_mentions=NO_PINGS
            )

    async def _post_duel(
        self,
        interaction: discord.Interaction,
        embed: discord.Embed,
        result: DuelResult,
    ) -> int:
        """Post in the legion's appointed channel, or right here if there is
        none or it's locked. Returns the channel id used."""
        legion = await self._legion_for(interaction.guild)
        channel = (
            interaction.guild.get_channel(legion.channel_id)
            if legion.channel_id
            else None
        )
        if channel is not None:
            try:
                message = await channel.send(
                    view=ResultView([embed]), allowed_mentions=NO_PINGS
                )
            except discord.HTTPException as exc:
                log.warning("Duel post failed: {}", exc)
            else:
                await self._post_log(
                    message.reply,
                    render.combat_log_file(result, embed.title),
                    mention_author=False,
                )
                return channel.id
        await interaction.followup.send(
            view=ResultView([embed]), allowed_mentions=NO_PINGS, wait=True
        )
        await self._post_log(
            interaction.followup.send, render.combat_log_file(result, embed.title)
        )
        return interaction.channel_id

    # --- 切磋 ------------------------------------------------------------------

    async def spar_context(
        self, interaction: discord.Interaction, member: discord.Member
    ) -> None:
        log.debug("spar menu by user {} on {}", interaction.user.id, member.id)
        if interaction.guild is None:
            return
        player = await self.ensure_player(interaction)
        if player is None:
            return
        if await self._opponent(interaction, player, member.id) is None:
            return
        view = SparView(self, interaction.user.id, member.id)
        await interaction.response.send_message(
            strings.SPAR_INVITE.format(name=player.username, target=member.mention),
            view=view,
            allowed_mentions=discord.AllowedMentions(users=[member]),
        )
        view.message = await interaction.original_response()

    async def accept_spar(
        self, interaction: discord.Interaction, challenger_discord_id: int
    ) -> None:
        await self._defer(interaction)
        target = await self.ensure_player(interaction)
        player = (
            await self._opponent(interaction, target, challenger_discord_id)
            if target is not None
            else None
        )
        if player is None:  # already told why
            await self._edit_tracked(
                interaction, content=strings.SPAR_EXPIRED, view=None
            )
            return
        result = await self._fight(player, target)
        embed = render.duel_result_embed(result, None, self.bot.color)
        await interaction.edit_original_response(
            content=None, view=ResultView([embed]), allowed_mentions=NO_PINGS
        )
        await self._post_log(
            interaction.followup.send, render.combat_log_file(result, embed.title)
        )

    async def decline_spar(self, interaction: discord.Interaction) -> None:
        await self._defer(interaction)
        player = await self.players.get(interaction.user.id)
        name = player.username if player else interaction.user.display_name
        await self._edit_tracked(
            interaction, content=strings.SPAR_DECLINED.format(name=name), view=None
        )

    # --- 決鬥排行 ----------------------------------------------------------------

    async def show_duel_ranking(
        self, interaction: discord.Interaction, legion: Legion
    ) -> None:
        """Private to the presser: /legion itself is a shared message."""
        season = self.duels.season()
        await interaction.response.send_message(
            embed=render.duel_ranking_embed(
                await self.duels.ranking(legion.id, season),
                await self.duels.titles(legion.id),
                datetime.combine(add_months(season, 1), time(), tzinfo=timezone.utc),
                self.bot.color,
            ),
            ephemeral=True,
        )
