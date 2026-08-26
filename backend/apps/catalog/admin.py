from django.contrib import admin

from apps.catalog.models import Customer, Product

admin.site.register(Customer)
admin.site.register(Product)
