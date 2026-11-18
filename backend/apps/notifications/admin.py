from django.contrib import admin

from apps.notifications.models import AppPushDevice, Notification, NotificationRead, WechatSubscribeGrant


admin.site.register(Notification)
admin.site.register(NotificationRead)


@admin.register(WechatSubscribeGrant)
class WechatSubscribeGrantAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "template_key", "remaining", "updated_at")
    list_filter = ("template_key",)
    search_fields = ("user__username",)


@admin.register(AppPushDevice)
class AppPushDeviceAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "platform", "client_id", "is_active", "app_version", "updated_at")
    list_filter = ("platform", "is_active")
    search_fields = ("user__username", "client_id")
