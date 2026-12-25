import django.db.models.deletion
from django.db import migrations, models


def find_first_requests(apps, schema_editor):
    """Until now every request made a contact of its own, and only a merge gives someone two. After
    a merge nobody can tell any more whose came first, so those people stay without."""
    Contact = apps.get_model("contacts", "Contact")
    LeadSubmission = apps.get_model("campaigns", "LeadSubmission")
    theirs = LeadSubmission.objects.filter(contact=models.OuterRef("pk")).values("pk")[:1]
    Contact.objects.filter(merged_from=None).update(first_request=models.Subquery(theirs))


class Migration(migrations.Migration):

    dependencies = [
        ("campaigns", "0002_ad_campaign_requests"),
        ("contacts", "0006_duplicate_kept"),
    ]

    operations = [
        migrations.AddField(
            model_name="contact",
            name="first_request",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="campaigns.leadsubmission",
            ),
        ),
        migrations.RunPython(find_first_requests, migrations.RunPython.noop, elidable=True),
    ]
