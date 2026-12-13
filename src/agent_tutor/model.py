import time

import httpx

from .errors import TutorError


class DeepSeekClient:
    def __init__(self, settings, transport=None, sleep=time.sleep):
        self.settings = settings
        self.transport = transport
        self.sleep = sleep

    def complete(self, messages, audit, stage):
        s = self.settings
        s.check_api()
        payload = {"model": s.model, "messages": messages, "stream": False,
                   "response_format": {"type": "json_object"},
                   "thinking": {"type": "disabled"}, "max_tokens": s.max_tokens}
        with httpx.Client(timeout=s.timeout, transport=self.transport, follow_redirects=False) as client:
            for attempt in range(s.retries + 1):
                entry = {"stage": stage, "attempt": attempt + 1, "request": payload}
                audit.data["requests"].append(entry)
                audit.save()
                start = time.perf_counter()
                try:
                    response = client.post(s.base_url + "/chat/completions", json=payload,
                                           headers={"Authorization": "Bearer " + s.api_key})
                except httpx.TransportError as exc:
                    entry.update(error_type=type(exc).__name__, elapsed_seconds=round(time.perf_counter()-start, 3))
                    audit.save()
                    if attempt < s.retries:
                        self.sleep(2 ** attempt)
                        continue
                    raise TutorError("MODEL_NETWORK_ERROR", "模型请求因网络或超时失败，已达到重试上限。请检查网络后重试。") from None
                entry.update(http_status=response.status_code, raw_response=response.text,
                             elapsed_seconds=round(time.perf_counter()-start, 3))
                try:
                    body = response.json()
                except ValueError:
                    body = None
                if isinstance(body, dict):
                    entry["returned_model"] = body.get("model")
                    entry["usage"] = body.get("usage")
                audit.save()
                if response.status_code in {408, 429, 500, 502, 503, 504}:
                    if attempt < s.retries:
                        self.sleep(2 ** attempt)
                        continue
                    raise TutorError("MODEL_TEMPORARY_ERROR", f"模型服务暂时失败（HTTP {response.status_code}），已达到重试上限。")
                if response.status_code != 200:
                    raise TutorError("MODEL_REQUEST_ERROR", f"模型拒绝请求（HTTP {response.status_code}）。请检查地址、模型、密钥或余额；此类错误不自动重试。")
                return body
