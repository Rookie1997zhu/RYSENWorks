from django.contrib import admin

from apps.ordersheets.models import Ordersheet, OrdersheetImage, OrdersheetItem


class OrdersheetItemInline(admin.TabularInline):
    model = OrdersheetItem
    extra = 0


@admin.register(Ordersheet)
class OrdersheetAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "order",
        "customer_display",
        "status",
        "generation_status",
        "created_at",
    )
    inlines = [OrdersheetItemInline]


@admin.register(OrdersheetImage)
class OrdersheetImageAdmin(admin.ModelAdmin):
    list_display = ("id", "ordersheet", "width", "height", "created_at")
