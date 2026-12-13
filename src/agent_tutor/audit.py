"""每次问答一个 JSON 文件，保存成功与失败，不保存鉴权头。"""
import json
import re
import time
from datetime import datetime, timezone
from uuid import uuid4

from .corpus import write_json


class Audit:
    def __init__(self, root, question, settings, profile="default"):
        self.key = settings.api_key
        self.started = time.perf_counter()
        self.path = root / "workspace/runs" / f"{uuid4().hex}.json"
        self.data = {"schema_version": 1, "started_at_utc": datetime.now(timezone.utc).isoformat(),
                     "question": question, "profile": profile, "requested_model": settings.model,
                     "simulation": False, "requests": [], "status": "started"}
        self.save()

    def save(self):
        self.data["elapsed_seconds"] = round(time.perf_counter() - self.started, 3)
        serialized = json.dumps(self.data, ensure_ascii=False)
        if self.key:
            serialized = serialized.replace(self.key, "[REDACTED]")
        serialized = re.sub(r"sk-[A-Za-z0-9_-]{8,}", "[REDACTED]", serialized)
        write_json(self.path, json.loads(serialized))
