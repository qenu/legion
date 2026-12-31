"""Checks on the shipped content.py -- pure data, no DB.

Run from the repo root: ``pytest maki/cogs/legion/tests/``
"""

from maki.cogs.legion.constants import REINFORCE_SHARD_KEY, REINFORCE_STATS
from maki.cogs.legion.content import PATCH
from maki.cogs.legion.seeds import validate_patch


def test_shipped_patch_is_valid():
    assert validate_patch() == []


def test_every_recipe_input_is_obtainable():
    """Each input drops from a mob some ground spawns, is gathered, or is crafted."""
    spawned = {
        key
        for g in PATCH["grounds"]
        if not g.get("boss_hp")  # boss runs drop nothing
        for e in g["pool"]
        for key in ([e["mob"]] if "mob" in e else e["mobs"])
    }
    sources = {
        d["material"]
        for m in PATCH["mobs"]
        if m["key"] in spawned
        for d in m.get("drops", [])
    }
    sources |= {y["material"] for s in PATCH["sites"] for y in s["yields"]}
    sources |= {r["material"] for r in PATCH["recipes"] if "material" in r}
    needed = {i["material"] for r in PATCH["recipes"] for i in r["inputs"]}
    assert needed - sources == set()


def test_crafted_ingredients_are_easier_than_the_dish():
    """A cook/brew chain never needs an ingredient from the other craft, or one
    at a higher level. Same-level inputs are fine but may not form a loop."""
    made = {r["material"]: r for r in PATCH["recipes"] if "material" in r}

    def depth(material, seen=()):
        assert material not in seen, f"recipe loop at {material}"
        recipe = made.get(material)
        if recipe is None:
            return 0
        for i in recipe["inputs"]:
            sub = made.get(i["material"])
            if sub is not None:
                assert sub["skill"] == recipe["skill"]
                assert sub.get("req", 0) <= recipe.get("req", 0)
        return 1 + max(
            depth(i["material"], (*seen, material)) for i in recipe["inputs"]
        )

    assert max(depth(m) for m in made) <= 3


def test_validator_rejects_consumables_that_do_nothing():
    import copy

    bad = copy.deepcopy(PATCH)
    by_key = {m["key"]: m for m in bad["materials"]}
    by_key["tail_soup"]["stat_bonus_type"] = "poison_res"  # food can't resist
    del by_key["fireproof_potion"]["duration"]
    assert len(validate_patch(bad)) == 2


def test_weapon_tree_is_reachable_and_loop_free():
    """Every consumed weapon can itself be forged, back to an entry weapon."""
    base = {r["weapon"]: r.get("base_weapon") for r in PATCH["recipes"] if "weapon" in r}
    for weapon in base:
        seen = []
        while weapon is not None:
            assert weapon in base, f"{weapon} is consumed but can't be forged"
            assert weapon not in seen, f"weapon loop at {weapon}"
            seen.append(weapon)
            weapon = base[weapon]


def test_reinforcement_covers_every_main_hand_category():
    assert REINFORCE_SHARD_KEY in {m["key"] for m in PATCH["materials"]}
    mains = {w["category"] for w in PATCH["weapons"] if w.get("main_weapon", True)}
    assert mains <= set(REINFORCE_STATS)
