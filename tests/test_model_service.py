"""全部模型返回均为模拟，仅检查程序行为，不是模型效果评估。"""
import json

import httpx
import pytest

from agent_tutor.corpus import Corpus, write_json
from agent_tutor.errors import TutorError
from agent_tutor.model import DeepSeekClient
from agent_tutor.schema import validate_answer
from agent_tutor.service import ask


@pytest.fixture
def synthetic_corpus(monkeypatch):
    # 显式模拟教材，只用于状态转移测试，不冒充课堂教材。
    corpus = Corpus("simulated-hash", [
        {"page": 1, "text": "模拟教材：行动是发出操作。观察是接收反馈。", "image_count": 1},
        {"page": 2, "text": "模拟教材：这里讨论智能体。", "image_count": 0},
        {"page": 3, "text": "模拟教材：第三页。", "image_count": 0},
        {"page": 4, "text": "模拟教材：第四页。", "image_count": 0},
    ], "simulated-hash")
    monkeypatch.setattr("agent_tutor.service.read_corpus", lambda root: corpus)
    return corpus


def answered(source_id="S01"):
    return {"status": "answered", "evidence": [{"source_id": source_id, "quote": "行动是发出操作。",
            "explanation": "模拟解释"}], "explanation": "模拟通俗解释，不是真实模型结果。",
            "example": {"label": "自拟例子", "subject": "空教室查询助手", "scenario": "模拟校园情境",
            "mappings": [{"behavior": "发出查询请求", "concept": "行动", "explanation": "模拟对应说明",
                          "source_ids": [source_id]}]}, "next_step": "对照原文核对"}


