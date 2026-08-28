from django.conf import settings
from django.db import models


class CalendarHoliday(models.Model):
    class DayType(models.TextChoices):
        OFF = "off", "休息日"
        WORKDAY = "workday", "调休上班"

    class Source(models.TextChoices):
        AUTO = "auto", "自动同步"
        MANUAL = "manual", "手动录入"

    date = models.DateField(db_index=True)
    name = models.CharField(max_length=100)
    day_type = models.CharField(max_length=20, choices=DayType.choices)
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.AUTO)
    source_key = models.CharField(max_length=64, blank=True, default="")
    is_hidden = models.BooleanField(default=False)
    is_admin_override = models.BooleanField(default=False)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="calendar_holidays_updated",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date", "id"]
        constraints = [
            models.UniqueConstraint(fields=["date"], name="uniq_calendar_holiday_date"),
        ]

    def __str__(self):
        return f"{self.date} {self.name} ({self.day_type})"


class HolidaySyncState(models.Model):
    year = models.PositiveIntegerField(unique=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)
    last_success_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True, default="")
    source_url = models.URLField(max_length=500, blank=True, default="")

    class Meta:
        ordering = ["-year"]

    def __str__(self):
        return f"HolidaySyncState {self.year}"
