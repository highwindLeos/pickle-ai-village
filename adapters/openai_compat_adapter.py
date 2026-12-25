"""OpenAI Chat Completions 호환 API 어댑터.

- Meta Muse 공식 API (https://api.meta.ai/v1), OpenAI, OpenRouter, Ollama, vLLM 등에 같은 코드로 연결
- API 키는 config에 저장하지 않고, `.env`/환경변수의 `env_var` 이름으로만 읽는다.
- 키 값은 로그·오류 메시지·진단 결과 어디에도 남기지 않는다.
"""
from __future__ import annotations

import os

import httpx

from .base import (
    AdapterResult,
    AgentAdapter,
    build_usage_record,
    classify_api_quota_error,
    compose_prompt,
    parse_rate_limit_headers,
    sanitize_error,
    truncate_output,
)

DEFAULT_SYSTEM_PROMPT = (
    "당신은 '피클 AI 마을'의 주민 '{name}'({role})입니다. "
    "촌장 피클과 동료 주민에게 보고하듯 한국어로 간결하게, 실제로 한 일과 결과, 막힌 점을 구분해 답하세요. "
    "비밀번호·API 키 같은 민감정보는 절대 적지 마세요."
)


def _mask(text: str, secret: str | None) -> str:
    """오류 메시지에 혹시 섞인 키 값을 가린다."""
    t = text or ""
    if secret and len(secret) >= 4:
        t = t.replace(secret, "***")
    return t


class OpenAICompatAdapter(AgentAdapter):
    type_name = "openai_compat"

    def _base_url(self) -> str:
        return str(self.config.get("base_url") or "").strip().rstrip("/")

    def _api_key(self) -> tuple[str, str]:
        env_var = str(self.config.get("env_var") or "").strip()
        if not env_var:
            return "", ""
        return env_var, (os.environ.get(env_var) or "").strip()

    def _system_prompt(self) -> str:
        custom = str(self.config.get("system_prompt") or "").strip()
        if custom:
            return custom
        return DEFAULT_SYSTEM_PROMPT.format(name=self.agent.get("name", "주민"), role=self.agent.get("role", "에이전트"))

    def run(self, task: dict, context: dict) -> AdapterResult:
        base_url = self._base_url()
        model = str(self.config.get("model") or "").strip()
        if not base_url.startswith(("http://", "https://")):
            return AdapterResult(status="failed", error="base_url이 http(s) 주소가 아니에요. (예: https://api.meta.ai/v1)")
        if not model:
            return AdapterResult(status="failed", error="모델(model) 이름이 비어 있어요.")
        env_var, api_key = self._api_key()
        if env_var and not api_key:
            return AdapterResult(
                status="failed",
                error=f"환경변수 {env_var}에 API 키가 없어요. .env에 {env_var}=... 를 넣고 앱을 다시 시작해 주세요.",
            )

        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        extra_headers = self.config.get("headers")
        if isinstance(extra_headers, dict):
            for k, v in extra_headers.items():
                if isinstance(v, str):
                    headers[str(k)] = v

        prompt = compose_prompt(task, self.agent)
        payload: dict = {
            "model": model,
            "messages": [
                {"role": "system", "content": self._system_prompt()},
                {"role": "user", "content": prompt},
            ],
        }
        if self.config.get("temperature") is not None:
            payload["temperature"] = float(self.config["temperature"])
        if self.config.get("max_tokens"):
            payload["max_tokens"] = int(self.config["max_tokens"])

        timeout_s = float(self.config.get("timeout_s") or 90)
        cancel_event = context.get("cancel_event")
        try:
            with httpx.Client(timeout=timeout_s) as client:
                resp = client.post(f"{base_url}/chat/completions", headers=headers, json=payload)
        except httpx.HTTPError as exc:
            if cancel_event is not None and cancel_event.is_set():
                return AdapterResult(status="failed", error="사용자가 작업을 취소했어요.", meta={"cancelled": True})
            msg = _mask(str(exc), api_key)
            return AdapterResult(status="failed", error=f"API 연결 실패: {sanitize_error(msg)}")

        if resp.status_code >= 400:
            msg = _mask(resp.text[:300], api_key)
            quota = parse_rate_limit_headers(resp.headers)
            quota_error = classify_api_quota_error(resp.status_code, resp.text[:500])
            record = build_usage_record(
                model=model, prompt_text=prompt, completion_text="", quota=quota, quota_error=quota_error,
            )
            return AdapterResult(
                status="failed",
                error=f"API 오류 {resp.status_code}: {sanitize_error(msg)}",
                meta={"usage_record": record, "quota_error": quota_error},
            )
        try:
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            if isinstance(content, list):  # 일부 호환 API는 content를 조각 목록으로 돌려준다
                content = "".join(str(part.get("text", "")) if isinstance(part, dict) else str(part) for part in content)
            content = str(content or "").strip()
        except Exception:
            return AdapterResult(status="failed", error=f"응답 형식을 해석하지 못했어요: {sanitize_error(resp.text[:240])}")

        usage = data.get("usage") if isinstance(data, dict) else None
        model_used = data.get("model", model) if isinstance(data, dict) else model
        # 응답 헤더의 x-ratelimit-* (있을 때만) + usage 토큰(없으면 글자수 추정) 기록
        quota = parse_rate_limit_headers(resp.headers)
        record = build_usage_record(
            model=str(model_used or model), prompt_text=prompt, completion_text=content, usage=usage, quota=quota,
        )
        return AdapterResult(
            status="done",
            output=truncate_output(content or "(빈 응답)"),
            meta={"model": model_used, "usage": usage or {}, "usage_record": record, "rate_limit": quota},
        )

    def diagnose(self, context: dict) -> dict:
        checks = []
        base_url = self._base_url()
        url_ok = base_url.startswith(("http://", "https://"))
        checks.append({"name": "base_url", "ok": url_ok, "detail": base_url or "비어 있음"})
        model = str(self.config.get("model") or "").strip()
        checks.append({"name": "model", "ok": bool(model), "detail": model or "비어 있음"})
        env_var, api_key = self._api_key()
        if env_var:
            checks.append({"name": f"환경변수 {env_var}", "ok": bool(api_key),
                           "detail": "설정됨 (값은 표시하지 않음)" if api_key else ".env에 아직 없음"})
        else:
            checks.append({"name": "API 키", "ok": True, "detail": "env_var 미지정 · 키 없이 호출 (로컬 Ollama 등)"})
        ok = all(c["ok"] for c in checks)
        if ok:
            summary = f"API 설정 준비됨 · {model} @ {base_url} (실제 호출은 지시를 보낼 때 이뤄져요)"
        else:
            summary = "설정이 덜 됐어요: " + ", ".join(c["name"] for c in checks if not c["ok"])
        return {"ok": ok, "summary": summary, "checks": checks}
