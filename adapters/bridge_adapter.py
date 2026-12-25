"""우편함(bridge) 어댑터 — pickle-claude-bridge 같은 파일 우편함 저장소로 지시를 편지로 전달.

- `BRIDGE_DIR`(로컬 클론 경로)의 `to-<상대>/` 폴더에 편지(.md)를 만든다.
- 답장이 `reply_to`에 이 편지를 달고 도착하면 bridge_sync가 작업을 자동 완료한다.
- BRIDGE_DIR이 설정되지 않았으면 graceful하게 failed로 안내한다.
"""
from __future__ import annotations

from .base import AdapterResult, AgentAdapter, compose_prompt


class BridgeAdapter(AgentAdapter):
    type_name = "bridge"

    def run(self, task: dict, context: dict) -> AdapterResult:
        bridge = context.get("bridge")
        if bridge is None or not bridge.enabled:
            return AdapterResult(
                status="failed",
                error="우편함(BRIDGE_DIR)이 설정되지 않았어요. .env의 BRIDGE_DIR에 우편함 저장소 로컬 경로를 넣어 주세요.",
            )
        folder = str(self.config.get("folder") or "to-claude").strip()
        from_name = str(self.config.get("bridge_from") or "village").strip() or "village"
        to_name = str(self.config.get("bridge_to") or task.get("to_agent_id") or "").strip()
        body = compose_prompt(task, self.agent)
        result = bridge.send_letter(
            folder=folder,
            from_name=from_name,
            to_name=to_name,
            subject=task.get("title") or "지시",
            body=body,
            task_id=task.get("id") or "",
            from_agent_id=task.get("from_agent_id") or "",
        )
        if not result.get("ok"):
            return AdapterResult(status="failed", error=result.get("error") or "편지를 쓰지 못했어요.")
        rel_path = result["path"]
        return AdapterResult(
            status="waiting_manual",
            output=(f"📮 우편함 {rel_path} 에 편지를 넣었어요.\n상대가 편지를 읽고 답장(reply_to)을 남기면 이 작업은 자동으로 완료돼요."),
            meta={"bridge_file": rel_path, "bridge_folder": folder},
        )

    def diagnose(self, context: dict) -> dict:
        bridge = context.get("bridge")
        folder = str(self.config.get("folder") or "to-claude").strip()
        if bridge is None or not bridge.enabled:
            return {
                "ok": False,
                "summary": "우편함 미연결 — .env의 BRIDGE_DIR에 우편함 저장소 로컬 경로를 넣어 주세요.",
                "checks": [{"name": "BRIDGE_DIR", "ok": False, "detail": "미설정 또는 폴더 없음"}],
            }
        valid = bridge.valid_folder(folder)
        exists = bridge.folder_exists(folder)
        checks = [
            {"name": "BRIDGE_DIR", "ok": True, "detail": str(bridge.base_dir)},
            {"name": "발신 폴더", "ok": valid, "detail": folder + (" (있음)" if exists else " (없음 · 편지를 쓸 때 자동 생성)")},
        ]
        return {
            "ok": valid,
            "summary": f"우편함 연결됨 · {folder}/",
            "checks": checks,
        }
