from tortoise import migrations
from tortoise.migrations import operations as ops


class Migration(migrations.Migration):
    """Convert stat_bonus_type values renamed by the elemental damage rework.

    burn_res became fire_res and freeze_res became cold_res in StatBonusType,
    but rows seeded before that kept the old strings. Reading such a row
    raises ValueError, which also blocks `admin patch` from repairing it
    (update_or_create loads the row first). Plain SQL on purpose: the ORM
    cannot load these rows. Safe to run when there is nothing to convert.
    """

    dependencies = [("legion", "0010_add_weapon_reinforce")]

    operations = [
        ops.RunSQL(
            [
                f"UPDATE {table} SET stat_bonus_type = '{new}' "
                f"WHERE stat_bonus_type = '{old}'"
                for table in ("passive_skills", "materials")
                for old, new in (("burn_res", "fire_res"), ("freeze_res", "cold_res"))
            ],
            # Nothing to undo: the old strings are invalid in current code.
            reverse_sql=ops.RunSQL.noop,
        ),
    ]
