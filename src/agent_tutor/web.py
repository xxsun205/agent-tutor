"""本机问答网页。浏览器只收到展示所需的数据，密钥和原始请求留在 Python 端。"""
import hashlib
import io
from pathlib import Path
import sqlite3
from threading import Lock
import webbrowser

import httpx
from flask import Flask, g, jsonify, request, send_file
from werkzeug.serving import make_server

from .config import Settings
from .corpus import expected_digest, read_pdf
from .errors import TutorError
from .history import followup_context, history, public_record, save_search
from .service import ask
from . import study


def verified_pdf(root):
    content = read_pdf(root)
    if hashlib.sha256(content).hexdigest() != expected_digest(root):
        raise TutorError("PDF_VERSION_MISMATCH", "教材与指定版本不一致或文件已损坏，请恢复课堂版原件。")
    return content


def create_app(root: Path):
    root = root.resolve()
    app = Flask(__name__)
    app.config.update(MAX_CONTENT_LENGTH=64 * 1024, TRUSTED_HOSTS=["127.0.0.1", "localhost"])
    study.initialize(root)
    busy = Lock()

    @app.before_request
    def local_requests():
        # 防止其他网页借用本地服务消耗模型额度或读取历史。
        origin = request.headers.get("Origin")
        if ((origin and origin != request.host_url.rstrip("/"))
                or request.headers.get("Sec-Fetch-Site") == "cross-site"):
            return jsonify(error="仅支持从本机学习助手页面访问。"), 403
        if request.method == "POST" and not request.is_json:
            return jsonify(error="请求格式不正确。"), 415

        if request.path.startswith("/api/") and request.path != "/api/profiles":
            g.profile = request.headers.get("X-Study-Profile", "default")
            if not any(p["id"] == g.profile for p in study.profiles(root)):
                raise TutorError("INVALID_PROFILE", "档案不存在，请刷新页面后重新选择。")

    @app.after_request
    def private(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
        )
        return response

    @app.errorhandler(sqlite3.Error)
    def db_error(exc):
        return jsonify(error="暂时无法读写本地学习档案，请稍后重试并检查 workspace 文件夹。"), 503

    @app.errorhandler(TutorError)
    def tutor_error(exc):
        status = 404 if exc.code == "NO_RECORD" else 400
        if exc.code == "STALE_PRACTICE":
            status = 409
        if exc.code.startswith("MODEL_"):
            status = 502
        return jsonify(code=exc.code, error=str(exc)), status

    @app.get("/")
    def home():
        response = app.send_static_file("index.html")
        response.headers["X-Agent-Tutor"] = hashlib.sha256(str(root).encode()).hexdigest()
        return response

    @app.get("/api/status")
    def status():
        pdf_error = model_error = None
        try:
            verified_pdf(root)
        except TutorError as exc:
            pdf_error = str(exc)
        try:
            Settings.load(root).check_api()
        except (TutorError, ValueError) as exc:
            model_error = str(exc) if isinstance(exc, TutorError) else "请检查本机模型配置。"
        return jsonify(pdf_error=pdf_error, model_error=model_error)

    @app.get("/chapter.pdf")
    def textbook():
        return send_file(io.BytesIO(verified_pdf(root)), mimetype="application/pdf",
                         download_name="chapter1.pdf")

    @app.route("/api/profiles", methods=["GET", "POST"])
    def profiles():
        if request.method == "POST":
            body = request.get_json(silent=True)
            return jsonify(study.add_profile(root, body.get("name") if isinstance(body, dict) else None))
        return jsonify(study.profiles(root))

    @app.get("/api/history")
    def list_history():
        return jsonify(history(root, g.profile))

    @app.get("/api/history/<record_id>")
    def history_item(record_id):
        return jsonify(public_record(root, g.profile, record_id))

    @app.route("/api/practice", methods=["GET", "POST"])
    def practice():
        if request.method == "GET":
            return jsonify(state=study.read_practice(root, g.profile))
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            raise TutorError("INVALID_ACTION", "请先打开情境练习。")
        return jsonify(state=study.change_practice(root, g.profile, body))

    @app.post("/api/ask")
    @app.post("/api/search")
    def submit():
        body = request.get_json(silent=True)
        question = body.get("question") if isinstance(body, dict) else None
        if not isinstance(question, str) or not 1 <= len(question.strip()) <= 4000:
            raise TutorError("INVALID_QUESTION", "请输入 1 到 4000 个字符的问题。")
        question = question.strip()
        if not busy.acquire(blocking=False):
            return jsonify(error="正在处理另一个问题，请稍后再试。"), 409
        try:
            settings = Settings.load(root)
            if request.path == "/api/search":
                record_id = save_search(settings, question, g.profile)
            else:
                context = followup_context(root, g.profile, body.get("parent_id"))
                practice = None
                if "practice_attempt" in body:
                    number = body["practice_attempt"]
                    state = study.read_practice(root, g.profile)
                    if (context or not state or type(number) is not int
                            or not 1 <= number <= len(state["attempts"])):
                        raise TutorError("INVALID_ANSWER", "请从当前档案选择已提交的答案。")
                    practice = {"attempt": number, "question": state["question"], "items": state["items"],
                                "source_sha256": state["source_sha256"], "answer": state["attempts"][number-1]}
                _, path = ask(settings, question, profile=g.profile, context=context, practice=practice)
                record_id = path.stem
            return jsonify(public_record(root, g.profile, record_id))
        except (OSError, ValueError):
            return jsonify(error="无法读取本地配置或保存记录，请检查项目文件和权限。"), 500
        finally:
            busy.release()

    return app


def serve(root: Path, port: int, open_browser: bool):
    """只监听本机地址，不在校园网或公网上提供服务。"""
    app = create_app(root)
    url = f"http://127.0.0.1:{port}/"
    # 重复双击时复用同一个项目的窗口入口，避免启动第二个服务。
    if open_browser:
        try:
            response = httpx.head(url, timeout=1, trust_env=False)
        except httpx.HTTPError:
            pass
        else:
            if response.headers.get("X-Agent-Tutor") != hashlib.sha256(str(root.resolve()).encode()).hexdigest():
                raise TutorError("PORT_IN_USE", f"端口 {port} 已被其他程序使用。请用 web --port 指定其他端口。")
            webbrowser.open(url)
            return
    with make_server("127.0.0.1", port, app, threaded=True) as server:
        print(f"初识智能体学习助手已启动  {url}\n保留此窗口，按 Ctrl+C 停止。", flush=True)
        if open_browser:
            webbrowser.open(url)
        server.serve_forever()
