"""Expedition mixin: /expedition, the anti-script captcha, ground pickers,
the lobby timer, and the fight -> settlement -> replay pipeline."""

import asyncio
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import discord
from discord import app_commands
from loguru import logger as log

from maki.cogs.legion import render, strings
from maki.cogs.legion.constants import (
    BOSS_MAX_TICKS,
    CAPTCHA_BLACKLIST_AT_SECONDS,
    CAPTCHA_BUTTONS,
    CAPTCHA_INTERVAL_TOLERANCE,
    CAPTCHA_LOCKOUT_BASE,
    CAPTCHA_RUNS_CHANCE_CAP,
    CAPTCHA_RUNS_CHANCE_STEP,
    CAPTCHA_RUNS_GRACE,
    CAPTCHA_RUNS_RESET_GAP,
    CAPTCHA_STREAK_TRIGGER,
    LOBBY_SECONDS,
    SIM_MAX_TICKS,
)
from maki.cogs.legion.mixins.base import LegionCogBase
from maki.cogs.legion.model.model import (
    DungeonInstance,
    DungeonParticipant,
    HuntingGround,
    Legion,
    LegionBoss,
    Mob,
    Player,
)
from maki.cogs.legion.simulation import (
    build_mob_state,
    build_player_state,
    make_boss,
    run_simulation,
)
from maki.cogs.legion.views import (
    CaptchaView,
    GroundSelectView,
    LobbyView,
    SettlementPaginator,
)


@dataclass
class _CaptchaState:
    """Per-user anti-script state, kept in memory only (cleared on restart)."""

    last_at: datetime | None = None  # last expedition attempt
    last_interval: int = 0  # previous gap, seconds
    streak: int = 0  # regular-gap run length
    runs: int = 0  # consecutive expeditions this session (volume)
    fails: int = 0  # consecutive test failures
    locked_until: datetime | None = None  # soft-lockout expiry


