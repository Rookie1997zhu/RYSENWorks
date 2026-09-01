from django.contrib import admin

from apps.logistics.models import CompanyProfile, FreightRate, Shipment, ShipmentItem


@admin.register(CompanyProfile)
class CompanyProfileAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "contact", "phone")


@admin.register(FreightRate)
class FreightRateAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "transport_mode",
        "payment_type",
        "weight_from",
        "weight_to",
        "amount",
        "currency",
    )
    list_filter = ("transport_mode", "payment_type", "currency")


class ShipmentItemInline(admin.TabularInline):
    model = ShipmentItem
    extra = 0


@admin.register(Shipment)
class ShipmentAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "order",
        "transport_mode",
        "payment_type",
        "invoice_no",
        "generation_status",
        "freight_amount",
        "freight_currency",
    )
    list_filter = ("transport_mode", "payment_type", "generation_status")
    inlines = [ShipmentItemInline]
