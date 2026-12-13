import json

from .audit import Audit
from .corpus import read_corpus
from .errors import TutorError
from .model import DeepSeekClient
from .retrieval import search, sources_for
from .schema import Answer, validate_answer


def confirmed_out_of_scope(root, question, sha256):
    """仅使用项目作者人工核对过、与当前教材指纹匹配的完整问题记录。"""
    path = root / "data/curated/scope_reviews.json"
    if not path.exists():
        return False
    try:
        reviews = json.loads(path.read_text(encoding="utf-8"))["reviews"]
        return any(r.get("question") == question and r.get("source_sha256") == sha256
                   and r.get("status") == "user_confirmed_not_covered"
                   and r.get("reviewed_by") and r.get("review_note") for r in reviews)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise TutorError("REVIEW_FILE_ERROR", "人工覆盖范围核对记录格式无效，请检查 scope_reviews.json。") from None


def render(answer: Answer, sources: list[dict]) -> str:
    """学生先读讲解。完整引文和案例对应的资料编号留在运行记录中。"""
    headings = {"answered": "通俗解释", "insufficient_evidence": "当前尚未找到充分依据",
                "not_covered": "教材未覆盖（已有人工核对记录）"}
    lines = [headings[answer.status], answer.explanation]
    if answer.example:
        example = answer.example
        lines.extend([f"\n自拟例子（主体：{example.subject}）", example.scenario])
        for m in example.mappings:
            lines.append(f"- {m.behavior} → {m.concept}。{m.explanation}")
    lines.extend(["\n学习建议" if answer.status == "answered" else "\n下一步", answer.next_step])
    if answer.evidence:
        page_by_id = {s["id"]: s["page"] for s in sources}
        # 同页只展示一条简短要点。说明过长时只列出处，避免截断原意。
        notes = {}
        for item in answer.evidence:
            page = page_by_id[item.source_id]
            note = " ".join(item.explanation.split())
            if page not in notes or not notes[page]:
                notes[page] = note if len(note) <= 40 else ""
        title = "教材依据" if answer.status == "answered" else "相关段落（依据仍不足）"
        if len(notes) > 2 or not any(notes.values()):
            pages = "、".join(str(p) for p in sorted(notes))
            lines.append(f"\n{title}　《第一章 初识智能体》PDF 第 {pages} 页")
        else:
            lines.append(f"\n{title}　《第一章 初识智能体》")
            for page, note in sorted(notes.items()):
                lines.append(f"- PDF 第 {page} 页　{note}".rstrip())
    return "\n".join(lines)


