"""에이전트 어댑터 공통 인터페이스.

모든 어댑터는 AgentAdapter.run(task, context) -> AdapterResult 를 구현한다.
- status: "done" | "waiting_manual" | "failed"
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class AdapterResult:
    status: str = "done"  # done | waiting_manual | failed
    output: str = ""
    error: str = ""
    meta: dict = field(default_factory=dict)


def compose_prompt(task: dict, agent: dict) -> str:
    """모든 어댑터가 공유하는 지시문 본문."""
    lines = [
        "[피클 AI 마을 지시]",
        f"보낸 주민: {task.get('from_name') or '촌장'}",
        "받는 주민: " + agent.get("name", "") + (f" ({agent.get('role')})" if agent.get("role") else ""),
        f"제목: {task.get('title', '')}",
        "",
        (task.get("instruction") or "").strip(),
        "",
        "작업이 끝나면 (1) 실제로 한 일 (2) 결과 (3) 막힌 점·확인이 필요한 점을 구분해 간결하게 보고해 주세요.",
        "비밀번호·API 키·주민번호·카드번호 같은 민감정보는 적지 마세요.",
    ]
    return "\n".join(lines)


class AgentAdapter:
    """어댑터 기본 클래스."""

    type_name = "base"

    def __init__(self, agent: dict):
        self.agent = agent or {}
        self.config = (agent or {}).get("config") or {}

    # 실행 -------------------------------------------------------------
    def run(self, task: dict, context: dict) -> AdapterResult:
        raise NotImplementedError

    # 진단 -------------------------------------------------------------
    def diagnose(self, context: dict) -> dict:
        """안전 진단: 비밀값은 절대 돌려주지 않는다."""
        return {"ok": True, "summary": "연결 진단 없음", "checks": []}


def sanitize_error(text: str, limit: int = 400) -> str:
    """오류 메시지에서 줄바꿈·과도한 길이만 정리. (키 값이 섞여도 그대로 노출하지 않도록 호출부에서 env 값 제거)"""
    t = (text or "").strip().replace("\r", " ")
    if len(t) > limit:
        t = t[:limit] + "…"
    return t


def truncate_output(text: str, limit: int = 20000) -> str:
    t = text or ""
    if len(t) <= limit:
        return t
    return t[: limit - 40] + f"\n… (생략 {len(t) - limit + 40}자) …\n" + t[-24:]


# ---------------------------------------------------------------- 사용량 추정·분류


def estimate_tokens(text: str) -> int:
    """문자 수 기반 근사 토큰 추정 (약 3자 ≈ 1토큰). 공식 수치가 아니다."""
    t = text or ""
    if not t:
        return 0
    return int(math.ceil(len(t) / 3))


def cli_stem(command: str) -> str:
    """CLI 명령(경로 포함 가능)의 실행 파일 이름(소문자 stem)."""
    s = str(command or "").strip()
    if not s:
        return ""
    return Path(s.replace("\\", "/")).stem.lower()


def classify_quota_error(text: str) -> str | None:
    """오류 문구에서 크레딧 부족(credit_low) · 사용 한도(rate_limit)를 자동 분류한다."""
    t = (text or "").lower()
    if not t:
        return None
    credit_markers = (
        "credit balance is too low",
        "credit balance",
        "credit_low",
        "insufficient_quota",
        "insufficient quota",
        "insufficient credit",
        "insufficient balance",
        "out of credits",
        "add credits",
        "billing hard limit",
        "payment required",
    )
    if any(m in t for m in credit_markers):
        return "credit_low"
    rate_markers = (
        "rate limit",
        "rate_limit",
        "ratelimit",
        "too many requests",
        "quota exceeded",
        "quota_exceeded",
        "exceeded quota",
        "resource_exhausted",
        "throttl",
        "429",
    )
    if any(m in t for m in rate_markers):
        return "rate_limit"
    return None


def classify_api_quota_error(status_code: int, body: str) -> str | None:
    """API 오류 응답(상태코드 + 본문)에서 quota_error 코드를 분류한다."""
    code = classify_quota_error(body or "")
    if code:
        return code
    if status_code == 402:
        return "credit_low"
    if status_code == 429:
        return "rate_limit"
    return None


def _to_int_or_none(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        s = str(value).strip().replace(",", "")
        if not s:
            return None
        return int(float(s))
    except (TypeError, ValueError):
        return None


def _header_str(value):
    if value is None:
        return None
    s = str(value).strip()
    return s or None


def _header_map(headers) -> dict:
    out: dict = {}
    if not headers:
        return out
    try:
        items = list(headers.items())
    except Exception:
        items = []
    for k, v in items:
        out[str(k).strip().lower()] = v
    return out


def parse_rate_limit_headers(headers) -> dict:
    """응답 헤더의 x-ratelimit-* 값(존재하는 것만)을 정리한다."""
    h = _header_map(headers)
    return {
        "quota_remaining": _to_int_or_none(h.get("x-ratelimit-remaining-tokens", h.get("x-ratelimit-remaining"))),
        "quota_limit": _to_int_or_none(h.get("x-ratelimit-limit-tokens", h.get("x-ratelimit-limit"))),
        "quota_reset": _header_str(h.get("x-ratelimit-reset-tokens", h.get("x-ratelimit-reset"))),
        "quota_remaining_requests": _to_int_or_none(h.get("x-ratelimit-remaining-requests")),
        "quota_limit_requests": _to_int_or_none(h.get("x-ratelimit-limit-requests")),
        "quota_reset_requests": _header_str(h.get("x-ratelimit-reset-requests")),
    }


def build_usage_record(*, model: str = "", prompt_text: str = "", completion_text: str = "", usage=None,
                       is_estimated: bool = False, quota: dict | None = None, quota_error: str | None = None) -> dict:
    """실행 1건의 사용량 기록(usage_logs 행)을 만든다.

    API가 실제 토큰 수를 주면 실측(is_estimated=False), 없으면 글자 수로 추정(is_estimated=True).
    """
    u = usage if isinstance(usage, dict) else {}
    prompt_t = _to_int_or_none(u.get("prompt_tokens"))
    if prompt_t is None:
        prompt_t = _to_int_or_none(u.get("input_tokens"))
    completion_t = _to_int_or_none(u.get("completion_tokens"))
    if completion_t is None:
        completion_t = _to_int_or_none(u.get("output_tokens"))
    total_t = _to_int_or_none(u.get("total_tokens"))
    estimated = bool(is_estimated)
    if prompt_t is None and completion_t is None and total_t is None:
        prompt_t = estimate_tokens(prompt_text)
        completion_t = estimate_tokens(completion_text)
        total_t = prompt_t + completion_t
        estimated = True
    else:
        prompt_t = prompt_t or 0
        completion_t = completion_t or 0
        if total_t is None:
            total_t = prompt_t + completion_t
    q = quota if isinstance(quota, dict) else {}
    return {
        "model": str(model or ""),
        "prompt_tokens": max(0, int(prompt_t)),
        "completion_tokens": max(0, int(completion_t)),
        "total_tokens": max(0, int(total_t)),
        "is_estimated": estimated,
        "quota_remaining": q.get("quota_remaining"),
        "quota_limit": q.get("quota_limit"),
        "quota_reset": q.get("quota_reset"),
        "quota_remaining_requests": q.get("quota_remaining_requests"),
        "quota_limit_requests": q.get("quota_limit_requests"),
        "quota_reset_requests": q.get("quota_reset_requests"),
        "quota_error": quota_error or None,
    }
