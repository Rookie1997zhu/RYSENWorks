"""Tests for streaming folder ZIP archive, OSS chunked stream, and preflight checks."""
from __future__ import annotations

import io
import zipfile
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.common.oss_storage import _OssChunkStream
from apps.common.signed_access import signPayload
from apps.orders.archive_service import compressionForPath, iterZipStream
from apps.orders.models import Order, StageAttachment, StageFolder

User = get_user_model()


class _FakeOssResp:
    def __init__(self):
        self.released = False
        self.closed = False

    def release_conn(self):
        self.released = True

    def close(self):
        self.closed = True


class _StrictChunkedOssResult:
    """Forbids whole-body read(); records every bounded read(size) and close."""

    def __init__(self, payload: bytes):
        self._buf = io.BytesIO(payload)
        self.read_sizes: list[int] = []
        self.closed = False
        self.resp = _FakeOssResp()

    def read(self, amt=None):
        if amt is None or amt <= 0:
            raise AssertionError("unbounded read() is forbidden for streaming archive")
        self.read_sizes.append(amt)
        return self._buf.read(amt)

    def close(self):
        self.closed = True


class _FakeStreamingStorage:
    def __init__(self, payloads: dict[str, bytes]):
        self.payloads = payloads
        self.results: dict[str, _StrictChunkedOssResult] = {}

    def openStream(self, name: str):
        res = _StrictChunkedOssResult(self.payloads[name])
        self.results[name] = res
        return _OssChunkStream(res)


