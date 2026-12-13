"""网页入口的离线检查。历史样本只写入临时目录，绝不发真实模型请求。"""
import httpx
import pytest

from agent_tutor import web
from agent_tutor.corpus import expected_digest, write_json
from agent_tutor.errors import TutorError


@pytest.fixture
def browser(project, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "")
    monkeypatch.setenv("TOP_K", "4")
    monkeypatch.setenv("CHUNK_SIZE", "600")
    monkeypatch.setenv("CHUNK_OVERLAP", "120")
    app = web.create_app(project)
    app.testing = True
    return app.test_client()


def test_web_search_offline_and_missing_key(browser, project):
    assert "教材问答" in browser.get("/").text
    for name in ("style.css", "app.js", "practice.js", "logo.svg", "icons.svg", "tutor.svg"):
        assert browser.get("/static/" + name).status_code == 200
    assert browser.get("/chapter.pdf").data == (project / "data/source/chapter1.pdf").read_bytes()
    status = browser.get("/api/status").json
    assert not status["pdf_error"] and "密钥" in status["model_error"]
    body = {"question": "行动和观察有什么区别"}
    saved = browser.post("/api/search", json=body).json
    hits = saved["hits"]
    assert len(hits) == 4 and hits[0]["page"] == 7
    assert hits[0]["text"].startswith("1. 感知 (Perception)")
    assert "3. 行动 (Action)" in hits[0]["text"] and hits[0]["text"].endswith("。")
    assert saved["kind"] == "search"
    assert browser.get("/api/history/" + saved["id"]).json == saved
    assert browser.post("/api/ask", json=body).json["code"] == "MISSING_KEY"
    assert [r["id"] for r in browser.get("/api/history").json] == [saved["id"]]
    (project / "data/source/chapter1.pdf").unlink()
    assert browser.get("/api/history/" + saved["id"]).json == saved


def test_web_history_projection_and_missing_pdf(browser, project):
    # 模拟磁盘格式的测试样本。仅在临时项目中构造“可见记录”和“隐藏记录”两种状态。
    folder = project / "workspace/runs"
    record = {
        "started_at_utc": "2026-01-01T00:00:00+00:00", "question": "模拟问题",
        "simulation": False, "status": "answered", "source_sha256": expected_digest(project),
        "requests": [{"raw_response": "PRIVATE_RESPONSE"}],
        "final_sources": [{"id": "S07", "page": 7, "text": "模拟引句甲。模拟引句乙。PRIVATE_PAGE"}],
        "final_answer": {
            "status": "answered", "explanation": "模拟解释", "next_step": "模拟建议",
            "evidence": [{"source_id": "S07", "quote": q, "explanation": "模拟说明"}
                         for q in ["模拟引句甲。", "模拟引句乙。"]],
            "example": {"label": "自拟例子", "subject": "模拟主体", "scenario": "模拟情境",
                        "mappings": [{"concept": "模拟概念", "behavior": "模拟行为",
                                      "explanation": "模拟对应", "source_ids": ["S07"]}]}
        }
    }
    path = folder / ("a" * 32 + ".json")
    write_json(path, record)
    write_json(folder / ("b" * 32 + ".json"), {**record, "simulation": True})
    write_json(folder / ("c" * 32 + ".json"), {**record, "status": "error"})
    (folder / ("d" * 32 + ".json")).write_text("{", encoding="utf-8")
    pdf = project / "data/source/chapter1.pdf"
    pdf.unlink()
    for endpoint in ("ask", "search"):
        response = browser.post("/api/" + endpoint, json={"question": "模拟问题"})
        assert response.json["code"] == "PDF_MISSING"
    assert browser.get("/chapter.pdf").json["code"] == "PDF_MISSING"
    items = browser.get("/api/history").json
    assert [item["id"] for item in items] == [path.stem]
    assert browser.get("/api/history/" + "b" * 32).status_code == 404
    response = browser.get("/api/history/" + path.stem)
    assert response.json["references"] == [{"page": 7, "quotes": ["模拟引句甲。", "模拟引句乙。"]}]
    assert "PRIVATE" not in response.text
    assert "requests" not in response.json and "final_sources" not in response.json
    record["final_answer"]["evidence"][0]["source_id"] = "S99"
    write_json(path, record)
    assert browser.get("/api/history/" + path.stem).status_code == 404


def test_web_version_and_private_files(browser, project, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-simulated-only")
    assert "sk-simulated-only" not in browser.get("/api/status").text
    assert browser.get("/.env").status_code == 404
    assert browser.get("/api/history/.env").status_code == 404
    assert browser.get("/api/history", headers={"Host": "example.invalid"}).status_code == 400
    assert browser.post("/api/ask", json={"question": "测试"},
                        headers={"Origin": "https://example.invalid"}).status_code == 403
    assert browser.post("/api/ask", data="text").status_code == 415
    assert browser.post("/api/ask", json={"question": "  "}).json["code"] == "INVALID_QUESTION"
    pdf = project / "data/source/chapter1.pdf"
    pdf.write_bytes(pdf.read_bytes() + b"\n% simulated edit\n")
    assert browser.get("/chapter.pdf").json["code"] == "PDF_VERSION_MISMATCH"
    assert browser.get("/api/status").json["pdf_error"]


def test_web_repeat_launch(browser, project, monkeypatch):
    # 模拟本机已有网页服务以及打开浏览器的操作。
    calls = []
    monkeypatch.setattr(web.webbrowser, "open", calls.append)
    response = httpx.Response(200, headers=browser.head("/").headers)
    monkeypatch.setattr(web.httpx, "head", lambda *a, **kw: response)
    web.serve(project, 8765, open_browser=True)
    assert calls == ["http://127.0.0.1:8765/"]
    response.headers.clear()
    with pytest.raises(TutorError) as exc:
        web.serve(project, 8765, open_browser=True)
    assert exc.value.code == "PORT_IN_USE" and len(calls) == 1
