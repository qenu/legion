"""Unit tests for the battle log text file.

Run from the repo root: ``pytest maki/cogs/legion/tests/``
"""

import asyncio
import random
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord

from maki.cogs.legion import strings
from maki.cogs.legion.constants import EffectType
from maki.cogs.legion.render import _round_lines, combat_log_bytes, combat_log_text
from maki.cogs.legion.simulation import (
    CombatEvent,
    LoadedSkill,
    MobState,
    PlayerState,
    make_duelist,
    run_duel,
    run_simulation,
)
from maki.cogs.legion.views import ResultView


def _skill(id_, name, effect, formula):
    skill = SimpleNamespace(id=id_, name=name, effect_type=effect)
    return LoadedSkill(skill=skill, cooldown=0, formula=formula)


def _hero(name="小明", **kw):
    stats = dict(max_hp=100, current_hp=100, atk=12, def_=2, speed=20) | kw
    return PlayerState(name=name, **stats)


def _mob(name="骷髏", rounds_limit=10, **kw):
    stats = dict(max_hp=80, current_hp=80, atk=15, def_=2, speed=15) | kw
    return MobState(name=name, rounds_limit=rounds_limit, **stats)


def test_moves_of_one_turn_share_a_line():
    hit = dict(tick=1, round=1, actor="a", target="b", kind="skill")
    lines = _round_lines(
        [
            CombatEvent(**hit, value=27, detail="斬擊"),
            CombatEvent(**hit, value=8, detail="震攝", absorbed=5),
            CombatEvent(tick=2, round=1, actor="b", target="a", kind="attack", value=3),
        ]
    )
    assert lines == ["a → b：斬擊 27、震攝 8（護盾吸收 5）", "b → a：攻擊 3"]


def test_dot_damage_is_summed_per_victim_flavor_and_source():
    def dot(actor, kind, value, source):
        return CombatEvent(
            tick=1, round=1, actor=actor, kind=kind, value=value, source=source
        )

    lines = _round_lines(
        [
            dot("mob", "poison_tick", 5, "a"),
            dot("mob", "poison_effect", 2, "a"),
            dot("mob", "poison_tick", 4, "b"),
            dot("mob", "bleed_tick", 7, "a"),
            CombatEvent(tick=1, round=1, actor="mob", kind="freeze_effect"),
        ]
    )
    assert lines == [
        "mob 受到 7 點中毒傷害（來自 a）",
        "mob 受到 4 點中毒傷害（來自 b）",
        "mob 受到 7 點流血傷害（來自 a）",
        "mob 遭到冰凍，無法行動！",
    ]


def test_every_event_kind_renders():
    for kind in (*strings.COMBAT_LOG_STATUS, *strings.COMBAT_LOG_NOTES,
                 "attack", "skill", "heal", "shield_applied"):
        event = CombatEvent(1, 1, "a", kind, target="b", value=1, detail="x")
        (line,) = _round_lines([event])
        assert "a" in line


def test_log_tracks_hp_statuses_and_twins():
    hero = _hero(
        skills=[
            _skill(1, "毒咬", EffectType.POISON, "3"),
            _skill(2, "石盾", EffectType.SHIELD, "10"),
        ]
    )
    mobs = [_mob(), _mob()]
    result = run_simulation([hero], mobs, rng=random.Random(1))
    assert [m.name for m in mobs] == ["骷髏 A", "骷髏 B"]
    text = combat_log_text(result, "對抗 **骷髏**")
    assert "**" not in text
    assert "中毒" in text and "護盾吸收" in text and "（來自 小明）" in text
    # HP in the last snapshot is the HP the fight ended with
    last = result.snapshots[result.rounds_fought]
    assert last["小明"].hp == max(0, hero.current_hp)
    # damage sources add up to the damage dealt
    dealt = sum(e.value for e in result.events if e.source == "小明")
    assert dealt == hero.damage_dealt


def test_rounds_fought_matches_the_log():
    timed_out = run_simulation(
        [_hero(atk=0, max_hp=9999, current_hp=9999)], [_mob(rounds_limit=3)]
    )
    assert timed_out.rounded_out and timed_out.rounds_fought == 3
    lost = run_simulation([_hero(current_hp=1, atk=0)], [_mob()])
    assert not lost.won and lost.rounds_fought == 1
    for seed in range(20):
        result = run_simulation([_hero()], [_mob()], rng=random.Random(seed))
        assert result.rounds_fought == max(e.round for e in result.events)


def test_duel_log():
    result = run_duel(
        make_duelist(_hero("甲")), make_duelist(_hero("乙", atk=20)), random.Random(2)
    )
    text = combat_log_text(result, "甲 vs 乙")
    assert strings.COMBAT_LOG_FIGHTERS in text and "0% 陣亡" in text
    assert combat_log_bytes(result, "甲 vs 乙").decode("utf-8-sig") == text


def _result_view(pages):
    embeds = []
    for page in range(pages):
        embed = discord.Embed(title=f"t{page}", description="d", color=1)
        embed.set_author(name="a").set_footer(text="x\ny")
        for i in range(3):
            embed.add_field(name=f"p{i}", value="```\nv\n```", inline=False)
        embeds.append(embed)
    return ResultView(embeds, b"log", {1: "mine"})


def _walk(components):
    for c in components:
        yield c
        yield from _walk(c.get("components", []))


def test_result_view_puts_the_log_last():
    async def check():
        single = _result_view(1).to_components()
        assert [c["type"] for c in single] == [17]  # container, no buttons
        file = single[0]["components"][-1]
        assert file["file"]["url"] == f"attachment://{strings.COMBAT_LOG_FILENAME}"

        view = _result_view(2)
        assert [f.filename for f in view.files()] == [strings.COMBAT_LOG_FILENAME]
        press = SimpleNamespace(response=SimpleNamespace(edit_message=AsyncMock()))
        await view._turn(press, 1)
        kwargs = press.response.edit_message.call_args.kwargs
        assert view.page == 1 and len(kwargs["attachments"]) == 1
        assert "t1" in view.to_components()[0]["components"][0]["content"]

        view.message = SimpleNamespace(edit=AsyncMock())
        await view.on_timeout()
        assert len(view.to_components()) == 1  # buttons gone, result stays

        view.drop_log()
        assert view.files() == []
        assert not [c for c in _walk(view.to_components()) if c["type"] == 13]

    asyncio.run(check())
