from tortoise import migrations
from tortoise.migrations import operations as ops
from tortoise import fields


class Migration(migrations.Migration):
    """Gather-mastery gates and empty rolls. Both columns carry a db_default
    of 0, so existing rows keep today's behavior until the content patch
    lands."""

    dependencies = [("legion", "0007_widen_enum_columns")]

    operations = [
        ops.AddField(
            "SiteYield",
            "mastery_level_required",
            fields.IntField(default=0, db_default=0),
        ),
        ops.AddField(
            "GatherSite",
            "empty_weight",
            fields.IntField(default=0, db_default=0),
        ),
    ]
