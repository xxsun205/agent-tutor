"""在临时项目中检查命令行。强制关闭模型访问，不改动学习记录和归档证据。"""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tmp/cli-checks"
OUT.mkdir(parents=True, exist_ok=True)
OUTSIDE = "如何用广义相对论计算黑洞霍金辐射温度"
CHECKS = [
    ("index", ["index"], 0, "已提取 19 页"),
    ("view-p07", ["view", "7"], 0, "3. 行动 (Action)"),
    ("retrieval-action", ["search", "行动和观察有什么区别"], 0, "候选 1 | PDF 第 7 页"),
    ("retrieval-agent", ["search", "什么是智能体"], 0, "PDF 第 1 页"),
    ("retrieval-outside", ["search", OUTSIDE], 0, "检索相似度仅用于候选排序"),
    ("missing-key", ["ask", "行动和观察有什么区别？能用校园生活解释吗？"], 2, "[MISSING_KEY]"),
    ("T02-reviewed", ["ask", OUTSIDE], 0, "教材未覆盖（已有人工核对记录）"),
    ("T03-missing", ["ask", "什么是智能体"], 2, "[PDF_MISSING]"),
]


def main():
    env = os.environ.copy()
    env["DEEPSEEK_API_KEY"] = ""
    for name in ("CHUNK_SIZE", "CHUNK_OVERLAP", "TOP_K"):
        env.pop(name, None)
    records = []
    with TemporaryDirectory(dir=OUT) as folder:
        project = Path(folder)
        for name in ("data/source/chapter1.pdf", "docs/materials_manifest.json", "data/curated/scope_reviews.json"):
            dest = project / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, dest)
        for check, args, expected, marker in CHECKS:
            if check == "T03-missing":
                # 只移除临时副本，保留此前生成的索引。
                (project / "data/source/chapter1.pdf").unlink()
            result = subprocess.run([sys.executable, "-m", "agent_tutor", *args], cwd=project, env=env,
                                    capture_output=True, text=True, encoding="utf-8", timeout=180)
            output = (result.stdout + result.stderr).replace(str(project), ".")
            (OUT / f"{check}.txt").write_text(output, encoding="utf-8")
            passed = result.returncode == expected and marker in output
            # 仅归档关键输出，去掉随机文件名和整页课文。
            lines = [s for s in output.splitlines() if s and not s.startswith("诊断记录")]
            if args[0] != "ask":
                lines = [s for s in lines if marker in s or s.startswith("候选 ")]
            records.append({"name": check, "args": args, "expected_exit": expected, "expected_text": marker,
                            "actual_exit": result.returncode, "output_excerpt": lines, "passed": passed})
            print(check, result.returncode, "PASS" if passed else "FAIL", flush=True)
    summary = {"run_at_utc": datetime.now(timezone.utc).isoformat(), "real_model_called": False, "checks": records}
    (OUT / "offline-checks.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if all(record["passed"] for record in records) else 1


if __name__ == "__main__":
    sys.exit(main())
