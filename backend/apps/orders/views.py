import logging
import mimetypes
import os
import uuid

from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Case, CharField, Count, Exists, F, IntegerField, OuterRef, Prefetch, Q, Value, When
from django.db.models.functions import Coalesce, TruncDate
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from pathlib import Path
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.accounting.ledger import hasPaymentRecords
from apps.common.gemini_translate import (
    GeminiNotConfiguredError,
    GeminiRateLimitError,
    GeminiTranslateError,
    translate_html,
)
from apps.common.gotenberg_convert import is_convertible_filename
from apps.common.oss_storage import scheduleStorageDeletesAfterCommit
from apps.common.permissions import (
    IsNotCustomerRole,
    IsProductionOrAdmin,
    IsPurchaseOrAdmin,
    RequirePermission,
    canDeleteAttachment,
    canRollback,
    canUploadOrAdvance,
    canViewStageFiles,
    isCustomerRole,
)
from apps.common.permission_registry import userHasPermission
from apps.common.response import fail, ok
from apps.common.html_sanitize import strip_html_to_text
from apps.common.system_settings import reminderConfig
from apps.audit.models import AuditLog
from apps.audit.services import recordAuditChanges, snapshot

ORDER_AUDIT_FIELDS = (
    "name",
    "customer",
    "end_customer",
    "product",
    "quantity",
    "delivery_date",
    "start_date",
    "sample_cost",
    "sample_shipping_fee",
    "sample_currency",
)
MILESTONE_AUDIT_FIELDS = ("kind", "date", "title", "quantity", "is_done")
from apps.notifications.models import Notification
from apps.notifications.services import (
    create_mention_notifications,
    create_notification,
    create_reply_notification,
)
from apps.orders.access import getOrderForUser
from apps.orders.attention import (
    attentionLevel,
    countDeliveryByLevel,
    countMilestoneByLevel,
    deliveryAttentionQuerySet,
    markDeliveryOverdueFlags,
    milestoneAttentionQuerySet,
    offsetDays,
    otherDeliveryQuerySet,
    shippingEnteredDateMap,
)
from apps.orders.workspace_summary import buildWorkspaceSummary
from apps.orders.models import (
    Order,
    OrderDeliveryChange,
    OrderMilestone,
    OrderProductionReport,
    OrderQualityInspection,
    OrderStageTransition,
    PurchasePoExtract,
    PurchaseSamplePriceSheet,
    StageAttachment,
    StageComment,
    StageFolder,
)
from apps.orders.services import (
    canManageSampleOrderFiles,
    recordStageTransition,
    syncOrderStageFromProductionActivity,
    syncOrderStageFromUpload,
)
from apps.orders.rich_media_urls import (
    extractFirstImageSrc,
    markOssObjectExists,
    prefetchCoverImageExistence,
    resignMediaSrc,
    resignRichMediaHtml,
    toStableMediaPath,
)
from apps.orders.serializers import (
    AttachmentReviewSerializer,
    OrderAttentionQuerySerializer,
    OrderCreateSerializer,
    PendingReviewQuerySerializer,
    OrderImageContentSerializer,
    OrderListSerializer,
    OrderMilestoneSerializer,
    OrderMilestoneWriteSerializer,
    OrderProductionReportSerializer,
    OrderProductionReportWriteSerializer,
    OrderQualityInspectionSerializer,
    OrderQualityInspectionWriteSerializer,
    OrderScheduleQuerySerializer,
    OrderScheduleSerializer,
    OrderSerializer,
    OrderUpdateSerializer,
    PurchasePoExtractSerializer,
    PurchaseSamplePriceSheetSerializer,
    StageAttachmentMoveSerializer,
    StageAttachmentSerializer,
    StageCommentSerializer,
    StageFolderSerializer,
    StageFolderWriteSerializer,
)
from apps.orders.purchase_po_extract import (
    backfillPurchasePoExtractsForOrder,
    schedulePurchasePoExtract,
)
from apps.orders.tasks import enqueue_attachment_pdf_conversion, enqueue_pdf_preview_copy

logger = logging.getLogger(__name__)

VALID_STAGES = {
    Order.Stage.ORDER,
    Order.Stage.PURCHASE,
    Order.Stage.WAREHOUSE,
    Order.Stage.PRODUCTION,
    Order.Stage.SHIPPING,
}

# 本表字段；customer 仅用于列表「客户分组」主排序键
ORDER_ORDERING_FIELDS = {
    "created_at": "created_at",
    "delivery_date": "delivery_date",
    "order_no": "order_no",
    "name": "name",
    "requirement": "requirement",
    "current_stage": "current_stage",
    "stage": "current_stage",
    "customer": "customer_id",
}


def applyOrderOrdering(queryset, ordering_param: str):
    """支持 `customer,delivery_date` / `customer,-order_no` 等多段排序。"""
    raw = (ordering_param or "").strip()
    if not raw:
        return queryset
    order_by = []
    for part in [item.strip() for item in raw.split(",") if item.strip()]:
        descending = part.startswith("-")
        key = part[1:] if descending else part
        field = ORDER_ORDERING_FIELDS.get(key)
        if not field:
            continue
        order_by.append(f"-{field}" if descending else field)
    if not order_by:
        return queryset
    order_by.append("id")
    return queryset.order_by(*order_by)


def resolveStageFolder(order, stage, folder_id):
    """Resolve folder_id to StageFolder or None; raises ValueError with (code, message)."""
    if folder_id in (None, "", "null"):
        return None
    try:
        folder_pk = int(folder_id)
    except (TypeError, ValueError):
        raise ValueError(("VALIDATION_ERROR", "无效的文件夹"))
    folder = StageFolder.objects.filter(pk=folder_pk, order=order, stage=stage).first()
    if folder is None:
        raise ValueError(("VALIDATION_ERROR", "文件夹不存在或不属于当前阶段"))
    return folder


def folderDepthFromParent(parent) -> int:
    if parent is None:
        return 0
    return parent.depth() + 1


def wouldCreateCycle(folder, new_parent) -> bool:
    if new_parent is None:
        return False
    if new_parent.pk == folder.pk:
        return True
    current = new_parent
    seen = {folder.pk}
    while current is not None:
        if current.pk in seen:
            return True
        seen.add(current.pk)
        current = current.parent
    return False


REVIEW_REQUIRED_STAGES = {
    Order.Stage.PURCHASE,
    Order.Stage.WAREHOUSE,
    Order.Stage.PRODUCTION,
    Order.Stage.SHIPPING,
}


