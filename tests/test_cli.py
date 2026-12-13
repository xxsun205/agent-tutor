import os
from pathlib import Path
import subprocess
import sys


def test_installed_package_from_another_directory(project, tmp_path):
    result = subprocess.run([sys.executable, "-m", "agent_tutor", "--root", str(project), "view", "7"],
                            cwd=tmp_path, capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0
    assert "PDF 第 7 页" in result.stdout


def test_missing_pdf_precedes_missing_key(project):
    (project / "data/source/chapter1.pdf").unlink()
    env = os.environ.copy()
    env.pop("DEEPSEEK_API_KEY", None)
    result = subprocess.run([sys.executable, "-m", "agent_tutor", "--root", str(project), "ask", "行动"],
                            env=env, capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 2
    assert "PDF_MISSING" in result.stderr
