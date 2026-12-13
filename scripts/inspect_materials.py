"""开发时阅读正式材料；不把作业要求放入问答知识源。"""
from pathlib import Path
import json
from zipfile import ZipFile
from xml.etree import ElementTree as ET
from pypdf import PdfReader

root = Path(__file__).resolve().parents[1]
out = root / "docs/inspection"
out.mkdir(exist_ok=True)
for source, label in [("docs/official/作业说明.pdf", "assignment"),
                      ("data/source/chapter1.pdf", "chapter")]:
    reader = PdfReader(root / source)
    pages = [{"page": i, "text": p.extract_text() or "", "images": len(p.images)}
             for i, p in enumerate(reader.pages, 1)]
    (out / f"{label}.json").write_text(json.dumps(pages, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / f"{label}.txt").write_text("\n\n".join(f"--- PDF 第 {p['page']} 页 ---\n{p['text']}" for p in pages), encoding="utf-8")
    print(label, "pages", len(pages), "page/characters/images", [(p['page'],len(p['text']),p['images']) for p in pages])
with ZipFile(root / "docs/official/期末综合项目报告模板.docx") as z:
    doc = ET.fromstring(z.read("word/document.xml"))
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    # 只取正文文本节点，避免重复表格内容。
    text = "\n".join("".join(t.text or "" for t in p.findall(".//w:t", ns)) for p in doc.findall(".//w:p", ns))
    (out / "report-template.txt").write_text(text, encoding="utf-8")