class OrderViewSet(viewsets.ModelViewSet):
    queryset = Order.objects.select_related(
        "customer", "end_customer", "product", "created_by"
    ).all()
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    # 列表与排程只展示客户名称，无需为每行拉取终端客户明细
    LIGHT_CUSTOMER_ACTIONS = {
        "list",
        "schedule",
        "attention",
        "other_delivery",
        "workspace_summary",
    }

    def get_permissions(self):
        if self.action in ("partial_update", "update"):
            self.permission_code = "order.edit"
            return [IsAuthenticated(), RequirePermission()]
        if self.action == "destroy":
            self.permission_code = "order.delete"
            return [IsAuthenticated(), RequirePermission()]
        if self.action in ("create", "duplicate"):
            self.permission_code = "order.create"
            return [IsAuthenticated(), RequirePermission()]
        if self.action in ("image_content", "rich_media", "rich_file"):
            self.permission_code = "order.meta_edit"
            return [IsAuthenticated(), RequirePermission()]
        if self.action in ("attention", "other_delivery", "workspace_summary"):
            return [IsAuthenticated(), IsNotCustomerRole()]
        return [IsAuthenticated()]

    def get_queryset(self):
        qs = super().get_queryset()
        if self.action not in self.LIGHT_CUSTOMER_ACTIONS:
            qs = qs.prefetch_related("customer__end_customers")
        user = self.request.user
        scope_user = user
        try:
            from apps.bots.services import effectiveOwner, isBotUser

            if isBotUser(user):
                scope_user = effectiveOwner(user)
        except Exception:
            scope_user = user
        from apps.orders.services import applySampleOrderVisibility, excludeSampleOrders

        qs = applySampleOrderVisibility(qs, scope_user if scope_user is not None else user)

        # 列表的四张单据状态：
        # done    = 单据已确认（出货单没有确认步骤，以已生成文件为准），或系统里没建单据但对应区域传了文件
        # draft   = 建了单据但还没确认
        # missing = 两者都没有
        from apps.boms.models import Bom
        from apps.logistics.models import Shipment
        from apps.ordersheets.models import Ordersheet
        from apps.proformas.models import ProformaInvoice

        zone_files = StageAttachment.objects.filter(order_id=OuterRef("pk"))

        def documentState(model, finished, files=None):
            docs = model.objects.filter(order_id=OuterRef("pk"))
            cases = [
                When(Exists(docs.filter(**finished)), then=Value("done")),
                When(Exists(docs), then=Value("draft")),
            ]
            if files is not None:
                cases.append(When(Exists(files), then=Value("done")))
            return Case(*cases, default=Value("missing"), output_field=CharField())

        qs = qs.annotate(
            _ordersheet_state=documentState(
                Ordersheet,
                {"status": "confirmed"},
                zone_files.filter(display_zone=StageAttachment.DisplayZone.ORDERSHEET),
            ),
            _pi_state=documentState(
                ProformaInvoice,
                {"status": "confirmed"},
                zone_files.filter(stage=Order.Stage.ORDER, display_zone=StageAttachment.DisplayZone.PROFORMA),
            ),
            _bom_state=documentState(
                Bom,
                {"status": "confirmed"},
                zone_files.filter(stage=Order.Stage.PURCHASE, display_zone=StageAttachment.DisplayZone.BOM),
            ),
            _shipment_state=documentState(Shipment, {"generation_status": "done"}),
        )

        if user.is_authenticated:
            unread_user = scope_user if scope_user is not None else user
            unread_base = (
                Notification.objects.filter(order_id=OuterRef("pk"))
                .filter(Q(recipient__isnull=True) | Q(recipient_id=unread_user.id))
                .exclude(actor_id=unread_user.id)
                .exclude(reads__user=unread_user)
            )
            unread_subquery = (
                unread_base.order_by()
                .values("order_id")
                .annotate(cnt=Count("id"))
                .values("cnt")[:1]
            )
            mention_exists = unread_base.filter(
                event_type=Notification.EventType.MENTION,
                recipient_id=unread_user.id,
            )
            reply_exists = unread_base.filter(
                event_type=Notification.EventType.REPLY,
                recipient_id=unread_user.id,
            )
            qs = qs.annotate(
                _unread_count=Coalesce(
                    unread_subquery,
                    Value(0),
                    output_field=IntegerField(),
                ),
                _has_unread_mention=Exists(mention_exists),
                _has_unread_reply=Exists(reply_exists),
            )

        search = (self.request.query_params.get("search") or "").strip()
        if search:
            qs = qs.filter(
                Q(order_no__icontains=search)
                | Q(name__icontains=search)
                | Q(customer__name__icontains=search)
                | Q(end_customer__name__icontains=search)
                | Q(requirement__icontains=search)
            )

        stage = (self.request.query_params.get("stage") or "").strip()
        if stage == "sample_active":
            qs = qs.filter(order_type=Order.OrderType.SAMPLE).exclude(
                current_stage=Order.Stage.DONE
            )
        elif stage == "sample_done":
            qs = qs.filter(
                order_type=Order.OrderType.SAMPLE,
                current_stage=Order.Stage.DONE,
            )
        elif stage == "active":
            qs = excludeSampleOrders(qs).exclude(current_stage=Order.Stage.DONE)
        elif stage == "done":
            qs = excludeSampleOrders(qs).filter(current_stage=Order.Stage.DONE)
        elif stage == "ready":
            from apps.material_arrivals.services import materialReadyOrderNorms, systemOrderNorm

            # 生产完成（shipping）单独在 production_complete Tab，不再出现在已齐料
            qs = excludeSampleOrders(qs).exclude(
                current_stage__in=[Order.Stage.DONE, Order.Stage.SHIPPING]
            )
            qs = qs.annotate(_arrival_norm=systemOrderNorm()).filter(
                _arrival_norm__in=materialReadyOrderNorms()
            )
        elif stage == "production_complete":
            qs = excludeSampleOrders(qs).filter(current_stage=Order.Stage.SHIPPING)
        elif stage in Order.Stage.values:
            qs = excludeSampleOrders(qs).filter(current_stage=stage)

        from apps.orders.list_filters import applyListFilters

        qs = applyListFilters(qs, self.request.query_params, allow_material=not isCustomerRole(scope_user))

        if isCustomerRole(scope_user):
            qs = (
                qs.filter(customer_id=scope_user.customer_id)
                if scope_user.customer_id
                else qs.none()
            )

        ordering = (self.request.query_params.get("ordering") or "").strip()
        if ordering and self.action == "list":
            qs = applyOrderOrdering(qs, ordering)

        return qs

    def get_serializer_class(self):
        if self.action == "create":
            return OrderCreateSerializer
        if self.action in ("partial_update", "update"):
            return OrderUpdateSerializer
        return OrderSerializer

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["request"] = self.request
        return ctx

    def _orderVisualContext(self, rows):
        from django.utils import timezone

        today = timezone.localdate()
        markDeliveryOverdueFlags(rows, today)
        ctx = self.get_serializer_context()
        ctx["today"] = today
        ctx["shipping_entered_by_order_id"] = shippingEnteredDateMap([row.id for row in rows])
        return ctx

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            # 封面图存在性并发预热，避免序列化时逐行串行 HEAD
            prefetchCoverImageExistence(page)
            ctx = self._orderVisualContext(page)
            serializer = OrderListSerializer(page, many=True, context=ctx)
            return self.get_paginated_response(serializer.data)
        rows = list(queryset)
        prefetchCoverImageExistence(rows)
        ctx = self._orderVisualContext(rows)
        return ok(OrderListSerializer(rows, many=True, context=ctx).data, request=request)

    def retrieve(self, request, *args, **kwargs):
        order = self.get_object()
        ctx = self._orderVisualContext([order])
        return ok(OrderSerializer(order, context=ctx).data, request=request)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = serializer.save()
        order = self.get_queryset().get(pk=order.pk)
        return ok(
            OrderSerializer(order, context=self.get_serializer_context()).data,
            message="创建成功",
            request=request,
            status=201,
        )

    @action(detail=True, methods=["post"], url_path="duplicate")
    def duplicate(self, request, pk=None):
        """返单复制：手填新建同款字段，复制源单各阶段文件夹与附件。"""
        source = self.get_object()
        serializer = OrderCreateSerializer(data=request.data, context=self.get_serializer_context())
        if not serializer.is_valid():
            return fail(
                "VALIDATION_ERROR",
                "校验失败",
                errors=serializer.errors,
                request=request,
                status=400,
            )
        from apps.orders.duplicate import duplicateOrder

        order = duplicateOrder(
            source=source,
            user=request.user,
            validated=serializer.validated_data,
        )
        order = self.get_queryset().get(pk=order.pk)
        return ok(
            OrderSerializer(order, context=self.get_serializer_context()).data,
            message="返单复制成功",
            request=request,
            status=201,
        )

    def partial_update(self, request, *args, **kwargs):
        order = self.get_object()
        before = snapshot(order, ORDER_AUDIT_FIELDS)
        serializer = self.get_serializer(order, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        reason = (serializer.validated_data.get("delivery_change_reason") or "").strip()
        new_date = serializer.validated_data.get("delivery_date", order.delivery_date)
        old_date = order.delivery_date
        if new_date != old_date and not reason:
            return fail(
                "ORDER_DELIVERY_REASON_REQUIRED",
                "修改交货日期需要填写原因",
                errors={"delivery_change_reason": "必填"},
                request=request,
            )
        with transaction.atomic():
            order = serializer.save()
            if new_date != old_date:
                OrderDeliveryChange.objects.create(
                    order=order,
                    from_date=old_date,
                    to_date=new_date,
                    reason=reason,
                    actor=request.user,
                )
                before = {**before, "delivery_change_reason": ""}
            after = snapshot(order, ORDER_AUDIT_FIELDS)
            if new_date != old_date:
                after = {**after, "delivery_change_reason": reason}
            recordAuditChanges(request, order, before, after, order=order)
        order = self.get_queryset().get(pk=order.pk)
        return ok(
            OrderSerializer(order, context=self.get_serializer_context()).data,
            message="更新成功",
            request=request,
        )

    def destroy(self, request, *args, **kwargs):
        order = self.get_object()
        if hasPaymentRecords(order):
            return fail(
                "ACCOUNTING_ORDER_HAS_PAYMENTS",
                "该订单有已付金额或汇款凭证，请先在会计管理里清除",
                request=request,
                status=409,
            )
        recordAuditChanges(
            request, order, snapshot(order, ORDER_AUDIT_FIELDS), {}, action=AuditLog.Action.DELETE
        )
        order.delete()
        return ok({}, message="已删除", request=request)

    @action(detail=False, methods=["get"], url_path="schedule")
    def schedule(self, request):
        query = OrderScheduleQuerySerializer(
            data={
                "from_date": request.query_params.get("from"),
                "to_date": request.query_params.get("to"),
            }
        )
        if not query.is_valid():
            return fail(
                "VALIDATION_ERROR",
                "校验失败",
                errors=query.errors,
                request=request,
                status=400,
            )
        from_date = query.validated_data["from_date"]
        to_date = query.validated_data["to_date"]
        milestone_order_ids = OrderMilestone.objects.filter(
            date__gte=from_date, date__lte=to_date
        ).values("order_id")
        qs = (
            self.get_queryset()
            .select_related("customer")
            .annotate(
                effective_start=Coalesce(
                    F("start_date"),
                    TruncDate("created_at"),
                )
            )
            .filter(
                Q(effective_start__lte=to_date, delivery_date__gte=from_date)
                | Q(id__in=milestone_order_ids)
            )
            .prefetch_related(
                Prefetch(
                    "milestones",
                    queryset=OrderMilestone.objects.filter(
                        date__gte=from_date, date__lte=to_date
                    ).select_related("created_by"),
                )
            )
            .order_by("effective_start", "id")
        )
        return ok(
            OrderScheduleSerializer(qs, many=True).data,
            request=request,
        )

    def _coverImageUrl(self, order) -> str:
        thumb = (getattr(order, "cover_thumb", "") or "").strip()
        if thumb:
            return resignMediaSrc(thumb, self.request)
        src = extractFirstImageSrc(getattr(order, "image_html", "") or "")
        return resignMediaSrc(src, self.request)

    @action(detail=False, methods=["get"], url_path="workspace-summary")
    def workspace_summary(self, request):
        """第 2 期工作台经营数字；非 Admin 不返回金额与审批块。"""
        if isCustomerRole(request.user):
            return fail("FORBIDDEN", "客户账号无法访问工作台汇总", request=request, status=403)
        from apps.orders.services import excludeSampleOrders

        data = buildWorkspaceSummary(
            # 经营概览不含样品，避免生产指标被样品污染
            base_qs=excludeSampleOrders(self.get_queryset()),
            user=request.user,
            today=timezone.localdate(),
        )
        return ok(data, request=request)

    @action(detail=False, methods=["get"], url_path="attention")
    def attention(self, request):
        query = OrderAttentionQuerySerializer(data=request.query_params)
        if not query.is_valid():
            return fail(
                "VALIDATION_ERROR",
                "校验失败",
                errors=query.errors,
                request=request,
                status=400,
            )
        today = timezone.localdate()
        reminder = reminderConfig()
        ahead = query.validated_data.get("ahead", int(reminder["attention_ahead_days"]))
        overdue = query.validated_data.get("overdue", int(reminder["attention_overdue_days"]))
        limit = query.validated_data.get("limit", 50)
        base_qs = self.get_queryset()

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

        delivery_rows = []
        milestone_rows = []
        if limit > 0:
            delivery_qs = deliveryAttentionQuerySet(today, ahead, base_qs=base_qs)
            scored = []
            for order in delivery_qs:
                offset = offsetDays(order.delivery_date, today)
                scored.append((offset, order))
            scored.sort(key=lambda item: (item[0], item[1].id))
            delivery_rows = scored[:limit]

            milestone_qs = milestoneAttentionQuerySet(today, ahead, overdue, base_qs=base_qs)
            scored = []
            for milestone in milestone_qs:
                offset = offsetDays(milestone.date, today)
                scored.append((offset, milestone))
            scored.sort(key=lambda item: (item[0], item[1].id))
            milestone_rows = scored[:limit]
            prefetchCoverImageExistence(
                [order for _, order in delivery_rows] + [milestone.order for _, milestone in milestone_rows]
            )

        delivery_items = []
        for offset, order in delivery_rows:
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
                    "cover_image_url": self._coverImageUrl(order),
                }
            )

        milestone_items = []
        for offset, milestone in milestone_rows:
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
                    "cover_image_url": self._coverImageUrl(order),
                }
            )

        return ok(
            {
                "as_of": today.isoformat(),
                "ahead_days": ahead,
                "overdue_days": overdue,
                "summary": summary,
                "stage_backlog": stage_backlog,
                "delivery": delivery_items,
                "milestone": milestone_items,
            },
            request=request,
        )

    @action(detail=False, methods=["get"], url_path="other-delivery")
    def other_delivery(self, request):
        query = OrderAttentionQuerySerializer(data=request.query_params)
        if not query.is_valid():
            return fail(
                "VALIDATION_ERROR",
                "校验失败",
                errors=query.errors,
                request=request,
                status=400,
            )
        today = timezone.localdate()
        ahead = query.validated_data.get("ahead", int(reminderConfig()["attention_ahead_days"]))
        qs = otherDeliveryQuerySet(today, ahead, base_qs=self.get_queryset())
        page = self.paginate_queryset(qs)
        rows = page if page is not None else list(qs)
        prefetchCoverImageExistence(rows)

        items = []
        for order in rows:
            customer = order.customer
            items.append(
                {
                    "order_id": order.id,
                    "order_no": order.order_no,
                    "name": order.name,
                    "customer_name": customer.display_name if customer else "",
                    "delivery_date": order.delivery_date.isoformat(),
                    "offset_days": offsetDays(order.delivery_date, today),
                    "current_stage": order.current_stage,
                    "current_stage_label": order.get_current_stage_display(),
                    "cover_image_url": self._coverImageUrl(order),
                }
            )

        if page is not None:
            return self.get_paginated_response(items)
        return ok(items, request=request)

    @action(detail=True, methods=["post"], url_path="advance")
    def advance(self, request, pk=None):
        order = self.get_object()
        if order.current_stage == Order.Stage.DONE:
            return fail("ORDER_ALREADY_DONE", "订单已完成", request=request, status=400)

        if order.order_type == Order.OrderType.SAMPLE:
            from apps.orders.services import userCanSeeSampleOrders

            if not userCanSeeSampleOrders(request.user):
                return fail("AUTH_FORBIDDEN", "无权完成样品单", request=request, status=403)
            if order.current_stage != Order.Stage.ORDER:
                return fail(
                    "SAMPLE_STAGE_NOT_ALLOWED",
                    "样品单仅可从进行中标记为已完成",
                    request=request,
                    status=400,
                )
            prev_stage = order.current_stage
            with transaction.atomic():
                order.current_stage = Order.Stage.DONE
                order.save(update_fields=["current_stage", "updated_at"])
                recordStageTransition(
                    order=order,
                    from_stage=prev_stage,
                    to_stage=order.current_stage,
                    kind=OrderStageTransition.Kind.ADVANCE,
                    actor=request.user,
                )
            create_notification(
                order=order,
                stage=prev_stage,
                event_type=Notification.EventType.ADVANCE,
                actor=request.user,
                summary=f"{request.user.username} 完成了样品单",
            )
            order = self.get_queryset().get(pk=order.pk)
            return ok(
                OrderSerializer(order, context=self.get_serializer_context()).data,
                message="样品单已完成",
                request=request,
            )

        is_admin = request.user.role == "admin"
        if not is_admin:
            if order.current_stage != Order.Stage.SHIPPING:
                return fail(
                    "ORDER_ADVANCE_ONLY_FROM_SHIPPING",
                    "仅出货阶段可完成订单；中间阶段由上传文件自动更新",
                    request=request,
                    status=400,
                )
            if not canUploadOrAdvance(request.user, order.current_stage):
                return fail("AUTH_FORBIDDEN", "无权推进当前阶段", request=request, status=403)
        prev_stage = order.current_stage
        try:
            with transaction.atomic():
                if is_admin:
                    order.current_stage = Order.Stage.DONE
                    order.save(update_fields=["current_stage", "updated_at"])
                else:
                    order.advance()
                recordStageTransition(
                    order=order,
                    from_stage=prev_stage,
                    to_stage=order.current_stage,
                    kind=OrderStageTransition.Kind.ADVANCE,
                    actor=request.user,
                )
        except ValueError as exc:
            return fail("ORDER_ALREADY_DONE", str(exc), request=request, status=400)
        create_notification(
            order=order,
            stage=prev_stage,
            event_type=Notification.EventType.ADVANCE,
            actor=request.user,
            summary=f"{request.user.username} 完成了订单",
        )
        order = self.get_queryset().get(pk=order.pk)
        return ok(
            OrderSerializer(order, context=self.get_serializer_context()).data,
            message="订单已完成",
            request=request,
        )

    @action(detail=True, methods=["post"], url_path="complete-production")
    def complete_production(self, request, pk=None):
        """生产阶段手动标记生产已完成，推进到出货。"""
        order = self.get_object()
        if order.order_type == Order.OrderType.SAMPLE:
            return fail(
                "SAMPLE_STAGE_NOT_ALLOWED",
                "样品单不支持生产完成推进",
                request=request,
                status=400,
            )
        if order.current_stage != Order.Stage.PRODUCTION:
            return fail(
                "ORDER_COMPLETE_PRODUCTION_ONLY_FROM_PRODUCTION",
                "仅生产阶段可标记生产已完成",
                request=request,
                status=400,
            )
        if not canUploadOrAdvance(request.user, Order.Stage.PRODUCTION):
            return fail("AUTH_FORBIDDEN", "无权推进生产阶段", request=request, status=403)
        prev_stage = order.current_stage
        stage_labels = dict(Order.Stage.choices)
        try:
            with transaction.atomic():
                order.advance()
                recordStageTransition(
                    order=order,
                    from_stage=prev_stage,
                    to_stage=order.current_stage,
                    kind=OrderStageTransition.Kind.ADVANCE,
                    actor=request.user,
                )
        except ValueError as exc:
            return fail("ORDER_ADVANCE_FAILED", str(exc), request=request, status=400)
        create_notification(
            order=order,
            stage=prev_stage,
            event_type=Notification.EventType.ADVANCE,
            actor=request.user,
            summary=(
                f"{request.user.username} 将订单从"
                f"{stage_labels.get(prev_stage, prev_stage)}推进到"
                f"{stage_labels.get(order.current_stage, order.current_stage)}"
            ),
        )
        order = self.get_queryset().get(pk=order.pk)
        return ok(
            OrderSerializer(order, context=self.get_serializer_context()).data,
            message="生产已完成",
            request=request,
        )

    @action(detail=True, methods=["post"], url_path="rollback")
    def rollback(self, request, pk=None):
        order = self.get_object()
        if order.order_type == Order.OrderType.SAMPLE:
            from apps.orders.services import userCanSeeSampleOrders

            if not userCanSeeSampleOrders(request.user):
                return fail("AUTH_FORBIDDEN", "无权回档样品单", request=request, status=403)
            if order.current_stage != Order.Stage.DONE:
                return fail(
                    "SAMPLE_STAGE_NOT_ALLOWED",
                    "样品单仅可从已完成回档到进行中",
                    request=request,
                    status=400,
                )
            from_stage = order.current_stage
            with transaction.atomic():
                order.current_stage = Order.Stage.ORDER
                order.save(update_fields=["current_stage", "updated_at"])
                recordStageTransition(
                    order=order,
                    from_stage=from_stage,
                    to_stage=order.current_stage,
                    kind=OrderStageTransition.Kind.ROLLBACK,
                    actor=request.user,
                )
            create_notification(
                order=order,
                stage=order.current_stage,
                event_type=Notification.EventType.ROLLBACK,
                actor=request.user,
                summary=f"{request.user.username} 将样品单回档到进行中",
            )
            order = self.get_queryset().get(pk=order.pk)
            return ok(
                OrderSerializer(order, context=self.get_serializer_context()).data,
                message="样品单已回档到进行中",
                request=request,
            )

        if order.current_stage == Order.Stage.ORDER:
            return fail("ORDER_AT_FIRST_STAGE", "已在首个阶段，无法回档", request=request, status=400)
        if not canRollback(request.user, order.current_stage):
            return fail("AUTH_FORBIDDEN", "无权回档当前阶段", request=request, status=403)
        from_stage = order.current_stage
        stage_labels = dict(Order.Stage.choices)
        try:
            with transaction.atomic():
                order.rollback()
                recordStageTransition(
                    order=order,
                    from_stage=from_stage,
                    to_stage=order.current_stage,
                    kind=OrderStageTransition.Kind.ROLLBACK,
                    actor=request.user,
                )
        except ValueError as exc:
            return fail("ORDER_AT_FIRST_STAGE", str(exc), request=request, status=400)
        create_notification(
            order=order,
            stage=order.current_stage,
            event_type=Notification.EventType.ROLLBACK,
            actor=request.user,
            summary=(
                f"{request.user.username} 将订单从"
                f"{stage_labels.get(from_stage, from_stage)}回档到"
                f"{stage_labels.get(order.current_stage, order.current_stage)}"
            ),
        )
        order = self.get_queryset().get(pk=order.pk)
        return ok(
            OrderSerializer(order, context=self.get_serializer_context()).data,
            message="已回档阶段",
            request=request,
        )

    @action(detail=True, methods=["patch"], url_path="image-content")
    def image_content(self, request, pk=None):
        order = self.get_object()
        serializer = OrderImageContentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order.image_html = serializer.validated_data.get("image_html", "")
        order.save(update_fields=["image_html", "updated_at"])
        from apps.orders.cover_thumb import syncOrderCoverThumb

        syncOrderCoverThumb(order)
        return ok(
            OrderSerializer(order, context=self.get_serializer_context()).data,
            message="保存成功",
            request=request,
        )

    @action(
        detail=True,
        methods=["post"],
        url_path="rich-media",
        parser_classes=[MultiPartParser, FormParser],
    )
    def rich_media(self, request, pk=None):
        order = self.get_object()
        upload = request.FILES.get("file")
        if not upload:
            return fail("VALIDATION_ERROR", "请上传文件", errors={"file": "必填"}, request=request)
        content_type = upload.content_type or mimetypes.guess_type(upload.name)[0] or ""
        if not content_type.startswith("image/"):
            return fail("VALIDATION_ERROR", "请上传图片文件", request=request, status=400)
        url = _save_rich_upload(request, order.pk, upload)
        return ok({"url": url}, message="上传成功", request=request, status=201)

    @action(
        detail=True,
        methods=["post"],
        url_path="rich-file",
        parser_classes=[MultiPartParser, FormParser],
    )
    def rich_file(self, request, pk=None):
        order = self.get_object()
        upload = request.FILES.get("file")
        if not upload:
            return fail("VALIDATION_ERROR", "请上传文件", errors={"file": "必填"}, request=request)
        url = _save_rich_upload(request, order.pk, upload)
        return ok({"url": url, "name": upload.name}, message="上传成功", request=request, status=201)


