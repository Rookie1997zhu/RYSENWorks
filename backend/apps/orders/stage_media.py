import mimetypes
import os

from django.conf import settings
from django.contrib.auth import get_user_model
from django.http import Http404, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView

from apps.common.oss_storage import isOssStorage
from apps.common.permissions import canViewStageFiles
from apps.common.response import fail, ok
from apps.common.signed_access import unsignPayload
from apps.common.streaming import resolveFieldSource, streamFileResponse
from apps.orders.access import getOrderForUser
from apps.orders.archive_service import (
    archiveMaxFiles,
    buildFolderArchiveEntries,
    streamFolderZipResponse,
)
from apps.orders.models import StageAttachment, StageFolder
from apps.orders.stage_media_urls import buildFolderArchiveSignedUrl


def _signedMaxAge() -> int:
    return int(getattr(settings, "STAGE_MEDIA_SIGNED_MAX_AGE", 3600))


def _previewRedirectEnabled() -> bool:
    return bool(getattr(settings, "OSS_PREVIEW_REDIRECT", False))


def _resolveUserFromRequest(request, payload_user_id: int | None):
    if request.user and request.user.is_authenticated:
        if payload_user_id and request.user.id != payload_user_id:
            raise Http404
        return request.user
    if payload_user_id:
        return get_object_or_404(get_user_model(), pk=payload_user_id)
    return None


class StageAttachmentContentView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, order_id, stage, attachment_id):
        token = request.query_params.get("token")
        purpose = request.query_params.get("purpose", "download")

        if token:
            try:
                payload = unsignPayload(token, max_age=_signedMaxAge())
            except ValueError as exc:
                return fail(str(exc), "链接无效或已过期", request=request, status=403)
            if payload.get("kind") != "attachment":
                raise Http404
            if (
                payload.get("attachment_id") != attachment_id
                or payload.get("order_id") != order_id
                or payload.get("stage") != stage
            ):
                raise Http404
            user = _resolveUserFromRequest(request, payload.get("user_id"))
            if user is None:
                return fail("AUTH_UNAUTHORIZED", "未认证", request=request, status=401)
            purpose = payload.get("purpose") or purpose
        else:
            user = _resolveUserFromRequest(request, None)
            if user is None:
                return fail("AUTH_UNAUTHORIZED", "未认证", request=request, status=401)

        order = getOrderForUser(user, order_id)
        if not canViewStageFiles(user, stage):
            return fail("AUTH_FORBIDDEN", "无权查看该阶段文件", request=request, status=403)

        attachment = get_object_or_404(StageAttachment, pk=attachment_id, order=order, stage=stage)

        if purpose == "preview" and attachment.preview_pdf:
            file_field = attachment.preview_pdf
            filename = os.path.basename(file_field.name)
            inline = True
        else:
            if not attachment.file:
                raise Http404
            file_field = attachment.file
            filename = attachment.original_name or os.path.basename(file_field.name)
            inline = purpose == "preview" and (filename.lower().endswith(".pdf") or attachment.is_image)

        storage = file_field.storage
        # 下载始终可 302；预览仅在自定义域名就绪且开关开启时 302，否则同域流式（避免默认域名强制 attachment 白屏）
        if isOssStorage(storage) and (not inline or _previewRedirectEnabled()):
            signed = storage.generateSignedUrl(
                file_field.name,
                as_attachment=not inline,
                filename=filename,
            )
            return HttpResponseRedirect(signed)

        file_size, open_full, open_range, last_modified = resolveFieldSource(file_field)
        content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        if purpose == "preview" and attachment.preview_pdf:
            etag_key = f"att-{attachment.id}-preview-{file_size}"
        else:
            etag_key = f"att-{attachment.id}-file-{file_size}"
        return streamFileResponse(
            request,
            file_size=file_size,
            open_full=open_full,
            open_range=open_range,
            content_type=content_type,
            filename=filename,
            inline=inline,
            etag_key=etag_key,
            last_modified=last_modified,
        )


def _prepareFolderArchive(order, stage: str, resolved_folder_id: int | None):
    folders = list(StageFolder.objects.filter(order=order, stage=stage))
    attachments = list(
        StageAttachment.objects.filter(
            order=order, stage=stage, display_zone=StageAttachment.DisplayZone.PANEL
        )
    )
    if resolved_folder_id is not None:
        valid_ids = {folder.id for folder in folders}
        if resolved_folder_id not in valid_ids:
            return None, ("VALIDATION_ERROR", "文件夹不存在", 400)
        folder_name = next(folder.name for folder in folders if folder.id == resolved_folder_id)
    else:
        folder_name = "root"

    empty_dirs, files = buildFolderArchiveEntries(folders, attachments, resolved_folder_id)
    if not empty_dirs and not files:
        return None, ("FOLDER_ARCHIVE_EMPTY", "当前目录没有可下载的内容", 400)

    max_files = archiveMaxFiles()
    if len(files) > max_files:
        return None, (
            "FOLDER_ARCHIVE_TOO_MANY_FILES",
            f"当前目录文件过多（{len(files)} 个，上限 {max_files} 个），请进入子文件夹分批下载",
            400,
        )

    return (folder_name, empty_dirs, files), None


class StageFolderArchiveView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, order_id, stage, folder_id):
        token = request.query_params.get("token")
        resolved_folder_id = None if folder_id == "root" else int(folder_id)

        if token:
            try:
                payload = unsignPayload(token, max_age=_signedMaxAge())
            except ValueError as exc:
                return fail(str(exc), "链接无效或已过期", request=request, status=403)
            if payload.get("kind") != "folder_archive":
                raise Http404
            if payload.get("order_id") != order_id or payload.get("stage") != stage:
                raise Http404
            if payload.get("folder_id") != resolved_folder_id:
                raise Http404
            user = _resolveUserFromRequest(request, payload.get("user_id"))
        else:
            user = _resolveUserFromRequest(request, None)

        if user is None:
            return fail("AUTH_UNAUTHORIZED", "未认证", request=request, status=401)

        order = getOrderForUser(user, order_id)
        if not canViewStageFiles(user, stage):
            return fail("AUTH_FORBIDDEN", "无权查看该阶段文件", request=request, status=403)

        prepared, err = _prepareFolderArchive(order, stage, resolved_folder_id)
        if err:
            code, message, status_code = err
            return fail(code, message, request=request, status=status_code)

        folder_name, empty_dirs, files = prepared
        archive_label = f"{order.order_no}_{stage}_{folder_name}"
        return streamFolderZipResponse(archive_label, empty_dirs, files)


class StageFolderArchiveIssueView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, order_id, stage, folder_id):
        order = getOrderForUser(request.user, order_id)
        if not canViewStageFiles(request.user, stage):
            return fail("AUTH_FORBIDDEN", "无权查看该阶段文件", request=request, status=403)
        resolved_folder_id = None if folder_id == "root" else int(folder_id)
        _, err = _prepareFolderArchive(order, stage, resolved_folder_id)
        if err:
            code, message, status_code = err
            return fail(code, message, request=request, status=status_code)
        url = buildFolderArchiveSignedUrl(request, order_id, stage, resolved_folder_id)
        return ok({"url": url}, request=request)
