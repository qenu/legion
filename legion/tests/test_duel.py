"""Duel engine: fairness rules and edge cases. Pure, no DB."""

import random
from datetime import date, datetime, timezone
from types import SimpleNamespace

from maki.cogs.legion.calculator import carried_rating, rating_change
from maki.cogs.legion.constants import (
    DUEL_FORM_RANGE,
    DUEL_HP_MULTIPLIER,
    DUEL_ROUNDS,
    EffectType,
)
from maki.cogs.legion.simulation import (
    DoT,
    LoadedSkill,
    PlayerState,
    fight_duel,
    make_duelist,
    run_duel,
)
from maki.cogs.legion.utils import add_months, month_start, months_between


def _duelist(name="a", hp=100, atk=20, def_=5, speed=10, skills=()):
    return make_duelist(
        PlayerState(
            name=name, max_hp=hp, current_hp=1, atk=atk, def_=def_, speed=speed,
            skills=list(skills),
        )
    )


def _wins(make_a, make_b, n=200):
    rng = random.Random(3)
    results = [fight_duel(make_a(), make_b(), rng).winner for _ in range(n)]
    return results.count(0) / n


def test_duelists_start_at_full_multiplied_hp():
    d = _duelist()
    assert d.current_hp == d.max_hp == 100 * DUEL_HP_MULTIPLIER
    assert d.formula_max_hp == 100


def test_equal_fighters_are_even_and_stronger_ones_are_favoured_not_certain():
    even = _wins(_duelist, lambda: _duelist("b"))
    assert 0.35 < even < 0.65
    better = _wins(lambda: _duelist(atk=30, hp=130), lambda: _duelist("b"))
    assert 0.55 < better < 0.98


def test_forms_stay_in_range_and_same_seed_repeats():
    a = fight_duel(_duelist(), _duelist("b"), random.Random(9))
    b = fight_duel(_duelist(), _duelist("b"), random.Random(9))
    assert a.forms == b.forms and a.winner == b.winner and a.events == b.events
    assert all(DUEL_FORM_RANGE[0] <= f <= DUEL_FORM_RANGE[1] for f in a.forms)


def test_stun_cannot_lock_the_target():
    stun = LoadedSkill(
        SimpleNamespace(id=1, name="s", effect_type=EffectType.STUN), 0, "1"
    )
    a = _duelist(atk=1, skills=[stun])
    b = _duelist("b", atk=1)
    result = run_duel(a, b, random.Random(1))
    kinds = [e.kind for e in result.events if e.actor == "b"]
    assert "stun_resisted" in kinds
    assert kinds.count("attack") >= DUEL_ROUNDS // 3


def test_time_limit_goes_to_higher_hp_share_and_exact_tie_is_a_draw():
    a, b = _duelist(atk=1), _duelist("b", atk=1)
    a.speed = b.speed = 1
    b.current_hp -= 50
    result = run_duel(a, b, random.Random(1))
    assert result.timed_out and result.winner == 0 and result.rounds == DUEL_ROUNDS
    c, d = _duelist(speed=0), _duelist("d", speed=0)
    assert run_duel(c, d, random.Random(1)).winner is None


def test_double_knockout_is_a_draw():
    a, b = _duelist(speed=0), _duelist("b", speed=0)
    a.dots.append(DoT(10**6, 1, b))
    b.dots.append(DoT(10**6, 1, a))
    result = run_duel(a, b, random.Random(1))
    assert not a.alive and not b.alive and result.winner is None


def test_rating_pays_more_for_beating_stronger_players():
    assert (rating_change(1000, 1000, 1), rating_change(1000, 1000, 0)) == (16, -16)
    assert (rating_change(1000, 1200, 1), rating_change(1000, 1200, 0)) == (24, -8)
    assert (rating_change(1200, 1000, 1), rating_change(1200, 1000, 0)) == (8, -24)
    assert rating_change(1000, 1000, 0.5) == 0


def test_scores_move_halfway_back_each_season():
    assert carried_rating(1200, 0) == 1200
    assert carried_rating(1200, 1) == 1100
    assert carried_rating(800, 2) == 950


def test_seasons_are_utc_months_across_new_year():
    season = month_start(datetime(2026, 12, 31, 23, 59, tzinfo=timezone.utc))
    assert season == date(2026, 12, 1)
    assert add_months(season, 1) == date(2027, 1, 1)
    assert add_months(date(2027, 1, 1), -1) == season
    assert months_between(season, date(2027, 2, 1)) == 2