def ask(settings, question, client=None, *, profile="default", context=None, practice=None):
    audit = Audit(settings.root, question, settings, profile)
    try:
        if not question.strip() or len(question) > 4000:
            raise TutorError("INVALID_QUESTION", "请输入 1—4000 个字符的问题。")
        corpus = read_corpus(settings.root)
        corpus.check_version()
        context = context or []
        if any(item["source_sha256"] != corpus.sha256 for item in context) or (
                practice and practice["source_sha256"] != corpus.sha256):
            raise TutorError("PDF_VERSION_MISMATCH", "这条记录使用了另一版教材，请新建问题。")
        if context:
            audit.data["parent_id"] = context[-1]["id"]
        if practice:
            audit.data["practice_attempt"] = practice["attempt"]
        # 只用显式选中的上下文辅助定位。所有证据仍须重新从原件提取。
        topic = " ".join(item["question"][:160] for item in context)
        hits = search(corpus, (topic + " " + question).strip(), settings)
        audit.data.update(source_sha256=corpus.sha256, visual_gap_pages=corpus.visual_gaps,
                          retrieval=[h.__dict__ for h in hits])
        # 人工核对过的全章范围判断可离线返回，不能由 AI 自动写入确认。
        if not context and not practice and confirmed_out_of_scope(settings.root, question, corpus.sha256):
            answer = Answer(status="not_covered", evidence=[], example=None,
                            explanation="该问题已经人工对照本版完整 PDF 核对，超出本章覆盖范围。",
                            next_step="请选择本章概念，或另找相应课程材料。")
            sources = sources_for(corpus, hits, full=True)
            audit.data["scope_review"] = "data/curated/scope_reviews.json"
        else:
            settings.check_api()
            client = client or DeepSeekClient(settings)
            prompt = (settings.root / "prompts/explain.txt").read_text(encoding="utf-8")
            if practice:
                prompt += "\n" + (settings.root / "prompts/feedback.txt").read_text(encoding="utf-8")
            full = not hits
            repair_used = False
            while True:
                sources = sources_for(corpus, hits, full=full)
                extra_pages = {7} if practice else set()
                for turn in context:
                    extra_pages.update(turn["pages"])
                if extra_pages and not full:
                    selected = {s["page"] for s in sources} | extra_pages
                    sources = [s for s in sources_for(corpus, [], full=True) if s["page"] in selected]
                payload = {"question": question, "full_chapter_text": full,
                           "visual_gap_pages": corpus.visual_gaps, "sources": sources}
                if context:
                    payload["prior_turns"] = [{"question": t["question"], "answer": t["answer"]} for t in context]
                if practice:
                    payload["practice"] = practice
                messages = [
                    {"role": "system", "content": prompt + "\nJSON Schema:\n" + json.dumps(Answer.model_json_schema(), ensure_ascii=False)},
                    {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}]
                stage = "full_chapter" if full else "retrieved_pages"
                while True:
                    body = client.complete(messages, audit, stage)
                    try:
                        choice = body["choices"][0]
                        if choice["finish_reason"] != "stop":
                            raise ValueError("模型输出未完整结束")
                        content = choice["message"]["content"]
                        if not isinstance(content, str):
                            raise ValueError("模型内容不是字符串")
                        answer = validate_answer(content, sources)
                        break
                    except (ValueError, TypeError, KeyError, IndexError):
                        audit.data.setdefault("validation_failures", []).append({"stage": stage,
                            "reason": "返回结构、必需栏目、完成状态、引用编号或原文引句检查失败"})
                        audit.save()
                        if repair_used:
                            raise TutorError("MODEL_FORMAT_ERROR", "模型返回格式或引用不合要求；已自动修复一次仍失败。原始返回已保存。") from None
                        repair_used = True
                        # 不把错误消息或不可信模型输出当成新指令。
                        messages.append({"role": "user", "content": "上次返回未通过栏目、原文引句或引用检查。请仅依据已提供资料，重新生成完全符合 JSON Schema 的对象，引用连续原句和合法编号。"})
                if answer.status == "answered" or full:
                    break
                # “没找到”只触发补查，不直接判定“没有”。最多补查全章一次。
                full = True
            if answer.status == "not_covered":
                audit.data["model_scope_suggestion"] = "not_covered"
                answer = Answer(status="insufficient_evidence", evidence=answer.evidence, example=None,
                    explanation="补查全章可提取文字后，仍未找到足够依据。本次检索不含图片内的文字，也没有适用于本题的人工范围结论，暂不能确认教材未覆盖。",
                    next_step="请对照原 PDF（包括图片表格）核对范围，再记录人工结论；不要用猜测补充教材。")
            audit.data["full_chapter_checked"] = full
        result = render(answer, sources)
        audit.data.update(status=answer.status, final_answer=answer.model_dump(), rendered_answer=result,
                          final_sources=sources)
        audit.save()
        return result, audit.path
    except TutorError as exc:
        audit.data.update(status="error", error={"code": exc.code, "message": str(exc)})
        audit.save()
        exc.audit_path = audit.path
        raise
    except OSError:
        audit.data.update(status="error", error={"code": "LOCAL_FILE_ERROR", "message": "本地提示词或记录文件不可读写"})
        audit.save()
        exc = TutorError("LOCAL_FILE_ERROR", "本地提示词或记录文件不可读写，请检查项目完整性与权限。")
        exc.audit_path = audit.path
        raise exc from None
