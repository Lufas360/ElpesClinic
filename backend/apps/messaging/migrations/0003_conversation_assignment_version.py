from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("messaging", "0002_message_safety_state")]

    operations = [
        migrations.AddField(
            model_name="conversation",
            name="assignment_version",
            field=models.PositiveBigIntegerField(default=1),
        ),
    ]
