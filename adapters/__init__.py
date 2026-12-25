"""어댑터 팩토리 및 UI용 메타데이터."""
from __future__ import annotations

from .base import AdapterResult, AgentAdapter, compose_prompt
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
]
