"""按学习档案读回已保存的结果。旧版讲解属于默认档案。"""
import json
import re

from .audit import Audit
from .corpus import expected_digest, read_corpus
from .errors import TutorError
from .retrieval import preview, search
from .schema import validate_answer
from .service import render

RECORD_ID = re.compile(r"[a-f0-9]{32}")


def save_search(settings, question, profile):
    corpus = read_corpus(settings.root)
    hits = search(corpus, question, settings)
    corpus.check_version()
    record = Audit(settings.root, question, settings, profile)
    record.data.update(status="searched", requested_model=None, source_sha256=corpus.sha256,
                       hits=[{"page": h.page, "text": preview(corpus, h)} for h in hits])
    record.save()
    return record.path.stem


def read_record(path, profile):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if (not isinstance(data, dict) or data.get("simulation") is not False
                or data.get("profile", "default") != profile
                or not isinstance(data.get("question"), str) or not isinstance(data.get("started_at_utc"), str)):
            return None
        if data.get("status") == "searched":
            if isinstance(data.get("hits"), list) and all(
                    isinstance(h, dict) and type(h.get("page")) is int and isinstance(h.get("text"), str)
                    for h in data["hits"]):
                return data
        elif (data.get("status") in ("answered", "insufficient_evidence", "not_covered")
              and isinstance(data.get("final_answer"), dict) and isinstance(data.get("final_sources"), list)):
            return data
    except (OSError, ValueError):
        pass
    return None


def summary(path, data):
    return {"id": path.stem, "question": data["question"], "time": data["started_at_utc"],
            "kind": "search" if data["status"] == "searched" else "ask",
            "parent_id": data.get("parent_id"), "practice_attempt": data.get("practice_attempt")}


def history(root, profile):
    items = []
    for path in (root / "workspace/runs").glob("*.json"):
        if RECORD_ID.fullmatch(path.stem):
            data = read_record(path, profile)
            if data:
                items.append(summary(path, data))
    return sorted(items, key=lambda item: item["time"], reverse=True)


def load_record(root, profile, record_id):
    if not isinstance(record_id, str) or not RECORD_ID.fullmatch(record_id):
        raise TutorError("NO_RECORD", "找不到这条记录。")
    path = root / "workspace/runs" / f"{record_id}.json"
    data = read_record(path, profile)
    if data is None:
        raise TutorError("NO_RECORD", "此档案中没有这条完整记录。")
    return summary(path, data), data


def followup_context(root, profile, parent_id):
    """沿所选分支回看最多两轮，不按时间猜测上一问，不接收浏览器编造的旧回答。"""
    turns = []
    while parent_id is not None and len(turns) < 2:
        info, data = load_record(root, profile, parent_id)
        if info["kind"] == "search":
            pages = [hit["page"] for hit in data["hits"][:4]]
            text = ""
        else:
            view = project_record(root, info, data)
            pages = [ref["page"] for ref in view["references"][:4]]
            text = view["text"][:1000]
        turns.append({"id": info["id"], "source_sha256": data.get("source_sha256"),
                      "question": info["question"], "answer": text, "pages": pages})
        parent_id = info["parent_id"]
    return list(reversed(turns))


def project_record(root, info, data):
    try:
        same_version = data.get("source_sha256") == expected_digest(root)
    except TutorError:
        same_version = False
    if info["kind"] == "search":
        hits = [{"page": h["page"], "text": h["text"]} for h in data["hits"]]
        return {**info, "hits": hits, "same_version": same_version}
    sources = data["final_sources"]
    try:
        answer = validate_answer(json.dumps(data["final_answer"]), sources)
        pages = {s["id"]: s["page"] for s in sources}
        citations = {}
        for item in answer.evidence:
            number = pages[item.source_id]
            citations.setdefault(number, []).append(item.quote)
        text = render(answer, sources)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        raise TutorError("NO_RECORD", "这条记录的回答或引用不完整。") from None
    # 只返回允许显示的字段，绝不把整个审计文件当作网页数据发送。
    return {**info, "status": answer.status, "explanation": answer.explanation,
            "example": answer.example.model_dump() if answer.example else None,
            "next_step": answer.next_step, "text": text, "same_version": same_version,
            "references": [{"page": p, "quotes": quotes} for p, quotes in sorted(citations.items())]}



def public_record(root, profile, record_id):
    return project_record(root, *load_record(root, profile, record_id))
