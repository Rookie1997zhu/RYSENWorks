from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("notifications", "0003_alter_notification_event_type"),
    ]

    operations = [
        migrations.AddIndex(
            model_name="notification",
            index=models.Index(fields=["-created_at"], name="notif_created_desc"),
        ),
        migrations.AddIndex(
            model_name="notification",
            index=models.Index(fields=["order", "actor"], name="notif_order_actor"),
        ),
        migrations.AddIndex(
            model_name="notificationread",
            index=models.Index(fields=["user", "notification"], name="notifread_user_notif"),
        ),
    ]
