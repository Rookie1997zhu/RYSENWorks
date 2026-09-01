from django.contrib import admin

from apps.boms.models import Bom, BomImage, BomItem


class BomItemInline(admin.TabularInline):
    model = BomItem
    extra = 0


class BomImageInline(admin.TabularInline):
    model = BomImage
    extra = 0
    readonly_fields = ("width", "height", "created_at")


@admin.register(Bom)
class BomAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "order",
        "title",
        "version",
        "status",
        "generation_status",
        "updated_at",
    )
    list_filter = ("status", "generation_status")
    inlines = [BomItemInline, BomImageInline]


@admin.register(BomImage)
class BomImageAdmin(admin.ModelAdmin):
    list_display = ("id", "bom", "width", "height", "created_at")


@admin.register(BomItem)
class BomItemAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "bom",
        "line_no",
        "row_type",
        "part_name",
        "quantity",
        "unit_price",
        "amount",
    )
