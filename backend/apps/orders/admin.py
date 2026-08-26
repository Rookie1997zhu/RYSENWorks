from django.contrib import admin

from apps.orders.models import Order, StageAttachment, StageComment

admin.site.register(Order)
admin.site.register(StageAttachment)
admin.site.register(StageComment)
