import html
import os
import uuid
from datetime import timedelta

from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse
from django.utils import timezone
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.views import APIView

from apps.audit.models import AuditLog
from apps.audit.services import recordAuditChanges
from apps.common.gemini_translate import (
    GeminiNotConfiguredError,
    GeminiRateLimitError,
    GeminiTranslateError,
    translate_html,
)
from apps.common.oss_storage import scheduleStorageDeletesAfterCommit
from apps.common.permissions import IsAdminRole
from apps.common.response import fail, ok
from apps.orders.rich_media_urls import (
    markOssObjectExists,
    resignMediaSrc,
    resignRichMediaHtml,
    toStableMediaPath,
)

from .models import Announcement, AnnouncementAttachment, AnnouncementRead
from .serializers import AnnouncementSerializer, AttachmentSerializer

INTERNAL_ROLES = ("admin", "purchase", "warehouse", "production")
HIDE_DAYS = 7
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
ATTACHMENT_EXTENSIONS = IMAGE_EXTENSIONS | {".pdf", ".xlsx", ".xls", ".csv", ".docx", ".doc"}
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
AUDIT_FIELDS = ("title", "body_html", "starts_on", "ends_on", "popup", "link_url")


class IsInternalStaff(BasePermission):
    def has_permission(self, request, view):
        return getattr(request.user, "role", "") in INTERNAL_ROLES


class StaffView(APIView):
    permission_classes = [IsAuthenticated, IsInternalStaff]


class AdminView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]


def notFound(request):
    return fail("NOT_FOUND", "公告不存在", request=request, status=404)


def published():
    """到了开始日期的公告，过期的也算（列表里可回看）。"""
    return Announcement.objects.filter(starts_on__lte=timezone.localdate())


def active():
    today = timezone.localdate()
    return published().filter(Q(ends_on__isnull=True) | Q(ends_on__gte=today))


def _markRead(item, user):
    record, _ = AnnouncementRead.objects.get_or_create(announcement=item, user=user)
    if record.read_at is None:
        record.read_at = timezone.now()
        record.save(update_fields=["read_at"])


def _readIds(user):
    return set(
        AnnouncementRead.objects.filter(user=user, read_at__isnull=False).values_list("announcement_id", flat=True)
    )


def _rows(items, request):
    readIds = _readIds(request.user)
    data = AnnouncementSerializer(items, many=True, context={"request": request}).data
    return [{**row, "unread": row["id"] not in readIds} for row in data]


class AnnouncementListView(StaffView):
    def get(self, request):
        items = published().prefetch_related("attachments")
        return ok({"items": _rows(items, request)}, request=request)


class PopupView(StaffView):
    def get(self, request):
        hidden = AnnouncementRead.objects.filter(user=request.user, hidden_until__gt=timezone.now())
        items = (
            active()
            .filter(popup=True)
            .exclude(pk__in=hidden.values("announcement_id"))
            .prefetch_related("attachments")
        )
        return ok({"items": _rows(items, request)}, request=request)


class UnreadCountView(StaffView):
    def get(self, request):
        return ok({"unread": active().exclude(pk__in=_readIds(request.user)).count()}, request=request)


class AnnouncementDetailView(StaffView):
    def get(self, request, pk):
        item = published().filter(pk=pk).first()
        if item is None:
            return notFound(request)
        return ok(_rows([item], request)[0], request=request)


class ReadView(StaffView):
    def post(self, request, pk):
        item = published().filter(pk=pk).first()
        if item is None:
            return notFound(request)
        _markRead(item, request.user)
        return ok({}, request=request)


class HideView(StaffView):
    def post(self, request):
        ids = request.data.get("ids")
        if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
            return fail("VALIDATION_ERROR", "校验失败", errors={"ids": ["必填"]}, request=request)
        until = timezone.now() + timedelta(days=HIDE_DAYS)
        for item in published().filter(pk__in=ids[:200]):
            AnnouncementRead.objects.update_or_create(
                announcement=item, user=request.user, defaults={"hidden_until": until}
            )
        return ok({}, request=request)


class TranslateView(StaffView):
    def post(self, request, pk):
        item = published().filter(pk=pk).first()
        if item is None:
            return notFound(request)
        target = (request.data.get("target_lang") or "").strip()
        if target not in ("zh-CN", "ko-KR"):
            return fail("VALIDATION_ERROR", "无效目标语言", request=request)
        try:
            title = translate_html(html.escape(item.title), target, user_id=request.user.id)
            body = translate_html(item.body_html, target, user_id=request.user.id)
        except GeminiNotConfiguredError:
            return fail("GEMINI_NOT_CONFIGURED", "翻译服务未配置", request=request, status=503)
        except GeminiRateLimitError:
            return fail("GEMINI_RATE_LIMITED", "翻译请求过于频繁，请稍后再试", request=request, status=429)
        except GeminiTranslateError:
            return fail("GEMINI_TRANSLATE_FAILED", "翻译失败，请稍后重试", request=request, status=502)
        return ok(
            {"title": html.unescape(title), "body_html": resignRichMediaHtml(body, request)}, request=request
        )


