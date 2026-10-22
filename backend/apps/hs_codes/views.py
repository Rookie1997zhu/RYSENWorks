from decimal import Decimal

from django.core.paginator import EmptyPage, Paginator
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.common.pagination import StandardPagination
from apps.common.permissions import IsNotCustomerRole
from apps.common.response import fail, ok
from apps.hs_codes.models import HsCategory, HsCode, HsImportMeta, HsProductName
from apps.hs_codes.services import category_tree, local_today, search_codes, tariff_queryset


class SearchQuerySerializer(serializers.Serializer):
    q = serializers.CharField(allow_blank=False, trim_whitespace=True)
    page = serializers.IntegerField(required=False, min_value=1, default=1)
    page_size = serializers.IntegerField(required=False, min_value=1, max_value=StandardPagination.max_page_size, default=20)


class TreeQuerySerializer(serializers.Serializer):
    prefix = serializers.CharField(required=False, allow_blank=True, default="")


class TariffQuerySerializer(serializers.Serializer):
    date = serializers.DateField(required=False)
    all = serializers.CharField(required=False, allow_blank=True, default="")


def _decimal(value):
    if value is None:
        return None
    return format(value.quantize(Decimal("0.0001")), "f")


def _tariff_payload(item):
    return {
        "id": item.id,
        "hs_code": item.hs_code,
        "tariff_type": item.tariff_type,
        "rate_raw": _decimal(item.rate_raw),
        "amount_per_unit": _decimal(item.amount_per_unit),
        "base_price": _decimal(item.base_price),
        "country_scope_code": item.country_scope_code,
        "purpose_rate_code": item.purpose_rate_code,
        "effective_from": item.effective_from,
        "effective_to": item.effective_to,
        "in_hs_master": item.in_hs_master,
        "source_file": item.source_file,
        "agreement_name": item.agreement_name,
    }


class HsSearchView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request):
        query = SearchQuerySerializer(data=request.query_params)
        if not query.is_valid():
            return fail("VALIDATION_ERROR", "查询参数不正确", errors=query.errors, request=request)
        params = query.validated_data
        matches = search_codes(params["q"])
        paginator = Paginator(matches, params["page_size"])
        try:
            page = paginator.page(params["page"])
        except EmptyPage:
            page = paginator.page(paginator.num_pages or 1) if paginator.count else None
        items = []
        if page is not None:
            items = [
                {"hs_code": code, "name_ko_official": name_ko, "name_en_official": name_en}
                for code, name_ko, name_en in page.object_list
            ]
        return ok(
            {
                "items": items,
                "pagination": {
                    "count": paginator.count,
                    "page": page.number if page is not None else 1,
                    "page_size": params["page_size"],
                    "total_pages": paginator.num_pages,
                },
            },
            request=request,
        )


class HsTreeView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request):
        query = TreeQuerySerializer(data=request.query_params)
        if not query.is_valid():
            return fail("VALIDATION_ERROR", "查询参数不正确", errors=query.errors, request=request)
        try:
            items = category_tree(query.validated_data["prefix"])
        except ValueError as exc:
            return fail("VALIDATION_ERROR", str(exc), request=request)
        return ok({"prefix": query.validated_data["prefix"], "items": items}, request=request)


class HsDetailView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request, hs_code):
        code = HsCode.objects.filter(pk=hs_code).first()
        if code is None:
            return fail("NOT_FOUND", "编码不存在", request=request, status=404)
        category = HsCategory.objects.filter(hs_code=hs_code).first()
        names = [
            {
                "name_id": item.name_id,
                "name_ko_official": item.name_ko_official,
                "name_en_official": item.name_en_official,
                "spec_ko": item.spec_ko,
                "spec_en": item.spec_en,
                "spec_value": item.spec_value,
                "detail": item.detail,
                "valid_from": item.valid_from,
                "valid_to": item.valid_to,
                "purpose_type": item.purpose_type,
            }
            for item in HsProductName.objects.filter(hs_code=hs_code)
        ]
        category_payload = None
        if category is not None:
            category_payload = {
                "chapter_2": category.chapter_2,
                "heading_4": category.heading_4,
                "subheading_6": category.subheading_6,
                "item_10": category.item_10,
                "nature_major_code": category.nature_major_code,
                "nature_major_name": category.nature_major_name,
                "nature_mid_code": category.nature_mid_code,
                "nature_mid_name": category.nature_mid_name,
                "nature_minor_code": category.nature_minor_code,
                "nature_minor_name": category.nature_minor_name,
            }
        return ok(
            {
                "hs_code": code.hs_code,
                "name_ko_official": code.name_ko_official,
                "name_en_official": code.name_en_official,
                "effective_from": code.effective_from,
                "effective_to": code.effective_to,
                "quantity_unit": code.quantity_unit,
                "weight_unit": code.weight_unit,
                "description": code.description,
                "source_file": code.source_file,
                "product_names": names,
                "category": category_payload,
            },
            request=request,
        )


class HsTariffView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request, hs_code):
        if not HsCode.objects.filter(pk=hs_code).exists():
            return fail("NOT_FOUND", "编码不存在", request=request, status=404)
        query = TariffQuerySerializer(data=request.query_params)
        if not query.is_valid():
            return fail("VALIDATION_ERROR", "查询参数不正确", errors=query.errors, request=request)
        include_all = query.validated_data.get("all") == "1"
        on_date = query.validated_data.get("date") or local_today()
        rows = tariff_queryset(hs_code, on_date=on_date, include_all=include_all)
        return ok(
            {
                "hs_code": hs_code,
                "date": None if include_all else on_date,
                "items": [_tariff_payload(item) for item in rows],
            },
            request=request,
        )


class HsMetaView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request):
        items = [
            {
                "dataset": item.dataset,
                "source_filename": item.source_filename,
                "source_sheet": item.source_sheet,
                "rows_exported": item.rows_exported,
                "official_data_date": item.official_data_date,
                "note": item.note,
                "imported_at": item.imported_at,
            }
            for item in HsImportMeta.objects.all()
        ]
        imported_at = max((item["imported_at"] for item in items), default=None)
        from apps.hs_vectors.services import ai_availability

        return ok({"imported_at": imported_at, "items": items, **ai_availability()}, request=request)
