import logging
import os
import re
import zipfile
from collections.abc import Iterator
from urllib.parse import quote

from django.conf import settings

from apps.common.streaming import CHUNK_SIZE
from apps.orders.models import StageAttachment, StageFolder

logger = logging.getLogger(__name__)

# 已压缩格式直接装包（ZIP_STORED），避免二次压缩消耗 CPU 与时间
PRECOMPRESSED_EXTS = {
    ".xlsx",
    ".docx",
    ".pptx",
    ".pdf",
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".webp",
    ".zip",
    ".rar",
    ".7z",
    ".gz",
    ".mp4",
    ".mov",
}


def compressionForPath(archive_path: str) -> int:
    _, ext = os.path.splitext((archive_path or "").lower())
    if ext in PRECOMPRESSED_EXTS:
        return zipfile.ZIP_STORED
    return zipfile.ZIP_DEFLATED


def _openAttachmentStream(attachment: StageAttachment):
    storage = attachment.file.storage
    open_stream = getattr(storage, "openStream", None)
    if callable(open_stream):
        return open_stream(attachment.file.name)
    return attachment.file.open("rb")


def archiveMaxFiles() -> int:
    return int(getattr(settings, "FOLDER_ARCHIVE_MAX_FILES", 500))


def archiveMaxBytes() -> int:
    return int(getattr(settings, "FOLDER_ARCHIVE_MAX_BYTES", 500 * 1024 * 1024))


def sanitizeZipPath(name: str) -> str:
    cleaned = (name or "file").replace("\\", "/").split("/")[-1].strip()
    cleaned = re.sub(r"[^\w\s.\-()가-힣一-龥]+", "_", cleaned)
    return cleaned or "file"


def collectSubtreeFolderIds(folders: list[StageFolder], root_folder_id: int | None) -> set[int | None]:
    folder_by_id = {folder.id: folder for folder in folders}
    if root_folder_id is None:
        return set(folder_by_id.keys())

    subtree = set()
    queue = [root_folder_id]
    while queue:
        current = queue.pop(0)
        if current in subtree:
            continue
        if current not in folder_by_id:
            continue
        subtree.add(current)
        for folder in folders:
            if folder.parent_id == current:
                queue.append(folder.id)
    return subtree


def folderRelativePath(folder_by_id: dict[int, StageFolder], folder_id: int | None, root_folder_id: int | None) -> str:
    if folder_id is None:
        return ""
    parts = []
    current_id = folder_id
    guard = set()
    while current_id is not None and current_id not in guard:
        guard.add(current_id)
        folder = folder_by_id.get(current_id)
        if folder is None:
            break
        parts.append(sanitizeZipPath(folder.name))
        if current_id == root_folder_id:
            break
        current_id = folder.parent_id
    parts.reverse()
    if root_folder_id is not None and parts:
        root_name = sanitizeZipPath(folder_by_id[root_folder_id].name)
        if parts[0] == root_name:
            parts = parts[1:]
    return "/".join(parts)


def buildFolderArchiveEntries(
    folders: list[StageFolder],
    attachments: list[StageAttachment],
    root_folder_id: int | None,
) -> tuple[list[str], list[tuple[str, StageAttachment]]]:
    folder_by_id = {folder.id: folder for folder in folders}
    subtree_ids = collectSubtreeFolderIds(folders, root_folder_id)

    empty_dirs: list[str] = []
    for folder_id in sorted(subtree_ids):
        rel = folderRelativePath(folder_by_id, folder_id, root_folder_id)
        if rel:
            empty_dirs.append(rel + "/")

    files: list[tuple[str, StageAttachment]] = []
    name_counts: dict[str, int] = {}
    for attachment in attachments:
        if root_folder_id is None:
            if attachment.folder_id is not None and attachment.folder_id not in subtree_ids:
                continue
        else:
            if attachment.folder_id not in subtree_ids:
                continue

        rel_dir = folderRelativePath(folder_by_id, attachment.folder_id, root_folder_id)
        base_name = sanitizeZipPath(attachment.original_name or os.path.basename(attachment.file.name))
        key = f"{rel_dir}/{base_name}" if rel_dir else base_name
        count = name_counts.get(key, 0)
        if count:
            stem, dot, ext = base_name.rpartition(".")
            final_name = f"{stem}_{count + 1}.{ext}" if dot else f"{base_name}_{count + 1}"
        else:
            final_name = base_name
        name_counts[key] = count + 1
        archive_path = f"{rel_dir}/{final_name}" if rel_dir else final_name
        files.append((archive_path, attachment))

    return empty_dirs, files


