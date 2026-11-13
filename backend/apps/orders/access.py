from django.http import Http404
from django.shortcuts import get_object_or_404

from apps.common.permissions import isCustomerRole
from apps.orders.models import Order


def getOrderForUser(user, order_id):
    order = get_object_or_404(Order, pk=order_id)
    scope_user = user
    try:
        from apps.bots.services import effectiveOwner, isBotUser

        if isBotUser(user):
            scope_user = effectiveOwner(user)
    except Exception:
        scope_user = user
    if isCustomerRole(scope_user) and order.customer_id != scope_user.customer_id:
        raise Http404
    return order
