from django.contrib import admin

from apps.orders.models import (
    Order,
    PurchasePoExtract,
    PurchasePoLine,
    PurchaseSamplePriceLine,
    PurchaseSamplePriceSheet,
    StageAttachment,
    StageComment,
)


class PurchasePoLineInline(admin.TabularInline):
    model = PurchasePoLine
    extra = 0


@admin.register(PurchasePoExtract)
class PurchasePoExtractAdmin(admin.ModelAdmin):
    list_display = ("id", "order", "po_no", "supplier_name", "status", "created_at")
    list_filter = ("status",)
    inlines = [PurchasePoLineInline]


class PurchaseSamplePriceLineInline(admin.TabularInline):
    model = PurchaseSamplePriceLine
    extra = 0


@admin.register(PurchaseSamplePriceSheet)
class PurchaseSamplePriceSheetAdmin(admin.ModelAdmin):
    list_display = ("id", "order", "supplier_name", "currency", "updated_at")
    inlines = [PurchaseSamplePriceLineInline]


admin.site.register(Order)
admin.site.register(StageAttachment)
admin.site.register(StageComment)