class ExpeditionMixin(LegionCogBase):
    _captcha: dict[int, _CaptchaState]
    _lobby_tasks: dict[int, asyncio.Task]
    _replay_tasks: set[asyncio.Task]

    # --- /expedition ---------------------------------------------------------

    @app_commands.command(
        name=strings.EXPEDITION_COMMAND_NAME,
        description=strings.EXPEDITION_COMMAND_DESC,
    )
    @app_commands.guild_only()
    async def expedition(self, interaction: discord.Interaction) -> None:
        log.debug("/expedition by user {}", interaction.user.id)
        if self._patch_blocked(session_start=True):
            await self._send_patch_blocked(interaction)
            return
        await self._defer(interaction, ephemeral=True)
        player = await self.ensure_player(interaction)
        if player is None or not await self.ensure_not_afk(interaction, player):
            return
        if not await self.ensure_battle_ready(interaction, player):
            return
        # Player-level check: already in SOME guild's pre-settlement run.
        if not await self.ensure_not_in_expedition(interaction, player):
            return
        legion = await self._legion_for(interaction.guild)
        if not legion.channel_id:
            await self._notify(interaction, strings.LEGION_NOT_CONFIGURED)
            return
        if await self.dungeons.active_for(legion) is not None:
            await self._notify(interaction, strings.HUNTING_EXPEDITION_BUSY_SHORT)
            return
        if not await self.ensure_captcha(interaction, player):
            return  # locked out, or a verification test was shown
        await self.show_ground_list(interaction, edit=True)

    # --- anti-script captcha -------------------------------------------------

    def _captcha_should_test(self, st: "_CaptchaState", now: datetime) -> str | None:
        """Update the heuristics and return a trigger reason, or None. Two tells:
        (1) robotic REGULARITY -- gaps matching within CAPTCHA_INTERVAL_TOLERANCE
        CAPTCHA_STREAK_TRIGGER times running; (2) VOLUME -- once consecutive
        expeditions pass CAPTCHA_RUNS_GRACE, each further run rolls a growing
        chance. A long gap resets the run counter (not a continuous grind)."""
        if st.last_at is not None:
            interval = int((now - st.last_at).total_seconds())
            if interval > CAPTCHA_RUNS_RESET_GAP:
                st.runs = 0  # a real break -- this isn't one grind session
            if (
                st.last_interval > 0
                and abs(interval - st.last_interval) <= CAPTCHA_INTERVAL_TOLERANCE
            ):
                st.streak += 1
            else:
                st.streak = 0
            st.last_interval = interval
        st.last_at = now
        st.runs += 1
        if st.streak >= CAPTCHA_STREAK_TRIGGER:
            return "regular-timing"
        if st.runs > CAPTCHA_RUNS_GRACE:
            chance = min(
                CAPTCHA_RUNS_CHANCE_CAP,
                (st.runs - CAPTCHA_RUNS_GRACE) * CAPTCHA_RUNS_CHANCE_STEP,
            )
            if random.random() < chance:
                return "high-volume"
        return None

    async def ensure_captcha(
        self, interaction: discord.Interaction, player: Player
    ) -> bool:
        """Gate the expedition. Returns True to proceed; False if the user is
        blacklisted/locked out or a test was shown (its outcome resumes)."""
        uid = interaction.user.id
        if uid in self.bot.blacklist:  # bot-wide core blacklist
            await self._edit_tracked(
                interaction,
                content=strings.CAPTCHA_BLACKLISTED,
                embed=None,
                view=None,
            )
            return False
        now = datetime.now(timezone.utc)
        st = self._captcha.setdefault(uid, _CaptchaState())
        if st.locked_until and now < st.locked_until:
            await self._edit_tracked(
                interaction,
                content=strings.CAPTCHA_LOCKED.format(
                    until=int(st.locked_until.timestamp())
                ),
                embed=None,
                view=None,
            )
            return False
        # A fail streak (post-lockout) force-tests until a pass clears it;
        # otherwise the timing/volume heuristics decide.
        if st.fails > 0:
            reason = "post-lockout"
        else:
            reason = self._captcha_should_test(st, now)
            if reason is None:
                return True
        log.info(
            "Captcha challenge: user {} ({}, streak={}, runs={}, fails={})",
            uid,
            reason,
            st.streak,
            st.runs,
            st.fails,
        )
        answer = random.randint(1, 9)
        others = random.sample(
            [n for n in range(1, 10) if n != answer], CAPTCHA_BUTTONS - 1
        )
        choices = others + [answer]
        random.shuffle(choices)
        view = CaptchaView(self, uid, player, answer, choices)
        await self._edit_tracked(
            interaction,
            content=strings.CAPTCHA_PROMPT.format(answer=answer),
            embed=None,
            view=view,
        )
        view.message = await interaction.original_response()
        return False

    async def captcha_passed(
        self, interaction: discord.Interaction, player: Player
    ) -> None:
        """Correct answer: wipe the retry state and continue into the ground list."""
        self._captcha.pop(interaction.user.id, None)
        await self.show_ground_list(interaction, edit=True)

    async def captcha_failed(
        self, interaction: discord.Interaction, player: Player
    ) -> None:
        """Wrong answer: soft-lock, doubling the window each consecutive fail --
        until it would reach the ceiling, at which point hand off to the
        bot-wide core blacklist."""
        uid = interaction.user.id
        st = self._captcha.setdefault(uid, _CaptchaState())
        secs = CAPTCHA_LOCKOUT_BASE * (2**st.fails)
        if secs >= CAPTCHA_BLACKLIST_AT_SECONDS:
            await self.bot.add_to_blacklist(uid)
            self._captcha.pop(uid, None)
            log.warning(
                "Captcha blacklist: user {} hit the lockout ceiling "
                "(added to the bot-wide blacklist)",
                uid,
            )
            await interaction.response.edit_message(
                content=strings.CAPTCHA_BLACKLISTED, embed=None, view=None
            )
            return
        st.locked_until = datetime.now(timezone.utc) + timedelta(seconds=secs)
        st.fails += 1
        log.info("Captcha fail: user {} locked {}s (fail #{})", uid, secs, st.fails)
        await interaction.response.edit_message(
            content=strings.CAPTCHA_FAILED.format(
                until=int(st.locked_until.timestamp())
            ),
            embed=None,
            view=None,
        )

    # --- ground pickers ------------------------------------------------------

    async def show_ground_list(
        self, interaction: discord.Interaction, edit: bool = False
    ) -> None:
        """Layer 1: embed listing every unlocked ground + 隨機遠征 button."""
        legion = await self._legion_for(interaction.guild)
        grounds = await self.dungeons.unlocked_grounds(legion.level)
        if not grounds:
            if edit:
                await self._edit_tracked(
                    interaction,
                    content="No hunting grounds are open to this legion yet.",
                    embed=None,
                    view=None,
                )
            else:
                await interaction.response.send_message(
                    "No hunting grounds are open to this legion yet.", ephemeral=True
                )
            return
        embed = render.ground_list_embed(grounds, self.bot.color)
        view = GroundSelectView(
            self,
            interaction.user.id,
            grounds,
            has_boss=await self.bosses.ground_for(legion.level) is not None,
        )
        if edit:
            await self._edit_tracked(interaction, content=None, embed=embed, view=view)
        else:
            await interaction.response.send_message(
                embed=embed, view=view, ephemeral=True
            )
            view.message = await interaction.original_response()

    async def show_ground_detail(
        self, interaction: discord.Interaction, ground_id: int
    ) -> None:
        """Layer 2: one ground's intel -- danger, encounter pool, possible
        drops -- with the launch button flipped to 發起遠征."""
        await self._defer(interaction)
        legion = await self._legion_for(interaction.guild)
        grounds = await self.dungeons.unlocked_grounds(legion.level)
        ground = next((g for g in grounds if g.id == ground_id), None)
        if ground is None:  # disabled/re-locked since the list rendered
            await self.show_ground_list(interaction, edit=True)
            return
        pool = await self.dungeons.ground_pool(ground)
        unique_mobs = {m.id: m for _, pack in pool for m in pack}
        drops = await self.dungeons.drop_preview(list(unique_mobs.values()))
        embed = render.ground_detail_embed(ground, pool, drops, self.bot.color)
        view = GroundSelectView(self, interaction.user.id, grounds, selected=ground)
        await self._edit_tracked(interaction, content=None, embed=embed, view=view)

    # --- lobby & fight -------------------------------------------------------

    async def start_expedition(
        self, interaction: discord.Interaction, is_random: bool, value: str
    ) -> None:
        await self._defer(interaction)
        # Re-check at launch: the picker may be stale (joined another guild's
        # lobby since it was opened).
        player = await self.players.get(interaction.user.id)
        if player is None or not await self.ensure_not_in_expedition(
            interaction, player
        ):
            return
        legion = await self._legion_for(interaction.guild)
        grounds = await self.dungeons.unlocked_grounds(legion.level)
        if is_random:
            ground = random.choice(grounds)
        else:
            ground = next((g for g in grounds if str(g.id) == value), None)
        if ground is None:
            await self._edit_tracked(
                interaction, content=strings.HUNTING_GROUND_GONE, embed=None, view=None
            )
            return
        mobs = await self.dungeons.roll_encounter(ground)
        if not mobs:
            await self._edit_tracked(
                interaction, content=strings.HUNTING_MOB_GONE, embed=None, view=None
            )
            return
        await self._open_lobby(
            interaction, player, legion, ground, mobs, is_random=is_random
        )

    async def _open_lobby(
        self,
        interaction: discord.Interaction,
        player: Player,
        legion: Legion,
        ground: HuntingGround,
        mobs: list[Mob],
        is_random: bool = False,
        boss: LegionBoss | None = None,
    ) -> None:
        """Post the join message in the legion channel and start its timer."""
        # Resolve the channel BEFORE spawning: an ACTIVE run without a lobby
        # timer would keep the legion "busy" until the next restart.
        channel = (
            interaction.guild.get_channel(legion.channel_id)
            if legion.channel_id
            else None
        )
        if channel is None:
            await self._edit_tracked(
                interaction,
                content=strings.HUNTING_CHANNEL_GONE,
                embed=None,
                view=None,
            )
            return
        expires_at = datetime.now().astimezone() + timedelta(seconds=LOBBY_SECONDS)
        instance = await self.dungeons.spawn(
            legion, ground, mobs, expires_at, random_ground=is_random, boss=boss
        )
        if instance is None:
            await self._edit_tracked(
                interaction,
                content=strings.HUNTING_EXPEDITION_BUSY_SHORT,
                embed=None,
                view=None,
            )
            return
        await self.dungeons.join(instance, player)  # starter auto-joins

        embed = await self._lobby_embed(instance, ground, mobs, [player], boss)
        lobby_view = LobbyView(self, instance.id)
        try:
            message = await channel.send(embed=embed, view=lobby_view)
        except discord.HTTPException as e:  # missing perms, channel just deleted
            log.warning("Lobby post failed in channel {}: {}", channel.id, e)
            await self.dungeons.void(instance)
            await self._edit_tracked(
                interaction,
                content=strings.HUNTING_CHANNEL_GONE,
                embed=None,
                view=None,
            )
            return
        lobby_view.message = message
        await self._edit_tracked(
            interaction,
            content=strings.EXPEDITION_INIT.format(channel=channel.mention),
            embed=None,
            view=None,
        )

        task = asyncio.create_task(self._run_lobby(instance.id, legion.id, message))
        self._lobby_tasks[legion.id] = task
        task.add_done_callback(lambda _: self._lobby_tasks.pop(legion.id, None))

    async def _lobby_embed(
        self,
        instance: DungeonInstance,
        ground: HuntingGround,
        mobs: list[Mob],
        players: list[Player],
        boss: LegionBoss | None,
        fought_from: int | None = None,
    ) -> discord.Embed:
        """The join post, for an expedition or a boss run. ``fought_from`` is
        set once the fight is over: the boss HP it began with."""
        started = fought_from is not None
        if boss is None:
            return render.lobby_embed(
                ground,
                mobs,
                instance.random_ground,
                [p.username for p in players],
                instance.expires_at,
                self.bot.color,
                started=started,
            )
        # A finished run already counts as used; an open lobby doesn't yet.
        pending = 0 if started else 1
        party = [
            (p.username, max(0, await self.bosses.attempts_left(p) - pending))
            for p in players
        ]
        return render.boss_lobby_embed(
            ground,
            mobs[0],
            fought_from if started else boss.hp,
            boss.max_hp,
            party,
            instance.expires_at,
            started=started,
        )

    async def join_expedition(
        self, interaction: discord.Interaction, instance_id: int
    ) -> None:
        # Deliberately NO patch/freeze gate here: spawning new expeditions is
        # what locks -- an already-open lobby is the players' FINAL game, and
        # anyone may still pile into it before it fires.
        await self._defer(interaction)
        player = await self.ensure_player(interaction, gate_patch=False)
        if player is None or not await self.ensure_not_afk(interaction, player):
            return
        if not await self.ensure_battle_ready(interaction, player):
            return
        instance = await DungeonInstance.get_or_none(id=instance_id).prefetch_related(
            "ground", "mob", "boss"
        )
        if instance is None or instance.status != "active":
            await self._notify(interaction, strings.HUNTING_EXPEDITION_OVER)
            return
        # One run at a time -- but re-pressing THIS lobby's join stays a
        # harmless idempotent re-join, not a scolding.
        active = await self.dungeons.active_for_player(player)
        if active is not None and active.id != instance.id:
            await self._notify(
                interaction,
                strings.HUNTING_EXPEDITION_BUSY.format(ground=active.ground.name),
            )
            return
        if instance.boss_id is not None and not await self.ensure_boss_attempt(
            interaction, player, instance.legion_id
        ):
            return
        await self.dungeons.join(instance, player)
        players = [
            dp.player
            for dp in await DungeonParticipant.filter(
                instance=instance
            ).prefetch_related("player")
        ]
        embed = await self._lobby_embed(
            instance,
            instance.ground,
            await self.dungeons.instance_mobs(instance),
            players,
            instance.boss,
        )
        await self._edit_tracked(interaction, embed=embed)

    async def _run_lobby(
        self, instance_id: int, legion_id: int, message: discord.Message
    ) -> None:
        await asyncio.sleep(LOBBY_SECONDS)
        instance = await DungeonInstance.get_or_none(id=instance_id).prefetch_related(
            "ground", "mob", "legion", "boss"
        )
        if instance is None or instance.status != "active":
            return
        participants = await DungeonParticipant.filter(
            instance=instance
        ).prefetch_related("player__legion")
        if not participants:
            await self.dungeons.expire(instance)
            await message.edit(embed=render.expired_embed(self.bot.color), view=None)
            return
        task = asyncio.create_task(self._run_fight(instance, participants, message))
        self._replay_tasks.add(task)
        task.add_done_callback(self._replay_tasks.discard)

    async def _run_fight(
        self,
        instance: DungeonInstance,
        participants: list[DungeonParticipant],
        message: discord.Message,
    ) -> None:
        party = []
        for dp in participants:
            own_level = dp.player.legion.level if dp.player.legion else 0
            party.append(await build_player_state(dp.player, own_level))
        # The whole pack, each member scaled independently -- deliberately NO
        # compensation: two mobs are simply twice the fight.
        mobs = await self.dungeons.instance_mobs(instance)
        mob_states = [
            await build_mob_state(m, instance.ground.danger, len(party)) for m in mobs
        ]
        boss_hp = 0
        if instance.boss is not None:
            boss_hp = instance.boss.hp
            make_boss(mob_states[0], boss_hp, instance.boss.max_hp)
        result = run_simulation(
            party,
            mob_states,
            max_ticks=BOSS_MAX_TICKS if instance.boss else SIM_MAX_TICKS,
        )

        # Settle FIRST: rewards are committed before a single story message.
        report = await self.settlement.settle(
            instance,
            result.to_results(),
            won=result.won,
            boss_damage=boss_hp - max(0, mob_states[0].current_hp),
        )

        # Flip the lobby's countdown line to "preparation over", then post the
        # results directly, with the full battle log attached as a text file.
        await message.edit(
            embed=await self._lobby_embed(
                instance,
                instance.ground,
                mobs,
                [dp.player for dp in participants],
                instance.boss,
                fought_from=boss_hp,
            ),
            view=None,
        )
        embeds, personal = render.settlement_embeds(report, result, self.bot.color)
        if len(embeds) == 1:
            await self._send_with_log(message.reply, result, embeds[0])
        else:
            # Public pager (shared page state, open to all) + ephemeral
            # my-result button. Turning pages keeps the attached log.
            pager = SettlementPaginator(embeds, personal)
            pager.message = await self._send_with_log(
                message.reply, result, embeds[0], view=pager
            )
        if report.boss_killed:
            await self.announce_boss_kill(message.channel, instance.legion, report.boss)
