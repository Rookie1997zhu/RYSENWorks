from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from apps.accounts.models import User, WechatBinding


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    fieldsets = DjangoUserAdmin.fieldsets + (("角色", {"fields": ("role",)}),)
    list_display = ("username", "email", "role", "is_staff", "is_active")
    list_filter = ("role", "is_staff", "is_active")


@admin.register(WechatBinding)
class WechatBindingAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "openid", "unionid", "created_at")
    search_fields = ("openid", "unionid", "user__username")
    readonly_fields = ("created_at",)
