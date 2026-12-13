"""使用临时项目和模拟学生操作。这里不调用真实模型。"""
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

import pytest

from agent_tutor import web
from agent_tutor.history import followup_context


@pytest.fixture
def client(project, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "")
    app = web.create_app(project)
    app.testing = True
    return app.test_client()


def test_profile_search_and_followup_boundary(client, project):
    assert client.get("/api/profiles").json[0]["id"] == "default"
    other = client.post("/api/profiles", json={"name": "模拟档案甲"}).json
    header = {"X-Study-Profile": other["id"]}
    assert client.post("/api/profiles", json={"name": "模拟档案甲"}).status_code == 400
    record = client.post("/api/search", json={"question":"什么是智能体？"}, headers=header).json
    log = json.loads((project / "workspace/runs" / (record["id"]+".json")).read_text(encoding="utf-8"))
    assert log["requests"] == [] and log["requested_model"] is None
    assert client.get("/api/history").json == []
    assert client.get("/api/history/" + record["id"]).status_code == 404
    assert client.get("/api/history", headers={"X-Study-Profile": "invalid"}).status_code == 400
    body = {"question":"它有什么特点？", "parent_id":record["id"]}
    assert client.post("/api/ask", json=body).status_code == 404
    assert client.post("/api/ask", json=body, headers=header).json["code"] == "MISSING_KEY"
    turns = followup_context(project, other["id"], record["id"])
    assert turns[-1]["question"] == "什么是智能体？" and 1 in turns[-1]["pages"]
    assert client.get("/api/history", headers=header).json[0]["kind"] == "search"


def test_practice_two_windows_and_missing_pdf(client, project):
    second = {"X-Study-Profile":client.post("/api/profiles", json={"name":"模拟档案乙"}).json["id"]}
    url = "/api/practice"
    state = client.post(url, json={"action":"start"}).json["state"]
    assert "key" not in state and "quotes" not in state and "reasons" not in state
    assert client.get(url, headers=second).json["state"] is None
    data = dict(action="hint", id=state["id"], revision=0, operation=uuid4().hex)
    assert client.post(url, json=data, headers=second).status_code == 409
    latest = client.post(url, json=data).json["state"]
    assert client.post(url, json=data).json["state"] == latest
    assert client.post(url, json={**data,"operation":uuid4().hex}).status_code == 409
    assert len(latest["hints"]) == 1
    second_hint = {**data, "revision":1, "operation":uuid4().hex}
    assert len(client.post(url,json=second_hint).json["state"]["hints"]) == 2
    third = {**data, "revision":2, "operation":uuid4().hex}
    assert client.post(url,json=third).json["code"] == "NO_MORE_HINTS"
    (project / "data/source/chapter1.pdf").unlink()
    assert client.post(url, json=third).json["code"] == "PDF_MISSING"
    assert len(client.get(url).json["state"]["hints"]) == 2


def test_restart_in_two_python_processes(project):
    # 两次从零导入 Python，不在父进程中复用数据库连接。检查原题、各次作答、已领提示。
    code = """
import json, os, sys
from pathlib import Path
from agent_tutor.web import create_app
client = create_app(Path(sys.argv[1])).test_client()
url = '/api/practice'
def submit(data):
    response = client.post(url, json=data)
    assert response.status_code == 200, response.json
    return response.json['state']
if sys.argv[2] == 'A':
    state = submit(dict(action='start'))
    state = submit(dict(action='hint',id=state['id'],revision=0,operation='a'*32))
    state = submit(dict(action='answer',choices=['观察','行动'],id=state['id'],revision=1,operation='b'*32))
    print(json.dumps(dict(pid=os.getpid(),state=state)))
else:
    restored = client.get(url).json['state']
    assert submit(dict(action='answer',choices=['观察','行动'],id=restored['id'],revision=1,operation='b'*32)) == restored
    corrected = submit(dict(action='answer',choices=['行动','观察'],id=restored['id'],revision=2,operation='c'*32))
    print(json.dumps(dict(pid=os.getpid(),state=restored,corrected=corrected)))
"""
    def run(phase):
        result = subprocess.run([sys.executable, "-X","utf8","-c",code,str(project),phase], cwd=project,
                                env={**os.environ, "DEEPSEEK_API_KEY":""},
                                check=True, capture_output=True, text=True, encoding="utf-8")
        return json.loads(result.stdout)

    a, b = run("A"), run("B")
    assert a["state"] == b["state"]
    assert len(a["state"]["hints"]) == len(b["state"]["attempts"]) == 1
    assert b["state"]["status"] == "需订正" and b["state"]["unresolved"] == [0,1]
    fixed = b["corrected"]
    assert len(fixed["attempts"]) == 2 and fixed["attempts"][0] == a["state"]["attempts"][0]
    assert all(item["correct"] for item in fixed["attempts"][-1]["feedback"])
    assert fixed["status"] == "已完成" and not fixed["unresolved"]
    assert fixed["page"] == 7 and len(fixed["quotes"]) == 2
    evidence = {"说明":"模拟学生作答，真实课堂 PDF 和本机规则，两次独立 Python 进程，未调用模型",
                "A":a,"B":b}
    (project / "restart-check.json").write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding="utf-8")
