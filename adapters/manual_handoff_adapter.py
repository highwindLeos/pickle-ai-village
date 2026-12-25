"""수동 핸드오프 어댑터 — 공식 API가 없는 AI(네이버 버드, 모두의 AI 에이닷올·이음큐브·톡톡박사 등)용.

지시를 '핸드오프 카드'로 만들어 기다리고(waiting_manual), 사용자가 결과를 붙여넣어 제출하면
작업이 완료되며 촌장·상관에게 보고가 남는다.
"""
from __future__ import annotations

from .base import AdapterResult, AgentAdapter, compose_prompt


class ManualHandoffAdapter(AgentAdapter):
    type_name = "manual_handoff"

    def run(self, task: dict, context: dict) -> AdapterResult:
        prompt = compose_prompt(task, self.agent)
        app_name = str(self.config.get("app_name") or self.agent.get("name") or "외부 AI")
        steps = self.config.get("steps") or []
        if isinstance(steps, str):
            steps = [s.strip() for s in steps.splitlines() if s.strip()]
        step_lines = "\n".join(f"  {i + 1}. {s}" for i, s in enumerate(steps))
        card = (
            f"📋 수동 핸드오프 — {app_name}\n"
            + (f"{step_lines}\n" if step_lines else "")
            + "\n── 아래 지시를 복사해 해당 AI에 전달하세요 ──\n"
            + prompt
        )
        return AdapterResult(
            status="waiting_manual",
            output=card,
            meta={
                "handoff_prompt": prompt,
                "app_name": app_name,
                "app_url": str(self.config.get("app_url") or ""),
                "steps": list(steps) if isinstance(steps, list) else [],
            },
        )

    def diagnose(self, context: dict) -> dict:
        app_name = str(self.config.get("app_name") or self.agent.get("name") or "")
        url = str(self.config.get("app_url") or "").strip()
        checks = [
            {"name": "방식", "ok": True, "detail": "수동 핸드오프 — 지시 복사 → 앱에서 작업 → 결과 붙여넣기"},
            {"name": "대상 앱", "ok": bool(app_name), "detail": app_name or "미지정"},
        ]
        if url:
            checks.append({"name": "앱 주소", "ok": url.startswith(("http://", "https://")), "detail": url})
        return {
            "ok": bool(app_name),
            "summary": f"수동 핸드오프 · {app_name} (외부 API 연결 없이 복사·붙여넣기로 협업)",
            "checks": checks,
        }
