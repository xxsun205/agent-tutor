import hashlib
import json
from pathlib import Path

import pytest

from agent_tutor.corpus import read_corpus, write_json
from agent_tutor.errors import TutorError
from agent_tutor.retrieval import search, sources_for


def test_official_pdf_pages_and_action_observation(settings):
    corpus = read_corpus(settings.root)
    corpus.check_version()
    assert len(corpus.pages) == 19
    assert corpus.pages[6]["page"] == 7
    assert "观察" in corpus.pages[6]["text"]
    assert corpus.pages[2]["image_count"] == 1
    assert corpus.pages[5]["image_count"] == 2
    hits = search(corpus, "行动和观察有什么区别", settings)
    assert len(hits) == 4
    assert any(h.page in (7, 8) for h in hits)
    sources = sources_for(corpus, hits)
    assert any(s["page"] == 7 and s["text"] == corpus.pages[6]["text"] for s in sources)


def test_missing_pdf_never_uses_old_index(settings):
    corpus = read_corpus(settings.root)
    search(corpus, "行动", settings)
    (settings.root / "data/source/chapter1.pdf").unlink()
    with pytest.raises(TutorError, match="原 PDF 不存在") as error:
        read_corpus(settings.root)
    assert error.value.code == "PDF_MISSING"
    assert (settings.root / "data/index/pages.json").exists()


def test_corrupt_pdf(settings):
    (settings.root / "data/source/chapter1.pdf").write_bytes(b"not a pdf")
    with pytest.raises(TutorError) as error:
        read_corpus(settings.root)
    assert error.value.code == "PDF_READ_ERROR"


def test_version_change_rebuilds_and_blocks_then_restore(settings):
    pdf = settings.root / "data/source/chapter1.pdf"
    original = pdf.read_bytes()
    old = read_corpus(settings.root)
    search(old, "行动", settings)
    # 有效 PDF 尾部附注会改变指纹，模拟下载了不同版本。
    pdf.write_bytes(original + b"\n% changed test version\n")
    updated = read_corpus(settings.root)
    search(updated, "行动", settings)
    for name in ["pages", "chunks"]:
        data = json.loads((settings.root / f"data/index/{name}.json").read_text(encoding="utf-8"))
        assert data["sha256"] == hashlib.sha256(pdf.read_bytes()).hexdigest()
        assert data["sha256"] != old.sha256
    with pytest.raises(TutorError) as error:
        updated.check_version()
    assert error.value.code == "PDF_VERSION_MISMATCH"
    pdf.write_bytes(original)
    read_corpus(settings.root).check_version()


@pytest.mark.parametrize("busy_count", [1, 4])
def test_windows_record_replace(tmp_path, monkeypatch, busy_count):
    """模拟 Windows 拒绝一次替换和持续拒绝，确认旧文件不会被不完整的写入覆盖。"""
    path = tmp_path / ("a" * 32 + ".json")
    write_json(path, {"version": 1})
    original = Path.replace
    attempts = []

    def simulate_busy(source, target):
        attempts.append(source)
        assert len(source.name) <= len(path.name)
        if len(attempts) <= busy_count:
            error = PermissionError("模拟文件占用")
            error.winerror = 5
            raise error
        return original(source, target)

    monkeypatch.setattr(Path, "replace", simulate_busy)
    if busy_count == 1:
        write_json(path, {"version": 2})
        assert len(attempts) == 2
        assert json.loads(path.read_text(encoding="utf-8")) == {"version": 2}
    else:
        with pytest.raises(PermissionError):
            write_json(path, {"version": 2})
        assert len(attempts) == 4
        assert json.loads(path.read_text(encoding="utf-8")) == {"version": 1}
    assert not list(tmp_path.glob("*.tmp"))