def _save_rich_upload(request, order_id, upload):
    ext = os.path.splitext(upload.name)[1]
    name = f"rich_files/{order_id}/{uuid.uuid4().hex}{ext}"
    path = default_storage.save(name, upload)
    # DB write paths normalize to stable /media/...; response is resigned for Quill preview.
    markOssObjectExists(path, True)
    stable = toStableMediaPath(path)
    return resignMediaSrc(stable, request)


def _comment_list_queryset(order, stage=None):
    qs = order.comments.select_related("author", "parent", "parent__author").prefetch_related(
        "mentioned_users"
    )
    if stage is not None:
        qs = qs.filter(stage=stage)
    return qs


def _comment_notification_summary(content, max_len=80):
    text = strip_html_to_text(content or "")
    if not text:
        return "留言"
    if len(text) > max_len:
        return text[:max_len] + "…"
    return text


def _emit_comment_notifications(*, order, stage, actor, comment):
    parent = comment.parent
    if parent is not None:
        create_reply_notification(
            order=order,
            stage=stage,
            actor=actor,
            comment=comment,
            parent_author=parent.author,
        )
        exclude_ids = [parent.author_id] if parent.author_id else []
        create_mention_notifications(
            order=order,
            stage=stage,
            actor=actor,
            comment=comment,
            mentioned_users=comment.mentioned_users.all(),
            exclude_user_ids=exclude_ids,
        )
        return

    create_notification(
        order=order,
        stage=stage,
        event_type="comment",
        actor=actor,
        summary=_comment_notification_summary(comment.content),
        comment=comment,
    )
    create_mention_notifications(
        order=order,
        stage=stage,
        actor=actor,
        comment=comment,
        mentioned_users=comment.mentioned_users.all(),
    )


class OrderCommentListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
        qs = _comment_list_queryset(order)
        return ok(
            StageCommentSerializer(qs, many=True, context={"request": request}).data,
            request=request,
        )

    @transaction.atomic
    def post(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
        stage = (request.data.get("stage") or Order.Stage.ORDER).strip()
        if stage not in VALID_STAGES:
            return fail("VALIDATION_ERROR", "无效阶段", request=request)
        serializer = StageCommentSerializer(
            data={**request.data, "stage": stage},
            context={"request": request, "order": order},
        )
        serializer.is_valid(raise_exception=True)
        comment = serializer.save(order=order, author=request.user, stage=stage)
        _emit_comment_notifications(order=order, stage=stage, actor=request.user, comment=comment)
        comment = _comment_list_queryset(order).filter(pk=comment.pk).first() or comment
        return ok(
            StageCommentSerializer(comment, context={"request": request}).data,
            message="留言成功",
            request=request,
            status=201,
        )


def _fileAreaAttachments(user, order, stage):
    """文件区内容：普通文件；采购阶段另含 BOM 文件（需 BOM 查看权限）。"""
    zones = [StageAttachment.DisplayZone.PANEL]
    if stage == Order.Stage.PURCHASE and userHasPermission(user, "bom.view"):
        zones.append(StageAttachment.DisplayZone.BOM)
    return order.attachments.filter(stage=stage, display_zone__in=zones)


class StageAttachmentSummaryView(APIView):
    """阶段附件轻量计数，不签发文件 URL。file_count 与文件区口径一致。"""

    permission_classes = [IsAuthenticated]

    def get(self, request, order_id, stage):
        if stage not in VALID_STAGES:
            return fail("VALIDATION_ERROR", "无效阶段", request=request)
        if not canViewStageFiles(request.user, stage):
            return fail("AUTH_FORBIDDEN", "无权查看该阶段文件", request=request, status=403)
        order = getOrderForUser(request.user, order_id)
        panel_qs = _fileAreaAttachments(request.user, order, stage)
        return ok(
            {
                "file_count": panel_qs.count(),
                "folder_count": order.folders.filter(stage=stage).count(),
                "pending_review_count": panel_qs.filter(
                    review_status=StageAttachment.ReviewStatus.PENDING,
                ).count(),
            },
            request=request,
        )


class StageAttachmentListCreateView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request, order_id, stage):
        if stage not in VALID_STAGES:
            return fail("VALIDATION_ERROR", "无效阶段", request=request)
        if not canViewStageFiles(request.user, stage):
            return fail("AUTH_FORBIDDEN", "无权查看该阶段文件", request=request, status=403)
        order = getOrderForUser(request.user, order_id)
        qs = _fileAreaAttachments(request.user, order, stage).select_related(
            "uploaded_by", "reviewed_by"
        )
        data = StageAttachmentSerializer(qs, many=True, context={"request": request}).data
        return ok(data, request=request)

    def post(self, request, order_id, stage):
        if isCustomerRole(request.user):
            return fail("AUTH_FORBIDDEN", "无权上传文件", request=request, status=403)
        if stage not in VALID_STAGES:
            return fail("VALIDATION_ERROR", "无效阶段", request=request)
        order = get_object_or_404(Order, pk=order_id)
        if not canUploadOrAdvance(request.user, stage) and not canManageSampleOrderFiles(
            request.user, order, stage
        ):
            return fail("AUTH_FORBIDDEN", "无权在此阶段上传", request=request, status=403)
        upload = request.FILES.get("file")
        if not upload:
            return fail("VALIDATION_ERROR", "请上传文件", errors={"file": "必填"}, request=request)

        content_type = upload.content_type or mimetypes.guess_type(upload.name)[0] or ""
        is_image = content_type.startswith("image/")
        zone = (request.data.get("display_zone") or StageAttachment.DisplayZone.PANEL).strip()
        if zone not in StageAttachment.DisplayZone.values:
            zone = StageAttachment.DisplayZone.PANEL
        review_status = (
            StageAttachment.ReviewStatus.PENDING
            if stage in REVIEW_REQUIRED_STAGES
            else StageAttachment.ReviewStatus.NONE
        )
        folder_raw = request.data.get("folder_id", None)
        try:
            folder = resolveStageFolder(order, stage, folder_raw)
        except ValueError as exc:
            code, message = exc.args[0]
            return fail(code, message, request=request)

        needs_conversion = (not is_image) and is_convertible_filename(upload.name)
        is_native_pdf = (not is_image) and (upload.name or "").lower().endswith(".pdf")
        conversion_status = (
            StageAttachment.ConversionStatus.PENDING
            if needs_conversion
            else (
                StageAttachment.ConversionStatus.PENDING
                if is_native_pdf
                else StageAttachment.ConversionStatus.NOT_REQUIRED
            )
        )
        with transaction.atomic():
            file_size = getattr(upload, "size", None)
            try:
                file_size = int(file_size) if file_size is not None else None
            except (TypeError, ValueError):
                file_size = None
            attachment = StageAttachment.objects.create(
                order=order,
                stage=stage,
                folder=folder,
                file=upload,
                original_name=upload.name,
                file_size=file_size,
                is_image=is_image,
                display_zone=zone,
                conversion_status=conversion_status,
                review_status=review_status,
                uploaded_by=request.user,
            )
            create_notification(
                order=order,
                stage=stage,
                event_type="upload",
                actor=request.user,
                summary=upload.name,
                attachment=attachment,
            )
            locked = Order.objects.select_for_update().get(pk=order.pk)
            syncOrderStageFromUpload(order=locked, stage=stage, actor=request.user)
            attachment_id = attachment.pk

            if needs_conversion:

                def _enqueue_conversion():
                    try:
                        enqueue_attachment_pdf_conversion(attachment_id)
                    except Exception:
                        logger.exception(
                            "Failed to enqueue PDF conversion attachment=%s",
                            attachment_id,
                        )
                        StageAttachment.objects.filter(pk=attachment_id).update(
                            conversion_status=StageAttachment.ConversionStatus.FAILED,
                            conversion_error="预览任务入队失败",
                        )

                transaction.on_commit(_enqueue_conversion)
            elif is_native_pdf:

                def _enqueue_preview():
                    try:
                        enqueue_pdf_preview_copy(attachment_id)
                    except Exception:
                        logger.exception(
                            "Failed to enqueue PDF preview copy attachment=%s",
                            attachment_id,
                        )
                        StageAttachment.objects.filter(pk=attachment_id).update(
                            conversion_status=StageAttachment.ConversionStatus.FAILED,
                            conversion_error="预览任务入队失败",
                        )

                transaction.on_commit(_enqueue_preview)

            def _enqueue_purchase_po():
                try:
                    schedulePurchasePoExtract(attachment_id)
                except Exception:
                    logger.exception(
                        "Failed to schedule purchase PO extract attachment=%s",
                        attachment_id,
                    )

            transaction.on_commit(_enqueue_purchase_po)

        attachment = StageAttachment.objects.select_related("uploaded_by", "reviewed_by").get(
            pk=attachment.pk
        )
        data = StageAttachmentSerializer(attachment, context={"request": request}).data
        return ok(data, message="上传成功", request=request, status=201)


