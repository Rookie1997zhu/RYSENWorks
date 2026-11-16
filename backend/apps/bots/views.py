from django.db.models import Count
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.bots.models import BotBinding
from apps.bots.serializers import BotBindingSerializer
from apps.bots.services import (
    createOrGetBindingForOwner,
    effectiveOwner,
    isBotUser,
    rotateBotToken,
)
from apps.common.permissions import IsAdminRole, IsNotCustomerRole
from apps.common.response import fail, ok
from apps.common.system_settings import reminderConfig
from apps.orders.attention import (
    attentionLevel,
    countDeliveryByLevel,
    countMilestoneByLevel,
    deliveryAttentionQuerySet,
    milestoneAttentionQuerySet,
    offsetDays,
)
from apps.orders.models import Order
from apps.orders.views import OrderViewSet


class BotBindingSelfView(APIView):
    """Owner manages their own bot binding."""

    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request):
        if isBotUser(request.user):
            return fail("AUTH_FORBIDDEN", "Bot 账号不能管理绑定", request=request, status=403)
        binding = (
            BotBinding.objects.select_related("bot_user", "owner_user")
            .filter(owner_user=request.user)
            .first()
        )
        if not binding:
            return ok({"binding": None}, request=request)
        return ok({"binding": BotBindingSerializer(binding).data}, request=request)

    def post(self, request):
        if isBotUser(request.user):
            return fail("AUTH_FORBIDDEN", "Bot 账号不能创建绑定", request=request, status=403)
        if request.user.role == "bot":
            return fail("AUTH_FORBIDDEN", "无权操作", request=request, status=403)
        binding, raw = createOrGetBindingForOwner(owner=request.user)
        data = BotBindingSerializer(binding).data
        payload = {"binding": data}
        if raw:
            payload["api_token"] = raw
            payload["token_hint"] = "请立即保存，明文 Token 仅显示一次"
        return ok(
            payload,
            message="已创建 Bot" if raw else "Bot 已存在",
            request=request,
            status=201 if raw else 200,
        )

    def patch(self, request):
        if isBotUser(request.user):
            return fail("AUTH_FORBIDDEN", "Bot 账号不能修改绑定", request=request, status=403)
        binding = (
            BotBinding.objects.select_related("bot_user", "owner_user")
            .filter(owner_user=request.user)
            .first()
        )
        if not binding:
            return fail("BOT_BINDING_NOT_FOUND", "请先创建 Bot", request=request, status=404)
        ser = BotBindingSerializer(binding, data=request.data, partial=True)
        if not ser.is_valid():
            return fail(
                "VALIDATION_ERROR",
                "校验失败",
                errors=ser.errors,
                request=request,
                status=400,
            )
        ser.save()
        return ok(
            {"binding": BotBindingSerializer(binding).data},
            message="已更新",
            request=request,
        )


class BotBindingRotateTokenView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def post(self, request):
        if isBotUser(request.user):
            return fail("AUTH_FORBIDDEN", "Bot 账号不能重置 Token", request=request, status=403)
        binding = BotBinding.objects.filter(owner_user=request.user).first()
        if not binding:
            return fail("BOT_BINDING_NOT_FOUND", "请先创建 Bot", request=request, status=404)
        raw = rotateBotToken(binding)
        return ok(
            {
                "binding": BotBindingSerializer(binding).data,
                "api_token": raw,
                "token_hint": "请立即保存，明文 Token 仅显示一次",
            },
            message="Token 已重置",
            request=request,
        )


class BotDailySummaryView(APIView):
    """Workbench-style daily summary for WorkBuddy cron. Bot Token required."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not isBotUser(request.user):
            return fail(
                "BOT_TOKEN_REQUIRED",
                "请使用 Bot Token 调用日报接口",
                request=request,
                status=403,
            )
        binding = getattr(request, "bot_binding", None) or getattr(
            request.user, "_bot_binding", None
        )
        if not binding or not binding.is_active:
            return fail("BOT_BINDING_INACTIVE", "Bot 未启用", request=request, status=403)
        if not binding.daily_summary_enabled:
            return fail(
                "BOT_DAILY_DISABLED",
                "未开启日报能力",
                request=request,
                status=403,
            )

        owner = effectiveOwner(request.user)
        # Reuse OrderViewSet queryset scoping with a fake request.user=owner
        view = OrderViewSet()
        view.request = request
        view.action = "attention"
        view.format_kwarg = None
        # Temporarily swap user for queryset scoping
        original_user = request.user
        request.user = owner
        try:
            base_qs = view.get_queryset()
        finally:
            request.user = original_user

        today = timezone.localdate()
        reminder = reminderConfig()
        ahead = int(reminder["attention_ahead_days"])
        overdue = int(reminder["attention_overdue_days"])
        limit = 20

        delivery_counts = countDeliveryByLevel(today, ahead, base_qs=base_qs)
        milestone_counts = countMilestoneByLevel(today, ahead, overdue, base_qs=base_qs)
        summary = {**delivery_counts, **milestone_counts}

        stage_rows = (
            base_qs.exclude(current_stage=Order.Stage.DONE)
            .values("current_stage")
            .annotate(count=Count("id"))
            .order_by("current_stage")
        )
        stage_labels = dict(Order.Stage.choices)
        stage_backlog = [
            {
                "stage": row["current_stage"],
                "stage_label": stage_labels.get(row["current_stage"], row["current_stage"]),
                "count": row["count"],
            }
            for row in stage_rows
        ]

        delivery_items = []
        scored = []
        for order in deliveryAttentionQuerySet(today, ahead, base_qs=base_qs):
            scored.append((offsetDays(order.delivery_date, today), order))
        scored.sort(key=lambda item: (item[0], item[1].id))
        for offset, order in scored[:limit]:
            customer = order.customer
            delivery_items.append(
                {
                    "order_id": order.id,
                    "order_no": order.order_no,
                    "name": order.name,
                    "customer_name": customer.display_name if customer else "",
                    "delivery_date": order.delivery_date.isoformat(),
                    "offset_days": offset,
                    "level": attentionLevel(offset),
                    "current_stage": order.current_stage,
                    "current_stage_label": order.get_current_stage_display(),
                }
            )

        milestone_items = []
        scored_m = []
        for milestone in milestoneAttentionQuerySet(today, ahead, overdue, base_qs=base_qs):
            scored_m.append((offsetDays(milestone.date, today), milestone))
        scored_m.sort(key=lambda item: (item[0], item[1].id))
        for offset, milestone in scored_m[:limit]:
            order = milestone.order
            milestone_items.append(
                {
                    "order_id": order.id,
                    "order_no": order.order_no,
                    "milestone_id": milestone.id,
                    "kind": milestone.kind,
                    "kind_label": milestone.get_kind_display(),
                    "title": milestone.title,
                    "date": milestone.date.isoformat(),
                    "offset_days": offset,
                    "level": attentionLevel(offset),
                }
            )

        return ok(
            {
                "as_of": today.isoformat(),
                "owner_username": owner.username,
                "ahead_days": ahead,
                "overdue_days": overdue,
                "summary": summary,
                "stage_backlog": stage_backlog,
                "delivery": delivery_items,
                "milestone": milestone_items,
            },
            request=request,
        )


class BotBindingAdminListView(APIView):
    """Admin can list all bindings (no plaintext tokens)."""

    permission_classes = [IsAuthenticated, IsAdminRole]

    def get(self, request):
        qs = BotBinding.objects.select_related("bot_user", "owner_user").order_by("-id")
        return ok(
            {"items": BotBindingSerializer(qs, many=True).data},
            request=request,
        )
