"""discord.ui views and modals for the legion cog.

Views are thin: they gate who may press what, then delegate to the cog's
service methods and re-render via render.py. No game logic lives here.
"""

from __future__ import annotations

import io
from typing import TYPE_CHECKING

import discord

from maki.cogs.legion import render, strings
from maki.cogs.legion.calculator import mutation_average
from maki.cogs.legion.constants import (
    CAPTCHA_TIMEOUT_SECONDS,
    CRAFT_BATCH_STEP,
    LOBBY_SECONDS,
    SPAR_ACCEPT_SECONDS,
    MASTERY_KIND_LIFE,
    MASTERY_KIND_WEAPONS,
)
from maki.cogs.legion.model.model import (
    GatherSite,
    HuntingGround,
    Legion,
    Player,
    PlayerWeapon,
    Recipe,
    Weapon,
)
from maki.cogs.legion.utils import clean_player_name

if TYPE_CHECKING:
    from maki.cogs.legion.cog import LegionCog

RANDOM_GROUND_VALUE = "__random__"

from maki.core.constants import interaction_error
from .strings import *


class _AuthorOnly(discord.ui.View):
    """Base: only the invoking user may interact. Tracks its message (set at
    send time by the cog, refreshed on every component press) so on_timeout
    can strip the dead buttons from the message."""

    def __init__(self, author_id: int, timeout: float | None = 180):
        super().__init__(timeout=timeout)
        self.author_id = author_id
        self.message: discord.Message | None = None

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.message is not None:
            self.message = interaction.message
        if interaction.user.id != self.author_id:
            await interaction.response.send_message(
                interaction_error["InteractionNotAuthor"], ephemeral=True
            )
            return False
        return True

    async def on_timeout(self) -> None:
        if self.message is not None:
            try:
                await self.message.edit(view=None)
            except discord.HTTPException:
                pass


# --- onboarding ---------------------------------------------------------------


class OnboardView(_AuthorOnly):
    """Ephemeral starter-weapon pick; creates the player on press."""

    def __init__(self, cog: "LegionCog", legion: Legion, starters: list[Weapon]):
        super().__init__(author_id=0, timeout=300)  # author set per-send
        self.cog = cog
        self.legion = legion
        for weapon in starters:
            self.add_item(self._button(weapon))

    def _button(self, weapon: Weapon) -> discord.ui.Button:
        button = discord.ui.Button(label=weapon.name, style=discord.ButtonStyle.primary)

        async def callback(interaction: discord.Interaction) -> None:
            player = await self.cog.onboard(interaction.user, self.legion, weapon)
            await interaction.response.edit_message(
                content=strings.ONBOARD_WELCOME.format(
                    legion=self.legion.name,
                    player=player.username,
                    weapon=weapon.name,
                ),
                view=None,
            )

        button.callback = callback
        return button

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.message is not None:
            self.message = interaction.message
        return True  # ephemeral message: only the target can see it anyway


# --- expedition ------------------------------------------------------------------


class GroundSelectView(_AuthorOnly):
    """Ephemeral two-layer picker. Layer 1 (selected=None): ground list embed,
    launch button reads 隨機遠征. Layer 2 (selected=ground): that ground's
    intel embed, launch button reads 發起遠征, plus a return button. The
    select persists on BOTH layers, so switching grounds is one click."""

    def __init__(
        self,
        cog: "LegionCog",
        author_id: int,
        grounds: list[HuntingGround],
        selected: HuntingGround | None = None,
        has_boss: bool = False,  # layer 1 only: this legion unlocked a boss
    ):
        super().__init__(author_id=author_id)
        self.cog = cog
        options = [
            discord.SelectOption(
                label=g.name,
                value=str(g.id),
                description=f"{DANGER_TITLE}{EXPONENT_TITLE} {g.danger}",
                default=selected is not None and g.id == selected.id,
            )
            for g in grounds[:25]
        ]
        select = discord.ui.Select(
            placeholder=f"{CHOOSE_TITLE}{HUNTING_TITLE}{AREA_TITLE}...", options=options
        )

        async def on_select(interaction: discord.Interaction) -> None:
            await self.cog.show_ground_detail(interaction, int(select.values[0]))

        select.callback = on_select
        self.add_item(select)

        launch = discord.ui.Button(
            label=EXPEDITION_START_TITLE if selected else EXPEDITION_RANDOM_TITLE,
            style=discord.ButtonStyle.success,
            emoji=BATTLE_EMOJI,
        )

        async def on_launch(interaction: discord.Interaction) -> None:
            if selected is None:
                await self.cog.start_expedition(interaction, True, RANDOM_GROUND_VALUE)
            else:
                await self.cog.start_expedition(interaction, False, str(selected.id))

        launch.callback = on_launch
        self.add_item(launch)

        if selected is None and has_boss:
            boss = discord.ui.Button(
                label=BOSS_BUTTON, style=discord.ButtonStyle.danger, emoji=SKULL_EMOJI
            )
            boss.callback = self.cog.show_boss
            self.add_item(boss)

        if selected is not None:
            back = discord.ui.Button(
                label=RETURN_TITLE, style=discord.ButtonStyle.secondary
            )

            async def on_back(interaction: discord.Interaction) -> None:
                await self.cog.show_ground_list(interaction, edit=True)

            back.callback = on_back
            self.add_item(back)


class UseItemView(_AuthorOnly):
    """Ephemeral picker under the 使用道具 context menu: the INVOKER'S
    consumable stacks; the chosen one is spent on the target (potions
    revive dead targets, food feeds living ones)."""

    def __init__(
        self,
        cog: "LegionCog",
        author_id: int,
        target_discord_id: int,
        stacks: list,  # PlayerMaterial with material prefetched
    ):
        super().__init__(author_id=author_id)
        self.cog = cog
        options = []
        for s in stacks[:25]:
            m = s.material
            desc = " · ".join(render.material_effect_lines(m))
            options.append(
                discord.SelectOption(
                    label=f"{m.name} {TIMES_EMOJI}{s.quantity}",
                    value=str(m.id),
                    description=desc[:100] or None,
                )
            )
        select = discord.ui.Select(
            placeholder=f"{CHOOSE_TITLE}{MATERIAL_TITLE}...", options=options
        )

        async def on_pick(interaction: discord.Interaction) -> None:
            await self.cog.use_item_on(
                interaction, target_discord_id, int(select.values[0])
            )

        select.callback = on_pick
        self.add_item(select)


