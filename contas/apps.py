from django.apps import AppConfig


class ContasConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'contas'
    verbose_name = '\u00c1rea de membros'

    def ready(self):
        from . import signals  # noqa: F401
