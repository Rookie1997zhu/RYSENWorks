from django.contrib import admin

from apps.proformas.models import ProformaImage, ProformaInvoice, ProformaInvoiceItem


class ProformaInvoiceItemInline(admin.TabularInline):
    model = ProformaInvoiceItem
    extra = 0


@admin.register(ProformaInvoice)
class ProformaInvoiceAdmin(admin.ModelAdmin):
    list_display = ("id", "pi_no", "order", "status", "generation_status", "created_at")
    inlines = [ProformaInvoiceItemInline]


@admin.register(ProformaImage)
class ProformaImageAdmin(admin.ModelAdmin):
    list_display = ("id", "proforma", "width", "height", "created_at")
