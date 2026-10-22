from django.conf import settings


class HsVectorRouter:
    app_label = "hs_vectors"

    def db_for_read(self, model, **hints):
        if model._meta.app_label == self.app_label and self._enabled():
            return "hs_vector"
        return None

    def db_for_write(self, model, **hints):
        if model._meta.app_label == self.app_label and self._enabled():
            return "hs_vector"
        return None

    def allow_relation(self, obj1, obj2, **hints):
        labels = {obj1._meta.app_label, obj2._meta.app_label}
        if self.app_label in labels:
            return labels == {self.app_label}
        return None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        if app_label == self.app_label:
            return db == "hs_vector" and self._enabled()
        if db == "hs_vector":
            return False
        return None

    def _enabled(self):
        return "hs_vector" in settings.DATABASES
