import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values

from .errors import TutorError


@dataclass
class Settings:
    root: Path
    api_key: str = field(default="", repr=False)
    base_url: str = ""
    model: str = ""
    timeout: float = 45
    retries: int = 1
    max_tokens: int = 2500
    chunk_size: int = 600
    overlap: int = 120
    top_k: int = 4

    @classmethod
    def load(cls, root: Path):
        # .env.example 提供可见默认值，.env 和环境变量依次覆盖；不会修改进程环境。
        values = {**dotenv_values(root / ".env.example"),
                  **dotenv_values(root / ".env"), **os.environ}
        def get(name, default=""):
            return values.get(name) or default
        try:
            s = cls(root=root.resolve(), api_key=get("DEEPSEEK_API_KEY"),
                    base_url=get("DEEPSEEK_BASE_URL").rstrip("/"), model=get("DEEPSEEK_MODEL"),
                    timeout=float(get("DEEPSEEK_TIMEOUT", "45")),
                    retries=int(get("DEEPSEEK_MAX_RETRIES", "1")),
                    max_tokens=int(get("DEEPSEEK_MAX_TOKENS", "2500")),
                    chunk_size=int(get("CHUNK_SIZE", "600")),
                    overlap=int(get("CHUNK_OVERLAP", "120")), top_k=int(get("TOP_K", "4")))
            if not (50 <= s.chunk_size <= 5000 and 0 <= s.overlap < s.chunk_size
                    and 1 <= s.top_k <= 20 and 0 <= s.retries <= 2
                    and 1 <= s.timeout <= 180 and 100 <= s.max_tokens <= 16000):
                raise ValueError()
            return s
        except ValueError:
            raise TutorError("CONFIG_ERROR", "配置数值无效，请检查 .env.example 中的参数范围。") from None

    def check_api(self):
        if not self.api_key.strip():
            raise TutorError("MISSING_KEY", "尚未配置密钥。请只在本地 .env 填写 DEEPSEEK_API_KEY；检索不需要密钥。")
        url = urlsplit(self.base_url)
        if not self.model or url.scheme != "https" or not url.netloc or url.username or url.password or url.query or url.fragment:
            raise TutorError("CONFIG_ERROR", "请设置模型名和 HTTPS 服务地址；地址中不能带账号、密钥、查询参数。")
