from tortoise import migrations
from tortoise.migrations import operations as ops
from tortoise import fields


class Migration(migrations.Migration):
    """Weapon reinforcement level. Existing weapons start at +0."""

    dependencies = [("legion", "0009_add_recipe_base_weapon")]

    operations = [
        ops.AddField(
            "PlayerWeapon",
            "reinforce",
            fields.IntField(default=0, db_default=0),
        ),
    ]
