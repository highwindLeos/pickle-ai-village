"""에이전트 어댑터 공통 인터페이스.

모든 어댑터는 AgentAdapter.run(task, context) -> AdapterResult 를 구현한다.
- status: "done" | "waiting_manual" | "failed"
"""
from __future__ import annotations

from dataclasses import dataclass, field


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
