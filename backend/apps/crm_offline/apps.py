from django.apps import AppConfig


class CrmOfflineConfig(AppConfig):
    name = "apps.crm_offline"

    def ready(self):
        from . import signals  # noqa: F401