class BossView(_AuthorOnly):
    """The boss page: start a run, claim a kill, or go back to the grounds."""

    def __init__(
        self,
        cog: "LegionCog",
        author_id: int,
        boss_id: int,
        can_start: bool,
        can_claim: bool,
    ):
        super().__init__(author_id=author_id)
        self.cog = cog
        self.boss_id = boss_id
        self.start.disabled = not can_start
        if can_claim:
            self.remove_item(self.start)
        else:
            self.remove_item(self.claim)

    @discord.ui.button(
        label=BOSS_START, style=discord.ButtonStyle.success, emoji=BATTLE_EMOJI
    )
    async def start(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.start_boss(interaction)

    @discord.ui.button(label=BOSS_CLAIM_BUTTON, style=discord.ButtonStyle.success)
    async def claim(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.claim_boss(interaction, self.boss_id)

    @discord.ui.button(label=RETURN_TITLE, style=discord.ButtonStyle.secondary)
    async def back(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.show_ground_list(interaction, edit=True)


class BossClaimButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"legion:boss_claim:(?P<boss_id>[0-9]+)",
):
    """領取獎勵 under a kill post. The boss id lives in the custom_id, so the
    button keeps working after a restart (the cog registers this class)."""

    def __init__(self, boss_id: int):
        super().__init__(
            discord.ui.Button(
                label=BOSS_CLAIM_BUTTON,
                style=discord.ButtonStyle.success,
                custom_id=f"legion:boss_claim:{boss_id}",
            )
        )
        self.boss_id = boss_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match["boss_id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        cog = interaction.client.get_cog("LegionCog")
        if cog is not None:
            await cog.claim_boss(interaction, self.boss_id, public=True)


class LobbyView(discord.ui.View):
    """The public Join button under the expedition announcement."""

    def __init__(self, cog: "LegionCog", instance_id: int):
        super().__init__(timeout=LOBBY_SECONDS + 30)
        self.cog = cog
        self.instance_id = instance_id
        self.message: discord.Message | None = None

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.message is not None:
            self.message = interaction.message
        return True

    async def on_timeout(self) -> None:
        # Safety net only: _run_lobby edits the view away at expiry.
        if self.message is not None:
            try:
                await self.message.edit(view=None)
            except discord.HTTPException:
                pass

    @discord.ui.button(
        label=JOIN_TITLE, style=discord.ButtonStyle.success, emoji=BATTLE_EMOJI
    )
    async def join(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.join_expedition(interaction, self.instance_id)


# --- settlement -------------------------------------------------------------------


class DuelConfirmView(_AuthorOnly):
    """開始決鬥 / 取消 under the private preview of a ranked duel."""

    def __init__(self, cog: "LegionCog", author_id: int, target_discord_id: int):
        super().__init__(author_id=author_id)
        self.cog = cog
        self.target_discord_id = target_discord_id

    @discord.ui.button(label=DUEL_START, style=discord.ButtonStyle.danger)
    async def start(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        self.stop()
        await self.cog.start_duel(interaction, self.target_discord_id)

    @discord.ui.button(label=DUEL_CANCEL, style=discord.ButtonStyle.secondary)
    async def cancel(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        self.stop()
        await interaction.response.defer()
        await interaction.delete_original_response()


class SparView(discord.ui.View):
    """A public spar invitation; only the invited player can answer."""

    def __init__(self, cog: "LegionCog", challenger_id: int, target_id: int):
        super().__init__(timeout=SPAR_ACCEPT_SECONDS)
        self.cog = cog
        self.challenger_id = challenger_id
        self.target_id = target_id
        self.message: discord.Message | None = None

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.target_id:
            return True
        await interaction.response.send_message(
            interaction_error["InteractionNotAuthor"], ephemeral=True
        )
        return False

    async def on_timeout(self) -> None:
        if self.message is not None:
            try:
                await self.message.edit(content=SPAR_EXPIRED, view=None)
            except discord.HTTPException:
                pass

    @discord.ui.button(label=SPAR_ACCEPT, style=discord.ButtonStyle.success)
    async def accept(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if self.is_finished():
            return
        self.stop()
        await self.cog.accept_spar(interaction, self.challenger_id)

    @discord.ui.button(label=SPAR_DECLINE, style=discord.ButtonStyle.secondary)
    async def decline(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if self.is_finished():
            return
        self.stop()
        await self.cog.decline_spar(interaction)


class ResultView(discord.ui.LayoutView):
    """A fight's result (components v2), drawn from the result embeds, one per
    page. Public and open to EVERYONE (shared page state). The 戰鬥紀錄 button
    posts the log file for everyone, once, as a normal attachment: inside a v2
    message a file shows no text preview. With several pages there are page
    buttons and an (ephemeral) my-result button too. All buttons go 10 minutes after the last
    press; the webhook-sent results can't be edited past 15."""

    def __init__(
        self,
        embeds: list[discord.Embed],
        log: bytes,
        personal: dict[int, str] | None = None,
    ):
        super().__init__(timeout=600)
        self.embeds = embeds
        self.log: bytes | None = log  # None once posted
        self.personal = personal or {}
        self.page = 0
        self.message: discord.Message | None = None
        self._draw()

    def _draw(self, buttons: bool = True) -> None:
        self.clear_items()
        embed = self.embeds[self.page]
        head = f"### {embed.title}"
        if embed.author.name:
            head = f"-# {embed.author.name}\n{head}"
        if embed.description:
            head += f"\n{embed.description}"
        box = discord.ui.Container(discord.ui.TextDisplay(head), accent_color=embed.color)
        if embed.fields:
            box.add_item(discord.ui.Separator())
        for f in embed.fields:
            box.add_item(discord.ui.TextDisplay(f"**{f.name}**\n{f.value}"))
        if embed.footer.text:
            foot = "\n".join(f"-# {line}" for line in embed.footer.text.split("\n"))
            box.add_item(discord.ui.TextDisplay(foot))
        if buttons and (self.log is not None or len(self.embeds) > 1):
            box.add_item(discord.ui.Separator())
            box.add_item(self._buttons())
        self.add_item(box)

    def _buttons(self) -> discord.ui.ActionRow:
        row = discord.ui.ActionRow()
        if len(self.embeds) > 1:
            previous = discord.ui.Button(label=ARROW_LEFT_EMOJI)
            following = discord.ui.Button(label=ARROW_RIGHT_EMOJI)
            mine = discord.ui.Button(
                label=SETTLE_MY_RESULT, style=discord.ButtonStyle.primary
            )
            previous.callback = lambda interaction: self._turn(interaction, -1)
            following.callback = lambda interaction: self._turn(interaction, 1)
            mine.callback = self._my_result
            row.add_item(previous).add_item(following).add_item(mine)
        if self.log is not None:
            log = discord.ui.Button(label=COMBAT_LOG_TITLE)
            log.callback = self._send_log
            row.add_item(log)
        return row

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.message is not None:
            self.message = interaction.message
        return True  # public message, public buttons

    async def _send_log(self, interaction: discord.Interaction) -> None:
        # Taken before the first await, so two quick presses can't post twice.
        data, self.log = self.log, None
        self._draw()
        none = discord.AllowedMentions.none()
        await interaction.response.edit_message(view=self, allowed_mentions=none)
        if data is None:
            return
        try:
            await interaction.followup.send(
                file=discord.File(io.BytesIO(data), filename=COMBAT_LOG_FILENAME),
                # The challenger's private copy of a duel stays private.
                ephemeral=interaction.message.flags.ephemeral,
            )
        except discord.HTTPException:
            self.log = data  # not posted after all: give the button back
            self._draw()
            await interaction.edit_original_response(view=self, allowed_mentions=none)
            raise

    async def _turn(self, interaction: discord.Interaction, step: int) -> None:
        self.page = (self.page + step) % len(self.embeds)
        self._draw()
        await interaction.response.edit_message(
            view=self, allowed_mentions=discord.AllowedMentions.none()
        )

    async def _my_result(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(
            self.personal.get(interaction.user.id) or SETTLE_MY_RESULT_NONE,
            ephemeral=True,
        )

    async def on_timeout(self) -> None:
        if self.message is None:
            return
        self._draw(buttons=False)
        try:
            await self.message.edit(
                view=self, allowed_mentions=discord.AllowedMentions.none()
            )
        except discord.HTTPException:
            pass


# --- legion ---------------------------------------------------------------------


class LegionView(_AuthorOnly):
    def __init__(
        self,
        cog: "LegionCog",
        author_id: int,
        legion: Legion,
        is_officer: bool,
        maxed: bool = False,
    ):
        super().__init__(author_id=author_id)
        self.cog = cog
        self.legion = legion
        if not is_officer:
            self.upgrade.disabled = True
            self.settings.disabled = True
        if maxed:  # no next-level cost defined: nothing left to upgrade into
            self.upgrade.disabled = True

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        # These aren't author-gated: Upgrade is perm-gated (any officer),
        # Daily Supply is personal (any member claims their own), and Donate
        # opens the presser's OWN ephemeral panel (any member may give).
        if interaction.message is not None:
            self.message = interaction.message
        open_buttons = {
            self.upgrade.custom_id,
            self.daily_supply.custom_id,
            self.donate.custom_id,
            self.duel_ranking.custom_id,
        }
        if interaction.data and interaction.data.get("custom_id") in open_buttons:
            return True
        return await super().interaction_check(interaction)

    @discord.ui.button(
        label=UPGRADE_TITLE, style=discord.ButtonStyle.primary, emoji=UP_EMOJI, row=0
    )
    async def upgrade(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.press_upgrade(interaction, self.legion)

    @discord.ui.button(label=DONATE_TITLE, style=discord.ButtonStyle.success, row=0)
    async def donate(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        # fresh=True: the panel arrives as the presser's own ephemeral message
        # -- the shared /legion embed is never edited.
        await self.cog.show_donate(interaction, self.legion, fresh=True)

    @discord.ui.button(label=MEMBERS_TITLE, style=discord.ButtonStyle.secondary, row=0)
    async def members(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.show_members(interaction, self.legion, page=0)

    @discord.ui.button(
        label=DAILY_SUPPLY_TITLE, style=discord.ButtonStyle.success, row=1
    )
    async def daily_supply(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.press_daily_supply(interaction, self.legion)

    @discord.ui.button(
        label=DUEL_RANKING_TITLE, style=discord.ButtonStyle.secondary, row=1
    )
    async def duel_ranking(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.show_duel_ranking(interaction, self.legion)

    @discord.ui.button(
        label=LEGION_SETTINGS_TITLE,
        style=discord.ButtonStyle.secondary,
        emoji=COG_EMOJI,
        row=1,
    )
    async def settings(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.show_legion_settings(interaction, self.legion)


class LegionNameModal(discord.ui.Modal):
    """Rename the legion -- same pattern as the profile nickname modal."""

    def __init__(self, cog: "LegionCog", legion: Legion):
        super().__init__(title=PROFILE_CHANGE_NICK)
        self.cog = cog
        self.legion = legion
        self.name = discord.ui.TextInput(label=LEGION_RENAME_PROMPT, max_length=64)
        self.add_item(self.name)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.cog.set_legion_name(interaction, self.legion, str(self.name.value))


class LegionSettingsView(_AuthorOnly):
    """Settings layer: current values in the embed; channel + manager selects
    and the rename modal live here. Officer-gated by the cog."""

    def __init__(self, cog: "LegionCog", author_id: int, legion: Legion):
        super().__init__(author_id=author_id)
        self.cog = cog
        self.legion = legion
        self.add_item(self._channel_select())
        self.add_item(self._manager_select())

    def _channel_select(self) -> discord.ui.ChannelSelect:
        select = discord.ui.ChannelSelect(
            placeholder=LEGION_SET_CHANNEL,
            channel_types=[discord.ChannelType.text],
            row=1,
        )

        async def callback(interaction: discord.Interaction) -> None:
            await self.cog.set_channel(interaction, self.legion, select.values[0].id)

        select.callback = callback
        return select

    def _manager_select(self) -> discord.ui.UserSelect:
        select = discord.ui.UserSelect(placeholder=LEGION_SET_MANAGER, row=2)

        async def callback(interaction: discord.Interaction) -> None:
            await self.cog.appoint_manager(interaction, self.legion, select.values[0])

        select.callback = callback
        return select

    @discord.ui.button(
        label=PROFILE_CHANGE_NICK, style=discord.ButtonStyle.secondary, row=3
    )
    async def rename(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await interaction.response.send_modal(LegionNameModal(self.cog, self.legion))

    @discord.ui.button(label=RETURN_TITLE, style=discord.ButtonStyle.secondary, row=3)
    async def back(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.show_legion_home(interaction)


class DonateQtyModal(discord.ui.Modal):
    def __init__(
        self,
        cog: "LegionCog",
        player: Player,
        legion: Legion,
        material_id: int,
        max_qty: int,
    ):
        super().__init__(title=DONATE_TITLE)
        self.cog = cog
        self.player = player
        self.legion = legion
        self.material_id = material_id
        self.max_qty = max_qty
        self.qty = discord.ui.TextInput(
            label=DONATE_QTY_LABEL,
            placeholder=DONATE_QTY_PLACEHOLDER.format(max=max_qty),
            default=str(max_qty),
            max_length=6,
        )
        self.add_item(self.qty)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        try:
            qty = int(str(self.qty.value))
        except ValueError:
            qty = 0
        if qty < 1 or qty > self.max_qty:
            await interaction.response.send_message(DONATE_INVALID_QTY, ephemeral=True)
            return
        await self.cog.do_donate(
            interaction, self.player, self.legion, self.material_id, qty
        )


class DonateView(_AuthorOnly):
    """Material select (upgrade-sheet needs tagged) -> quantity modal."""

    def __init__(
        self,
        cog: "LegionCog",
        author_id: int,
        player: Player,
        legion: Legion,
        stacks: list,  # PlayerMaterial with material prefetched
        sheet_map: dict[int, tuple[int, int]],
    ):
        super().__init__(author_id=author_id)
        self.cog = cog
        self.player = player
        self.legion = legion
        self.stacks = {s.material_id: s for s in stacks}
        if stacks:
            options = [
                discord.SelectOption(
                    label=INVENTORY_CONSUMABLE_NAME.format(
                        material=s.material.name, qty=s.quantity
                    ),
                    value=str(s.material_id),
                    description=(
                        DONATE_NEEDED_TAG.format(
                            have=sheet_map[s.material_id][1],
                            need=sheet_map[s.material_id][0],
                        )
                        if s.material_id in sheet_map
                        else None
                    ),
                )
                for s in stacks[:25]
            ]
            select = discord.ui.Select(placeholder=DONATE_PICK, options=options)

            async def callback(interaction: discord.Interaction) -> None:
                material_id = int(select.values[0])
                stack = self.stacks[material_id]
                await interaction.response.send_modal(
                    DonateQtyModal(
                        self.cog,
                        self.player,
                        self.legion,
                        material_id,
                        stack.quantity,
                    )
                )

            select.callback = callback
            self.add_item(select)

    @discord.ui.button(label=RETURN_TITLE, style=discord.ButtonStyle.secondary, row=2)
    async def back(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.show_legion_home(interaction)


class MembersView(_AuthorOnly):
    PAGE_SIZE = 10

    def __init__(
        self,
        cog: "LegionCog",
        author_id: int,
        player: Player | None,
        legion: Legion,
        page: int,
        pages: int,
    ):
        super().__init__(author_id=author_id)
        self.cog = cog
        self.legion = legion
        self.page = page
        self.prev.disabled = page <= 0
        self.next.disabled = page >= pages - 1

        if isinstance(player, Player) and (player.legion_id == legion.id):
            self.add_item(self._leave_button())
        else:
            self.add_item(self._join_button())

    @discord.ui.button(label=RETURN_TITLE, style=discord.ButtonStyle.secondary, row=1)
    async def back(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.show_legion_home(interaction)

    @discord.ui.button(
        label=ARROW_LEFT_EMOJI, style=discord.ButtonStyle.secondary, row=0
    )
    async def prev(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.show_members(interaction, self.legion, self.page - 1)

    @discord.ui.button(
        label=ARROW_RIGHT_EMOJI, style=discord.ButtonStyle.secondary, row=0
    )
    async def next(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.show_members(interaction, self.legion, self.page + 1)

    def _join_button(self) -> discord.ui.Button:
        button = discord.ui.Button(
            label=JOIN_TITLE + LEGION_REFER, style=discord.ButtonStyle.success, row=1
        )

        async def callback(interaction: discord.Interaction) -> None:
            await self.cog.press_join_legion(interaction, self.legion)

        button.callback = callback
        return button

    def _leave_button(self) -> discord.ui.Button:
        button = discord.ui.Button(
            label=LEAVE_TITLE + LEGION_REFER, style=discord.ButtonStyle.danger, row=1
        )

        async def callback(interaction: discord.Interaction) -> None:
            await self.cog.press_leave_legion(interaction, self.legion)

        button.callback = callback
        return button


# --- profile ---------------------------------------------------------------------


class NicknameModal(discord.ui.Modal, title=PROFILE_CHANGE_NICK):
    nickname = discord.ui.TextInput(label=PROFILE_CHANGE_NICK_PROMPT, max_length=32)

    def __init__(self, cog: "LegionCog", player: Player):
        super().__init__()
        self.cog = cog
        self.player = player

    async def on_submit(self, interaction: discord.Interaction) -> None:
        name = clean_player_name(str(self.nickname.value))
        await self.cog.players.set_username(self.player, name)
        await interaction.response.send_message(
            PROFILE_NEW_NICK.format(nickname=name), ephemeral=True
        )


class ProfileView(_AuthorOnly):
    def __init__(
        self,
        cog: "LegionCog",
        author_id: int,
        player: Player,
        show_return: bool = False,
    ):
        super().__init__(author_id=author_id)
        self.cog = cog
        self.player = player
        if show_return:
            self.add_item(self._return_button())

    def _return_button(self) -> discord.ui.Button:
        button = discord.ui.Button(
            label=RETURN_TITLE, style=discord.ButtonStyle.secondary, row=1
        )

        async def callback(interaction: discord.Interaction) -> None:
            await self.cog.show_profile(interaction, self.player, edit=True)

        button.callback = callback
        return button

    @discord.ui.button(label=EQUIP_TITLE, style=discord.ButtonStyle.primary)
    async def equipment(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.show_equipment(interaction, self.player, fresh=True)

    @discord.ui.button(label=INVENTORY_TITLE, style=discord.ButtonStyle.primary)
    async def inventory(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.show_inventory(interaction, self.player)

    @discord.ui.button(label=PROFILE_MASTERY, style=discord.ButtonStyle.secondary)
    async def mastery(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.show_mastery(interaction, self.player)

    @discord.ui.button(label=PROFILE_CHANGE_NICK, style=discord.ButtonStyle.secondary)
    async def nickname(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await interaction.response.send_modal(NicknameModal(self.cog, self.player))


class LegionMasteryView(_AuthorOnly):
    """The mastery page: a select flips between the weapon-grip pool and the
    life-skill pool (one embed each -- both at once was too crowded)."""

    def __init__(self, cog: "LegionCog", author_id: int, player: Player, kind: str):
        super().__init__(author_id=author_id)
        self.cog = cog
        self.player = player
        select = discord.ui.Select(
            options=[
                discord.SelectOption(
                    label=MASTERY_WEAPON,
                    value=MASTERY_KIND_WEAPONS,
                    default=kind == MASTERY_KIND_WEAPONS,
                ),
                discord.SelectOption(
                    label=MASTERY_LIFE,
                    value=MASTERY_KIND_LIFE,
                    default=kind == MASTERY_KIND_LIFE,
                ),
            ],
        )

        async def on_pick(interaction: discord.Interaction) -> None:
            await self.cog.show_mastery(interaction, self.player, kind=select.values[0])

        select.callback = on_pick
        self.add_item(select)

    @discord.ui.button(label=RETURN_TITLE, style=discord.ButtonStyle.secondary, row=1)
    async def back(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.show_profile(interaction, self.player, edit=True)


def _weapon_options(weapons: list[PlayerWeapon]) -> list[PlayerWeapon]:
    """Discord shows 25 choices at most: worn ones first, then the strongest."""
    return sorted(
        weapons,
        key=lambda w: (w.in_use, w.reinforce, mutation_average(w.mutations or {})),
        reverse=True,
    )


class InventoryView(_AuthorOnly):
    """The bag: a select straight onto the consumables. 使用 appears once one
    is picked, and a pick stays after use while any are left."""

    def __init__(
        self,
        cog: "LegionCog",
        author_id: int,
        player: Player,
        consumables: list,  # PlayerMaterial with material prefetched
        selected: int | None = None,
    ):
        super().__init__(author_id=author_id)
        self.cog = cog
        self.player = player
        self.selected = selected
        if selected is None:
            self.remove_item(self.use)
        if not consumables:
            return
        select = discord.ui.Select(
            placeholder=INVENTORY_CHOOSE,
            options=[
                discord.SelectOption(
                    label=INVENTORY_CONSUMABLE_NAME.format(
                        material=s.material.name, qty=s.quantity
                    ),
                    value=str(s.material_id),
                    emoji="🧪",
                    description=" · ".join(render.material_effect_lines(s.material))[
                        :100
                    ]
                    or None,
                    default=s.material_id == selected,
                )
                for s in consumables[:25]
            ],
            row=0,
        )

        async def callback(interaction: discord.Interaction) -> None:
            await self.cog.show_inventory(
                interaction, self.player, selected=int(select.values[0])
            )

        select.callback = callback
        self.add_item(select)

    @discord.ui.button(label=INVENTORY_USE, style=discord.ButtonStyle.green, row=1)
    async def use(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.press_use(interaction, self.player, self.selected)

    @discord.ui.button(label=RETURN_TITLE, style=discord.ButtonStyle.secondary, row=1)
    async def back(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.show_profile(interaction, self.player, edit=True)


class WeaponListView(_AuthorOnly):
    """Every owned weapon; picking one opens its page (reinforce, dismantle)."""

    def __init__(
        self,
        cog: "LegionCog",
        author_id: int,
        player: Player,
        weapons: list[PlayerWeapon],
    ):
        super().__init__(author_id=author_id)
        if not weapons:
            return
        select = discord.ui.Select(
            placeholder=EQUIP_PICK,
            options=[
                discord.SelectOption(
                    label=render.weapon_display(w, plain=True),
                    value=str(w.id),
                    description=(
                        (INVENTORY_MAIN if w.weapon.main_weapon else INVENTORY_SUB)
                        + (f" ({INVENTORY_EQUIPPED})" if w.equipped_slot else "")
                        + (f" ({LOADOUT_DUEL})" if w.duel_slot else "")
                    ),
                )
                for w in _weapon_options(weapons)[:25]
            ],
        )

        async def callback(interaction: discord.Interaction) -> None:
            await cog.show_weapon_detail(interaction, player, int(select.values[0]))

        select.callback = callback
        self.add_item(select)


class EquipmentView(discord.ui.LayoutView):
    """The equipment screen (components v2): loadout select, then per hand a
    weapon select over that weapon's skills, then the summed stats. It lives in
    its own message, because a v2 message can't turn back into an embed one."""

    SAME = "same"  # duel hand: follow the expedition loadout

    def __init__(
        self,
        cog: "LegionCog",
        author_id: int,
        player: Player,
        duel: bool,
        hands: list[tuple[str, list[PlayerWeapon], str]],  # (slot, choices, text)
        stats_text: str,
        color: discord.Colour,
    ):
        super().__init__(timeout=180)
        self.cog = cog
        self.author_id = author_id
        self.player = player
        self.duel = duel
        self.message: discord.Message | None = None

        loadout = discord.ui.Select(
            options=[
                discord.SelectOption(
                    label=LOADOUT_EXPEDITION, value="expedition", default=not duel
                ),
                discord.SelectOption(label=LOADOUT_DUEL, value="duel", default=duel),
            ]
        )

        async def on_loadout(interaction: discord.Interaction) -> None:
            await cog.show_equipment(
                interaction, player, duel=loadout.values[0] == "duel"
            )

        loadout.callback = on_loadout
        box = discord.ui.Container(accent_colour=color)
        box.add_item(discord.ui.ActionRow(loadout))
        for slot, weapons, text in hands:
            box.add_item(discord.ui.Separator())
            box.add_item(discord.ui.TextDisplay(f"### {EQUIP_HANDS[slot]}"))
            box.add_item(discord.ui.ActionRow(self._hand_select(slot, weapons)))
            box.add_item(discord.ui.TextDisplay(text))
        box.add_item(discord.ui.Separator())
        box.add_item(discord.ui.TextDisplay(stats_text))
        self.add_item(box)

        manage = discord.ui.Button(
            label=EQUIP_MANAGE, style=discord.ButtonStyle.secondary
        )

        async def on_manage(interaction: discord.Interaction) -> None:
            await cog.show_weapons(interaction, player, fresh=True)

        manage.callback = on_manage
        self.add_item(discord.ui.ActionRow(manage))

    def _hand_select(
        self, slot: str, weapons: list[PlayerWeapon]
    ) -> discord.ui.Select:
        def worn(w: PlayerWeapon) -> bool:
            return (w.duel_slot if self.duel else w.equipped_slot) is not None

        options = [
            discord.SelectOption(
                label=render.weapon_display(w, plain=True),
                value=str(w.id),
                description=f"{w.weapon.category.name} · "
                + INVENTORY_POTENTIAL.format(pct=mutation_average(w.mutations or {})),
                default=worn(w),
            )
            for w in _weapon_options(weapons)
        ]
        if self.duel:
            options.insert(
                0,
                discord.SelectOption(
                    label=EQUIP_SAME,
                    value=self.SAME,
                    default=not any(o.default for o in options),
                ),
            )
        select = discord.ui.Select(
            placeholder=EQUIP_PICK,
            options=options[:25]
            or [discord.SelectOption(label=INVENTORY_EMPTY, value=self.SAME)],
            disabled=not options,
        )

        async def callback(interaction: discord.Interaction) -> None:
            picked = select.values[0]
            await self.cog.press_equip_hand(
                interaction,
                self.player,
                slot,
                None if picked == self.SAME else int(picked),
                self.duel,
            )

        select.callback = callback
        return select

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.message is not None:
            self.message = interaction.message
        return interaction.user.id == self.author_id

    async def on_timeout(self) -> None:
        # A v2 message is nothing but its view: gray it out, don't strip it.
        for item in self.walk_children():
            if isinstance(item, (discord.ui.Select, discord.ui.Button)):
                item.disabled = True
        if self.message is not None:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass


class WeaponDetailView(_AuthorOnly):
    """Layer 3: one weapon. Use equips into its hand, Dismantle destroys
    (unequipped only), Return goes back to the weapons list."""

    def __init__(
        self,
        cog: "LegionCog",
        author_id: int,
        player: Player,
        pw_id: int,
        can_reinforce: bool = False,
    ):
        super().__init__(author_id=author_id)
        self.cog = cog
        self.player = player
        self.pw_id = pw_id
        if not can_reinforce:
            self.remove_item(self.reinforce)

    @discord.ui.button(label=EQUIP_TITLE, style=discord.ButtonStyle.green)
    async def use(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.press_detail_equip(interaction, self.player, self.pw_id)

    @discord.ui.button(label=REINFORCE_TITLE, style=discord.ButtonStyle.primary)
    async def reinforce(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.show_reinforce(interaction, self.player, self.pw_id)

    @discord.ui.button(label=INVENTORY_DISMANTLE, style=discord.ButtonStyle.gray)
    async def dismantle(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.press_dismantle(interaction, self.player, f"w:{self.pw_id}")

    @discord.ui.button(label=RETURN_TITLE, style=discord.ButtonStyle.secondary)
    async def back(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.show_weapons(interaction, self.player)


class ReinforceView(_AuthorOnly):
    """Reinforcement, one try per press. The button carries the level it was
    drawn for, so a stale press can't roll at the next level's price."""

    def __init__(
        self,
        cog: "LegionCog",
        author_id: int,
        player: Player,
        pw_id: int,
        level: int,
        affordable: int,  # tries the bag covers; 0 also when maxed
    ):
        super().__init__(author_id=author_id)
        self.cog = cog
        self.player = player
        self.pw_id = pw_id
        self.level = level
        self.attempt.disabled = affordable < 1

    @discord.ui.button(label=REINFORCE_TITLE, style=discord.ButtonStyle.success, row=0)
    async def attempt(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.do_reinforce(interaction, self.player, self.pw_id, self.level)

    @discord.ui.button(label=RETURN_TITLE, style=discord.ButtonStyle.secondary, row=1)
    async def back(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.show_weapon_detail(interaction, self.player, self.pw_id)


class CraftResultView(_AuthorOnly):
    """On the fresh-forged weapon message: 裝備 straight from the anvil, or
    拆解 immediately (through the usual are-you-sure). Equip re-renders into
    the full weapon detail (this view retires there)."""

    def __init__(self, cog: "LegionCog", author_id: int, player: Player, pw_id: int):
        super().__init__(author_id=author_id)
        self.cog = cog
        self.player = player
        self.pw_id = pw_id

    @discord.ui.button(label=EQUIP_TITLE, style=discord.ButtonStyle.green)
    async def equip(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.press_detail_equip(interaction, self.player, self.pw_id)

    @discord.ui.button(label=INVENTORY_DISMANTLE, style=discord.ButtonStyle.gray)
    async def dismantle(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.press_dismantle(interaction, self.player, f"w:{self.pw_id}")


# --- gathering ---------------------------------------------------------------------


class GatherIdleView(_AuthorOnly):
    def __init__(
        self,
        cog: "LegionCog",
        author_id: int,
        player: Player,
        sites: list[GatherSite],
    ):
        super().__init__(author_id=author_id)
        self.cog = cog
        self.player = player
        options = [
            discord.SelectOption(
                label=s.name,
                value=str(s.id),
                description=strings.GATHER_SKILL_TYPES.get(
                    s.skill.value, s.skill.value
                ),
            )
            for s in sites[:25]
        ]
        select = discord.ui.Select(placeholder=PICK_DESTINATION_TITLE, options=options)

        async def callback(interaction: discord.Interaction) -> None:
            await self.cog.start_gather(interaction, self.player, int(select.values[0]))

        select.callback = callback
        self.add_item(select)


class GatherBusyView(_AuthorOnly):
    def __init__(self, cog: "LegionCog", author_id: int, player: Player):
        super().__init__(author_id=author_id, timeout=None)
        self.cog = cog
        self.player = player

    @discord.ui.button(label=LEAVE_TITLE, style=discord.ButtonStyle.danger)
    async def stop_button(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.stop_gather(interaction, self.player)


# --- patching ---------------------------------------------------------------------


class PatchView(_AuthorOnly):
    """Stage 1: current patch + 'Check for update' (enables View update on a
    hash mismatch). If a patch is already scheduled, shows Cancel instead."""

    def __init__(self, cog: "LegionCog", author_id: int, pending_exists: bool):
        super().__init__(author_id=author_id)
        self.cog = cog
        self.view_update.disabled = True
        if pending_exists:
            self.clear_items()
            self.add_item(self._cancel_scheduled())

    @discord.ui.button(label=PATCH_CHECK, style=discord.ButtonStyle.primary, emoji="🔍")
    async def check(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        # The cog flips the button states on this view before responding.
        await self.cog.patch_check(interaction, self)

    @discord.ui.button(
        label=PATCH_VIEW_UPDATE, style=discord.ButtonStyle.success, emoji="📋"
    )
    async def view_update(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.patch_show_compare(interaction)

    def _cancel_scheduled(self) -> discord.ui.Button:
        button = discord.ui.Button(
            label=PATCH_CANCELLED, style=discord.ButtonStyle.danger
        )

        async def callback(interaction: discord.Interaction) -> None:
            await self.cog.patch_cancel_scheduled(interaction)

        button.callback = callback
        return button


class PatchDecisionView(_AuthorOnly):
    """Stage 2: the diff is on screen — Update / Cancel, Force on row 2."""

    def __init__(self, cog: "LegionCog", author_id: int):
        super().__init__(author_id=author_id)
        self.cog = cog

    @discord.ui.button(
        label=PATCH_UPDATE, style=discord.ButtonStyle.success, emoji="🗓️"
    )
    async def update(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.patch_schedule(interaction)

    @discord.ui.button(label=CANCEL_TITLE, style=discord.ButtonStyle.secondary)
    async def cancel(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await interaction.response.edit_message(
            content=PATCH_CANCELLED, embed=None, view=None
        )

    @discord.ui.button(
        label=PATCH_FORCE_UPDATE, style=discord.ButtonStyle.danger, emoji="⚠️", row=1
    )
    async def force(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        confirm = ForceConfirmView(self.cog, interaction.user.id)
        await interaction.response.send_message(
            strings.PATCH_FORCE_CONFIRM, view=confirm, ephemeral=True
        )
        confirm.message = await interaction.original_response()


class ForceConfirmView(_AuthorOnly):
    """Stage 3: the two-stage predicate for force updates."""

    def __init__(self, cog: "LegionCog", author_id: int):
        super().__init__(author_id=author_id, timeout=60)
        self.cog = cog

    @discord.ui.button(
        label=f"{CONFIRM_TITLE}{PATCH_FORCE_UPDATE}", style=discord.ButtonStyle.danger
    )
    async def confirm(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.patch_apply_now(interaction)

    @discord.ui.button(label=CANCEL_TITLE, style=discord.ButtonStyle.secondary)
    async def cancel(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await interaction.response.edit_message(
            content=CANCEL_TITLE + PATCH_FORCE_UPDATE, view=None
        )


# --- crafting ---------------------------------------------------------------------


class CraftHomeView(_AuthorOnly):
    """Top level: one button per workstation; the embed shows masteries and
    what each station can make."""

    def __init__(self, cog: "LegionCog", author_id: int, player: Player):
        super().__init__(author_id=author_id)
        self.cog = cog
        self.player = player

    @discord.ui.button(
        label=FORGE_TITLE, style=discord.ButtonStyle.primary, emoji=FORGE_EMOJI
    )
    async def forge(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.show_craft_surface(interaction, self.player, "forge")

    @discord.ui.button(
        label=COOK_TITLE, style=discord.ButtonStyle.primary, emoji=COOK_EMOJI
    )
    async def cook(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.show_craft_surface(interaction, self.player, "cook")

    @discord.ui.button(
        label=BREW_TITLE, style=discord.ButtonStyle.primary, emoji=BREW_EMOJI
    )
    async def brew(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.show_craft_surface(interaction, self.player, "brew")


class CraftSurfaceView(_AuthorOnly):
    """One workstation: a select of its UNLOCKED recipes + Return. Locked
    recipes appear in the embed only, so the select never crowds. Past
    CRAFT_SURFACE_PAGE_SIZE recipes the embed paginates: ◀ ▶ flip between
    the pre-built pages in place (no DB round-trip); the select always
    carries every unlocked recipe regardless of the visible page."""

    def __init__(
        self,
        cog: "LegionCog",
        author_id: int,
        player: Player,
        surface: str,
        craftable: list[Recipe],
        embeds: list[discord.Embed] | None = None,
    ):
        super().__init__(author_id=author_id)
        self.cog = cog
        self.player = player
        self.surface = surface
        self.embeds = embeds or []
        self.page = 0
        if len(self.embeds) > 1:
            prev_b = discord.ui.Button(
                label=ARROW_LEFT_EMOJI,
                style=discord.ButtonStyle.secondary,
                row=1,
                disabled=True,
            )
            next_b = discord.ui.Button(
                label=ARROW_RIGHT_EMOJI,
                style=discord.ButtonStyle.secondary,
                row=1,
            )

            async def flip(interaction: discord.Interaction, delta: int) -> None:
                self.page = max(0, min(len(self.embeds) - 1, self.page + delta))
                prev_b.disabled = self.page == 0
                next_b.disabled = self.page == len(self.embeds) - 1
                await interaction.response.edit_message(
                    embed=self.embeds[self.page], view=self
                )

            prev_b.callback = lambda i: flip(i, -1)
            next_b.callback = lambda i: flip(i, +1)
            self.add_item(prev_b)
            self.add_item(next_b)
        if craftable:
            options = [
                discord.SelectOption(label=r.name, value=str(r.id))
                for r in craftable[:25]
            ]
            select = discord.ui.Select(placeholder=CRAFT_PICK, options=options)

            async def callback(interaction: discord.Interaction) -> None:
                await self.cog.show_recipe_detail(
                    interaction, self.player, int(select.values[0])
                )

            select.callback = callback
            self.add_item(select)

    @discord.ui.button(label=RETURN_TITLE, style=discord.ButtonStyle.secondary, row=2)
    async def back(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.show_craft_home(interaction, self.player, edit=True)


class RecipeDetailView(_AuthorOnly):
    """Craft layer 3: one recipe in full. Craft (disabled when unaffordable)
    -> ephemeral confirm; Return -> the workstation. Cook/brew also get batch
    buttons: xSTEP and x(as many as the bag covers). Forge upgrades add a select
    for WHICH copy to consume, and Craft waits for that choice."""

    def __init__(
        self,
        cog: "LegionCog",
        author_id: int,
        player: Player,
        surface: str,
        recipe_id: int,
        times: int,  # crafts the bag covers; 0 = can't craft
        bases: list[PlayerWeapon] | None = None,  # None = consumes no weapon
    ):
        super().__init__(author_id=author_id)
        self.cog = cog
        self.player = player
        self.surface = surface
        self.recipe_id = recipe_id
        self.base_id: int | None = None
        self.craft_button.disabled = times < 1 or bases is not None
        if bases:
            self.add_item(self._base_select(bases, times))
        if surface != "forge":
            self.add_item(self._batch_button(CRAFT_BATCH_STEP, times))
            if times > 1 and times != CRAFT_BATCH_STEP:
                self.add_item(self._batch_button(times, times))

    def _base_select(self, bases: list[PlayerWeapon], times: int) -> discord.ui.Select:
        select = discord.ui.Select(
            placeholder=CRAFT_BASE_PICK,
            row=2,
            options=[
                discord.SelectOption(
                    label=render.weapon_display(w, plain=True),
                    value=str(w.id),
                    description=INVENTORY_POTENTIAL.format(
                        pct=mutation_average(w.mutations)
                    ),
                )
                for w in bases[:25]
            ],
        )

        async def callback(interaction: discord.Interaction) -> None:
            self.base_id = int(select.values[0])
            for option in select.options:  # keep the choice visible
                option.default = option.value == select.values[0]
            self.craft_button.disabled = times < 1
            await interaction.response.edit_message(view=self)

        select.callback = callback
        return select

    def _batch_button(self, count: int, times: int) -> discord.ui.Button:
        button = discord.ui.Button(
            label=CRAFT_BATCH_LABEL.format(count=count),
            style=discord.ButtonStyle.success,
            disabled=times < count,
            row=0,
        )

        async def callback(interaction: discord.Interaction) -> None:
            await self.cog.confirm_craft(
                interaction, self.player, self.recipe_id, count
            )

        button.callback = callback
        return button

    @discord.ui.button(label=CRAFT_ACTION, style=discord.ButtonStyle.success, row=0)
    async def craft_button(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.confirm_craft(
            interaction, self.player, self.recipe_id, base_id=self.base_id
        )

    @discord.ui.button(label=RETURN_TITLE, style=discord.ButtonStyle.secondary, row=1)
    async def back(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.show_craft_surface(interaction, self.player, self.surface)


class CraftConfirmView(_AuthorOnly):
    """The ephemeral are-you-sure. Yes runs the craft (with the dot-count
    quality tell animation); Cancel closes."""

    def __init__(
        self,
        cog: "LegionCog",
        author_id: int,
        player: Player,
        recipe_id: int,
        count: int = 1,
        base_id: int | None = None,
    ):
        super().__init__(author_id=author_id, timeout=60)
        self.cog = cog
        self.player = player
        self.recipe_id = recipe_id
        self.count = count
        self.base_id = base_id

    @discord.ui.button(label=CONFIRM_TITLE, style=discord.ButtonStyle.success)
    async def yes(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.do_craft(
            interaction, self.player, self.recipe_id, self.count, self.base_id
        )

    @discord.ui.button(label=CANCEL_TITLE, style=discord.ButtonStyle.secondary)
    async def cancel(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await interaction.response.edit_message(
            content=CRAFT_CANCELLED, embed=None, view=None
        )


class DismantleConfirmView(_AuthorOnly):
    """The ephemeral are-you-sure before dismantling. Yes destroys the weapon
    (rolling salvage); Cancel closes."""

    def __init__(self, cog: "LegionCog", author_id: int, player: Player, pw_id: int):
        super().__init__(author_id=author_id, timeout=60)
        self.cog = cog
        self.player = player
        self.pw_id = pw_id

    @discord.ui.button(label=CONFIRM_TITLE, style=discord.ButtonStyle.danger)
    async def yes(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.cog.do_dismantle(interaction, self.player, self.pw_id)

    @discord.ui.button(label=CANCEL_TITLE, style=discord.ButtonStyle.secondary)
    async def cancel(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await interaction.response.edit_message(
            content=INVENTORY_DISMANTLE_CANCELLED, embed=None, view=None
        )


class CaptchaView(_AuthorOnly):
    """Anti-script button test: click the number named in the prompt. A correct
    click continues to the ground list; a wrong one soft-locks the player."""

    def __init__(
        self,
        cog: "LegionCog",
        author_id: int,
        player: Player,
        answer: int,
        choices: list[int],
    ):
        super().__init__(author_id=author_id, timeout=CAPTCHA_TIMEOUT_SECONDS)
        self.cog = cog
        self.player = player
        self.answer = answer
        for choice in choices:
            button = discord.ui.Button(
                label=str(choice), style=discord.ButtonStyle.secondary
            )

            async def cb(interaction: discord.Interaction, value: int = choice) -> None:
                if value == self.answer:
                    await self.cog.captcha_passed(interaction, self.player)
                else:
                    await self.cog.captcha_failed(interaction, self.player)

            button.callback = cb
            self.add_item(button)
