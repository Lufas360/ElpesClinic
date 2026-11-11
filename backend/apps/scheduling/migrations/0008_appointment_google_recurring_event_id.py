from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("scheduling", "0007_remove_appointment_appointment_personal_google_event_once_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="appointment",
            name="google_recurring_event_id",
            field=models.CharField(blank=True, max_length=255, null=True),
        ),
    ]
