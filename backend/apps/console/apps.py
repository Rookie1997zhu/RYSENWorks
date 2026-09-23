from django.apps import AppConfig


class ConsoleConfig(AppConfig):
    """Admin console API aggregation; owns no models."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.console"
    label = "console"
