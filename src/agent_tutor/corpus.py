"""始终读取原 PDF。JSON 索引可重建，不能代替原教材。"""
import hashlib
import io
import json
import time
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import pypdf
from pypdf import PdfReader

from .errors import TutorError


def write_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    # 同目录写完再替换。独立的短文件名避免重复拼接记录编号。
    temporary = path.with_name(f"{uuid4().hex}.tmp")
    try:
        temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
        for attempt in range(4):
            try:
                temporary.replace(path)
                return
            except PermissionError as exc:
                # Windows 文件被短暂占用时，最多额外等 20、40、80 毫秒。
                if getattr(exc, "winerror", None) not in (5, 32, 33) or attempt == 3:
                    raise
                time.sleep(0.02 * 2**attempt)
    finally:
        temporary.unlink(missing_ok=True)


@dataclass
class Corpus:
    sha256: str
    pages: list[dict]
    approved_sha256: str

    @property
    def visual_gaps(self):
        return [p["page"] for p in self.pages if p["image_count"]]

    def check_version(self):
        if self.sha256 != self.approved_sha256:
            raise TutorError("PDF_VERSION_MISMATCH", "教材指纹与正式来源记录不同。已重新提取，暂停讲解；请恢复指定原件，或先核对新版本并更新来源记录。")


def read_pdf(root: Path) -> bytes:
    pdf = root / "data/source/chapter1.pdf"
    try:
        return pdf.read_bytes()
    except FileNotFoundError:
        raise TutorError("PDF_MISSING", "原 PDF 不存在，暂停新的教材讲解。请恢复 data/source/chapter1.pdf；已有运行记录保留。") from None
    except OSError:
        raise TutorError("PDF_READ_ERROR", "无法读取原 PDF，请检查文件访问权限。") from None


def expected_digest(root: Path) -> str:
    try:
        manifest = json.loads((root / "docs/materials_manifest.json").read_text(encoding="utf-8"))
        return next(f["sha256"] for f in manifest["files"] if f["local_path"] == "data/source/chapter1.pdf")
    except (OSError, ValueError, KeyError, StopIteration, TypeError):
        raise TutorError("SOURCE_MANIFEST_ERROR", "教材来源记录缺失或无效，请恢复 docs/materials_manifest.json。") from None


def read_corpus(root: Path) -> Corpus:
    content = read_pdf(root)
    fingerprint = hashlib.sha256(content).hexdigest()
    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted:
            raise ValueError("encrypted")
        pages = []
        for i, page in enumerate(reader.pages, 1):
            # 不清洗原文；只在检索计算时另做轻量空白归一化。
            text = page.extract_text() or ""
            pages.append({"page": i, "text": text, "image_count": len(page.images)})
        if not pages or not any(p["text"].strip() for p in pages):
            raise ValueError("empty extraction")
    except Exception:
        raise TutorError("PDF_READ_ERROR", "PDF 损坏、加密或没有可提取的文字，暂停讲解；请检查原文件。") from None
    corpus = Corpus(fingerprint, pages, expected_digest(root))
    # 19 页很短，每次重新读取，避免缓存或原件变动后仍沿用旧页码。
    write_json(root / "data/index/pages.json", {
        "schema_version": 1, "sha256": fingerprint, "pypdf_version": pypdf.__version__,
        "page_numbering": "PDF 第一张为 1", "pages": pages})
    return corpus
