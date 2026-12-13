from pathlib import Path
import shutil

import pytest

from agent_tutor.config import Settings

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def project(tmp_path):
    # 异常只改临时副本，不移动、删除项目原件。
    for relative in ["data/source/chapter1.pdf", "docs/materials_manifest.json", "prompts/explain.txt"]:
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / relative, target)
    return tmp_path


@pytest.fixture
def settings(project):
    return Settings(project, api_key="sk-simulated-secret-only", base_url="https://example.invalid",
                    model="SIMULATED_MODEL", retries=1)
