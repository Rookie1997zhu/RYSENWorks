"""阶段附件的存储文件名。页面显示用 original_name，这里只管存到磁盘/OSS 的名字。"""

import re
from datetime import datetime

# 按字节限制：本地磁盘单个文件名最多 255 字节，中韩文每字 3 字节，还要给重名后缀留位置
MAX_STEM_BYTES = 180


def safeStorageName(filename: str) -> str:
    """主干里不留点号（Django 会把第一个点之后都当扩展名，超长时无法截短），并限制长度。"""
    name = str(filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    stem, dot, ext = name.rpartition(".")
    if not dot or not re.fullmatch(r"\w{1,10}", ext):
        stem, ext = name, ""
    stem = re.sub(r"[^\-\w]+", "_", stem).strip("_")
    stem = stem.encode("utf-8")[:MAX_STEM_BYTES].decode("utf-8", errors="ignore") or "file"
    return f"{stem}.{ext}" if ext else stem


def stageFileUploadTo(instance, filename: str) -> str:
    return f"stage_files/{datetime.now():%Y/%m}/{safeStorageName(filename)}"


def stagePreviewUploadTo(instance, filename: str) -> str:
    return f"stage_previews/{datetime.now():%Y/%m}/{safeStorageName(filename)}"
