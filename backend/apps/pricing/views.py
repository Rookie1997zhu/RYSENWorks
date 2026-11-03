from django.db import transaction
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated

from apps.common.pagination import StandardPagination
from apps.common.permissions import IsAdminRole
from apps.common.response import fail, ok
from apps.pricing.models import ExchangeRateSnapshot, PricingRule, PricingRuleVersion, QuoteDraft
from apps.pricing.serializers import (
    ExchangeRateCreateSerializer,
    ExchangeRateSerializer,
    PricingRuleDetailSerializer,
    PricingRuleListSerializer,
    PricingRuleVersionSerializer,
    PricingRuleWriteSerializer,
    PublishRuleSerializer,
    QuoteCalculateSerializer,
    QuoteDraftBriefSerializer,
    QuoteDraftDetailSerializer,
    QuoteDraftWriteSerializer,
    QuoteReviewSerializer,
    QuoteSuggestSerializer,
)
from apps.pricing.services import (
    PricingError,
    applyCalculationToDraft,
    assertDraftEditable,
    calculateFormula,
    matchEffectiveRuleVersion,
    publishRule,
)
from apps.pricing.suggest import applyAiToDraft, suggestQuoteDraft


class PricingRuleViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, IsAdminRole]
    pagination_class = StandardPagination
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = PricingRule.objects.select_related("current_version", "created_by").prefetch_related("versions")
        category = (self.request.query_params.get("category") or "").strip()
        if category:
            qs = qs.filter(category=category)
        lifecycle = (self.request.query_params.get("lifecycle") or "").strip()
        if lifecycle:
            qs = qs.filter(lifecycle=lifecycle)
        return qs.order_by("category", "name", "id")

    def get_serializer_class(self):
        if self.action == "retrieve":
            return PricingRuleDetailSerializer
        if self.action in {"create", "partial_update"}:
            return PricingRuleWriteSerializer
        if self.action == "publish":
            return PublishRuleSerializer
        return PricingRuleListSerializer

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        serializer = PricingRuleListSerializer(page if page is not None else queryset, many=True)
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return ok(serializer.data, request=request)

    def retrieve(self, request, *args, **kwargs):
        return ok(PricingRuleDetailSerializer(self.get_object()).data, request=request)

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        serializer = PricingRuleWriteSerializer(data=request.data)
        if not serializer.is_valid():
            return fail("VALIDATION_ERROR", "校验失败", errors=serializer.errors, request=request)
        data = serializer.validated_data
        rule = PricingRule.objects.create(
            name=data["name"],
            category=data["category"],
            lifecycle=PricingRule.Lifecycle.DRAFT,
            created_by=request.user,
        )
        version = PricingRuleVersion.objects.create(
            rule=rule,
            version=1,
            markup_rate=data["markup_rate"],
            cost_basis=data.get("cost_basis") or PricingRuleVersion.CostBasis.BOM_CNY,
            priority=data.get("priority") or 100,
            effective_from=data.get("effective_from"),
            effective_to=data.get("effective_to"),
            customer_id=data.get("customer"),
            notes=data.get("notes") or "",
            change_reason=data.get("change_reason") or "initial",
            is_published=False,
        )
        rule.current_version = version
        rule.save(update_fields=["current_version", "updated_at"])
        return ok(PricingRuleDetailSerializer(rule).data, request=request, status=201)

    @transaction.atomic
    def partial_update(self, request, *args, **kwargs):
        rule = self.get_object()
        serializer = PricingRuleWriteSerializer(data=request.data, partial=True)
        if not serializer.is_valid():
            return fail("VALIDATION_ERROR", "校验失败", errors=serializer.errors, request=request)
        data = serializer.validated_data
        if "name" in data:
            rule.name = data["name"]
        if "category" in data:
            rule.category = data["category"]

        latest = rule.versions.order_by("-version", "-id").first()
        if latest is None:
            return fail("VALIDATION_ERROR", "规则缺少版本", request=request)

        if latest.is_published:
            working = PricingRuleVersion.objects.create(
                rule=rule,
                version=latest.version + 1,
                markup_rate=data.get("markup_rate", latest.markup_rate),
                cost_basis=data.get("cost_basis", latest.cost_basis),
                priority=data.get("priority", latest.priority),
                effective_from=data.get("effective_from", latest.effective_from),
                effective_to=data.get("effective_to", latest.effective_to),
                customer_id=data["customer"] if "customer" in data else latest.customer_id,
                notes=data.get("notes", latest.notes),
                change_reason=data.get("change_reason") or "",
                is_published=False,
            )
        else:
            working = latest
            for field in ("markup_rate", "cost_basis", "priority", "effective_from", "effective_to", "notes", "change_reason"):
                if field in data:
                    setattr(working, field, data[field])
            if "customer" in data:
                working.customer_id = data["customer"]
            working.save()

        rule.lifecycle = PricingRule.Lifecycle.DRAFT if not working.is_published else rule.lifecycle
        rule.current_version = working
        rule.save(update_fields=["name", "category", "lifecycle", "current_version", "updated_at"])
        return ok(PricingRuleDetailSerializer(rule).data, request=request)

    @action(detail=True, methods=["post"])
    def publish(self, request, pk=None):
        rule = self.get_object()
        serializer = PublishRuleSerializer(data=request.data)
        if not serializer.is_valid():
            return fail("VALIDATION_ERROR", "校验失败", errors=serializer.errors, request=request)
        try:
            publishRule(rule, user=request.user, change_reason=serializer.validated_data.get("change_reason") or "")
        except PricingError as exc:
            return fail(exc.code, exc.message, errors=exc.details, request=request)
        rule.refresh_from_db()
        return ok(PricingRuleDetailSerializer(rule).data, request=request)

    @action(detail=False, methods=["get"])
    def effective(self, request):
        category = (request.query_params.get("category") or "").strip()
        customer_raw = (request.query_params.get("customer_id") or "").strip()
        customer_id = int(customer_raw) if customer_raw.isdigit() else None
        if not category:
            return fail("VALIDATION_ERROR", "category 必填", request=request)
        try:
            version = matchEffectiveRuleVersion(category=category, customer_id=customer_id)
        except PricingError as exc:
            return fail(exc.code, exc.message, errors=exc.details, request=request)
        return ok(
            {
                "rule_id": version.rule_id,
                "rule_name": version.rule.name,
                "version": PricingRuleVersionSerializer(version).data,
            },
            request=request,
        )


class ExchangeRateViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, IsAdminRole]
    pagination_class = StandardPagination
    http_method_names = ["get", "post", "head", "options"]
    queryset = ExchangeRateSnapshot.objects.all().order_by("-captured_at", "-id")

    def get_serializer_class(self):
        if self.action == "create":
            return ExchangeRateCreateSerializer
        return ExchangeRateSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        active = (self.request.query_params.get("is_active") or "").strip().lower()
        if active in {"1", "true", "yes"}:
            qs = qs.filter(is_active=True)
        elif active in {"0", "false", "no"}:
            qs = qs.filter(is_active=False)
        return qs

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        serializer = ExchangeRateSerializer(page if page is not None else queryset, many=True)
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return ok(serializer.data, request=request)

    def retrieve(self, request, *args, **kwargs):
        return ok(ExchangeRateSerializer(self.get_object()).data, request=request)

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        serializer = ExchangeRateCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return fail("VALIDATION_ERROR", "校验失败", errors=serializer.errors, request=request)
        data = serializer.validated_data
        activate = data.get("activate", True)
        if activate:
            ExchangeRateSnapshot.objects.filter(is_active=True).update(is_active=False)
        snap = ExchangeRateSnapshot.objects.create(
            pair=ExchangeRateSnapshot.Pair.CNY_KRW,
            rate=data["rate"],
            source=ExchangeRateSnapshot.Source.MANUAL,
            captured_at=data.get("captured_at") or timezone.now(),
            business_date=data.get("business_date"),
            is_active=activate,
            notes=data.get("notes") or "",
            created_by=request.user,
        )
        return ok(ExchangeRateSerializer(snap).data, request=request, status=201)

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        snap = self.get_object()
        snap.is_active = False
        snap.save(update_fields=["is_active"])
        return ok(ExchangeRateSerializer(snap).data, request=request)


class QuoteDraftViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, IsAdminRole]
    pagination_class = StandardPagination
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = QuoteDraft.objects.select_related(
            "customer",
            "pricing_rule_version",
            "fx_snapshot",
            "created_by",
            "approved_by",
        )
        status = (self.request.query_params.get("status") or "").strip()
        if status:
            qs = qs.filter(status=status)
        category = (self.request.query_params.get("category") or "").strip()
        if category:
            qs = qs.filter(category=category)
        return qs.order_by("-id")

    def get_serializer_class(self):
        if self.action == "retrieve":
            return QuoteDraftDetailSerializer
        if self.action in {"create", "partial_update", "calculate"}:
            return QuoteDraftWriteSerializer
        if self.action == "suggest":
            return QuoteSuggestSerializer
        if self.action in {"submit", "approve", "reject"}:
            return QuoteReviewSerializer
        return QuoteDraftBriefSerializer

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        serializer = QuoteDraftBriefSerializer(page if page is not None else queryset, many=True)
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return ok(serializer.data, request=request)

    def retrieve(self, request, *args, **kwargs):
        return ok(QuoteDraftDetailSerializer(self.get_object()).data, request=request)

    def _runCalculate(self, data):
        return calculateFormula(
            cost_cny=data["cost_cny"],
            category=data["category"],
            customer_id=data.get("customer"),
            fx_snapshot_id=data.get("fx_snapshot_id"),
        )

    @action(detail=False, methods=["post"])
    def calculate(self, request):
        serializer = QuoteCalculateSerializer(data=request.data)
        if not serializer.is_valid():
            return fail("VALIDATION_ERROR", "校验失败", errors=serializer.errors, request=request)
        try:
            result = self._runCalculate(serializer.validated_data)
        except PricingError as exc:
            return fail(exc.code, exc.message, errors=exc.details, request=request)
        return ok(result.calc_payload, request=request)

    def _runSuggest(self, data):
        return suggestQuoteDraft(
            product_name=data.get("product_name") or "",
            spec_summary=data.get("spec_summary") or "",
            qty=data.get("qty"),
            category=data["category"],
            customer_id=data.get("customer"),
            cost_cny=data["cost_cny"],
            fx_snapshot_id=data.get("fx_snapshot_id"),
            operator_id=getattr(self.request.user, "id", None),
        )

    @action(detail=False, methods=["post"])
    def suggest(self, request):
        serializer = QuoteSuggestSerializer(data=request.data)
        if not serializer.is_valid():
            return fail("VALIDATION_ERROR", "校验失败", errors=serializer.errors, request=request)
        result = self._runSuggest(serializer.validated_data)
        return ok(
            {
                "formula": result.formula,
                "ai": result.ai,
                "candidates_brief": result.candidates_brief,
            },
            request=request,
        )

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        serializer = QuoteDraftWriteSerializer(data=request.data)
        if not serializer.is_valid():
            return fail("VALIDATION_ERROR", "校验失败", errors=serializer.errors, request=request)
        data = serializer.validated_data
        with_ai = bool(data.pop("with_ai", False))
        try:
            result = self._runCalculate(data)
        except PricingError as exc:
            return fail(exc.code, exc.message, errors=exc.details, request=request)

        draft = QuoteDraft.objects.create(
            product_name=data.get("product_name") or "",
            spec_summary=data.get("spec_summary") or "",
            qty=data.get("qty"),
            category=data["category"],
            customer_id=data.get("customer"),
            cost_cny=data["cost_cny"],
            cost_date=data.get("cost_date"),
            source_quote_id=data.get("source_quote"),
            status=QuoteDraft.Status.DRAFT,
            created_by=request.user,
        )
        applyCalculationToDraft(draft, result)
        if with_ai:
            suggest = self._runSuggest(
                {
                    **data,
                    "cost_cny": draft.cost_cny,
                    "category": draft.category,
                    "customer": draft.customer_id,
                }
            )
            applyAiToDraft(draft, suggest)
        draft.refresh_from_db()
        return ok(QuoteDraftDetailSerializer(draft).data, request=request, status=201)

    @transaction.atomic
    def partial_update(self, request, *args, **kwargs):
        draft = self.get_object()
        try:
            assertDraftEditable(draft)
        except PricingError as exc:
            return fail(exc.code, exc.message, request=request)

        serializer = QuoteDraftWriteSerializer(data=request.data, partial=True)
        if not serializer.is_valid():
            return fail("VALIDATION_ERROR", "校验失败", errors=serializer.errors, request=request)
        data = serializer.validated_data
        with_ai = bool(data.pop("with_ai", False))

        for field in ("product_name", "spec_summary", "qty", "category", "cost_cny", "cost_date"):
            if field in data:
                setattr(draft, field, data[field])
        if "customer" in data:
            draft.customer_id = data["customer"]
        if "source_quote" in data:
            draft.source_quote_id = data["source_quote"]
        if draft.status == QuoteDraft.Status.REJECTED:
            draft.status = QuoteDraft.Status.DRAFT
        draft.save()

        calc_input = {
            "cost_cny": draft.cost_cny,
            "category": draft.category,
            "customer": draft.customer_id,
            "fx_snapshot_id": data.get("fx_snapshot_id"),
        }
        try:
            result = self._runCalculate(calc_input)
        except PricingError as exc:
            return fail(exc.code, exc.message, errors=exc.details, request=request)
        applyCalculationToDraft(draft, result)
        if with_ai:
            suggest = self._runSuggest(
                {
                    "product_name": draft.product_name,
                    "spec_summary": draft.spec_summary,
                    "qty": draft.qty,
                    "category": draft.category,
                    "customer": draft.customer_id,
                    "cost_cny": draft.cost_cny,
                    "fx_snapshot_id": data.get("fx_snapshot_id"),
                }
            )
            applyAiToDraft(draft, suggest)
        draft.refresh_from_db()
        return ok(QuoteDraftDetailSerializer(draft).data, request=request)

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        draft = self.get_object()
        try:
            assertDraftEditable(draft)
        except PricingError as exc:
            return fail(exc.code, exc.message, request=request)
        if draft.formula_krw is None:
            return fail("VALIDATION_ERROR", "请先完成公式计算", request=request)
        serializer = QuoteReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=False)
        draft.status = QuoteDraft.Status.PENDING_APPROVAL
        if serializer.is_valid() and serializer.validated_data.get("review_notes"):
            draft.review_notes = serializer.validated_data["review_notes"]
        draft.save(update_fields=["status", "review_notes", "updated_at"])
        return ok(QuoteDraftDetailSerializer(draft).data, request=request)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        draft = self.get_object()
        if draft.status not in {QuoteDraft.Status.PENDING_APPROVAL, QuoteDraft.Status.DRAFT}:
            return fail("PRICING_DRAFT_NOT_EDITABLE", "当前状态不可审批通过", request=request)
        if draft.formula_krw is None:
            return fail("VALIDATION_ERROR", "缺少公式结果，无法审批", request=request)
        serializer = QuoteReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=False)
        draft.status = QuoteDraft.Status.APPROVED
        draft.approved_by = request.user
        draft.approved_at = timezone.now()
        if serializer.is_valid() and serializer.validated_data.get("review_notes") is not None:
            draft.review_notes = serializer.validated_data.get("review_notes") or draft.review_notes
        draft.save(update_fields=["status", "approved_by", "approved_at", "review_notes", "updated_at"])
        return ok(QuoteDraftDetailSerializer(draft).data, request=request)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        draft = self.get_object()
        if draft.status in {QuoteDraft.Status.APPROVED}:
            return fail("PRICING_DRAFT_NOT_EDITABLE", "已通过草稿不可驳回", request=request)
        serializer = QuoteReviewSerializer(data=request.data)
        if not serializer.is_valid():
            return fail("VALIDATION_ERROR", "校验失败", errors=serializer.errors, request=request)
        draft.status = QuoteDraft.Status.REJECTED
        draft.review_notes = serializer.validated_data.get("review_notes") or ""
        draft.save(update_fields=["status", "review_notes", "updated_at"])
        return ok(QuoteDraftDetailSerializer(draft).data, request=request)
