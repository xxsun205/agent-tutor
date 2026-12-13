import argparse
from pathlib import Path
import sys

from .config import Settings
from .corpus import read_corpus
from .errors import TutorError
from .retrieval import preview, search, sources_for
from .service import ask


def main(argv=None):
    # 保证 Windows 重定向测试记录时也使用 UTF-8。
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="初识智能体学习助手：仅使用指定课堂 PDF")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="项目根目录（默认当前目录）")
    sub = parser.add_subparsers(dest="command", required=True)
    web = sub.add_parser("web", help="在本机启动问答网页")
    web.add_argument("--port", type=int, default=8765, help="本机端口，默认 8765")
    web.add_argument("--no-browser", action="store_true", help="只启动服务，不自动打开浏览器")
    sub.add_parser("index", help="重新逐页提取文字，检查教材版本")
    view = sub.add_parser("view", help="查看 PDF 某页的原始提取文字")
    view.add_argument("page", type=int)
    retrieve = sub.add_parser("search", help="仅检索，不调用模型")
    retrieve.add_argument("question")
    retrieve.add_argument("--top-k", type=int)
    retrieve.add_argument("--chunk-size", type=int)
    retrieve.add_argument("--full-pages", action="store_true", help="同时显示会提供给模型的整页文字")
    generate = sub.add_parser("ask", help="调用真实 DeepSeek 生成讲解")
    generate.add_argument("question")
    generate.add_argument("--show-log", action="store_true", help="额外显示保存完整引文的运行记录路径")
    args = parser.parse_args(argv)
    try:
        if args.command == "web":
            from .web import serve
            if not 1 <= args.port <= 65535:
                parser.error("端口应在 1 到 65535 之间")
            serve(args.root.resolve(), args.port, open_browser=not args.no_browser)
            return 0
        s = Settings.load(args.root)
        if args.command == "ask":
            answer, path = ask(s, args.question)
            print(answer)
            if args.show_log:
                print(f"\n运行记录：{path}", file=sys.stderr)
            return 0
        corpus = read_corpus(s.root)
        if args.command == "view":
            if not 1 <= args.page <= len(corpus.pages):
                raise TutorError("INVALID_PAGE", f"页码应在 1—{len(corpus.pages)} 之间。")
            page = corpus.pages[args.page - 1]
            print(f"PDF 第 {args.page} 页 | SHA-256 {corpus.sha256}\n{page['text']}")
            print(f"\n本页图片数：{page['image_count']}；图片内部文字未提取。原件：{s.root / 'data/source/chapter1.pdf'}")
            corpus.check_version()
        else:
            if args.command == "search":
                if args.top_k is not None:
                    s.top_k = args.top_k
                if args.chunk_size is not None:
                    s.chunk_size = args.chunk_size
                if not 1 <= s.top_k <= 20 or not s.overlap < s.chunk_size <= 5000:
                    raise TutorError("CONFIG_ERROR", "top-k 应为 1—20；chunk-size 应大于 overlap 且不超过 5000。")
            hits = search(corpus, args.question if args.command == "search" else "智能体", s)
            corpus.check_version()
            if args.command == "index":
                print(f"已提取 {len(corpus.pages)} 页并重建检索片段。\nSHA-256：{corpus.sha256}\n原始文字：data/index/pages.json\n含图片页（图片文字未提取）：{corpus.visual_gaps}")
            else:
                print("检索相似度仅用于候选排序，不是答案正确率。")
                for i, h in enumerate(hits, 1):
                    print(f"\n候选 {i} | PDF 第 {h.page} 页 | 相似度 {h.score:.4f}\n{preview(corpus, h)}")
                if not hits:
                    print("当前未找到候选，不能据此断言教材未覆盖；ask 将补查全章文字。")
                sources = sources_for(corpus, hits, full=not hits)
                print("\n生成时读回的整页（含邻页）：" + "、".join(str(s["page"]) for s in sources))
                if args.full_pages:
                    for source in sources:
                        print(f"\n{source['id']} | PDF 第 {source['page']} 页\n{source['text']}")
        return 0
    except TutorError as exc:
        print(f"[{exc.code}] {exc}", file=sys.stderr)
        if hasattr(exc, "audit_path"):
            print(f"诊断记录：{exc.audit_path}", file=sys.stderr)
        return 2
    except OSError:
        print("[LOCAL_FILE_ERROR] 本地文件无法读写，请检查目录和权限。", file=sys.stderr)
        return 2