class StageAttachmentDetailView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    @transaction.atomic
    def patch(self, request, order_id, stage, attachment_id):
        if stage not in VALID_STAGES:
            return fail("VALIDATION_ERROR", "无效阶段", request=request)
        order = get_object_or_404(Order, pk=order_id)
        if not canUploadOrAdvance(request.user, stage) and not canManageSampleOrderFiles(
            request.user, order, stage
        ):
            return fail("AUTH_FORBIDDEN", "无权移动此阶段文件", request=request, status=403)
        attachment = get_object_or_404(StageAttachment, pk=attachment_id, order=order, stage=stage)
        serializer = StageAttachmentMoveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        folder_raw = serializer.validated_data.get("folder_id")
        try:
            folder = resolveStageFolder(order, stage, folder_raw)
        except ValueError as exc:
            code, message = exc.args[0]
            return fail(code, message, request=request)
        attachment.folder = folder
        attachment.save(update_fields=["folder"])
        data = StageAttachmentSerializer(attachment, context={"request": request}).data
        return ok(data, message="已移动", request=request)

    @transaction.atomic
    def delete(self, request, order_id, stage, attachment_id):
        if stage not in VALID_STAGES:
            return fail("VALIDATION_ERROR", "无效阶段", request=request)
        order = get_object_or_404(Order, pk=order_id)
        attachment = get_object_or_404(StageAttachment, pk=attachment_id, order=order, stage=stage)
        if not canDeleteAttachment(request.user, attachment):
            return fail("AUTH_FORBIDDEN", "无权删除该附件", request=request, status=403)
        storage_names = []
        if attachment.file:
            storage_names.append(attachment.file.name)
        if attachment.preview_pdf:
            storage_names.append(attachment.preview_pdf.name)
        attachment.delete()
        scheduleStorageDeletesAfterCommit(storage_names)
        return ok({}, message="已删除", request=request)



def collectFolderSubtreeIds(root_folder):
    """Return root + all descendant folder ids (BFS)."""
    ids = [root_folder.id]
    queue = [root_folder.id]
    while queue:
        parent_id = queue.pop(0)
        child_ids = list(
            StageFolder.objects.filter(parent_id=parent_id).values_list("id", flat=True)
        )
        ids.extend(child_ids)
        queue.extend(child_ids)
    return ids


