from django.db import migrations

import apps.core.crypto


class Migration(migrations.Migration):
    dependencies = [("messaging", "0003_conversation_assignment_version")]

    operations = [
        migrations.AddField(
            model_name="message",
            name="template_payload",
            field=apps.core.crypto.EncryptedJSONField(blank=True, null=True),
        ),
    ]
