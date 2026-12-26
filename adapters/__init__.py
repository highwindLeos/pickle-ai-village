"""어댑터 팩토리 및 UI용 메타데이터."""
from __future__ import annotations

from .base import AdapterResult, AgentAdapter, cli_stem, compose_prompt
from .bridge_adapter import BridgeAdapter
from .cli_adapter import CliAdapter
from .http_proxy_adapter import HttpProxyAdapter
from .manual_handoff_adapter import ManualHandoffAdapter
from .openai_compat_adapter import OpenAICompatAdapter

ADAPTER_CLASSES = {
    "cli": CliAdapter,
    "openai_compat": OpenAICompatAdapter,
    "http_proxy": HttpProxyAdapter,
    "manual_handoff": ManualHandoffAdapter,
    "bridge": BridgeAdapter,
}

ADAPTER_TYPES = [
    {"value": "manual_handoff", "label": "수동 핸드오프", "icon": "📋",
     "desc": "API 없는 AI용 — 지시 복사 → 앱에서 작업 → 결과 붙여넣기 (네이버 버드·모두의 AI 등)"},
    {"value": "openai_compat", "label": "OpenAI 호환 API", "icon": "🔑",
     "desc": "Meta Muse 공식 API, OpenAI, Ollama, vLLM 등 /chat/completions 호환 서버"},
    {"value": "cli", "label": "CLI (로컬 터미널)", "icon": "💻",
     "desc": "이 PC에 설치된 claude · codex · gemini · muse CLI를 직접 실행"},
    {"value": "http_proxy", "label": "HTTP 프록시 / 웹훅", "icon": "🔌",
     "desc": "사용자 지정 REST 엔드포인트 · 비공식 Birdomation 로컬 프록시 등"},
    {"value": "bridge", "label": "우편함 편지 (pickle-claude-bridge)", "icon": "📮",
     "desc": "우편함 저장소의 to-<상대>/ 폴더에 편지로 지시를 전달하고 답장으로 완료"},
]

# ---------------------------------------------------------------- 모델 프리셋 · 공식 사용량 링크

# AI 서비스별 모델 선택 프리셋. value "" 는 "CLI 자체 설정(기본값) 사용"이라는 뜻이다.
MODEL_PRESETS = {
    "claude-code": [
        {"value": "", "label": "기본 · CLI 설정"},
        {"value": "claude-sonnet-4-5", "label": "claude-sonnet-4-5"},
        {"value": "claude-opus-4-1", "label": "claude-opus-4-1"},
        {"value": "claude-haiku-3-5", "label": "claude-haiku-3-5"},
    ],
    "codex": [
        {"value": "", "label": "기본 · CLI 설정"},
        {"value": "gpt-5-codex", "label": "gpt-5-codex"},
        {"value": "gpt-5", "label": "gpt-5"},
        {"value": "o4-mini", "label": "o4-mini"},
    ],
    "gemini": [
        {"value": "", "label": "기본 · CLI 설정"},
        {"value": "auto", "label": "auto (자동 선택 · 추천)"},
        {"value": "flash", "label": "flash (빠른 모델)"},
        {"value": "pro", "label": "pro (고성능 모델)"},
        {"value": "flash-lite", "label": "flash-lite (경량 모델)"},
        {"value": "gemini-3.5-flash", "label": "gemini-3.5-flash"},
        {"value": "gemini-3.8-flash", "label": "gemini-3.8-flash"},
        {"value": "gemini-3.1-pro-preview", "label": "gemini-3.1-pro-preview"},
    ],
    "meta-muse": [
        {"value": "muse-wonder-1.0", "label": "muse-wonder-1.0"},
        {"value": "muse-spark-1.3", "label": "muse-spark-1.3"},
        {"value": "muse-ember-1.1", "label": "muse-ember-1.1"},
    ],
}

# 각 AI 서비스의 공식 사용량·크레딧 확인 페이지 (직통 링크)
USAGE_URLS = {
    "claude-code": [
        {"label": "Claude 사용량", "url": "https://claude.ai/settings/usage"},
        {"label": "Anthropic 결제·크레딧", "url": "https://console.anthropic.com/settings/billing"},
    ],
    "codex": [
        {"label": "OpenAI 사용량", "url": "https://platform.openai.com/usage"},
        {"label": "ChatGPT Codex 사용량", "url": "https://chatgpt.com/codex/settings/usage"},
    ],
    "gemini": [
        {"label": "Google AI Studio 사용량", "url": "https://aistudio.google.com/usage"},
    ],
    "meta-muse": [
        {"label": "Meta Model API 콘솔", "url": "https://api.meta.ai"},
    ],
}


def agent_provider(agent: dict) -> str:
    """주민이 쓰는 AI 서비스 키 (claude-code / codex / gemini / meta-muse / '')."""
    agent = agent or {}
    adapter_type = str(agent.get("adapter_type") or "")
    cfg = agent.get("config") or {}
    if adapter_type == "cli":
        stem = cli_stem(cfg.get("command"))
        if stem in ("claude", "codex", "gemini"):
            return stem if stem != "claude" else "claude-code"
        return ""
    if adapter_type == "openai_compat":
        base = str(cfg.get("base_url") or "").lower()
        model = str(cfg.get("model") or "").lower()
        aid = str(agent.get("id") or "").lower()
        if "meta.ai" in base or model.startswith("muse") or "muse" in aid:
            return "meta-muse"
    return ""


def agent_usage_urls(agent: dict) -> list[dict]:
    """주민의 공식 사용량 확인 링크 목록 (없으면 빈 목록 — 가짜 링크를 만들지 않는다)."""
    return [dict(u) for u in USAGE_URLS.get(agent_provider(agent), [])]


def agent_model_info(agent: dict) -> dict:
    """주민의 현재 모델·선택 가능 여부·추천 프리셋·공식 사용량 링크."""
    agent = agent or {}
    adapter_type = str(agent.get("adapter_type") or "manual_handoff")
    cfg = agent.get("config") or {}
    current = str(cfg.get("model") or "").strip()
    provider = agent_provider(agent)
    if adapter_type == "cli":
        stem = cli_stem(cfg.get("command"))
        selectable = stem in ("claude", "codex", "gemini")
    elif adapter_type == "openai_compat":
        selectable = True
    else:
        selectable = False  # bridge · manual_handoff · http_proxy 는 모델 선택 대상 아님
    presets = [dict(p) for p in MODEL_PRESETS.get(provider, [])] if selectable else []
    if not selectable:
        display = current or ("기본 모델" if adapter_type == "cli" else "서비스 기본")
    else:
        display = current or "기본 모델"
    return {
        "provider": provider,
        "current": current,
        "model_selectable": selectable,
        "presets": presets,
        "display": display,
        "usage_urls": [dict(u) for u in USAGE_URLS.get(provider, [])],
    }


def get_adapter(agent: dict) -> AgentAdapter:
    adapter_type = (agent or {}).get("adapter_type") or "manual_handoff"
    cls = ADAPTER_CLASSES.get(adapter_type, ManualHandoffAdapter)
    return cls(agent)


__all__ = [
    "AdapterResult",
    "AgentAdapter",
    "compose_prompt",
    "get_adapter",
    "ADAPTER_TYPES",
    "ADAPTER_CLASSES",
    "MODEL_PRESETS",
    "USAGE_URLS",
    "agent_provider",
    "agent_usage_urls",
    "agent_model_info",
    "cli_stem",
]
