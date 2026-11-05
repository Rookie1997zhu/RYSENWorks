import logging
import os

from django.core.files.storage import default_storage
from collections import OrderedDict

from django.db.models import Count, Max, OuterRef, Prefetch, Q, Subquery
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated

from apps.archive.models import ArchiveFile, HistoricalOrder, HistoricalQuote
from apps.archive.serializers import (
    ArchiveFileBriefSerializer,
    BulkExtractSerializer,
    HistoricalOrderDetailSerializer,
    HistoricalOrderListSerializer,
    HistoricalQuoteBriefSerializer,
    HistoricalQuoteBulkSerializer,
    HistoricalQuoteDetailSerializer,
    HistoricalQuoteOrderGroupSerializer,
    HistoricalQuoteUpdateSerializer,
    quoteOrderTotals,
)
from apps.archive.services import enqueuePrimaryQuoteExtract
from apps.common.oss_storage import isOssStorage, ossConfigured
from apps.common.pagination import StandardPagination
from apps.common.permissions import IsAdminRole
from apps.common.response import fail, ok

logger = logging.getLogger(__name__)

PREVIEW_EXPIRES_SECONDS = 600


def _annotateHistoricalOrders(qs):
    primary_id = (
        ArchiveFile.objects.filter(
            historical_order_id=OuterRef("pk"),
            role=ArchiveFile.Role.PRIMARY_QUOTE,
        )
        .order_by("id")
        .values("id")[:1]
    )
    return qs.annotate(
        file_count=Count("files", distinct=True),
        quote_count=Count("quotes", distinct=True),
        primary_quote_file_id=Subquery(primary_id),
    )


class HistoricalOrderViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated, IsAdminRole]
    pagination_class = StandardPagination

    def get_serializer_class(self):
        if self.action == "retrieve":
            return HistoricalOrderDetailSerializer
        return HistoricalOrderListSerializer

    def get_queryset(self):
        qs = HistoricalOrder.objects.all().order_by("-year", "customer_folder", "order_code", "id")
        params = self.request.query_params

        customer_folder = (params.get("customer_folder") or "").strip()
        if customer_folder:
            qs = qs.filter(customer_folder__iexact=customer_folder)

        year = (params.get("year") or "").strip()
        if year.isdigit():
            qs = qs.filter(year=int(year))

        order_code = (params.get("order_code") or "").strip()
        if order_code:
            qs = qs.filter(order_code__icontains=order_code)

        category = (params.get("category") or "").strip()
        if category:
            qs = qs.filter(category=category)

        confidence = (params.get("confidence") or "").strip()
        if confidence:
            qs = qs.filter(confidence=confidence)

        batch_id = (params.get("batch_id") or "").strip()
        if batch_id:
            qs = qs.filter(batch_id=batch_id)

        q = (params.get("q") or "").strip()
        if q:
            qs = qs.filter(
                Q(order_code__icontains=q)
                | Q(order_folder__icontains=q)
                | Q(customer_folder__icontains=q)
                | Q(customer_name__icontains=q)
                | Q(notes__icontains=q)
            )

        if self.action == "retrieve":
            return qs.prefetch_related(
                Prefetch("files", queryset=ArchiveFile.objects.order_by("role", "oss_key")),
                Prefetch("quotes", queryset=HistoricalQuote.objects.order_by("-id")),
            )

        return _annotateHistoricalOrders(qs)

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        serializer = self.get_serializer(page if page is not None else queryset, many=True)
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return ok(serializer.data, request=request)

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        annotated = (
            _annotateHistoricalOrders(HistoricalOrder.objects.filter(pk=instance.pk))
            .prefetch_related(
                Prefetch("files", queryset=ArchiveFile.objects.order_by("role", "oss_key")),
                Prefetch("quotes", queryset=HistoricalQuote.objects.order_by("-id")),
            )
            .first()
        )
        serializer = self.get_serializer(annotated or instance)
        return ok(serializer.data, request=request)

    @action(detail=False, methods=["post"], url_path="extract")
    def extract(self, request):
        serializer = BulkExtractSerializer(data=request.data)
        if not serializer.is_valid():
            return fail("VALIDATION_ERROR", "参数不正确", errors=serializer.errors, request=request)

        data = serializer.validated_data
        qs = ArchiveFile.objects.filter(
            role=ArchiveFile.Role.PRIMARY_QUOTE,
        ).filter(Q(oss_key__iendswith=".xlsx") | Q(original_path__iendswith=".xlsx"))

        batch_id = (data.get("batch_id") or "").strip()
        if batch_id:
            qs = qs.filter(historical_order__batch_id=batch_id)
        confidence = (data.get("confidence") or "").strip()
        if confidence:
            qs = qs.filter(historical_order__confidence=confidence)

        limit = int(data.get("limit") or 50)
        file_ids = list(qs.order_by("id").values_list("id", flat=True)[:limit])
        jobs = []
        for file_id in file_ids:
            try:
                job_id = enqueuePrimaryQuoteExtract(file_id)
                jobs.append({"file_id": file_id, "job_id": job_id})
            except Exception:
                logger.exception("archive bulk enqueue failed file_id=%s", file_id)
                jobs.append({"file_id": file_id, "job_id": None, "error": "ENQUEUE_FAILED"})

        return ok({"enqueued": len([j for j in jobs if j.get("job_id")]), "jobs": jobs}, request=request)


class ArchiveFileViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated, IsAdminRole]
    pagination_class = StandardPagination
    serializer_class = ArchiveFileBriefSerializer
    queryset = ArchiveFile.objects.select_related("historical_order", "customer").all().order_by("id")

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params

        historical_order = (params.get("historical_order") or "").strip()
        if historical_order.isdigit():
            qs = qs.filter(historical_order_id=int(historical_order))

        role = (params.get("role") or "").strip()
        if role:
            qs = qs.filter(role=role)

        upload_status = (params.get("upload_status") or "").strip()
        if upload_status:
            qs = qs.filter(upload_status=upload_status)

        q = (params.get("q") or "").strip()
        if q:
            qs = qs.filter(Q(oss_key__icontains=q) | Q(original_path__icontains=q))

        return qs

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        serializer = self.get_serializer(page if page is not None else queryset, many=True)
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return ok(serializer.data, request=request)

    def retrieve(self, request, *args, **kwargs):
        return ok(self.get_serializer(self.get_object()).data, request=request)

    @action(detail=True, methods=["post"], url_path="preview")
    def preview(self, request, pk=None):
        archive_file = self.get_object()
        if archive_file.upload_status != ArchiveFile.UploadStatus.UPLOADED:
            return fail(
                "ARCHIVE_FILE_NOT_UPLOADED",
                "文件尚未标记为已上传，无法预览",
                request=request,
                status=400,
            )
        if not archive_file.oss_key:
            return fail("ARCHIVE_FILE_NO_KEY", "缺少 OSS Key", request=request, status=400)
        if not ossConfigured() or not isOssStorage():
            return fail(
                "ARCHIVE_OSS_NOT_CONFIGURED",
                "当前环境未配置私有 OSS，无法签发预览链接",
                request=request,
                status=503,
            )

        filename = os.path.basename(archive_file.oss_key.replace("\\", "/")) or "preview"
        try:
            url = default_storage.generateSignedUrl(
                archive_file.oss_key,
                expires=PREVIEW_EXPIRES_SECONDS,
                as_attachment=False,
                filename=filename,
            )
        except Exception:
            logger.exception(
                "archive preview sign failed file_id=%s oss_key=%s user=%s",
                archive_file.id,
                archive_file.oss_key,
                getattr(request.user, "id", None),
            )
            return fail(
                "ARCHIVE_PREVIEW_SIGN_FAILED",
                "签发预览链接失败",
                request=request,
                status=500,
            )

        return ok(
            {
                "url": url,
                "expires_in": PREVIEW_EXPIRES_SECONDS,
                "file_id": archive_file.id,
                "oss_key": archive_file.oss_key,
                "filename": filename,
                "mime": archive_file.mime,
            },
            request=request,
        )

    @action(detail=True, methods=["post"], url_path="extract")
    def extract(self, request, pk=None):
        archive_file = self.get_object()
        if archive_file.role != ArchiveFile.Role.PRIMARY_QUOTE:
            return fail("ARCHIVE_ROLE_INVALID", "仅支持 primary_quote 文件", request=request, status=400)
        if not archive_file.isXlsx:
            return fail("UNSUPPORTED_FORMAT", "仅支持 .xlsx", request=request, status=400)
        try:
            job_id = enqueuePrimaryQuoteExtract(archive_file.id)
        except Exception:
            logger.exception("archive enqueue failed file_id=%s", archive_file.id)
            return fail("ARCHIVE_ENQUEUE_FAILED", "入队失败", request=request, status=500)
        return ok({"file_id": archive_file.id, "job_id": job_id}, request=request)


class HistoricalQuoteViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, IsAdminRole]
    pagination_class = StandardPagination
    http_method_names = ["get", "patch", "post", "head", "options"]

    def get_queryset(self):
        qs = HistoricalQuote.objects.select_related(
            "historical_order", "source_file", "reviewed_by"
        ).all().order_by("-id")
        params = self.request.query_params

        historical_order = (params.get("historical_order") or "").strip()
        if historical_order.isdigit():
            qs = qs.filter(historical_order_id=int(historical_order))

        source_file = (params.get("source_file") or "").strip()
        if source_file.isdigit():
            qs = qs.filter(source_file_id=int(source_file))

        review_status = (params.get("review_status") or "").strip()
        if review_status:
            qs = qs.filter(review_status=review_status)

        confidence = (params.get("confidence") or params.get("extract_confidence") or "").strip()
        if confidence:
            qs = qs.filter(extract_confidence=confidence)

        currency = (params.get("currency") or "").strip().upper()
        if currency:
            qs = qs.filter(currency=currency)

        line_type = (params.get("line_type") or "").strip()
        if line_type:
            qs = qs.filter(line_type=line_type)

        customer = (params.get("customer") or "").strip()
        if customer.isdigit():
            qs = qs.filter(historical_order__customer_id=int(customer))

        quality = (params.get("quality") or "").strip().lower()
        if quality in {"junk", "ok"}:
            from apps.pricing.recall import qualityFilterQ

            if quality == "ok":
                qs = qs.filter(qualityFilterQ())
            else:
                qs = qs.exclude(qualityFilterQ())

        q = (params.get("q") or "").strip()
        if q:
            qs = qs.filter(
                Q(product_name__icontains=q)
                | Q(spec_summary__icontains=q)
                | Q(fee_label__icontains=q)
                | Q(historical_order__order_code__icontains=q)
            )

        return qs

    def get_serializer_class(self):
        if self.action in {"partial_update", "update"}:
            return HistoricalQuoteUpdateSerializer
        if self.action in {"bulk_approve", "bulk_reject"}:
            return HistoricalQuoteBulkSerializer
        if self.action == "retrieve":
            return HistoricalQuoteDetailSerializer
        return HistoricalQuoteBriefSerializer

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        view_mode = (request.query_params.get("view") or "flat").strip().lower()
        if view_mode == "by_order":
            return self._listByOrder(request, queryset)

        page = self.paginate_queryset(queryset)
        serializer = HistoricalQuoteBriefSerializer(
            page if page is not None else queryset, many=True
        )
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return ok(serializer.data, request=request)

    def _listByOrder(self, request, queryset):
        """Paginate by historical_order; each group contains all matching quote rows."""
        order_rows = list(
            queryset.values("historical_order_id")
            .annotate(latest_quote_id=Max("id"))
            .order_by("-latest_quote_id")
        )
        page = self.paginate_queryset(order_rows)
        page_rows = page if page is not None else order_rows
        order_ids = [
            row["historical_order_id"]
            for row in page_rows
            if row.get("historical_order_id") is not None
        ]
        quotes = list(
            queryset.filter(historical_order_id__in=order_ids)
            .select_related("historical_order", "source_file", "reviewed_by")
            .order_by("id")
        )
        grouped: OrderedDict[int, list] = OrderedDict((oid, []) for oid in order_ids)
        for quote in quotes:
            oid = quote.historical_order_id
            if oid in grouped:
                grouped[oid].append(quote)

        results = []
        for oid, rows in grouped.items():
            order = rows[0].historical_order if rows else None
            payload = {
                "historical_order_id": oid,
                "order_code": (getattr(order, "order_code", None) or "") if order else "",
                "order_product_name": (
                    (getattr(order, "product_name", None) or "") if order else ""
                ),
                "quote_count": len(rows),
                "totals": quoteOrderTotals(rows),
                "quotes": rows,
            }
            results.append(HistoricalQuoteOrderGroupSerializer(payload).data)

        if page is not None:
            return self.get_paginated_response(results)
        return ok(results, request=request)

    def retrieve(self, request, *args, **kwargs):
        return ok(HistoricalQuoteDetailSerializer(self.get_object()).data, request=request)

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = HistoricalQuoteUpdateSerializer(instance, data=request.data, partial=True)
        if not serializer.is_valid():
            return fail("VALIDATION_ERROR", "校验失败", errors=serializer.errors, request=request)
        old_confidence = instance.extract_confidence
        serializer.save()
        instance.refresh_from_db()
        if (
            "extract_confidence" in serializer.validated_data
            and instance.extract_confidence != old_confidence
        ):
            note = (serializer.validated_data.get("review_notes") or instance.review_notes or "").strip()
            stamp = f"[confidence {old_confidence}->{instance.extract_confidence}]"
            if stamp not in note:
                instance.review_notes = f"{note} {stamp}".strip()
                instance.save(update_fields=["review_notes", "updated_at"])
        return ok(HistoricalQuoteDetailSerializer(instance).data, message="已更新", request=request)

    def _bulkSetStatus(self, request, *, status_value: str, default_note: str):
        serializer = HistoricalQuoteBulkSerializer(data=request.data)
        if not serializer.is_valid():
            return fail("VALIDATION_ERROR", "校验失败", errors=serializer.errors, request=request)
        ids = serializer.validated_data["ids"]
        notes = (serializer.validated_data.get("review_notes") or "").strip() or default_note
        now = timezone.now()
        updated = HistoricalQuote.objects.filter(id__in=ids).update(
            review_status=status_value,
            reviewed_by=request.user,
            reviewed_at=now,
            review_notes=notes,
        )
        return ok({"updated": updated, "ids": ids, "review_status": status_value}, request=request)

    @action(detail=False, methods=["post"], url_path="bulk-approve")
    def bulk_approve(self, request):
        return self._bulkSetStatus(
            request,
            status_value=HistoricalQuote.ReviewStatus.APPROVED,
            default_note="bulk approve",
        )

    @action(detail=False, methods=["post"], url_path="bulk-reject")
    def bulk_reject(self, request):
        return self._bulkSetStatus(
            request,
            status_value=HistoricalQuote.ReviewStatus.REJECTED,
            default_note="bulk reject",
        )

    @action(detail=True, methods=["post"], url_path="approve")
    def approve(self, request, pk=None):
        quote = self.get_object()
        quote.review_status = HistoricalQuote.ReviewStatus.APPROVED
        quote.reviewed_by = request.user
        quote.reviewed_at = timezone.now()
        notes = (request.data.get("review_notes") or "").strip()
        if notes:
            quote.review_notes = notes
        quote.save(
            update_fields=["review_status", "reviewed_by", "reviewed_at", "review_notes", "updated_at"]
        )
        return ok(HistoricalQuoteDetailSerializer(quote).data, message="已通过", request=request)

    @action(detail=True, methods=["post"], url_path="reject")
    def reject(self, request, pk=None):
        quote = self.get_object()
        quote.review_status = HistoricalQuote.ReviewStatus.REJECTED
        quote.reviewed_by = request.user
        quote.reviewed_at = timezone.now()
        notes = (request.data.get("review_notes") or "").strip()
        if notes:
            quote.review_notes = notes
        quote.save(
            update_fields=["review_status", "reviewed_by", "reviewed_at", "review_notes", "updated_at"]
        )
        return ok(HistoricalQuoteDetailSerializer(quote).data, message="已驳回", request=request)
