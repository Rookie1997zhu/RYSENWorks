from django.db.models import Exists, OuterRef, Q
from django.utils import timezone
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.common.html_sanitize import strip_html_to_text
from apps.common.pagination import StandardPagination
from apps.common.permissions import isCustomerRole
from apps.common.response import fail, ok
from apps.notifications.models import Notification, NotificationRead
from apps.orders.models import Order


REMINDER_EVENT_TYPES = (
    Notification.EventType.DELIVERY_DUE,
    Notification.EventType.MILESTONE_DUE,
)


class NotificationSerializer(serializers.ModelSerializer):
    actor_name = serializers.SerializerMethodField()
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
            "recipient",
            "created_at",
            "is_read",
        )

    def get_actor_name(self, obj):
        if obj.actor_id and obj.actor:
            return obj.actor.username
        return "系统"

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # Legacy comment summaries may still store raw HTML
        data["summary"] = strip_html_to_text(data.get("summary") or "")
        return data


def notificationsForUser(user):
    """Broadcast (recipient null) or directed to this user."""
    from apps.orders.services import userCanSeeSampleOrders

    qs = Notification.objects.filter(Q(recipient__isnull=True) | Q(recipient_id=user.id))
    if isCustomerRole(user):
        qs = qs.exclude(event_type__in=REMINDER_EVENT_TYPES)
        qs = qs.filter(order__customer_id=user.customer_id) if user.customer_id else qs.none()
    if not userCanSeeSampleOrders(user):
        qs = qs.exclude(order__order_type=Order.OrderType.SAMPLE)
    return qs


def orderAccessibleByUser(user, order_id):
    from apps.orders.services import applySampleOrderVisibility

    qs = applySampleOrderVisibility(Order.objects.all(), user)
    order = qs.filter(pk=order_id).first()
    if order is None:
        return None
    if isCustomerRole(user) and order.customer_id != user.customer_id:
        return None
    return order


class NotificationListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        read_exists = NotificationRead.objects.filter(
            notification_id=OuterRef("pk"),
            user_id=user.id,
        )
        qs = (
            notificationsForUser(user)
            .select_related("order", "actor")
            .annotate(is_read=Exists(read_exists))
        )
        unread_only = str(request.query_params.get("unread_only") or "").strip().lower()
        if unread_only in ("1", "true", "yes"):
            qs = qs.filter(is_read=False)
        raw_types = str(request.query_params.get("event_types") or "").strip()
        if raw_types:
            allowed = {choice.value for choice in Notification.EventType}
            selected = []
            for part in raw_types.split(","):
                value = part.strip()
                if not value:
                    continue
                if value not in allowed:
                    return fail(
                        "VALIDATION_ERROR",
                        "查询参数不正确",
                        errors={"event_types": f"无效类型: {value}"},
                        request=request,
                        status=400,
                    )
                if value not in selected:
                    selected.append(value)
            if selected:
                qs = qs.filter(event_type__in=selected)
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
        base = notificationsForUser(user)
        total = base.count()
        unread_qs = base.annotate(_is_read=Exists(read_exists)).filter(_is_read=False)
        unread = unread_qs.count()
        mention_unread = unread_qs.filter(event_type=Notification.EventType.MENTION).count()
        reply_unread = unread_qs.filter(event_type=Notification.EventType.REPLY).count()
        return ok(
            {
                "unread": unread,
                "total": total,
                "mention_unread": mention_unread,
                "reply_unread": reply_unread,
            },
            request=request,
        )


class NotificationMarkReadView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk=None):
        if pk:
            notification = notificationsForUser(request.user).filter(pk=pk).first()
            if notification:
                NotificationRead.objects.get_or_create(notification=notification, user=request.user)
            return ok({}, message="已标记已读", request=request)

        unread_ids = (
            notificationsForUser(request.user)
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
        if orderAccessibleByUser(request.user, order_id) is None:
            return fail("NOT_FOUND", "订单不存在", request=request, status=404)
        unread_ids = (
            notificationsForUser(request.user)
            .filter(order_id=order_id)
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
