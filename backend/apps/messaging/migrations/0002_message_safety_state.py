from django.db import migrations, models


def preserve_unknown_on_reverse(apps, schema_editor):
    """Old readers still see pending work; retain an explicit nonretryable ambiguity marker."""
    messages = apps.get_model("messaging", "Message").objects.using(schema_editor.connection.alias)
    messages.filter(state="UNKNOWN").update(state="PENDING", error_code="dispatch_outcome_unknown")


class Migration(migrations.Migration):
    dependencies = [("messaging", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="conversation",
            name="unread_revision",
            field=models.PositiveBigIntegerField(default=0),
        ),
        migrations.AlterField(
            model_name="message",
            name="state",
            field=models.CharField(
                choices=[
                    ("RECEIVED", "Recebida"),
                    ("PENDING", "A enviar"),
                    ("UNKNOWN", "Resultado desconhecido"),
                    ("SENT", "Enviada"),
                    ("DELIVERED", "Entregue"),
                    ("READ", "Lida"),
                    ("FAILED", "Falhou"),
                ],
                max_length=10,
            ),
        ),
        migrations.RunPython(migrations.RunPython.noop, preserve_unknown_on_reverse),
    ]
