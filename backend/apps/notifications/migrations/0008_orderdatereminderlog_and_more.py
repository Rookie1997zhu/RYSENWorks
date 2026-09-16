# Generated manually for delivery/milestone reminders

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("notifications", "0007_notification_event_type_reply"),
        ("orders", "0015_ordermilestone"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterField(
            model_name="notification",
            name="actor",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="acted_notifications",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterField(
            model_name="notification",
            name="event_type",
            field=models.CharField(
                choices=[
                    ("comment", "留言"),
                    ("upload", "上传附件"),
                    ("advance", "推进阶段"),
                    ("rollback", "回档"),
                    ("mention", "提及"),
                    ("reply", "回复"),
                    ("delivery_due", "交期临近"),
                    ("milestone_due", "节点临近"),
                ],
                max_length=20,
            ),
        ),
        migrations.CreateModel(
            name="OrderDateReminderLog",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "kind",
                    models.CharField(
                        choices=[("delivery", "交期"), ("milestone", "节点")],
                        max_length=20,
                    ),
                ),
                ("target_date", models.DateField()),
                (
                    "offset_days",
                    models.IntegerField(help_text="正数=提前天数，0=当天，负数=逾期天数"),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "milestone",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="date_reminder_logs",
                        to="orders.ordermilestone",
                    ),
                ),
                (
                    "notification",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="date_reminder_logs",
                        to="notifications.notification",
                    ),
                ),
                (
                    "order",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="date_reminder_logs",
                        to="orders.order",
                    ),
                ),
            ],
        ),
        migrations.AddIndex(
            model_name="orderdatereminderlog",
            index=models.Index(fields=["order", "target_date"], name="ord_date_rem_order_tgt"),
        ),
        migrations.AddConstraint(
            model_name="orderdatereminderlog",
            constraint=models.UniqueConstraint(
                fields=("order", "milestone", "kind", "target_date", "offset_days"),
                name="uniq_order_date_reminder",
                nulls_distinct=False,
            ),
        ),
    ]
