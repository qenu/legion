from tortoise import migrations
from tortoise.migrations import operations as ops
from tortoise import fields
from tortoise.fields.base import OnDelete


class Migration(migrations.Migration):
    """Forge upgrades: the weapon a recipe consumes. Null = built from
    materials only, so existing recipes are untouched until the content patch
    lands."""

    dependencies = [("legion", "0008_add_yield_gates")]

    operations = [
        ops.AddField(
            "Recipe",
            "base_weapon",
            fields.ForeignKeyField(
                "legion.Weapon",
                source_field="base_weapon_id",
                null=True,
                db_constraint=True,
                to_field="id",
                related_name="upgrades",
                on_delete=OnDelete.SET_NULL,
            ),
        ),
    ]
