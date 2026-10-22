from django.conf import settings
from django.core.paginator import EmptyPage, Paginator
from rest_framework import serializers
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.common.permissions import IsAdminRole, IsNotCustomerRole
from apps.common.response import fail, ok
from apps.hs_codes.imports import confirm_import_upload, discard_import_upload, load_import_preview, save_import_upload
from apps.hs_codes.services import HsImportError
from apps.hs_codes.views import SearchQuerySerializer
from apps.hs_vectors.services import HsAiError, RecommendDisabled, collect_candidates, hydrate_codes, recommend_codes


class RecommendationSerializer(serializers.Serializer):
    description = serializers.CharField(max_length=500)
    material = serializers.CharField(required=False, allow_blank=True, max_length=100)
    use = serializers.CharField(required=False, allow_blank=True, max_length=200)

    def validate(self, attrs):
        total = len(attrs.get("description") or "") + len(attrs.get("material") or "") + len(attrs.get("use") or "")
        if total > 800:
            raise serializers.ValidationError("描述、材质和用途合计过长")
        return attrs


class HsAiSearchView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request):
        query = SearchQuerySerializer(data=request.query_params)
        if not query.is_valid():
            return fail("VALIDATION_ERROR", "查询参数不正确", errors=query.errors, request=request)
        params = query.validated_data
        found = collect_candidates(params["q"], user_id=request.user.id)
        paginator = Paginator(found["codes"], params["page_size"])
        try:
            page = paginator.page(params["page"])
        except EmptyPage:
            page = paginator.page(paginator.num_pages or 1) if paginator.count else None
        page_codes = list(page.object_list) if page is not None else []
        sources = found.get("sources") or {}
        items = hydrate_codes(page_codes)
        for item in items:
            item["sources"] = sources.get(item["hs_code"], [])
        return ok(
            {
                "mode": found["mode"],
                "fallback_reason": found["fallback_reason"],
                "vector_reason": found["vector_reason"],
                "keywords": found["keywords"],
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


class HsRecommendationView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def post(self, request):
        body = RecommendationSerializer(data=request.data)
        if not body.is_valid():
            return fail("VALIDATION_ERROR", "请填写商品描述", errors=body.errors, request=request)
        data = body.validated_data
        try:
            result = recommend_codes(
                data["description"],
                data.get("material") or "",
                data.get("use") or "",
                user_id=request.user.id,
            )
        except RecommendDisabled:
            return fail("HS_AI_RECOMMEND_DISABLED", "AI 推荐尚未开放", request=request, status=403)
        except HsAiError as exc:
            return fail("HS_AI_UNAVAILABLE", "AI 暂不可用", errors={"reason": exc.reason}, request=request, status=503)
        return ok(result, request=request)


class HsImportUploadView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        upload = request.FILES.get("file")
        if upload is None:
            return fail("VALIDATION_ERROR", "请上传 xlsx 文件", request=request)
        if not str(upload.name).lower().endswith(".xlsx"):
            return fail("HS_IMPORT_INVALID", "只接受 xlsx 文件", request=request)
        if upload.size > settings.HS_UPLOAD_MAX_BYTES:
            return fail("HS_IMPORT_INVALID", "文件超过 20MB", request=request)
        token, _path = save_import_upload(upload, request.user.id)
        try:
            preview = load_import_preview(token)
        except HsImportError as exc:
            discard_import_upload(token)
            return fail("HS_IMPORT_INVALID", str(exc), request=request)
        return ok(preview, request=request)


class HsImportConfirmView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def post(self, request, import_id):
        try:
            result = confirm_import_upload(import_id)
        except HsImportError as exc:
            return fail("HS_IMPORT_INVALID", str(exc), request=request)
        return ok(result, request=request)
