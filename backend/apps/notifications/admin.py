from django.contrib import admin

from apps.notifications.models import Notification, NotificationRead

admin.site.register(Notification)
admin.site.register(NotificationRead)
