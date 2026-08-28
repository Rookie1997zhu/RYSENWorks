import os
import re
import zipfile
from collections.abc import Iterator
from io import BytesIO

from apps.orders.models import StageAttachment, StageFolder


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


def iterZipStream(empty_dirs: list[str], files: list[tuple[str, StageAttachment]]) -> Iterator[bytes]:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
        for path in empty_dirs:
            zf.writestr(path, b"")
        for archive_path, attachment in files:
            if not attachment.file or not attachment.file.name:
                continue
            try:
                with attachment.file.open("rb") as fh:
                    zf.writestr(archive_path, fh.read())
            except Exception:
                continue
    buffer.seek(0)
    while True:
        chunk = buffer.read(1024 * 256)
        if not chunk:
            break
        yield chunk


def streamFolderZipResponse(filename: str, empty_dirs, files):
    from django.http import StreamingHttpResponse

    response = StreamingHttpResponse(
        iterZipStream(empty_dirs, files),
        content_type="application/zip",
    )
    response["Content-Disposition"] = f'attachment; filename="{sanitizeZipPath(filename)}.zip"'
    return response
