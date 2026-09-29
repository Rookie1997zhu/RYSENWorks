from django.apps import AppConfig


class ConsoleConfig(AppConfig):
    """Admin console API, including release jobs executed by the host agent."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.console"
    label = "console"
