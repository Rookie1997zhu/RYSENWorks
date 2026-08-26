from django.contrib import admin

from apps.inventory.models import StockItem, StockMovement

admin.site.register(StockItem)
admin.site.register(StockMovement)