def cascadeDeleteStageFolder(folder):
    """Delete folder subtree: DB rows first, then best-effort storage deletes after commit."""
    folder_ids = collectFolderSubtreeIds(folder)
    attachments = list(StageAttachment.objects.filter(folder_id__in=folder_ids))
    storage_names = []
    for attachment in attachments:
        if attachment.file:
            storage_names.append(attachment.file.name)
        if attachment.preview_pdf:
            storage_names.append(attachment.preview_pdf.name)
    StageAttachment.objects.filter(folder_id__in=folder_ids).delete()
    folder.delete()
    scheduleStorageDeletesAfterCommit(storage_names)


class StageFolderListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, order_id, stage):
        if stage not in VALID_STAGES:
            return fail("VALIDATION_ERROR", "无效阶段", request=request)
        if not canViewStageFiles(request.user, stage):
            return fail("AUTH_FORBIDDEN", "无权查看该阶段文件", request=request, status=403)
        order = getOrderForUser(request.user, order_id)
        qs = order.folders.filter(stage=stage).select_related("created_by", "parent")
        data = StageFolderSerializer(qs, many=True).data
        return ok(data, request=request)

    @transaction.atomic
    def post(self, request, order_id, stage):
        if isCustomerRole(request.user):
            return fail("AUTH_FORBIDDEN", "无权管理文件夹", request=request, status=403)
        if stage not in VALID_STAGES:
            return fail("VALIDATION_ERROR", "无效阶段", request=request)
        order = get_object_or_404(Order, pk=order_id)
        if not canUploadOrAdvance(request.user, stage) and not canManageSampleOrderFiles(
            request.user, order, stage
        ):
            return fail("AUTH_FORBIDDEN", "无权在此阶段管理文件夹", request=request, status=403)
        serializer = StageFolderWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        name = serializer.validated_data.get("name")
        if not name:
            return fail("VALIDATION_ERROR", "文件夹名称不能为空", errors={"name": "必填"}, request=request)
        parent_raw = serializer.validated_data.get("parent_id", None)
        if "parent_id" not in request.data:
            parent_raw = None
        else:
            parent_raw = serializer.validated_data.get("parent_id", None)
        try:
            parent = resolveStageFolder(order, stage, parent_raw)
        except ValueError as exc:
            code, message = exc.args[0]
            return fail(code, message, request=request)
        depth = folderDepthFromParent(parent)
        if depth >= StageFolder.MAX_DEPTH:
            return fail("VALIDATION_ERROR", f"文件夹最多嵌套 {StageFolder.MAX_DEPTH} 层", request=request)
        if StageFolder.objects.filter(order=order, stage=stage, parent=parent, name=name).exists():
            return fail("VALIDATION_ERROR", "同级已存在同名文件夹", errors={"name": "重名"}, request=request)
        folder = StageFolder.objects.create(
            order=order,
            stage=stage,
            name=name,
            parent=parent,
            created_by=request.user,
        )
        return ok(StageFolderSerializer(folder).data, message="创建成功", request=request, status=201)


class StageFolderDetailView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    @transaction.atomic
    def patch(self, request, order_id, stage, folder_id):
        if stage not in VALID_STAGES:
            return fail("VALIDATION_ERROR", "无效阶段", request=request)
        order = get_object_or_404(Order, pk=order_id)
        if not canUploadOrAdvance(request.user, stage) and not canManageSampleOrderFiles(
            request.user, order, stage
        ):
            return fail("AUTH_FORBIDDEN", "无权在此阶段管理文件夹", request=request, status=403)
        folder = get_object_or_404(StageFolder, pk=folder_id, order=order, stage=stage)
        write = StageFolderWriteSerializer(data=request.data)
        write.is_valid(raise_exception=True)
        new_name = write.validated_data.get("name", folder.name)
        new_parent = folder.parent
        if "parent_id" in request.data:
            try:
                new_parent = resolveStageFolder(order, stage, write.validated_data.get("parent_id"))
            except ValueError as exc:
                code, message = exc.args[0]
                return fail(code, message, request=request)
            if wouldCreateCycle(folder, new_parent):
                return fail("FOLDER_CYCLE", "不能将文件夹移动到自身或其子文件夹下", request=request)
            depth = folderDepthFromParent(new_parent)
            if depth >= StageFolder.MAX_DEPTH:
                return fail(
                    "VALIDATION_ERROR",
                    f"文件夹最多嵌套 {StageFolder.MAX_DEPTH} 层",
                    request=request,
                )
        if (
            StageFolder.objects.filter(order=order, stage=stage, parent=new_parent, name=new_name)
            .exclude(pk=folder.pk)
            .exists()
        ):
            return fail("VALIDATION_ERROR", "同级已存在同名文件夹", errors={"name": "重名"}, request=request)
        folder.name = new_name
        folder.parent = new_parent
        folder.save(update_fields=["name", "parent", "updated_at"])
        return ok(StageFolderSerializer(folder).data, message="已更新", request=request)

    @transaction.atomic
    def delete(self, request, order_id, stage, folder_id):
        if stage not in VALID_STAGES:
            return fail("VALIDATION_ERROR", "无效阶段", request=request)
        order = get_object_or_404(Order, pk=order_id)
        if not canUploadOrAdvance(request.user, stage) and not canManageSampleOrderFiles(
            request.user, order, stage
        ):
            return fail("AUTH_FORBIDDEN", "无权在此阶段管理文件夹", request=request, status=403)
        folder = get_object_or_404(StageFolder, pk=folder_id, order=order, stage=stage)
        cascadeDeleteStageFolder(folder)
        return ok({}, message="已删除", request=request)


class StageAttachmentPendingReviewView(APIView):
    """Dashboard: pending attachment reviews for users with attachment.review."""

    permission_classes = [IsAuthenticated, RequirePermission]
    permission_code = "attachment.review"

    def get(self, request):
        query = PendingReviewQuerySerializer(data=request.query_params)
        if not query.is_valid():
            return fail(
                "VALIDATION_ERROR",
                "校验失败",
                errors=query.errors,
                request=request,
                status=400,
            )
        limit = query.validated_data.get("limit", 50)
        qs = (
            StageAttachment.objects.filter(
                review_status=StageAttachment.ReviewStatus.PENDING,
                stage__in=REVIEW_REQUIRED_STAGES,
            )
            .select_related("order", "uploaded_by")
            .order_by("-created_at", "-id")
        )
        count = qs.count()
        items = []
        for attachment in qs[:limit]:
            uploader = attachment.uploaded_by
            uploaded_by_name = ""
            if uploader:
                uploaded_by_name = (uploader.first_name or "").strip() or uploader.username
            items.append(
                {
                    "id": attachment.id,
                    "order_id": attachment.order_id,
                    "order_no": attachment.order.order_no if attachment.order_id else "",
                    "stage": attachment.stage,
                    "original_name": attachment.original_name,
                    "uploaded_by_name": uploaded_by_name,
                    "uploaded_at": attachment.created_at.isoformat() if attachment.created_at else None,
                }
            )
        return ok({"count": count, "items": items}, request=request)


class StageAttachmentApproveAllPendingView(APIView):
    """Dashboard: approve all pending attachments that require review."""

    permission_classes = [IsAuthenticated, RequirePermission]
    permission_code = "attachment.review"

    @transaction.atomic
    def post(self, request):
        now = timezone.now()
        approved_count = StageAttachment.objects.filter(
            review_status=StageAttachment.ReviewStatus.PENDING,
            stage__in=REVIEW_REQUIRED_STAGES,
        ).update(
            review_status=StageAttachment.ReviewStatus.APPROVED,
            reject_reason="",
            reviewed_by=request.user,
            reviewed_at=now,
        )
        return ok({"approved_count": approved_count}, message="审核完成", request=request)


class StageAttachmentReviewView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_code = "attachment.review"

    @transaction.atomic
    def post(self, request, order_id, stage, attachment_id):
        if stage not in REVIEW_REQUIRED_STAGES:
            return fail("VALIDATION_ERROR", "该阶段无需审核", request=request)
        order = get_object_or_404(Order, pk=order_id)
        attachment = get_object_or_404(StageAttachment, pk=attachment_id, order=order, stage=stage)
        serializer = AttachmentReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        action_name = serializer.validated_data["action"]
        if attachment.review_status != StageAttachment.ReviewStatus.PENDING:
            return fail("ATTACHMENT_NOT_PENDING", "当前附件不在待审核状态", request=request, status=409)

        if action_name == "approve":
            attachment.review_status = StageAttachment.ReviewStatus.APPROVED
            attachment.reject_reason = ""
        else:
            attachment.review_status = StageAttachment.ReviewStatus.REJECTED
            attachment.reject_reason = serializer.validated_data["reject_reason"].strip()
        attachment.reviewed_by = request.user
        attachment.reviewed_at = timezone.now()
        attachment.save()
        data = StageAttachmentSerializer(attachment, context={"request": request}).data
        return ok(data, message="审核完成", request=request)


class StageCommentListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, order_id, stage):
        if stage not in VALID_STAGES:
            return fail("VALIDATION_ERROR", "无效阶段", request=request)
        order = getOrderForUser(request.user, order_id)
        qs = _comment_list_queryset(order, stage=stage)
        return ok(
            StageCommentSerializer(qs, many=True, context={"request": request}).data,
            request=request,
        )

    @transaction.atomic
    def post(self, request, order_id, stage):
        if stage not in VALID_STAGES:
            return fail("VALIDATION_ERROR", "无效阶段", request=request)
        order = getOrderForUser(request.user, order_id)
        serializer = StageCommentSerializer(
            data={**request.data, "stage": stage},
            context={"request": request, "order": order},
        )
        serializer.is_valid(raise_exception=True)
        comment = serializer.save(order=order, author=request.user, stage=stage)
        _emit_comment_notifications(order=order, stage=stage, actor=request.user, comment=comment)
        comment = _comment_list_queryset(order, stage=stage).filter(pk=comment.pk).first() or comment
        return ok(
            StageCommentSerializer(comment, context={"request": request}).data,
            message="留言成功",
            request=request,
            status=201,
        )


class CommentTranslateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, order_id, comment_id):
        getOrderForUser(request.user, order_id)
        comment = get_object_or_404(StageComment, pk=comment_id, order_id=order_id)
        target_lang = (request.data.get("target_lang") or "").strip()
        if target_lang not in ("zh-CN", "ko-KR"):
            return fail("VALIDATION_ERROR", "无效目标语言", request=request)

        try:
            translated_html = translate_html(comment.content, target_lang, user_id=request.user.id)
        except GeminiNotConfiguredError:
            return fail("GEMINI_NOT_CONFIGURED", "翻译服务未配置", request=request, status=503)
        except GeminiRateLimitError:
            return fail("GEMINI_RATE_LIMITED", "翻译请求过于频繁，请稍后再试", request=request, status=429)
        except GeminiTranslateError:
            return fail("GEMINI_TRANSLATE_FAILED", "翻译失败，请稍后重试", request=request, status=502)

        return ok(
            {"translated_html": resignRichMediaHtml(translated_html, request)},
            message="翻译成功",
            request=request,
        )


def _apply_milestone_done_defaults(validated, instance=None):
    """When marking done without done_at, default to today; clearing done clears done_at."""
    is_done = validated.get("is_done")
    if is_done is None and instance is not None:
        is_done = instance.is_done
    if is_done is True and "done_at" not in validated:
        if instance is None or not instance.done_at:
            validated["done_at"] = timezone.localdate()
    if is_done is False and "done_at" not in validated:
        validated["done_at"] = None
    return validated