@override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)
class FolderArchiveStreamingTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="arch_admin", password="x", role="admin")
        self.customer_user = User.objects.create_user(
            username="arch_cust", password="x", role="customer"
        )
        self.customer = Customer.objects.create(name="HM", name_en="HELLO")
        self.order = Order.objects.create(
            order_no="RY-ARCH-001",
            customer=self.customer,
            delivery_date="2026-05-01",
            start_date="2026-04-01",
            created_by=self.admin,
        )
        self.client.force_authenticate(self.admin)

    def test_compression_strategy(self):
        self.assertEqual(compressionForPath("report.xlsx"), zipfile.ZIP_STORED)
        self.assertEqual(compressionForPath("doc.pdf"), zipfile.ZIP_STORED)
        self.assertEqual(compressionForPath("photo.JPG"), zipfile.ZIP_STORED)
        self.assertEqual(compressionForPath("pic.png"), zipfile.ZIP_STORED)
        self.assertEqual(compressionForPath("data.csv"), zipfile.ZIP_DEFLATED)
        self.assertEqual(compressionForPath("notes.txt"), zipfile.ZIP_DEFLATED)

    def test_oss_chunked_stream_emits_before_all_files_read_and_releases_connections(self):
        storage = _FakeStreamingStorage(
            {
                "a.pdf": b"P" * (1024 * 128),
                "b.txt": b"hello world\n" * 5000,
            }
        )
        att_a = SimpleNamespace(pk=1, file=SimpleNamespace(name="a.pdf", storage=storage))
        att_b = SimpleNamespace(pk=2, file=SimpleNamespace(name="b.txt", storage=storage))

        gen = iterZipStream(["empty_sub/"], [("a.pdf", att_a), ("b.txt", att_b)])
        first_chunk = next(gen)
        self.assertTrue(len(first_chunk) > 0)
        # 尚未读取第二个文件就已经吐出首块 ZIP 数据
        self.assertNotIn("b.txt", storage.results)

        rest = b"".join(gen)
        archive_bytes = first_chunk + rest
        with zipfile.ZipFile(io.BytesIO(archive_bytes), "r") as zf:
            names = set(zf.namelist())
            self.assertIn("empty_sub/", names)
            self.assertIn("a.pdf", names)
            self.assertIn("b.txt", names)
            self.assertEqual(zf.getinfo("a.pdf").compress_type, zipfile.ZIP_STORED)
            self.assertEqual(zf.getinfo("b.txt").compress_type, zipfile.ZIP_DEFLATED)
            self.assertEqual(zf.read("a.pdf"), storage.payloads["a.pdf"])
            self.assertEqual(zf.read("b.txt"), storage.payloads["b.txt"])

        for key in ("a.pdf", "b.txt"):
            res = storage.results[key]
            self.assertTrue(res.closed)
            self.assertTrue(res.resp.released)
            self.assertTrue(res.resp.closed)
            self.assertTrue(all(size > 0 for size in res.read_sizes))

    def test_oss_chunked_stream_releases_connection_on_early_close(self):
        storage = _FakeStreamingStorage({"big.pdf": b"X" * (1024 * 256)})
        att = SimpleNamespace(pk=1, file=SimpleNamespace(name="big.pdf", storage=storage))
        gen = iterZipStream([], [("big.pdf", att)])
        first_chunk = next(gen)
        self.assertTrue(len(first_chunk) > 0)
        gen.close()
        res = storage.results["big.pdf"]
        self.assertTrue(res.closed)
        self.assertTrue(res.resp.released)
        self.assertTrue(res.resp.closed)

    @override_settings(FOLDER_ARCHIVE_MAX_BYTES=64)
    def test_truncation_marker_when_exceeding_max_bytes(self):
        storage = _FakeStreamingStorage(
            {"a.txt": b"A" * 100, "b.txt": b"B" * 100}
        )
        att_a = SimpleNamespace(pk=1, file=SimpleNamespace(name="a.txt", storage=storage))
        att_b = SimpleNamespace(pk=2, file=SimpleNamespace(name="b.txt", storage=storage))
        data = b"".join(iterZipStream([], [("a.txt", att_a), ("b.txt", att_b)]))
        with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
            self.assertIn("_ARCHIVE_TRUNCATED.txt", zf.namelist())

    def test_issue_preflight_checks_and_end_to_end_download(self):
        issue_root_url = f"/api/orders/{self.order.id}/stages/order/folders/root/archive-issue/"
        # 空目录在签发前即报错
        res_empty = self.client.post(issue_root_url)
        self.assertEqual(res_empty.status_code, 400)
        self.assertEqual(res_empty.data["code"], "FOLDER_ARCHIVE_EMPTY")

        # 不存在的目录报错
        res_missing = self.client.post(
            f"/api/orders/{self.order.id}/stages/order/folders/999999/archive-issue/"
        )
        self.assertEqual(res_missing.status_code, 400)
        self.assertEqual(res_missing.data["code"], "VALIDATION_ERROR")

        # 创建中韩文嵌套目录与文件
        folder = StageFolder.objects.create(
            order=self.order, stage="order", name="报价单_견적", created_by=self.admin
        )
        StageAttachment.objects.create(
            order=self.order,
            stage="order",
            folder=folder,
            display_zone=StageAttachment.DisplayZone.PANEL,
            original_name="清单_목록.txt",
            file=SimpleUploadedFile("list.txt", b"line1\nline2\n"),
            uploaded_by=self.admin,
        )

        # 超文件数上限在签发前拦截
        with override_settings(FOLDER_ARCHIVE_MAX_FILES=0):
            res_too_many = self.client.post(issue_root_url)
            self.assertEqual(res_too_many.status_code, 400)
            self.assertEqual(res_too_many.data["code"], "FOLDER_ARCHIVE_TOO_MANY_FILES")

        # 正常签发并下载
        res_issue = self.client.post(
            f"/api/orders/{self.order.id}/stages/order/folders/{folder.id}/archive-issue/"
        )
        self.assertEqual(res_issue.status_code, 200)
        signed_url = res_issue.data["data"]["url"]
        self.assertIn("/archive/?token=", signed_url)

        res_zip = self.client.get(signed_url)
        self.assertEqual(res_zip.status_code, 200)
        self.assertEqual(res_zip["X-Accel-Buffering"], "no")
        self.assertIn("filename*=UTF-8''", res_zip["Content-Disposition"])
        body = b"".join(res_zip.streaming_content)
        with zipfile.ZipFile(io.BytesIO(body), "r") as zf:
            self.assertIn("清单_목록.txt", zf.namelist())
            self.assertEqual(zf.read("清单_목록.txt"), b"line1\nline2\n")

        # 签名过期返回 403
        expired_token = signPayload(
            {
                "kind": "folder_archive",
                "order_id": self.order.id,
                "stage": "order",
                "folder_id": folder.id,
                "user_id": self.admin.id,
            }
        )
        with patch("apps.orders.stage_media._signedMaxAge", return_value=-1):
            res_expired = self.client.get(
                f"/api/orders/{self.order.id}/stages/order/folders/{folder.id}/archive/?token={expired_token}"
            )
            self.assertEqual(res_expired.status_code, 403)
