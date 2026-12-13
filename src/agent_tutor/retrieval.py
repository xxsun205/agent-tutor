import re
from dataclasses import dataclass

from sklearn.feature_extraction.text import TfidfVectorizer

from .corpus import Corpus, write_json
from .config import Settings
from .errors import TutorError


def normalize(text: str) -> str:
    return re.sub(r"\s+", "", text).lower()


@dataclass
class Hit:
    page: int
    text: str
    score: float
    start: int


def preview(corpus: Corpus, hit: Hit) -> str:
    """只把预览补到本页的句子边界，原始片段、排序和发送给模型的整页不变。"""
    page = corpus.pages[hit.page - 1]["text"]
    end = hit.start + len(hit.text.rstrip())
    left, right = 0, len(page)
    # PDF 的换行往往只是排版，不能单独用它断句。列表前的冒号也可作边界。
    for boundary in re.finditer(r"[。！？][”’]?|：(?=\s*\n\d+\.)", page):
        if boundary.end() <= hit.start:
            left = boundary.end()
        if boundary.end() >= end:
            right = boundary.end()
            break
    return page[left:right].strip()


def search(corpus: Corpus, question: str, settings: Settings) -> list[Hit]:
    if not question.strip():
        raise TutorError("EMPTY_QUESTION", "请输入一个概念问题。")
    chunks = []
    step = settings.chunk_size - settings.overlap
    for p in corpus.pages:
        for start in range(0, len(p["text"]), step):
            text = p["text"][start:start + settings.chunk_size]
            if len(normalize(text)) >= 2:
                chunks.append({"page": p["page"], "start": start, "text": text})
    write_json(settings.root / "data/index/chunks.json", {
        "sha256": corpus.sha256, "chunk_size": settings.chunk_size,
        "overlap": settings.overlap, "ngram_range": [2, 4], "chunks": chunks})
    if not chunks:
        return []
    vectorizer = TfidfVectorizer(analyzer="char", ngram_range=(2, 4), preprocessor=normalize)
    matrix = vectorizer.fit_transform(c["text"] for c in chunks)
    scores = (matrix @ vectorizer.transform([question]).T).toarray().ravel()
    best = sorted(range(len(chunks)), key=lambda i: (-float(scores[i]), i))[:settings.top_k]
    return [Hit(chunks[i]["page"], chunks[i]["text"], float(scores[i]), chunks[i]["start"])
            for i in best if scores[i] > 0]


def sources_for(corpus: Corpus, hits: list[Hit], full=False):
    # 邻页补全跨页定义；每条资料对应一个真实 PDF 页面。
    selected = set(range(1, len(corpus.pages) + 1)) if full else {
        n for h in hits for n in (h.page - 1, h.page, h.page + 1)
        if 1 <= n <= len(corpus.pages)}
    return [{"id": f"S{p['page']:02d}", "page": p["page"], "text": p["text"],
             "image_content_included": False, "has_images": bool(p["image_count"])}
            for p in corpus.pages if p["page"] in selected]
