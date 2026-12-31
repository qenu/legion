"""Equipment mixin: the equipment screen (expedition and duel loadouts) and the
weapon list behind it."""

import discord

from maki.cogs.legion import render
from maki.cogs.legion.constants import ContentStatus, WeaponSlot
from maki.cogs.legion.mixins.base import LegionCogBase
from maki.cogs.legion.model.model import (
    Player,
    PlayerWeapon,
    WeaponActiveSkill,
    WeaponMastery,
    WeaponPassiveSkill,
)
from maki.cogs.legion.simulation import (
    build_player_state,
    gear_stats,
    loadout_weapon,
)
from maki.cogs.legion.views import EquipmentView, WeaponListView


class EquipmentMixin(LegionCogBase):
    async def _weapon_skills(
        self, player: Player, pw: PlayerWeapon
    ) -> tuple[list[WeaponActiveSkill], list[WeaponPassiveSkill], int]:
        """``(actives, passives, the player's mastery level)`` for one weapon."""
        actives = (
            await WeaponActiveSkill.filter(
                weapon=pw.weapon, active_skill__status=ContentStatus.ENABLED
            )
            .order_by("tier")
            .prefetch_related("active_skill")
        )
        passives = (
            await WeaponPassiveSkill.filter(
                weapon=pw.weapon, passive_skill__status=ContentStatus.ENABLED
            )
            .order_by("tier")
            .prefetch_related("passive_skill")
        )
        mastery = await WeaponMastery.get_or_none(
            player=player, category_id=pw.weapon.category_id
        )
        return actives, passives, mastery.level if mastery else 0

    @staticmethod
    async def _show(
        interaction: discord.Interaction, view: discord.ui.view.BaseView, fresh: bool, **kwargs
    ) -> None:
        """Redraw in place, or open a private message of its own."""
        if fresh:
            view.message = await interaction.followup.send(
                view=view, ephemeral=True, wait=True, **kwargs
            )
        else:
            await LegionCogBase._edit_tracked(interaction, view=view, **kwargs)

    async def show_equipment(
        self,
        interaction: discord.Interaction,
        player: Player,
        duel: bool = False,
        fresh: bool = False,
    ) -> None:
        await self._defer(interaction)
        weapons = await PlayerWeapon.filter(player=player).prefetch_related(
            "weapon__category"
        )
        hands = []
        for slot in (WeaponSlot.MAIN, WeaponSlot.SUB):
            pw = await loadout_weapon(player, slot, duel)
            skills = await self._weapon_skills(player, pw) if pw else ([], [], 0)
            is_main = slot == WeaponSlot.MAIN
            hands.append(
                (
                    slot.value,
                    [w for w in weapons if w.weapon.main_weapon == is_main],
                    render.hand_text(pw, *skills),
                )
            )
        state = await build_player_state(player, timed_buffs=False, duel=duel)
        view = EquipmentView(
            self,
            interaction.user.id,
            player,
            duel,
            hands,
            render.gear_stats_text(gear_stats(state)),
            self.bot.color,
        )
        await self._show(interaction, view, fresh)

    async def press_equip_hand(
        self,
        interaction: discord.Interaction,
        player: Player,
        slot: str,
        pw_id: int | None,
        duel: bool,
    ) -> None:
        """One pick on the equipment screen. ``pw_id`` None = the duel hand
        goes back to following the expedition loadout."""
        await self._defer(interaction)
        # Duel gear is never in use while gathering; expedition gear stays locked.
        if not duel and not await self.ensure_not_afk(interaction, player):
            return
        if pw_id is None:
            if duel:
                await self.inventory.clear_duel_slot(player, WeaponSlot(slot))
        else:
            # Gone (dismantled elsewhere) = just redraw what's really there.
            pw = await PlayerWeapon.get_or_none(id=pw_id)
            if pw is not None:
                await self.inventory.equip(player, pw, duel=duel)
        await self.show_equipment(interaction, player, duel=duel)

    async def show_weapons(
        self, interaction: discord.Interaction, player: Player, fresh: bool = False
    ) -> None:
        """Every owned weapon; the way to 強化 and 拆解."""
        await self._defer(interaction)
        weapons = await PlayerWeapon.filter(player=player).prefetch_related(
            "weapon__category"
        )
        view = WeaponListView(self, interaction.user.id, player, weapons)
        embed = render.inventory_weapons_embed(weapons, self.bot.color)
        if fresh:
            await self._show(interaction, view, True, embed=embed)
        else:
            await self._show(interaction, view, False, content=None, embed=embed)
