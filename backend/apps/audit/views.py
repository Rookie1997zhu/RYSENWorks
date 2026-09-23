from datetime import timedelta

from django.db.models import Q
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.models import AuditLog
from apps.audit.serializers import AuditLogQuerySerializer, AuditLogSerializer
from apps.common.pagination import StandardPagination
from apps.common.permissions import IsAdminRole


class AuditLogListView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def get(self, request):
        query = AuditLogQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        params = query.validated_data
        since = timezone.now() - timedelta(days=params["days"])
        qs = AuditLog.objects.select_related("order").filter(created_at__gte=since)
        if params["target_type"]:
            qs = qs.filter(target_type=params["target_type"])
        if params["action"]:
            qs = qs.filter(action=params["action"])
        if params["actor"]:
            qs = qs.filter(actor_id=params["actor"])
        if params["order"]:
            qs = qs.filter(order_id=params["order"])
        keyword = params["search"].strip()
        if keyword:
            qs = qs.filter(
                Q(target_label__icontains=keyword)
                | Q(actor_name__icontains=keyword)
                | Q(order__order_no__icontains=keyword)
            )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        return paginator.get_paginated_response(AuditLogSerializer(page, many=True).data)
