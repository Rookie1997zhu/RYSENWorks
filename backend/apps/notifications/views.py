from django.db.models import Exists, OuterRef
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.common.pagination import StandardPagination
from apps.common.response import fail, ok
from apps.notifications.models import Notification, NotificationRead
from apps.orders.models import Order
from rest_framework import serializers


class NotificationSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.username", read_only=True)
    order_no = serializers.CharField(source="order.order_no", read_only=True)
    event_type_label = serializers.CharField(source="get_event_type_display", read_only=True)
    is_read = serializers.BooleanField(read_only=True)

    class Meta:
        model = Notification
        fields = (
            "id",
            "order",
            "order_no",
            "stage",
            "event_type",
            "event_type_label",
            "summary",
            "actor",
            "actor_name",
            "created_at",
            "is_read",
        )


class NotificationListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        read_exists = NotificationRead.objects.filter(
            notification_id=OuterRef("pk"),
            user_id=user.id,
        )
        qs = (
            Notification.objects.select_related("order", "actor")
            .annotate(is_read=Exists(read_exists))
            .all()
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(qs, request)
        serializer = NotificationSerializer(page, many=True, context={"request": request})
        return paginator.get_paginated_response(serializer.data)


class NotificationUnreadCountView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        read_exists = NotificationRead.objects.filter(
            notification_id=OuterRef("pk"),
            user_id=user.id,
        )
        total = Notification.objects.count()
        unread = Notification.objects.annotate(_is_read=Exists(read_exists)).filter(_is_read=False).count()
        return ok({"unread": unread, "total": total}, request=request)


class NotificationMarkReadView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk=None):
        if pk:
            notification = Notification.objects.filter(pk=pk).first()
            if notification:
                NotificationRead.objects.get_or_create(notification=notification, user=request.user)
            return ok({}, message="已标记已读", request=request)

        unread_ids = (
            Notification.objects.annotate(
                _is_read=Exists(
                    NotificationRead.objects.filter(
                        notification_id=OuterRef("pk"),
                        user_id=request.user.id,
                    )
                )
            )
            .filter(_is_read=False)
            .values_list("id", flat=True)
        )
        now = timezone.now()
        batch = []
        for notification_id in unread_ids.iterator(chunk_size=500):
            batch.append(
                NotificationRead(notification_id=notification_id, user=request.user, read_at=now)
            )
            if len(batch) >= 500:
                NotificationRead.objects.bulk_create(batch, ignore_conflicts=True)
                batch = []
        if batch:
            NotificationRead.objects.bulk_create(batch, ignore_conflicts=True)
        return ok({}, message="全部已读", request=request)


class NotificationMarkOrderReadView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, order_id):
        if not Order.objects.filter(pk=order_id).exists():
            return fail("NOT_FOUND", "订单不存在", request=request, status=404)
        unread_ids = (
            Notification.objects.filter(order_id=order_id)
            .annotate(
                _is_read=Exists(
                    NotificationRead.objects.filter(
                        notification_id=OuterRef("pk"),
                        user_id=request.user.id,
                    )
                )
            )
            .filter(_is_read=False)
            .values_list("id", flat=True)
        )
        now = timezone.now()
        batch = [
            NotificationRead(notification_id=nid, user=request.user, read_at=now)
            for nid in unread_ids
        ]
        if batch:
            NotificationRead.objects.bulk_create(batch, ignore_conflicts=True)
        return ok({}, message="订单通知已读", request=request)