class OrderMilestoneListCreateView(APIView):
    permission_classes = [IsAuthenticated]
    permission_map = {"POST": "order.meta_edit"}

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), RequirePermission()]
        return [IsAuthenticated()]

    def get(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
        qs = order.milestones.select_related("created_by").all()
        return ok(OrderMilestoneSerializer(qs, many=True).data, request=request)

    @transaction.atomic
    def post(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
        serializer = OrderMilestoneWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        if "date" not in data:
            return fail(
                "VALIDATION_ERROR",
                "校验失败",
                errors={"date": "必填"},
                request=request,
                status=400,
            )
        if "kind" not in data:
            data["kind"] = OrderMilestone.Kind.CONFIRM_SAMPLE
        data = _apply_milestone_done_defaults(data)
        milestone = OrderMilestone.objects.create(
            order=order,
            created_by=request.user,
            kind=data.get("kind", OrderMilestone.Kind.CONFIRM_SAMPLE),
            date=data["date"],
            title=data.get("title", ""),
            quantity=data.get("quantity"),
            is_done=data.get("is_done", False),
            done_at=data.get("done_at"),
        )
        milestone = OrderMilestone.objects.select_related("created_by").get(pk=milestone.pk)
        return ok(
            OrderMilestoneSerializer(milestone).data,
            message="已创建",
            request=request,
            status=201,
        )


class OrderMilestoneDetailView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_code = "order.meta_edit"

    def get_milestone(self, user, order_id, milestone_id):
        order = getOrderForUser(user, order_id)
        milestone = get_object_or_404(OrderMilestone, pk=milestone_id)
        if milestone.order_id != order.id:
            raise Http404
        return milestone

    @transaction.atomic
    def patch(self, request, order_id, milestone_id):
        milestone = self.get_milestone(request.user, order_id, milestone_id)
        serializer = OrderMilestoneWriteSerializer(
            data=request.data, instance=milestone, partial=True
        )
        serializer.is_valid(raise_exception=True)
        data = _apply_milestone_done_defaults(dict(serializer.validated_data), milestone)
        before = snapshot(milestone, MILESTONE_AUDIT_FIELDS)
        for field in ("kind", "date", "title", "quantity", "is_done", "done_at"):
            if field in data:
                setattr(milestone, field, data[field])
        milestone.save()
        recordAuditChanges(
            request,
            milestone,
            before,
            snapshot(milestone, MILESTONE_AUDIT_FIELDS),
            target_label=milestone.title or milestone.get_kind_display(),
            order=milestone.order,
        )
        milestone = OrderMilestone.objects.select_related("created_by").get(pk=milestone.pk)
        return ok(OrderMilestoneSerializer(milestone).data, message="已更新", request=request)

    @transaction.atomic
    def delete(self, request, order_id, milestone_id):
        milestone = self.get_milestone(request.user, order_id, milestone_id)
        recordAuditChanges(
            request,
            milestone,
            snapshot(milestone, MILESTONE_AUDIT_FIELDS),
            {},
            action=AuditLog.Action.DELETE,
            target_label=milestone.title or milestone.get_kind_display(),
            order=milestone.order,
        )
        milestone.delete()
        return ok({}, message="已删除", request=request)


PRODUCTION_DEFECT_TEMPLATE_DIR = Path(__file__).resolve().parent / "assets"
PRODUCTION_DEFECT_TEMPLATES = {
    "ko": ("RYSEN_不良改善报告.docx", "RYSEN_不良改善报告.docx"),
    "zh": ("RYSEN_不良改善报告_中文.docx", "RYSEN 不良改善报告（中文版）.docx"),
}
PRODUCTION_DEFECT_TEMPLATE_NAME = PRODUCTION_DEFECT_TEMPLATES["ko"][0]
PRODUCTION_DEFECT_TEMPLATE_PATH = PRODUCTION_DEFECT_TEMPLATE_DIR / PRODUCTION_DEFECT_TEMPLATE_NAME
PRODUCTION_DEFECT_TEMPLATE_ZH_PATH = PRODUCTION_DEFECT_TEMPLATE_DIR / PRODUCTION_DEFECT_TEMPLATES["zh"][0]
PRODUCTION_REPORT_AUDIT_FIELDS = ("work_date", "completed_qty", "remark")
QUALITY_INSPECTION_AUDIT_FIELDS = (
    "work_date",
    "kind",
    "part_name",
    "inspected_qty",
    "defect_qty",
    "remark",
)


class OrderProductionReportListCreateView(APIView):
    """生产报工列表可读（内部员工）；新增仅生产或管理员。"""

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsProductionOrAdmin()]
        return [IsAuthenticated(), IsNotCustomerRole()]

    def get(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
        qs = order.production_reports.select_related("created_by").all()
        return ok(OrderProductionReportSerializer(qs, many=True).data, request=request)

    @transaction.atomic
    def post(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
        serializer = OrderProductionReportWriteSerializer(data=request.data)
        if not serializer.is_valid():
            return fail("VALIDATION_ERROR", "校验失败", errors=serializer.errors, request=request)
        data = serializer.validated_data
        if "work_date" not in data:
            return fail(
                "VALIDATION_ERROR",
                "校验失败",
                errors={"work_date": "必填"},
                request=request,
            )
        report = OrderProductionReport.objects.create(
            order=order,
            created_by=request.user,
            work_date=data["work_date"],
            completed_qty=data.get("completed_qty", 0),
            remark=data.get("remark", ""),
        )
        locked = Order.objects.select_for_update().get(pk=order.pk)
        syncOrderStageFromProductionActivity(order=locked, actor=request.user)
        report = OrderProductionReport.objects.select_related("created_by").get(pk=report.pk)
        return ok(
            OrderProductionReportSerializer(report).data,
            message="已创建",
            request=request,
            status=201,
        )


class OrderProductionReportDetailView(APIView):
    permission_classes = [IsAuthenticated, IsProductionOrAdmin]

    def get_report(self, user, order_id, report_id):
        order = getOrderForUser(user, order_id)
        report = get_object_or_404(OrderProductionReport, pk=report_id)
        if report.order_id != order.id:
            raise Http404
        return report

    @transaction.atomic
    def patch(self, request, order_id, report_id):
        report = self.get_report(request.user, order_id, report_id)
        serializer = OrderProductionReportWriteSerializer(
            data=request.data, instance=report, partial=True
        )
        if not serializer.is_valid():
            return fail("VALIDATION_ERROR", "校验失败", errors=serializer.errors, request=request)
        data = serializer.validated_data
        before = snapshot(report, PRODUCTION_REPORT_AUDIT_FIELDS)
        for field in ("work_date", "completed_qty", "remark"):
            if field in data:
                setattr(report, field, data[field])
        report.save()
        recordAuditChanges(
            request,
            report,
            before,
            snapshot(report, PRODUCTION_REPORT_AUDIT_FIELDS),
            target_label=str(report.work_date),
            order=report.order,
        )
        report = OrderProductionReport.objects.select_related("created_by").get(pk=report.pk)
        return ok(OrderProductionReportSerializer(report).data, message="已更新", request=request)

    @transaction.atomic
    def delete(self, request, order_id, report_id):
        report = self.get_report(request.user, order_id, report_id)
        recordAuditChanges(
            request,
            report,
            snapshot(report, PRODUCTION_REPORT_AUDIT_FIELDS),
            {},
            action=AuditLog.Action.DELETE,
            target_label=str(report.work_date),
            order=report.order,
        )
        report.delete()
        return ok({}, message="已删除", request=request)


class OrderQualityInspectionListCreateView(APIView):
    """质检列表可读（内部员工）；新增仅生产或管理员。"""

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsProductionOrAdmin()]
        return [IsAuthenticated(), IsNotCustomerRole()]

    def get(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
        qs = order.quality_inspections.select_related("created_by").all()
        return ok(OrderQualityInspectionSerializer(qs, many=True).data, request=request)

    @transaction.atomic
    def post(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
        serializer = OrderQualityInspectionWriteSerializer(data=request.data)
        if not serializer.is_valid():
            return fail("VALIDATION_ERROR", "校验失败", errors=serializer.errors, request=request)
        data = serializer.validated_data
        inspection = OrderQualityInspection.objects.create(
            order=order,
            created_by=request.user,
            work_date=data["work_date"],
            kind=data["kind"],
            part_name=data.get("part_name", ""),
            inspected_qty=data.get("inspected_qty"),
            defect_qty=data.get("defect_qty", 0),
            remark=data.get("remark", ""),
        )
        locked = Order.objects.select_for_update().get(pk=order.pk)
        syncOrderStageFromProductionActivity(order=locked, actor=request.user)
        inspection = OrderQualityInspection.objects.select_related("created_by").get(pk=inspection.pk)
        return ok(
            OrderQualityInspectionSerializer(inspection).data,
            message="已创建",
            request=request,
            status=201,
        )


class OrderQualityInspectionDetailView(APIView):
    permission_classes = [IsAuthenticated, IsProductionOrAdmin]

    def get_inspection(self, user, order_id, inspection_id):
        order = getOrderForUser(user, order_id)
        inspection = get_object_or_404(OrderQualityInspection, pk=inspection_id)
        if inspection.order_id != order.id:
            raise Http404
        return inspection

    @transaction.atomic
    def patch(self, request, order_id, inspection_id):
        inspection = self.get_inspection(request.user, order_id, inspection_id)
        serializer = OrderQualityInspectionWriteSerializer(
            data=request.data, instance=inspection, partial=True
        )
        if not serializer.is_valid():
            return fail("VALIDATION_ERROR", "校验失败", errors=serializer.errors, request=request)
        data = serializer.validated_data
        before = snapshot(inspection, QUALITY_INSPECTION_AUDIT_FIELDS)
        for field in QUALITY_INSPECTION_AUDIT_FIELDS:
            if field in data:
                setattr(inspection, field, data[field])
        inspection.save()
        recordAuditChanges(
            request,
            inspection,
            before,
            snapshot(inspection, QUALITY_INSPECTION_AUDIT_FIELDS),
            target_label=str(inspection.work_date),
            order=inspection.order,
        )
        inspection = OrderQualityInspection.objects.select_related("created_by").get(pk=inspection.pk)
        return ok(OrderQualityInspectionSerializer(inspection).data, message="已更新", request=request)

    @transaction.atomic
    def delete(self, request, order_id, inspection_id):
        inspection = self.get_inspection(request.user, order_id, inspection_id)
        recordAuditChanges(
            request,
            inspection,
            snapshot(inspection, QUALITY_INSPECTION_AUDIT_FIELDS),
            {},
            action=AuditLog.Action.DELETE,
            target_label=str(inspection.work_date),
            order=inspection.order,
        )
        inspection.delete()
        return ok({}, message="已删除", request=request)


class ProductionDefectReportTemplateView(APIView):
    """不良改善报告 Word 模板原样下载。仅生产或管理员。"""

    permission_classes = [IsAuthenticated, IsProductionOrAdmin]

    def get(self, request):
        lang = (request.query_params.get("lang") or "ko").strip() or "ko"
        template = PRODUCTION_DEFECT_TEMPLATES.get(lang)
        if template is None:
            return fail(
                "VALIDATION_ERROR",
                "校验失败",
                errors={"lang": "只支持 ko 或 zh"},
                request=request,
            )
        asset_name, download_name = template
        path = PRODUCTION_DEFECT_TEMPLATE_DIR / asset_name
        if not path.is_file():
            return fail(
                "PRODUCTION_TEMPLATE_MISSING",
                "不良报告模板不存在",
                request=request,
                status=404,
            )
        handle = open(path, "rb")
        response = FileResponse(
            handle,
            as_attachment=True,
            filename=download_name,
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        return response


class PurchasePoExtractListView(APIView):
    """Read-only purchase PO extract table for purchase role or admin."""

    permission_classes = [IsAuthenticated, IsPurchaseOrAdmin]

    def get(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
        qs = (
            PurchasePoExtract.objects.filter(order=order)
            .select_related("attachment")
            .prefetch_related("lines")
            .order_by("-id")
        )
        data = PurchasePoExtractSerializer(qs, many=True).data
        return ok(data, request=request)


class PurchasePoExtractBackfillView(APIView):
    """Queue extract for existing purchase-stage panel/bom xlsx attachments."""

    permission_classes = [IsAuthenticated, IsPurchaseOrAdmin]

    def post(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
        result = backfillPurchasePoExtractsForOrder(order.id)
        return ok(result, message="已处理补抽请求", request=request)


class PurchasePoExtractDeleteView(APIView):
    """Delete a failed purchase PO extract record (not the source attachment)."""

    permission_classes = [IsAuthenticated, IsPurchaseOrAdmin]

    def delete(self, request, order_id, extract_id):
        order = getOrderForUser(request.user, order_id)
        extract = PurchasePoExtract.objects.filter(order=order, pk=extract_id).first()
        if extract is None:
            return fail("NOT_FOUND", "提取记录不存在", request=request, status=404)
        if extract.status != PurchasePoExtract.Status.FAILED:
            return fail(
                "PURCHASE_PO_EXTRACT_NOT_DELETABLE",
                "仅失败的提取记录可删除",
                request=request,
                status=400,
            )
        extract.delete()
        return ok({"id": extract_id}, message="已删除失败提取记录", request=request)


class PurchaseSamplePriceSheetView(APIView):
    """Sample-price image HTML for an order (purchase/admin only)."""

    permission_classes = [IsAuthenticated, IsPurchaseOrAdmin]

    def get(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
        sheet = PurchaseSamplePriceSheet.objects.filter(order=order).first()
        if sheet is None:
            data = {"id": None, "image_html": "", "updated_at": None}
            return ok(data, request=request)
        return ok(
            PurchaseSamplePriceSheetSerializer(
                sheet, context={"request": request}
            ).data,
            request=request,
        )

    def put(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
        sheet = PurchaseSamplePriceSheet.objects.filter(order=order).first()
        serializer = PurchaseSamplePriceSheetSerializer(
            instance=sheet,
            data=request.data,
            context={"request": request},
        )
        if not serializer.is_valid():
            return fail(
                "VALIDATION_ERROR",
                "校验失败",
                errors=serializer.errors,
                request=request,
            )
        if sheet is None:
            sheet = serializer.save(order=order)
        else:
            sheet = serializer.save()
        return ok(
            PurchaseSamplePriceSheetSerializer(
                sheet, context={"request": request}
            ).data,
            message="样品价格已保存",
            request=request,
        )
