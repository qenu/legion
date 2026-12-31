from tortoise import migrations
from tortoise.migrations import operations as ops
from tortoise import fields
from tortoise.fields.base import OnDelete

from maki.cogs.legion.constants import WeaponSlot


def _pk():
    return fields.IntField(generated=True, primary_key=True, unique=True, db_index=True)


def _fk(model: str, column: str, related_name: str, **kwargs):
    kwargs.setdefault("on_delete", OnDelete.CASCADE)
    return fields.ForeignKeyField(
        model,
        source_field=column,
        db_constraint=True,
        to_field="id",
        related_name=related_name,
        **kwargs,
    )


class Migration(migrations.Migration):
    """Player duels: the second loadout, seasonal scores, and the duel log."""

    dependencies = [("legion", "0012_add_legion_boss")]

    operations = [
        ops.AddField(
            "PlayerWeapon",
            "duel_slot",
            fields.CharEnumField(enum_type=WeaponSlot, null=True, max_length=4),
        ),
        ops.CreateModel(
            name="DuelRating",
            fields=[
                ("id", _pk()),
                ("player", _fk("legion.Player", "player_id", "duel_ratings")),
                (
                    "legion",
                    _fk(
                        "legion.Legion",
                        "legion_id",
                        "duel_ratings",
                        null=True,
                        on_delete=OnDelete.SET_NULL,
                    ),
                ),
                ("season", fields.DateField()),
                ("rating", fields.IntField()),
                ("duels", fields.IntField(default=0)),
            ],
            options={
                "table": "duel_ratings",
                "app": "legion",
                "unique_together": (("player", "season"),),
                "pk_attr": "id",
                "table_description": "A player's duel score for one season (a UTC month).",
            },
            bases=["Model"],
        ),
        ops.CreateModel(
            name="Duel",
            fields=[
                ("id", _pk()),
                ("challenger", _fk("legion.Player", "challenger_id", "duels_started")),
                ("defender", _fk("legion.Player", "defender_id", "duels_received")),
                ("won", fields.BooleanField(null=True)),
                ("challenger_change", fields.IntField()),
                ("defender_change", fields.IntField()),
                (
                    "created_at",
                    fields.DatetimeField(auto_now=False, auto_now_add=True),
                ),
            ],
            options={
                "table": "duels",
                "app": "legion",
                "pk_attr": "id",
                "table_description": "One ranked duel. Sparring isn't recorded.",
            },
            bases=["Model"],
        ),
    ]
