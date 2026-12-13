"""免登录学习档案和本机练习。SQLite 负责把一次修改完整写入或完整撤回。"""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import re
import sqlite3
from uuid import uuid4

from .corpus import expected_digest, read_corpus
from .errors import TutorError


@contextmanager
def database(root):
    path = root / "workspace/study.sqlite3"
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=5)
    try:
        with db:
            yield db
    finally:
        db.close()


def initialize(root):
    with database(root) as db:
        db.execute("CREATE TABLE IF NOT EXISTS profiles (id TEXT PRIMARY KEY, name TEXT UNIQUE COLLATE NOCASE)")
        db.execute("INSERT OR IGNORE INTO profiles VALUES ('default', '默认学习者')")
        db.execute("CREATE TABLE IF NOT EXISTS practice (profile TEXT PRIMARY KEY, state TEXT NOT NULL)")


def profiles(root):
    with database(root) as db:
        return [{"id": key, "name": name} for key, name in db.execute("SELECT id, name FROM profiles ORDER BY rowid")]


def add_profile(root, name):
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 20 or not name.strip().isprintable():
        raise TutorError("INVALID_PROFILE", "请输入 1 到 20 个字符的昵称。")
    name = name.strip()
    if re.search(r"sk-[\w-]{8,}", name):
        raise TutorError("INVALID_PROFILE", "请使用昵称，不要填写密钥。")
    key = uuid4().hex
    try:
        with database(root) as db:
            db.execute("INSERT INTO profiles VALUES (?,?)", (key, name))
    except sqlite3.IntegrityError:
        raise TutorError("INVALID_PROFILE", "已有这个昵称，请直接选择或换一个昵称。") from None
    return {"id": key, "name": name}


def new_exercise(corpus):
    # 题目取自项目约定的校园场景。第 7 页的原句必须能从当前课堂版中读到。
    page = corpus.pages[6]
    quotes = []
    for phrase in ("决策完成后，智能体通过其执行器", "这些信息，即观察"):
        start = page["text"].find(phrase)
        end = page["text"].find("。", start)
        if start < 0 or end < 0:
            raise TutorError("PRACTICE_SOURCE", "无法在指定教材中定位练习依据，请核对第 7 页。")
        quotes.append(page["text"][start:end+1])
    return {
        "id": uuid4().hex, "source_sha256": corpus.sha256, "revision": 0,
        "goal": "站在同一个主体的角度，区分行动和观察。",
        "subject": "空教室查询助手",
        "question": "同学想找一间空教室。以空教室查询助手为主体，判断下面两件事分别属于行动还是观察。",
        "items": ["助手向教务系统发出空教室查询请求。", "助手收到教务系统返回的“301 教室空闲”。"],
        "choices": ["行动", "观察"], "page": page["page"], "quotes": quotes,
        "key": ["行动", "观察"],
        "reasons": ["助手主动调用教务系统，发出了操作。即使没有改变教室的占用情况，调用本身也是行动。",
                    "助手接收了环境传来的信息。教务系统发送结果是对方的操作，这里判断的是助手收到结果。"],
        "hints": [], "attempts": [], "operations": {},
        "status": "待作答", "unresolved": [0, 1], "next_step": "分别判断两项，再提交答案。"
    }


def load_state(db, profile):
    row = db.execute("SELECT state FROM practice WHERE profile=?", (profile,)).fetchone()
    return json.loads(row[0]) if row else None


def practice_view(root, state):
    # 判定要点保存在本机。作答前只把题目和已经领取的提示交给页面。
    view = {k: v for k, v in state.items() if k not in ("key", "reasons", "operations", "quotes")}
    try:
        view["same_version"] = state["source_sha256"] == expected_digest(root)
    except TutorError:
        view["same_version"] = False
    if state["attempts"]:
        view["quotes"] = state["quotes"]
    return view


def read_practice(root, profile):
    with database(root) as db:
        state = load_state(db, profile)
        return practice_view(root, state) if state else None


def apply_action(state, action, choices):
    now = datetime.now(timezone.utc).isoformat()
    if action == "hint":
        if state["status"] == "已完成" or len(state["hints"]) >= 2:
            raise TutorError("NO_MORE_HINTS", "当前没有更多提示，请查看已有提示或上次反馈。")
        if not state["hints"]:
            text = "先圈出主语“空教室查询助手”。不要站在同学或教务系统的角度判断。"
        else:
            clues = ["第一项中，请求是从助手发出去的，想想它在执行什么操作。",
                     "第二项中，信息传到了助手这里，想想它新知道了什么。"]
            text = "".join(clues[i] for i in state["unresolved"])
        state["hints"].append({"text": text, "time": now})
        state["next_step"] = "用提示重新判断还没解决的项目。"
        return
    if action != "answer" or not isinstance(choices, list) or len(choices) != len(state["items"]) or any(
            x not in state["choices"] for x in choices):
        raise TutorError("INVALID_ANSWER", "请为每一项选择行动或观察。")
    results = [{"correct": choice == expected, "answer": expected, "reason": reason}
               for choice, expected, reason in zip(choices, state["key"], state["reasons"])]
    state["unresolved"] = [i for i, item in enumerate(results) if not item["correct"]]
    state["attempts"].append({"choices": choices, "feedback": results, "time": now,
                              "hints_used": len(state["hints"])})
    state["status"] = "需订正" if state["unresolved"] else "已完成"
    state["next_step"] = ("对照第 7 页，修改判断后再提交。" if state["unresolved"]
                          else "换个角度想一想，如果主体变成教务系统，发送结果属于什么？")


def change_practice(root, profile, body):
    action = body.get("action")
    if action not in ("start", "hint", "answer"):
        raise TutorError("INVALID_ACTION", "请选择开始、提示或提交答案。")
    corpus = read_corpus(root)
    corpus.check_version()
    with database(root) as db:
        # 先取得写入权再读进度，防止两个进程用旧进度相互覆盖。
        db.execute("BEGIN IMMEDIATE")
        state = load_state(db, profile)
        if state is None:
            if action != "start":
                raise TutorError("STALE_PRACTICE", "请先打开当前档案的原题。")
            state = new_exercise(corpus)
        if state["source_sha256"] != corpus.sha256:
            raise TutorError("PDF_VERSION_MISMATCH", "原题对应的教材已变更，请恢复原版本。")
        if action != "start":
            operation = body.get("operation")
            if not isinstance(operation, str) or not re.fullmatch("[a-f0-9-]{32,36}", operation):
                raise TutorError("INVALID_ACTION", "操作编号无效，请重新打开练习。")
            request_data = [action, body.get("choices"), body.get("revision")]
            if body.get("id") != state["id"]:
                raise TutorError("STALE_PRACTICE", "原题不匹配，请重新打开练习。")
            if operation in state["operations"]:
                if state["operations"][operation] != request_data:
                    raise TutorError("STALE_PRACTICE", "操作已处理，请重新打开练习。")
                return practice_view(root, state)
            if body.get("revision") != state["revision"]:
                raise TutorError("STALE_PRACTICE", "另一个窗口已经更新进度，已保留最新记录，请重新打开练习。")
            apply_action(state, action, body.get("choices"))
            state["operations"][operation] = request_data
            state["revision"] += 1
        db.execute("INSERT INTO practice VALUES (?,?) ON CONFLICT(profile) DO UPDATE SET state=excluded.state",
                   (profile, json.dumps(state, ensure_ascii=False)))
        return practice_view(root, state)