def _auditValues(item):
    return {key: str(value) if value is not None else None for key, value in ((k, getattr(item, k)) for k in AUDIT_FIELDS)}


def _audit(request, item, before, after, action):
    recordAuditChanges(request, item, before, after, action=action, target_label=item.title)


class ManageListView(AdminView):
    def get(self, request):
        items = Announcement.objects.prefetch_related("attachments")
        data = AnnouncementSerializer(items, many=True, context={"request": request}).data
        return ok({"items": data}, request=request)

    def post(self, request):
        serializer = AnnouncementSerializer(data=request.data, context={"request": request})
        if not serializer.is_valid():
            return fail("VALIDATION_ERROR", "校验失败", errors=serializer.errors, request=request)
        with transaction.atomic():
            item = serializer.save(created_by=request.user)
            _audit(request, item, {}, _auditValues(item), AuditLog.Action.CREATE)
        return ok(serializer.data, message="已发布", request=request, status=201)


class ManageDetailView(AdminView):
    def patch(self, request, pk):
        item = Announcement.objects.filter(pk=pk).first()
        if item is None:
            return notFound(request)
        before = _auditValues(item)
        serializer = AnnouncementSerializer(item, data=request.data, partial=True, context={"request": request})
        if not serializer.is_valid():
            return fail("VALIDATION_ERROR", "校验失败", errors=serializer.errors, request=request)
        with transaction.atomic():
            item = serializer.save()
            _audit(request, item, before, _auditValues(item), AuditLog.Action.UPDATE)
        return ok(serializer.data, message="已保存", request=request)

    def delete(self, request, pk):
        item = Announcement.objects.filter(pk=pk).first()
        if item is None:
            return notFound(request)
        names = [row.file.name for row in item.attachments.all() if row.file]
        with transaction.atomic():
            _audit(request, item, _auditValues(item), {}, AuditLog.Action.DELETE)
            item.delete()
            scheduleStorageDeletesAfterCommit(names)
        return ok({}, message="已删除", request=request)


def _checkUpload(request, extensions):
    upload = request.FILES.get("file")
    if not upload:
        return None, "请上传文件"
    if os.path.splitext(upload.name)[1].lower() not in extensions:
        return None, "不支持的文件类型"
    if upload.size > MAX_UPLOAD_BYTES:
        return None, "单个文件不能超过 20 MB"
    return upload, ""


class ImageUploadView(AdminView):
    """正文里插的图片，和订单富文本一样走 rich_files。"""

    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        upload, error = _checkUpload(request, IMAGE_EXTENSIONS)
        if error:
            return fail("VALIDATION_ERROR", error, request=request)
        ext = os.path.splitext(upload.name)[1].lower()
        path = default_storage.save(f"rich_files/announcements/{uuid.uuid4().hex}{ext}", upload)
        markOssObjectExists(path, True)
        url = resignMediaSrc(toStableMediaPath(path), request)
        return ok({"url": url}, message="上传成功", request=request, status=201)


class AttachmentUploadView(AdminView):
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, pk):
        item = Announcement.objects.filter(pk=pk).first()
        if item is None:
            return notFound(request)
        upload, error = _checkUpload(request, ATTACHMENT_EXTENSIONS)
        if error:
            return fail("VALIDATION_ERROR", error, request=request)
        name = os.path.basename(upload.name)[-255:]
        # 存储名用随机串：原名只在下载时还原
        upload.name = f"{uuid.uuid4().hex}{os.path.splitext(name)[1].lower()}"
        row = AnnouncementAttachment.objects.create(
            announcement=item, file=upload, original_name=name, size=upload.size
        )
        return ok(AttachmentSerializer(row).data, message="已上传", request=request, status=201)


class AttachmentDeleteView(AdminView):
    def delete(self, request, pk):
        row = AnnouncementAttachment.objects.filter(pk=pk).first()
        if row is None:
            return notFound(request)
        with transaction.atomic():
            name = row.file.name
            row.delete()
            scheduleStorageDeletesAfterCommit([name])
        return ok({}, message="已删除", request=request)


class AttachmentDownloadView(StaffView):
    def get(self, request, pk):
        row = AnnouncementAttachment.objects.select_related("announcement").filter(pk=pk).first()
        visible = row and (
            request.user.role == "admin" or row.announcement.starts_on <= timezone.localdate()
        )
        if not visible:
            return notFound(request)
        return FileResponse(row.file.open("rb"), as_attachment=True, filename=row.original_name)
