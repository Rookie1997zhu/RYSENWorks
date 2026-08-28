from django.http import Http404
from django.shortcuts import get_object_or_404

from apps.common.permissions import isCustomerRole
from apps.orders.models import Order


def getOrderForUser(user, order_id):
    order = get_object_or_404(Order, pk=order_id)
    if isCustomerRole(user) and order.customer_id != user.customer_id:
        raise Http404
    return order