def envelope(answer):
    return {"model": "SIMULATED_MODEL", "choices": [{"finish_reason": "stop",
            "message": {"content": json.dumps(answer, ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 20, "completion_tokens": 30, "total_tokens": 50}}


def mock_client(settings, responses):
    calls = []
    def handler(request):
        calls.append(json.loads(request.content))
        result = responses[min(len(calls)-1, len(responses)-1)]
        if isinstance(result, Exception):
            raise result
        if isinstance(result, int):
            return httpx.Response(result, json={"error": "SIMULATED_ERROR"})
        return httpx.Response(200, json=result)
    class SimulatedClient(DeepSeekClient):
        def complete(self, messages, audit, stage):
            audit.data["simulation"] = True
            return super().complete(messages, audit, stage)
    return SimulatedClient(settings, transport=httpx.MockTransport(handler), sleep=lambda _: None), calls


def test_simulated_answer_audit_and_real_page_mapping(settings, synthetic_corpus):
    data = answered()
    data["evidence"].append({"source_id": "S01", "quote": "观察是接收反馈。", "explanation": "模拟的第二条依据"})
    client, calls = mock_client(settings, [envelope(data)])
    output, path = ask(settings, "行动", client)
    body, references = output.split("教材依据")
    assert body.index("通俗解释") < body.index("自拟例子") < body.index("学习建议")
    assert "PDF" not in body and "S01" not in body
    assert references.count("PDF 第 1 页") == 1
    assert "观察是接收反馈。" not in output
    assert len(calls) == 1
    log = json.loads(path.read_text(encoding="utf-8"))
    assert log["final_answer"]["evidence"] == data["evidence"]
    assert log["rendered_answer"] == output
    assert log["simulation"] is True
    assert log["requests"][0]["usage"]["total_tokens"] == 50
    assert log["requests"][0]["raw_response"]
    assert log["final_sources"][0]["text"] == synthetic_corpus.pages[0]["text"]
    assert settings.api_key not in path.read_text(encoding="utf-8")


@pytest.mark.parametrize("bad", ["invalid-json", answered("S99"), {"status": "answered"},
                                 {**answered(), "unexpected_field": "no"}])
def test_format_or_citation_only_one_repair(settings, synthetic_corpus, bad):
    client, calls = mock_client(settings, [envelope(bad), envelope(bad)])
    with pytest.raises(TutorError) as error:
        ask(settings, "行动", client)
    assert error.value.code == "MODEL_FORMAT_ERROR"
    assert len(calls) == 2
    assert error.value.audit_path.exists()


def test_repair_succeeds(settings, synthetic_corpus):
    client, calls = mock_client(settings, [envelope(answered("S99")), envelope(answered())])
    output, _ = ask(settings, "行动", client)
    assert "模拟通俗解释" in output and "PDF 第 1 页" in output and len(calls) == 2


@pytest.mark.parametrize("status", [400, 401, 402, 403, 404, 422])
def test_configuration_http_errors_not_retried(settings, synthetic_corpus, status):
    client, calls = mock_client(settings, [status])
    with pytest.raises(TutorError) as error:
        ask(settings, "行动", client)
    assert error.value.code == "MODEL_REQUEST_ERROR" and len(calls) == 1


@pytest.mark.parametrize("status", [429, 500, 503])
def test_transient_failures_bounded(settings, synthetic_corpus, status):
    client, calls = mock_client(settings, [status])
    with pytest.raises(TutorError) as error:
        ask(settings, "行动", client)
    assert error.value.code == "MODEL_TEMPORARY_ERROR" and len(calls) == 2


def test_network_failure_bounded(settings, synthetic_corpus):
    client, calls = mock_client(settings, [httpx.ConnectError("SIMULATED_NETWORK_FAILURE")])
    with pytest.raises(TutorError) as error:
        ask(settings, "行动", client)
    assert error.value.code == "MODEL_NETWORK_ERROR" and len(calls) == 2


def test_transient_failure_then_success(settings, synthetic_corpus):
    client, calls = mock_client(settings, [503, envelope(answered())])
    output, path = ask(settings, "行动", client)
    log = json.loads(path.read_text(encoding="utf-8"))
    assert [request["http_status"] for request in log["requests"]] == [503, 200]
    assert log["status"] == "answered" and len(calls) == 2
    assert answered()["explanation"] in output


def test_full_chapter_check_does_not_claim_uncovered(settings, synthetic_corpus):
    insufficient = {"status": "insufficient_evidence", "evidence": [], "explanation": "模拟：依据不足",
                    "example": None, "next_step": "补查"}
    client, calls = mock_client(settings, [envelope(insufficient), envelope({**insufficient, "status": "not_covered"})])
    output, path = ask(settings, "行动", client)
    assert len(calls) == 2
    payload = json.loads(calls[1]["messages"][1]["content"])
    assert payload["full_chapter_text"] is True
    assert len(payload["sources"]) == 4
    assert "当前尚未找到充分依据" in output
    assert "没有适用于本题的人工范围结论" in output
    assert json.loads(path.read_text(encoding="utf-8"))["status"] == "insufficient_evidence"


def test_confirmed_uncovered_requires_version_match(settings, synthetic_corpus):
    question = "模拟的已人工核对问题"
    review = {"question": question, "source_sha256": synthetic_corpus.sha256,
              "status": "user_confirmed_not_covered", "reviewed_by": "SIMULATED_REVIEWER",
              "review_note": "仅测试用的模拟人工核对记录"}
    write_json(settings.root / "data/curated/scope_reviews.json", {"reviews": [review]})
    settings.api_key = ""
    output, path = ask(settings, question)
    assert "教材未覆盖（已有人工核对记录）" in output
    assert not json.loads(path.read_text(encoding="utf-8"))["requests"]
    review["source_sha256"] = "old-hash"
    write_json(settings.root / "data/curated/scope_reviews.json", {"reviews": [review]})
    with pytest.raises(TutorError) as error:
        ask(settings, question)
    assert error.value.code == "MISSING_KEY"


def test_missing_key_still_keeps_local_retrieval(settings, synthetic_corpus):
    settings.api_key = ""
    with pytest.raises(TutorError) as error:
        ask(settings, "行动")
    assert error.value.code == "MISSING_KEY"
    log = json.loads(error.value.audit_path.read_text(encoding="utf-8"))
    assert not log["requests"] and log["retrieval"]


def test_wrong_quote_rejected():
    data = answered()
    data["evidence"][0]["quote"] = "这不是原文"
    with pytest.raises(ValueError):
        validate_answer(json.dumps(data), [{"id": "S01", "text": "行动是发出操作。"}])


def test_secret_redacted_even_if_echoed_in_response(settings, synthetic_corpus):
    data = answered()
    data["explanation"] = settings.api_key
    client, _ = mock_client(settings, [envelope(data)])
    _, path = ask(settings, "行动", client)
    assert settings.api_key not in path.read_text(encoding="utf-8")


def test_followup_uses_selected_context_and_fresh_sources(settings, synthetic_corpus):
    client, calls = mock_client(settings, [envelope(answered())])
    turn = {"id":"a"*32, "question":"模拟上一问", "answer":"模拟的前次答复", "pages":[4],
            "source_sha256":synthetic_corpus.sha256}
    _, path = ask(settings, "它如何行动？", client, profile="demo", context=[turn])
    payload = json.loads(calls[0]["messages"][1]["content"])
    assert payload["prior_turns"] == [{"question":turn["question"],"answer":turn["answer"]}]
    assert payload["question"] == "它如何行动？"
    assert payload["sources"][-1]["text"] == "模拟教材：第四页。"
    log = json.loads(path.read_text(encoding="utf-8"))
    assert log["profile"] == "demo" and log["parent_id"] == turn["id"] and log["simulation"]
    turn["source_sha256"] = "changed"
    with pytest.raises(TutorError) as error:
        ask(settings, "再举个例子", client, context=[turn])
    assert error.value.code == "PDF_VERSION_MISMATCH" and len(calls) == 1