class _ZipStreamSink:
    """ZipFile 的只写目标：仅暂存待发送字节，按写入量维护 offset。

    不提供 seek，ZipFile 因此会以 data descriptor 方式写入条目，
    无需回填头部，从而支持边压缩边输出。
    """

    def __init__(self):
        self._chunks: list[bytes] = []
        self._offset = 0

    def write(self, data) -> int:
        if not data:
            return 0
        payload = bytes(data)
        self._chunks.append(payload)
        self._offset += len(payload)
        return len(payload)

    def tell(self) -> int:
        return self._offset

    def flush(self) -> None:
        return None

    def drain(self) -> bytes:
        if not self._chunks:
            return b""
        payload = b"".join(self._chunks)
        self._chunks.clear()
        return payload


def iterZipStream(empty_dirs: list[str], files: list[tuple[str, StageAttachment]]) -> Iterator[bytes]:
    """边读边压边发：内存占用为单个分块，而非整个归档。"""
    sink = _ZipStreamSink()
    max_bytes = archiveMaxBytes()
    written_bytes = 0
    truncated_at = ""

    with zipfile.ZipFile(sink, mode="w", compression=zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
        for path in empty_dirs:
            zf.writestr(path, b"")
            chunk = sink.drain()
            if chunk:
                yield chunk

        for archive_path, attachment in files:
            if not attachment.file or not attachment.file.name:
                continue
            if written_bytes >= max_bytes:
                truncated_at = archive_path
                break
            try:
                info = zipfile.ZipInfo(archive_path)
                info.compress_type = compressionForPath(archive_path)
                with _openAttachmentStream(attachment) as source, zf.open(info, "w") as target:
                    header_chunk = sink.drain()
                    if header_chunk:
                        yield header_chunk
                    while True:
                        block = source.read(CHUNK_SIZE)
                        if not block:
                            break
                        target.write(block)
                        written_bytes += len(block)
                        chunk = sink.drain()
                        if chunk:
                            yield chunk
                        if written_bytes >= max_bytes:
                            truncated_at = archive_path
                            break
            except Exception:
                logger.warning(
                    "folder archive skipped entry attachment_id=%s path=%s",
                    attachment.pk,
                    archive_path,
                    exc_info=True,
                )
            chunk = sink.drain()
            if chunk:
                yield chunk
            if truncated_at:
                break

        if truncated_at:
            logger.warning(
                "folder archive truncated at %s after %s bytes (limit %s)",
                truncated_at,
                written_bytes,
                max_bytes,
            )
            zf.writestr(
                "_ARCHIVE_TRUNCATED.txt",
                (
                    "归档已达到单次下载体积上限，未包含全部文件。\n"
                    f"上限：{max_bytes} 字节\n"
                    "请进入子文件夹分批下载。\n"
                ).encode("utf-8"),
            )

    chunk = sink.drain()
    if chunk:
        yield chunk


def streamFolderZipResponse(filename: str, empty_dirs, files):
    from django.http import StreamingHttpResponse

    safe_name = f"{sanitizeZipPath(filename)}.zip"
    ascii_fallback = re.sub(r"[^\x20-\x7e]+", "_", safe_name)
    if not ascii_fallback.strip("_."):
        ascii_fallback = "folder.zip"
    quoted = quote(safe_name)

    response = StreamingHttpResponse(
        iterZipStream(empty_dirs, files),
        content_type="application/zip",
    )
    response["Content-Disposition"] = (
        f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{quoted}'
    )
    response["X-Accel-Buffering"] = "no"
    return response
