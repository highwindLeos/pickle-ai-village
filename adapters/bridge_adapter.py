"""우편함(bridge) 어댑터 — pickle-claude-bridge 같은 파일 우편함 저장소로 지시를 편지로 전달.

- `BRIDGE_DIR`(로컬 클론 경로)의 `to-<상대>/` 폴더에 편지(.md)를 만든다.
- 답장이 `reply_to`에 이 편지를 달고 도착하면 bridge_sync가 작업을 자동 완료한다.
- `BRIDGE_DIR`이 origin 리모트가 있는 git 저장소이면 `bridge.send_letter`가 자동으로
  pull --rebase --autostash → 이 편지만 commit → push 를 수행한다(공유 락 `bridge_sync.GIT_LOCK`).
  실패해도 편지는 로컬에 저장되고 작업은 `waiting_manual`로 남는다.
- BRIDGE_DIR이 설정되지 않았으면 graceful하게 failed로 안내한다.
"""
from __future__ import annotations

from bridge_sync import GIT_LOCK  # noqa: F401  (발신 git 작업이 이 공유 락으로 직렬화된다)

from .base import AdapterResult, AgentAdapter, compose_prompt

_GIT_OK_STATUSES = ("pushed",)
_GIT_FAIL_STATUSES = ("pull-failed", "add-failed", "commit-failed", "push-failed", "git-error")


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
        git_sync = result.get("git_sync") or {}
        git_status = str(git_sync.get("status") or result.get("git") or "none")
        meta = {
            "bridge_file": rel_path,
            "bridge_folder": folder,
            "bridge_git_status": git_status,
            "bridge_git_pushed": bool(git_sync.get("pushed")),
            "bridge_git_committed": bool(git_sync.get("committed")),
        }
        if git_sync.get("error"):
            meta["bridge_git_error"] = str(git_sync["error"])[:300]

        output = (f"📮 우편함 {rel_path} 에 편지를 넣었어요.\n"
                  "상대가 편지를 읽고 답장(reply_to)을 남기면 이 작업은 자동으로 완료돼요.")
        if git_status in _GIT_OK_STATUSES:
            output += "\n🔄 자동 git 동기화: 원격 저장소에 푸시했어요."
        elif git_status in _GIT_FAIL_STATUSES:
            output += ("\n⚠️ 자동 git 동기화에 실패했어요 — 편지는 로컬에 저장돼 있어요. "
                       "git 로그인(자격 증명)·네트워크를 확인한 뒤 수동으로 push해 주세요.")
            if git_sync.get("error"):
                output += f"\n사유: {git_sync['error']}"
        return AdapterResult(status="waiting_manual", output=output, meta=meta)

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
        info = bridge.git_info()
        checks = [
            {"name": "BRIDGE_DIR", "ok": True, "detail": str(bridge.base_dir)},
            {"name": "발신 폴더", "ok": valid, "detail": folder + (" (있음)" if exists else " (없음 · 편지를 쓸 때 자동 생성)")},
            {"name": "git", "ok": info["git_installed"],
             "detail": ("사용 가능 · " + info["git_path"]) if info["git_installed"] else "git 실행 파일을 찾을 수 없음 (Git 설치 필요)"},
            {"name": "git 저장소", "ok": info["is_repo"],
             "detail": "우편함이 git 저장소예요" if info["is_repo"] else "git 저장소가 아님 (파일만 사용)"},
            {"name": "origin 리모트", "ok": info["has_origin"],
             "detail": info["origin"] if info["has_origin"] else "origin 리모트 없음"},
        ]
        if info["active"]:
            how = "자동" if info["mode"] == "auto" else "BRIDGE_GIT_SYNC=1"
            sync_detail = f"켜짐({how}) · 수신 pull {info['interval_s']:g}초 쿨다운 · 발신 pull→commit→push"
            summary = f"우편함 연결됨 · {folder}/ · 자동 git 동기화 켜짐"
        else:
            sync_detail = f"꺼짐 · {info['reason']}"
            summary = f"우편함 연결됨 · {folder}/ · git 동기화 꺼짐"
        checks.append({"name": "자동 git 동기화", "ok": info["active"], "detail": sync_detail})

        last_pull = info.get("last_pull") or {}
        last_push = info.get("last_push") or {}
        if last_pull or last_push:
            parts = []
            sync_ok = True
            if last_pull:
                st = last_pull.get("status", "")
                ok = st in ("pulled", "up-to-date")
                sync_ok = sync_ok and ok
                parts.append(f"pull {'성공' if ok else '실패'}({st}) {last_pull.get('at', '')}".rstrip())
                if not ok and last_pull.get("error"):
                    parts.append(f"pull 오류: {last_pull['error']}")
            if last_push:
                st = last_push.get("status", "")
                ok = st in ("pushed", "committed")
                sync_ok = sync_ok and ok
                parts.append(f"push {'성공' if ok else '실패'}({st}) {last_push.get('at', '')}".rstrip())
                if not ok and last_push.get("error"):
                    parts.append(f"push 오류: {last_push['error']}")
            checks.append({"name": "최근 git 동기화", "ok": sync_ok, "detail": " · ".join(parts)})
            if not sync_ok:
                summary += " · 최근 동기화 오류 있음"
        return {
            "ok": valid,
            "summary": summary,
            "checks": checks,
            "git": info,
        }
