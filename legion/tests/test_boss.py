"""Legion boss rules that don't need a DB.

Run from the repo root: ``pytest maki/cogs/legion/tests/``
"""

import copy
import random
from datetime import date, datetime, timezone

from maki.cogs.legion.constants import BOSS_MAX_TICKS, SIM_MAX_TICKS
from maki.cogs.legion.content import PATCH
from maki.cogs.legion.seeds import validate_patch
from maki.cogs.legion.simulation import (
    DoT,
    MobState,
    PlayerState,
    _stats_of,
    make_boss,
    run_simulation,
)
from maki.cogs.legion.utils import week_start


def _boss(pool=100_000, **kw):
    mob = MobState(
        name="boss", max_hp=1000, current_hp=1000, atk=1, def_=0, speed=5, **kw
    )
    return make_boss(mob, pool // 2, pool)


def _player():
    return PlayerState(
        name="p", max_hp=10**6, current_hp=10**6, atk=10, def_=0, speed=10
    )


def test_percent_effects_use_body_hp_not_the_pool():
    boss = _boss()
    seen = _stats_of(_player(), boss)["target"]
    assert (seen.max_health, seen.health) == (1000, 500)
    boss.dots.append(DoT(0, 1, _player(), label="poison", pct_max_hp=0.01))
    run_simulation([_player()], [boss], random.Random(1), max_ticks=20)
    # One 1% poison proc of 1000 plus one or two basic hits of 10.
    assert 10 <= 50_000 - boss.current_hp <= 30


def test_slow_boss_reaches_its_round_limit_only_with_the_boss_tick_cap():
    short = run_simulation([_player()], [_boss(rounds_limit=50)], random.Random(1))
    full = run_simulation(
        [_player()], [_boss(rounds_limit=50)], random.Random(1), BOSS_MAX_TICKS
    )
    assert short.ticks == SIM_MAX_TICKS and not short.rounded_out
    assert full.rounds == 50 and full.rounded_out


def test_week_starts_on_monday():
    assert week_start(datetime(2027, 1, 3, 23, 59, tzinfo=timezone.utc)) == date(2026, 12, 28)
    assert week_start(datetime(2027, 1, 4, tzinfo=timezone.utc)) == date(2027, 1, 4)


def test_boss_ground_rejects_packs():
    patch = copy.deepcopy(PATCH)
    altar = next(g for g in patch["grounds"] if g.get("boss_hp"))
    altar["pool"] = [{"mobs": ["slime", "slime"], "weight": 1}]
    assert any("fights alone" in e for e in validate_patch(patch))
