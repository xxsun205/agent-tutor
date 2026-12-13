"""下载已核对提交中的四份正式材料，不下载整个课程仓库。"""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
COMMIT = "713867e71699494b924f1bede1a8b9f2049f9598"
FILES = {
    "README.md": "docs/official/README.md",
    "作业说明.pdf": "docs/official/作业说明.pdf",
    "第一章 初识智能体.pdf": "data/source/chapter1.pdf",
    "期末综合项目报告模板.docx": "docs/official/期末综合项目报告模板.docx",
}

def main():
    records = []
    for name, destination in FILES.items():
        url = f"https://raw.githubusercontent.com/jjyaoao/hands-on-llm-apps/{COMMIT}/final-project/{quote(name)}"
        path = ROOT / destination
        path.parent.mkdir(parents=True, exist_ok=True)
        with urlopen(url, timeout=45) as response:
            content = response.read()
        if path.exists() and path.read_bytes() != content:
            raise RuntimeError(f"已有文件不同，停止覆盖：{destination}")
        path.write_bytes(content)
        records.append({"original_name": name, "local_path": destination,
                        "url": url, "sha256": hashlib.sha256(content).hexdigest(),
                        "bytes": len(content)})
        print(destination, len(content))
    manifest = {"repository": "https://github.com/jjyaoao/hands-on-llm-apps",
                "commit": COMMIT, "retrieved_date": datetime.now(timezone(timedelta(hours=8))).date().isoformat(),
                "files": records}
    (ROOT / "docs/materials_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

if __name__ == "__main__":
    main()
