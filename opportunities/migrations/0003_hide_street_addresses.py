"""C-08: care posts are shown to every caregiver, but some were saved with
the owner's street address. Replace those with the owner's neighborhood
(or "New York City" if the owner hasn't set one); posts saved with a
neighborhood, borough or ZIP code are left as they are."""

import re

from django.db import migrations

HOUSE_NUMBER = re.compile(r"^\s*\d+(?:-\d+)?\b")
ZIP_CODE = re.compile(r"^\s*\d{5}\s*$")


def hide_street_addresses(apps, schema_editor):
    CareOpportunity = apps.get_model("opportunities", "CareOpportunity")
    AccountProfile = apps.get_model("accounts", "AccountProfile")
    for post in CareOpportunity.objects.all():
        if not HOUSE_NUMBER.match(post.location) or ZIP_CODE.match(post.location):
            continue
        profile = AccountProfile.objects.filter(user_id=post.owner_id).first()
        post.location = (profile.neighborhood if profile else "") or "New York City"
        post.save(update_fields=["location"])


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0008_cache_table"),
        ("opportunities", "0002_careopportunityinterest"),
    ]

    operations = [
        migrations.RunPython(hide_street_addresses, migrations.RunPython.noop),
    ]
