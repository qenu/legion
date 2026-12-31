"""Boss mixin: the weekly legion boss page, its run gates, the kill post and the
claim button. The lobby and the fight itself are the ordinary expedition ones."""

from datetime import datetime, time, timedelta, timezone

import discord
from loguru import logger as log

from maki.cogs.legion import render, strings
from maki.cogs.legion.constants import (
    BOSS_CLAIM_ATTEMPTS,
    BOSS_CLAIM_HOURS,
    BOSS_REWARD_SHARDS,
)
from maki.cogs.legion.mixins.base import LegionCogBase
from maki.cogs.legion.model.model import Legion, LegionBoss, Player
from maki.cogs.legion.views import BossClaimButton, BossView


def _claim_until(boss: LegionBoss) -> datetime:
    return boss.killed_at + timedelta(hours=BOSS_CLAIM_HOURS)


class BossMixin(LegionCogBase):
    async def _current_boss(self, legion: Legion) -> LegionBoss | None:
        ground = await self.bosses.ground_for(legion.level)
        if ground is None:
            return None
        mobs = await self.dungeons.roll_encounter(ground)
        if not mobs:
            return None
        members = await self.legions.active_member_count(legion)
        return await self.bosses.current(legion, ground, mobs, members)

    async def show_boss(self, interaction: discord.Interaction) -> None:
        """The boss page, from the 首領怪物 button on the ground list."""
        await self._defer(interaction)
        player = await self.ensure_player(interaction)
        if player is None:
            return
        legion = await self._legion_for(interaction.guild)
        boss = await self._current_boss(legion)
        if boss is None:
            await self._notify(interaction, strings.BOSS_NONE)
            return
        left = await self.bosses.attempts_left(player)
        runs = await self.bosses.runs_by(boss, player)
        next_at = datetime.combine(
            boss.week + timedelta(days=7), time(), tzinfo=timezone.utc
        )
        now = datetime.now(timezone.utc)
        await self._edit_tracked(
            interaction,
            content=None,
            embed=render.boss_embed(
                boss,
                left,
                runs,
                await self.bosses.ranking(boss),
                next_at,
                self.bot.color,
            ),
            view=BossView(
                self,
                interaction.user.id,
                boss.id,
                can_start=boss.hp > 0 and left > 0 and player.legion_id == legion.id,
                can_claim=boss.killed_at is not None and now < _claim_until(boss),
            ),
        )

    async def ensure_boss_attempt(
        self, interaction: discord.Interaction, player: Player, legion_id: int
    ) -> bool:
        """Boss runs are for the legion's own members, with a daily limit."""
        if player.legion_id != legion_id:
            legion = await Legion.get(id=legion_id)
            await self._notify(
                interaction, strings.BOSS_MEMBERS_ONLY.format(legion=legion.name)
            )
            return False
        if await self.bosses.attempts_left(player) <= 0:
            midnight = datetime.combine(
                datetime.now(timezone.utc).date() + timedelta(days=1),
                time(),
                tzinfo=timezone.utc,
            )
            await self._notify(
                interaction,
                strings.BOSS_NO_ATTEMPTS.format(ts=int(midnight.timestamp())),
            )
            return False
        return True

    async def start_boss(self, interaction: discord.Interaction) -> None:
        """發起討伐: every gate again, since the page may have been open a while."""
        await self._defer(interaction)
        if self._patch_blocked(session_start=True):
            await self._send_patch_blocked(interaction)
            return
        player = await self.ensure_player(interaction)
        if player is None or not await self.ensure_not_afk(interaction, player):
            return
        if not await self.ensure_battle_ready(interaction, player):
            return
        if not await self.ensure_not_in_expedition(interaction, player):
            return
        legion = await self._legion_for(interaction.guild)
        if not await self.ensure_boss_attempt(interaction, player, legion.id):
            return
        boss = await self._current_boss(legion)
        if boss is None or boss.hp <= 0:
            await self._notify(interaction, strings.BOSS_OVER)
            return
        await self._open_lobby(
            interaction, player, legion, boss.ground, [boss.mob], boss=boss
        )

    async def announce_boss_kill(
        self, channel: discord.abc.Messageable, legion: Legion, boss: LegionBoss
    ) -> None:
        """Gold post with the claim button. If it can't be sent, the boss page
        offers the same claim."""
        view = discord.ui.View(timeout=None)
        view.add_item(BossClaimButton(boss.id))
        try:
            await channel.send(
                embed=render.boss_kill_embed(
                    (await boss.mob).name,
                    legion.name,
                    await self.bosses.ranking(boss),
                    _claim_until(boss),
                ),
                view=view,
            )
        except discord.HTTPException as exc:
            log.warning("Boss kill post failed: {}", exc)

    async def claim_boss(
        self, interaction: discord.Interaction, boss_id: int, public: bool = False
    ) -> None:
        """Hand out one kill reward. Works while dead or gathering. ``public``
        = pressed on the kill post, whose button is removed once it expires."""
        await self._defer(interaction)
        if self._patch_blocked():
            await self._send_patch_blocked(interaction)
            return
        boss = await LegionBoss.get_or_none(id=boss_id)
        if (
            boss is None
            or boss.killed_at is None
            or datetime.now(timezone.utc) >= _claim_until(boss)
        ):
            await self._notify(interaction, strings.BOSS_CLAIM_EXPIRED)
            if public:
                try:
                    await interaction.edit_original_response(view=None)
                except discord.HTTPException:
                    pass
            return
        player = await self.players.get(interaction.user.id)
        runs = await self.bosses.runs_by(boss, player) if player else 0
        if runs < BOSS_CLAIM_ATTEMPTS:
            await self._notify(
                interaction,
                strings.BOSS_CLAIM_SHORT.format(runs=runs, need=BOSS_CLAIM_ATTEMPTS),
            )
            return
        shard = await self.inventory.shard()
        if shard is None or not await self.bosses.claim(
            boss, player, shard, BOSS_REWARD_SHARDS, self.inventory
        ):
            await self._notify(interaction, strings.BOSS_CLAIM_AGAIN)
            return
        await self._notify(
            interaction,
            strings.BOSS_CLAIMED.format(item=shard.name, qty=BOSS_REWARD_SHARDS),
        )
