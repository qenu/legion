from tortoise import migrations
from tortoise.migrations import operations as ops
from tortoise import fields
from tortoise.fields.base import OnDelete


def _pk():
    return fields.IntField(generated=True, primary_key=True, unique=True, db_index=True)


def _fk(model: str, column: str, related_name: str, null: bool = False):
    return fields.ForeignKeyField(
        model,
        source_field=column,
        null=null,
        db_constraint=True,
        to_field="id",
        related_name=related_name,
        on_delete=OnDelete.CASCADE,
    )


class Migration(migrations.Migration):
    """Weekly legion bosses: the boss grounds, one pool per legion per week,
    the runs against it, and who has claimed the kill reward."""

    dependencies = [("legion", "0011_rename_elemental_res")]

    operations = [
        ops.AddField(
            "HuntingGround", "boss_hp", fields.IntField(default=0, db_default=0)
        ),
        ops.CreateModel(
            name="LegionBoss",
            fields=[
                ("id", _pk()),
                ("legion", _fk("legion.Legion", "legion_id", "bosses")),
                ("ground", _fk("legion.HuntingGround", "ground_id", "bosses")),
                ("mob", _fk("legion.Mob", "mob_id", "bosses")),
                ("week", fields.DateField()),
                ("max_hp", fields.IntField()),
                ("hp", fields.IntField()),
                (
                    "killed_at",
                    fields.DatetimeField(null=True, auto_now=False, auto_now_add=False),
                ),
            ],
            options={
                "table": "legion_bosses",
                "app": "legion",
                "unique_together": (("legion", "week"),),
                "pk_attr": "id",
                "table_description": "One legion's boss for one UTC week.",
            },
            bases=["Model"],
        ),
        ops.CreateModel(
            name="BossClaim",
            fields=[
                ("id", _pk()),
                ("boss", _fk("legion.LegionBoss", "boss_id", "claims")),
                ("player", _fk("legion.Player", "player_id", "boss_claims")),
                (
                    "claimed_at",
                    fields.DatetimeField(auto_now=False, auto_now_add=True),
                ),
            ],
            options={
                "table": "boss_claims",
                "app": "legion",
                "unique_together": (("boss", "player"),),
                "pk_attr": "id",
                "table_description": (
                    "A kill reward already handed out: at most one per player per boss."
                ),
            },
            bases=["Model"],
        ),
        ops.AddField(
            "DungeonInstance",
            "boss",
            _fk("legion.LegionBoss", "boss_id", "runs", null=True),
        ),
    ]
