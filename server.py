"""피클 AI 마을 — FastAPI 서버 (기본 127.0.0.1:8792)

역할:
- 주민(에이전트) CRUD · 지시/협업 작업 · 수동 핸드오프 완료 · 우편함(bridge) 동기화
- 어댑터(cli / openai_compat / http_proxy / manual_handoff / bridge) 실행 워커
- `web/` 정적 프론트엔드 서빙 · SSE 실시간 상태 알림

실행:  python server.py   (또는 uvicorn server:app --host 127.0.0.1 --port 8792)
"""
from __future__ import annotations

import asyncio
import ipaddress
import json
import mimetypes
import os
import sys
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Callable, Optional

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

try:  # .env를 환경변수로 불러온다 (API 키도 여기서 os.environ으로 들어옴)
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env")
except Exception:  # pragma: no cover
    pass

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import db
from adapters import (
    ADAPTER_CLASSES,
    ADAPTER_TYPES,
    MODEL_PRESETS,
    USAGE_URLS,
    agent_model_info,
    agent_usage_urls,
    get_adapter,
)
from adapters.base import AdapterResult
from bridge_sync import BridgeSync

VERSION = "1.1.0"
WEB_DIR = BASE_DIR / "web"

# 캐릭터 스킨(web/art/<skin>/) — pickle 은 자체 민트 도트 폴백,
# naver_bird/naver_bird_boy·codex_girl·gemini_girl·pickle_boy 는 새 커스텀 캐릭터 아트,
# s_01~s_25 는 agent-village 아트(MIT), s_01_boy·s_02_boy·s_04_boy~s_08_boy 는 1차 남자아이 페어 아트,
# s_09_boy~s_25_boy 는 2·3차 남자아이 페어 아트(s_19_boy 는 골든 리트리버 강아지 소년 페어).
# 피클 촌장 기본 스킨은 s_03(연두머리 초록 인형), 네이버 버드 기본 스킨은 naver_bird(소녀).
SKINS = (
    "pickle", "naver_bird", "naver_bird_boy", "codex", "codex_girl", "gemini", "gemini_girl", "pickle_boy",
) + tuple(f"s_{i:02d}" for i in range(1, 26)) + tuple(f"s_{i:02d}_boy" for i in (1, 2) + tuple(range(4, 26)))

BRIDGE = BridgeSync()
EXECUTOR = ThreadPoolExecutor(max_workers=6, thread_name_prefix="village-worker")

# 실행 중인 서버 PID (stop.bat 이 이 파일을 읽어 깔끔하게 종료한다). 런타임 파일이라 커밋하지 않는다.
PID_FILE = BASE_DIR / ".village.pid"
# 콘솔 없는 pythonw.exe 로 실행(launch.vbs 숨김 실행)할 때 print·uvicorn 로그가 여기로 append 된다.
SERVER_LOG = BASE_DIR / "data" / "server.log"
SERVER_LOG_MAX_BYTES = 2 * 1024 * 1024
# main() 에서 uvicorn.Server 를 담아 둔다 — /api/shutdown 이 should_exit 로 정상 종료를 요청한다.
_UVICORN_SERVER: dict[str, object] = {"server": None}
# 테스트에서 실제 프로세스 종료 대신 호출되는 대체 콜백 (None 이면 실제 종료)
_shutdown_hook: Optional[Callable[[], None]] = None

_STATE_LOCK = threading.Lock()
_STATE_VERSION = 0
_RUNNING: dict[str, dict] = {}
_AGENT_LOCKS: dict[str, threading.Lock] = {}
_AGENT_LOCKS_GUARD = threading.Lock()
_POLL_STARTED = False


# ================================================================ 상태/공통

def state_version() -> int:
    return _STATE_VERSION


def bump() -> None:
    global _STATE_VERSION
    with _STATE_LOCK:
        _STATE_VERSION += 1


def _agent_lock(agent_id: str) -> threading.Lock:
    with _AGENT_LOCKS_GUARD:
        return _AGENT_LOCKS.setdefault(agent_id, threading.Lock())


def recompute_status(agent_id: str) -> str:
    """작업·편지 상태로 주민 상태(working/needs_input/idle)를 다시 계산한다."""
    agent = db.get_agent(agent_id)
    if not agent:
        return "idle"
    active = db.active_tasks_for_agent(agent_id)
    statuses = {t["status"] for t in active}
    if "working" in statuses:
        status = "working"
    elif "waiting_manual" in statuses or agent.get("mail_pending"):
        status = "needs_input"
    else:
        status = "idle"
    if agent["status"] != status:
        db.set_agent_status(agent_id, status)
    return status


def _log(agent_id: str | None, kind: str, content: str, task_id: str | None = None, role: str = "system") -> int:
    mid = db.add_message(agent_id, kind, content, task_id=task_id, role=role)
    bump()
    return mid


def _chief_id() -> str | None:
    chief = db.get_chief()
    return chief["id"] if chief else None


def _subordinates(agent_id: str) -> list[dict]:
    return [a for a in db.list_agents() if a.get("boss_id") == agent_id]


def _short_title(instruction: str, title: Optional[str]) -> str:
    t = (title or "").strip()
    if t:
        return t[:120]
    first = next((line.strip() for line in (instruction or "").splitlines() if line.strip()), "")
    return (first[:60] or "(제목 없음)") if first else "(제목 없음)"


# ================================================================ 작업 실행

def _submit(task_id: str) -> None:
    EXECUTOR.submit(_run_task_safe, task_id)


def _run_task_safe(task_id: str) -> None:
    try:
        _run_task(task_id)
    except Exception as exc:  # 워커가 죽지 않도록 마지막 방어
        try:
            task = db.get_task(task_id)
            if task and task["status"] in ("queued", "working"):
                _fail_task(task, f"내부 오류: {type(exc).__name__}: {exc}")
        except Exception:
            pass


def _run_task(task_id: str) -> None:
    task = db.get_task(task_id)
    if not task or task["status"] != "queued":
        return
    agent = db.get_agent(task["to_agent_id"])
    if not agent:
        _fail_task(task, "대상 주민을 찾을 수 없어요.")
        return

    lock = _agent_lock(agent["id"])
    with lock:
        task = db.get_task(task_id)
        if not task or task["status"] != "queued":  # 대기 중 취소됐을 수 있음
            return
        db.update_task(task_id, {"status": "working", "started_at": db.now_iso()})
        recompute_status(agent["id"])
        db.add_message(agent["id"], "system", f"▶ {agent['name']} 작업 시작: {task['title']}", task_id=task_id)
        bump()

        cancel_event = threading.Event()
        entry: dict = {"cancel_event": cancel_event, "proc": None}
        _RUNNING[task_id] = entry

        def register_proc(proc):
            entry["proc"] = proc

        context = {
            "cancel_event": cancel_event,
            "register_proc": register_proc,
            "bridge": BRIDGE,
            "db": db,
            "chief_id": _chief_id(),
        }
        try:
            adapter = get_adapter(agent)
            res = adapter.run(task, context)
            if not isinstance(res, AdapterResult):
                res = AdapterResult(status="failed", error="어댑터가 결과를 돌려주지 않았어요.")
        except Exception as exc:
            res = AdapterResult(status="failed", error=f"어댑터 오류: {type(exc).__name__}: {exc}")
        finally:
            _RUNNING.pop(task_id, None)

        if not res.meta.get("cancelled"):
            _record_usage(agent, task_id, res)

        fresh = db.get_task(task_id)
        if not fresh:
            return
        if fresh["status"] == "cancelled" or res.meta.get("cancelled"):
            if fresh["status"] != "cancelled":
                db.update_task(task_id, {"status": "cancelled", "finished_at": db.now_iso()})
            recompute_status(agent["id"])
            bump()
            return

        if res.status == "done":
            meta = dict(fresh.get("meta") or {})
            if res.meta.get("usage"):
                meta["usage"] = res.meta["usage"]
            if res.meta.get("returncode") is not None:
                meta["returncode"] = res.meta["returncode"]
            db.update_task(task_id, {"meta": meta})
            complete_task(task_id, res.output, source="agent")
        elif res.status == "waiting_manual":
            meta = dict(fresh.get("meta") or {})
            meta.update(res.meta or {})
            meta["handoff_card"] = res.output
            db.update_task(task_id, {"status": "waiting_manual", "meta": meta, "result": res.output})
            # 우편함으로 보낸 편지는 발신 기록을 남긴다 (나중에 같은 파일을 받은 편지로 다시 읽지 않도록)
            bridge_file = res.meta.get("bridge_file")
            if bridge_file and "/" in bridge_file:
                bf_folder, bf_name = bridge_file.split("/", 1)
                db.add_mailbox_event(
                    "out", bf_folder, bf_name,
                    subject=fresh["title"], from_name=fresh.get("from_name") or "",
                    to_name=agent["name"], status="sent", file_path=bridge_file,
                    task_id=task_id, agent_id=agent["id"],
                    meta={"bridge_folder": res.meta.get("bridge_folder") or bf_folder},
                )
            db.add_message(
                agent["id"], "waiting",
                f"⏸ {agent['name']}: 확인/입력 대기 — {fresh['title']} (주민을 눌러 결과를 붙여넣거나 답장을 기다려요)",
                task_id=task_id,
            )
            recompute_status(agent["id"])
            bump()
        else:
            _fail_task(fresh, res.error or "알 수 없는 오류", output=res.output)


def _record_usage(agent: dict, task_id: str, res: AdapterResult) -> None:
    """어댑터가 돌려준 usage_record 를 usage_logs 에 기록한다 (실측/추정·quota 헤더·오류 분류)."""
    rec = (res.meta or {}).get("usage_record")
    if not isinstance(rec, dict) or not agent:
        return
    try:
        db.add_usage_log(
            agent_id=agent["id"],
            task_id=task_id,
            model=rec.get("model") or "",
            prompt_tokens=rec.get("prompt_tokens") or 0,
            completion_tokens=rec.get("completion_tokens") or 0,
            total_tokens=rec.get("total_tokens") or 0,
            is_estimated=bool(rec.get("is_estimated")),
            quota_remaining=rec.get("quota_remaining"),
            quota_limit=rec.get("quota_limit"),
            quota_reset=rec.get("quota_reset"),
            quota_remaining_requests=rec.get("quota_remaining_requests"),
            quota_limit_requests=rec.get("quota_limit_requests"),
            quota_reset_requests=rec.get("quota_reset_requests"),
            quota_error=rec.get("quota_error"),
        )
    except Exception:
        pass  # 사용량 기록 실패가 작업 결과를 막지 않는다


def _attach_agent_meta(agents: list[dict]) -> list[dict]:
    """주민 객체에 model_info(모델 표시·프리셋·공식 사용량 링크)와 usage_summary(배지용 요약)를 붙인다."""
    summaries = db.usage_summaries()
    out: list[dict] = []
    for a in agents or []:
        item = dict(a)
        item["model_info"] = agent_model_info(a)
        item["usage_summary"] = summaries.get(a.get("id")) or db.empty_usage_summary()
        out.append(item)
    return out


def _fail_task(task: dict, error: str, output: str = "") -> None:
    db.update_task(task["id"], {
        "status": "failed",
        "error": error,
        "result": output or task.get("result") or "",
        "finished_at": db.now_iso(),
    })
    db.add_message(task.get("to_agent_id"), "error",
                   f"❌ {task.get('to_name') or '주민'} 실패: {task['title']} — {error}", task_id=task["id"])
    if task.get("to_agent_id"):
        recompute_status(task["to_agent_id"])
    bump()


def complete_task(task_id: str, result_text: str, source: str = "user") -> dict:
    """작업 완료 처리 + 촌장/상관에게 보고 메시지."""
    task = db.get_task(task_id)
    if not task:
        raise ValueError("작업을 찾을 수 없어요.")
    if task["status"] == "done":
        return task
    if task["status"] == "cancelled":
        raise ValueError("취소된 작업은 완료 처리할 수 없어요.")

    db.update_task(task_id, {
        "status": "done",
        "result": result_text or "",
        "error": "",
        "finished_at": db.now_iso(),
    })
    agent = db.get_agent(task["to_agent_id"])
    to_name = task.get("to_name") or (agent["name"] if agent else "주민")
    db.add_message(task.get("to_agent_id"), "result",
                   f"✅ {to_name} 완료: {task['title']}\n{(result_text or '')[:1500]}", task_id=task_id)

    # 보고: 상관과 촌장에게
    chief = db.get_chief()
    boss = db.get_agent(agent.get("boss_id")) if agent and agent.get("boss_id") else None
    summary = " ".join((result_text or "").split())
    if len(summary) > 160:
        summary = summary[:160] + "…"
    targets: list[dict] = []
    if boss:
        targets.append(boss)
    if chief and (not boss or boss["id"] != chief["id"]):
        targets.append(chief)
    for target in targets:
        db.add_message(
            target["id"], "report",
            f"📮 보고 · {to_name} → {target['name']}: '{task['title']}' 완료 — {summary or '(결과 본문 없음)'}",
            task_id=task_id,
        )
    if agent:
        recompute_status(agent["id"])
    bump()
    return db.get_task(task_id)


def cancel_task(task_id: str) -> dict:
    task = db.get_task(task_id)
    if not task:
        raise ValueError("작업을 찾을 수 없어요.")
    if task["status"] not in ("queued", "working", "waiting_manual"):
        raise ValueError("진행 중인 작업만 취소할 수 있어요.")
    entry = _RUNNING.get(task_id)
    if entry:
        entry["cancel_event"].set()
        proc = entry.get("proc")
        if proc is not None:
            try:
                proc.terminate()
            except Exception:
                pass
    db.update_task(task_id, {"status": "cancelled", "finished_at": db.now_iso()})
    db.add_message(task.get("to_agent_id"), "system", f"🚫 취소됨: {task['title']}", task_id=task_id)
    if task.get("to_agent_id"):
        recompute_status(task["to_agent_id"])
    bump()
    return db.get_task(task_id)


def _chat_title(message: str) -> str:
    """1:1 대화 질문을 작업 제목으로 요약한다 (공백 정리 후 앞 32자)."""
    flat = " ".join((message or "").split())
    if len(flat) <= 32:
        return flat or "(제목 없음)"
    return flat[:32].rstrip() + "…"


def create_chat_task(agent: dict, message: str) -> dict:
    """1:1 대화창 질문을 기존 tasks·messages 테이블의 대화 작업으로 기록하고 실행한다."""
    text = (message or "").strip()
    task = db.create_task({
        "title": _chat_title(text),
        "instruction": text,
        "from_agent_id": "user",
        "from_name": "나",
        "to_agent_id": agent["id"],
        "to_name": agent["name"],
        "status": "queued",
        "meta": {"mode": "chat"},
    })
    db.add_message(agent["id"], "chat", f"💬 나 → {agent['name']}: {text[:600]}", task_id=task["id"], role="user")
    bump()
    _submit(task["id"])
    return task


def _new_task(title: str, instruction: str, from_agent: dict | None, to_agent: dict,
              parent_id: str | None = None) -> dict:
    chief = db.get_chief()
    from_name = (from_agent or {}).get("name") or (chief["name"] if chief else "마을")
    task = db.create_task({
        "title": title,
        "instruction": instruction,
        "from_agent_id": (from_agent or {}).get("id"),
        "from_name": from_name,
        "to_agent_id": to_agent["id"],
        "to_name": to_agent["name"],
        "parent_id": parent_id,
        "status": "queued",
    })
    db.add_message(to_agent["id"], "task", f"📨 {from_name} → {to_agent['name']}: {title}", task_id=task["id"])
    if from_agent and chief and from_agent["id"] != chief["id"]:
        db.add_message(chief["id"], "hub", f"📨 {from_name} → {to_agent['name']} 위임: {title}", task_id=task["id"])
    bump()
    _submit(task["id"])
    return task


def create_task_with_cascade(title: str, instruction: str, from_agent: dict | None, to_agent: dict,
                             cascade: bool = False) -> list[dict]:
    created = [_new_task(title, instruction, from_agent, to_agent, parent_id=None)]
    if not cascade:
        return created
    # 상관 → 부하 연쇄 전달 (조직도 아래로 BFS, 최대 30명)
    queue: list[tuple[dict, str]] = [(to_agent, created[0]["id"])]
    depth = 0
    while queue and len(created) < 30 and depth < 6:
        next_queue: list[tuple[dict, str]] = []
        for boss, parent_task_id in queue:
            for sub in _subordinates(boss["id"]):
                if any(t["to_agent_id"] == sub["id"] for t in created):
                    continue
                child = _new_task(f"↳ {title}", instruction, boss, sub, parent_id=parent_task_id)
                created.append(child)
                next_queue.append((sub, child["id"]))
        queue = next_queue
        depth += 1
    return created


# ================================================================ 우편함 동기화

def find_agent_for_folder(folder: str) -> dict | None:
    for a in db.list_agents():
        cfg = a.get("config") or {}
        if str(cfg.get("folder") or "").strip() == folder:
            return a
    return None


def _reply_matches(bridge_file: str, reply_to: str) -> bool:
    if not bridge_file or not reply_to:
        return False
    if bridge_file == reply_to:
        return True
    return bridge_file.split("/")[-1] == reply_to.split("/")[-1]


def sync_bridge(force_git_pull: bool = False) -> dict:
    """우편함 to-* 폴더를 훑어 새 편지를 기록·알림하고, 답장이면 대기 작업을 완료한다.

    자동 git 동기화가 켜져 있으면 먼저 원격 변경을 받아온다(pull --rebase --autostash).
    폴링에서는 BRIDGE_GIT_INTERVAL_S 쿨다운을 지키고, 수동 동기화(POST /api/bridge/sync)는 force_git_pull=True.
    """
    result = {"enabled": BRIDGE.enabled, "new": [], "replies": [], "skipped": 0, "git": None}
    if not BRIDGE.enabled:
        return result

    try:
        result["git"] = BRIDGE.pull_if_due(force=force_git_pull)
    except Exception as exc:  # pull 실패·오류는 로컬 스캔을 막지 않는다
        result["git"] = {"status": "error", "pulled": False, "error": f"{type(exc).__name__}: {exc}"}

    letters = BRIDGE.list_incoming()
    for letter in letters:
        folder, filename, rel = letter["folder"], letter["filename"], letter["path"]
        # 우리가 보낸 편지(발신 기록 있음)나 이미 처리한 편지는 건너뛴다
        if db.mailbox_event_exists("out", folder, filename) or db.mailbox_event_exists("in", folder, filename):
            result["skipped"] += 1
            continue

        recipient = find_agent_for_folder(folder)
        chief = db.get_chief()
        ev_id = db.add_mailbox_event(
            "in", folder, filename,
            subject=letter["subject"], from_name=letter["from"], to_name=letter["to"],
            status="new", file_path=rel,
            agent_id=recipient["id"] if recipient else (chief["id"] if chief else None),
            meta={"body_preview": (letter["body"] or "")[:400], "from_session": letter.get("from_session", "")},
        )
        result["new"].append(rel)

        # 1) 답장(reply_to)으로 대기 중인 우편함 작업 자동 완료
        reply_to = (letter.get("reply_to") or "").strip()
        replied_task = None
        if reply_to:
            for t in db.waiting_bridge_tasks():
                if _reply_matches((t.get("meta") or {}).get("bridge_file", ""), reply_to):
                    replied_task = t
                    break
        if replied_task:
            complete_task(replied_task["id"], letter["body"])
            db.update_mailbox_event(ev_id, status="replied", task_id=replied_task["id"], processed_at=db.now_iso())
            result["replies"].append(replied_task["id"])
            bump()
            continue

        # 2) 받는 주민에게 알림
        who = letter.get("from") or letter.get("from_name") or "우편함"
        if recipient:
            preview = " ".join((letter["body"] or "").split())[:200]
            db.add_message(recipient["id"], "mail_in",
                           f"📮 새 편지 ({folder}/) · {who} → {recipient['name']}: {letter['subject']}\n{preview}")
            if recipient["status"] != "working":
                db.set_mail_pending(recipient["id"], True)
            recompute_status(recipient["id"])
        if chief and (not recipient or chief["id"] != recipient["id"]):
            db.add_message(chief["id"], "hub",
                           f"📮 우편함 도착: {folder}/ · {who}의 편지 '{letter['subject']}' (받는 주민: {recipient['name'] if recipient else '미지정'})")
        db.update_mailbox_event(ev_id, status="delivered", processed_at=db.now_iso())
    db.set_setting("bridge_last_sync", db.now_iso())
    bump()
    return result


def archive_mailbox_event(file_path: str) -> dict:
    res = BRIDGE.archive(file_path)
    if not res.get("ok"):
        return res
    ev = db.mailbox_event_by_path(file_path)
    if ev:
        db.update_mailbox_event(ev["id"], status="archived", processed_at=db.now_iso(), file_path=res["path"])
        if ev.get("agent_id"):
            agent = db.get_agent(ev["agent_id"])
            if agent:
                still_pending = any(
                    e.get("agent_id") == agent["id"] and e.get("status") in ("delivered", "new") and e["id"] != ev["id"]
                    for e in db.list_mailbox_events(200)
                )
                if not still_pending:
                    db.set_mail_pending(agent["id"], False)
                recompute_status(agent["id"])
    bump()
    return res


def _bridge_poll_loop(interval: float) -> None:
    while True:
        time.sleep(interval)
        try:
            if BRIDGE.enabled:
                sync_bridge()  # 내부에서 쿨다운(BRIDGE_GIT_INTERVAL_S)마다 git pull
        except Exception:
            pass


def _initial_bridge_sync() -> None:
    """서버 시작 직후 첫 동기화. git pull이 서버 시작을 막지 않도록 백그라운드 스레드에서 돈다."""
    try:
        sync_bridge()
    except Exception:
        pass


def start_background() -> None:
    global _POLL_STARTED
    if os.environ.get("VILLAGE_NO_BRIDGE_POLL") == "1":
        return
    if not _POLL_STARTED:
        _POLL_STARTED = True
        try:
            interval = float(os.environ.get("BRIDGE_POLL_S") or 60)
        except ValueError:
            interval = 60.0
        interval = max(5.0, interval)
        if BRIDGE.enabled:
            threading.Thread(target=_initial_bridge_sync, daemon=True, name="bridge-initial").start()
        threading.Thread(target=_bridge_poll_loop, args=(interval,), daemon=True, name="bridge-poll").start()


# ================================================================ FastAPI

@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    start_background()
    yield


app = FastAPI(title="피클 AI 마을", version=VERSION, lifespan=lifespan)


# ---------------------------------------------------------------- pydantic 모델

class AgentCreate(BaseModel):
    name: str
    role: str = ""
    adapter_type: str = "manual_handoff"
    config: dict = Field(default_factory=dict)
    color: str = "#6ee7b7"
    skin: str = ""
    is_chief: bool = False
    in_village: bool = True
    home_x: Optional[float] = None
    home_y: Optional[float] = None
    boss_id: Optional[str] = None
    sort_order: Optional[int] = None


class AgentUpdate(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    adapter_type: Optional[str] = None
    config: Optional[dict] = None
    # config.model 만 바꿀 때 쓰는 간편 필드 (config와 함께 보내면 model이 우선)
    model: Optional[str] = None
    color: Optional[str] = None
    skin: Optional[str] = None
    is_chief: Optional[bool] = None
    in_village: Optional[bool] = None
    # PATCH에서 {"home_x": null, "home_y": null} 을 보내면 자동 슬롯 배치로 초기화된다.
    home_x: Optional[float] = None
    home_y: Optional[float] = None
    boss_id: Optional[str] = None
    sort_order: Optional[int] = None


class TaskCreate(BaseModel):
    title: Optional[str] = None
    instruction: str
    to_agent_id: str
    from_agent_id: Optional[str] = None
    cascade: bool = False


class ChatRequest(BaseModel):
    message: str = ""


class TaskComplete(BaseModel):
    result: str = ""


class ArchiveRequest(BaseModel):
    file_path: str


class BgmTrackCreate(BaseModel):
    url: str = ""
    title: Optional[str] = None


class BgmSettingsPatch(BaseModel):
    volume: Optional[int] = None
    loop_mode: Optional[str] = None
    muted: Optional[bool] = None
    last_track_id: Optional[int] = None


# ---------------------------------------------------------------- 기본 API

@app.get("/api/health")
def api_health():
    return {
        "ok": True,
        "name": "pickle-ai-village",
        "version": VERSION,
        "time": db.now_iso(),
        "bridge_enabled": BRIDGE.enabled,
        "db": db.db_path().name,
    }


def build_state() -> dict:
    agents = _attach_agent_meta(db.list_agents())
    chief = db.get_chief()
    return {
        "version": state_version(),
        "server_time": db.now_iso(),
        "chief_id": chief["id"] if chief else None,
        "agents": agents,
        "tasks": db.list_tasks(60),
        "messages": db.list_messages(80),
        "mailbox_events": db.list_mailbox_events(40),
        "bridge": BRIDGE.status(),
        "bridge_last_sync": db.get_setting("bridge_last_sync"),
        "stats": {
            "working": sum(1 for a in agents if a["status"] == "working"),
            "needs_input": sum(1 for a in agents if a["status"] == "needs_input"),
            "idle": sum(1 for a in agents if a["status"] == "idle"),
        },
        "adapter_types": ADAPTER_TYPES,
        "skins": list(SKINS),
    }


@app.get("/api/state")
def api_state():
    return build_state()


@app.get("/api/events")
async def api_events(request: Request):
    """SSE: 상태 버전이 바뀌면 알려 준다. (프론트는 이 신호를 받아 /api/state를 다시 읽음)"""
    async def gen():
        last = -1
        yield f"event: hello\ndata: {json.dumps({'version': state_version()})}\n\n"
        idle_ticks = 0
        while True:
            if await request.is_disconnected():
                break
            v = state_version()
            if v != last:
                last = v
                idle_ticks = 0
                yield f"event: state\ndata: {json.dumps({'version': v})}\n\n"
            else:
                idle_ticks += 1
                if idle_ticks >= 15:
                    idle_ticks = 0
                    yield ": ping\n\n"
            await asyncio.sleep(1.0)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache",
        "X-Accel-Buffering": "no",
    })


# ---------------------------------------------------------------- 프리셋

def _manual(app_name: str, app_url: str = "", steps: list[str] | None = None) -> dict:
    return {
        "app_name": app_name,
        "app_url": app_url,
        "steps": steps or ["해당 AI 앱/웹을 열어요", "아래 지시를 복사해 붙여넣고 작업을 부탁해요", "결과를 복사해 여기에 붙여넣고 제출해요"],
    }


PRESETS = [
    {"key": "meta-muse", "emoji": "🎨", "label": "Meta Muse (공식 API)", "name": "메타 뮤즈", "role": "콘텐츠 반장",
     "color": "#f472b6", "skin": "s_15", "adapter_type": "openai_compat",
     "config": {"base_url": "https://api.meta.ai/v1", "model": "muse-wonder-1.0", "env_var": "MODEL_API_KEY",
                "temperature": 0.4, "max_tokens": 1500, "timeout_s": 90},
     "note": "Meta 공식 Model API · OpenAI 호환 · .env에 MODEL_API_KEY 필요"},
    {"key": "claude-code", "emoji": "🤖", "label": "Claude Code (CLI)", "name": "Claude Code", "role": "개발 반장",
     "color": "#f59e0b", "skin": "s_08", "adapter_type": "cli",
     "config": {"command": "claude", "args": ["-p", "{prompt}"], "timeout_s": 300, "cwd": "", "folder": "to-claude", "bridge_id": "claude-code"},
     "note": "이 PC에 claude CLI 설치·로그인 필요 · 우편함 연결 시 to-claude/로도 편지 수신"},
    {"key": "codex", "emoji": "🧑‍💻", "label": "Codex (CLI)", "name": "Codex", "role": "개발 요원",
     "color": "#60a5fa", "skin": "codex", "adapter_type": "cli",
     "config": {"command": "codex", "args": ["exec", "{prompt}"], "timeout_s": 300, "cwd": "", "bridge_id": "codex"},
     "note": "이 PC에 codex CLI 설치 필요"},
    {"key": "gemini", "emoji": "💎", "label": "Gemini (CLI)", "name": "Gemini", "role": "조사·리서치",
     "color": "#a78bfa", "skin": "gemini", "adapter_type": "cli",
     "config": {"command": "gemini", "args": ["-p", "{prompt}"], "timeout_s": 300, "cwd": "", "folder": "to-gemini", "bridge_id": "gemini"},
     "note": "gemini CLI(또는 agy) 설치 필요 · 우편함 연결 시 to-gemini/로도 편지 수신"},
    {"key": "muse-cli", "emoji": "🎧", "label": "Muse Code (CLI)", "name": "Muse Code", "role": "에이전트",
     "color": "#f472b6", "skin": "s_25", "adapter_type": "cli",
     "config": {"command": "muse", "args": ["-p", "{prompt}"], "timeout_s": 300, "cwd": ""},
     "note": "muse CLI 인자 형식은 `muse --help`로 확인 후 수정 (미검증)"},
    {"key": "naver-bird", "emoji": "🐦", "label": "Naver Bird (수동 핸드오프)", "name": "네이버 버드", "role": "검색·일상 도우미",
     "color": "#22c55e", "skin": "naver_bird", "adapter_type": "manual_handoff",
     "config": _manual("네이버 버드 (NAVER 앱)", "", ["NAVER 앱에서 '버드'를 열어요", "아래 지시를 복사해 붙여넣고 실행해요", "버드의 답변을 복사해 여기에 붙여넣고 제출해요"]),
     "note": "공식 외부 API 아직 없음(내년 초 예정) → 지시 복사·결과 붙여넣기"},
    {"key": "naver-bird-proxy", "emoji": "🐦", "label": "Naver Bird (로컬 프록시 · 비공식)", "name": "네이버 버드 (프록시)", "role": "검색·일상 도우미",
     "color": "#22c55e", "skin": "naver_bird", "adapter_type": "http_proxy",
     "config": {"url": "http://127.0.0.1:8095/v1/chat/completions", "method": "POST",
                "body_template": {"model": "bird", "messages": [{"role": "user", "content": "{prompt}"}]},
                "response_path": "choices.0.message.content", "timeout_s": 90, "env_var": ""},
     "note": "비공식 Birdomation 로컬 프록시(127.0.0.1:8095)를 직접 켰을 때만 연동"},
    {"key": "adot", "emoji": "🇰🇷", "label": "모두의 AI · 에이닷올(SKT)", "name": "에이닷올", "role": "모두의 AI · 생활 도우미",
     "color": "#ef4444", "skin": "s_01", "adapter_type": "manual_handoff",
     "config": _manual("모두의 AI · 에이닷올 (SKT)", "https://ai4all.go.kr/",
                       ["ai4all.go.kr 접속 또는 휴대폰에서 '에이닷' 열기", "아래 지시를 복사해 붙여넣고 작업을 부탁해요", "결과를 복사해 여기에 붙여넣고 제출해요"]),
     "note": "공개 호출 API 없음 → 수동 핸드오프 (추후 공식 API 공개 시 OpenAI 호환으로 교체)"},
    {"key": "eumcube", "emoji": "🇰🇷", "label": "모두의 AI · 이음큐브(KT)", "name": "이음큐브", "role": "모두의 AI · 일정 도우미",
     "color": "#06b6d4", "skin": "s_14", "adapter_type": "manual_handoff",
     "config": _manual("모두의 AI · 이음큐브 (KT)", "https://ai4all.go.kr/",
                       ["ai4all.go.kr 접속 또는 KT 서비스에서 '이음큐브' 열기", "아래 지시를 복사해 붙여넣고 작업을 부탁해요", "결과를 복사해 여기에 붙여넣고 제출해요"]),
     "note": "공개 호출 API 없음 → 수동 핸드오프"},
    {"key": "toktalk", "emoji": "🇰🇷", "label": "모두의 AI · 톡톡박사(카카오)", "name": "톡톡박사", "role": "모두의 AI · 상담 도우미",
     "color": "#facc15", "skin": "s_10", "adapter_type": "manual_handoff",
     "config": _manual("모두의 AI · 톡톡박사 (카카오)", "https://ai4all.go.kr/",
                       ["카카오톡에서 '톡톡박사' 채널 열기 (또는 ai4all.go.kr)", "아래 지시를 복사해 붙여넣고 물어봐요", "답변을 복사해 여기에 붙여넣고 제출해요"]),
     "note": "공개 호출 API 없음 → 수동 핸드오프"},
    {"key": "pickle-chief", "emoji": "🥒", "label": "피클 촌장 (우편함 허브)", "name": "피클 촌장", "role": "마을 촌장 · 허브",
     "color": "#34d399", "skin": "s_03", "adapter_type": "bridge", "is_chief": True,
     "config": {"folder": "to-pickle", "bridge_from": "village", "bridge_to": "pickle", "app_name": "Pickle"},
     "note": "to-pickle/ 우편함으로 요청·보고를 주고받는 촌장 (새로 추가하면 기존 촌장이 교체돼요)"},
    {"key": "ollama", "emoji": "🦙", "label": "Ollama (로컬 모델)", "name": "올라마", "role": "로컬 LLM",
     "color": "#94a3b8", "skin": "s_20", "adapter_type": "openai_compat",
     "config": {"base_url": "http://127.0.0.1:11434/v1", "model": "qwen2.5:7b", "env_var": "", "timeout_s": 180},
     "note": "Ollama가 켜져 있으면 API 키 없이 무료로 로컬 모델과 대화"},
    {"key": "openai-custom", "emoji": "🔑", "label": "OpenAI 호환 (직접 입력)", "name": "새 API 주민", "role": "에이전트",
     "color": "#38bdf8", "skin": "s_23", "adapter_type": "openai_compat",
     "config": {"base_url": "https://api.openai.com/v1", "model": "gpt-4o-mini", "env_var": "OPENAI_API_KEY", "timeout_s": 90},
     "note": "base_url·model·env_var(키 환경변수 이름)를 입력하세요"},
    {"key": "cli-custom", "emoji": "💻", "label": "CLI (직접 입력)", "name": "새 CLI 주민", "role": "에이전트",
     "color": "#fb923c", "skin": "s_08", "adapter_type": "cli",
     "config": {"command": "", "args": ["-p", "{prompt}"], "timeout_s": 300, "cwd": ""},
     "note": "command에 실행 파일 이름, args에 인자 ({prompt} 자리에 지시문이 들어감)"},
    {"key": "proxy-custom", "emoji": "🔌", "label": "HTTP 프록시 (직접 입력)", "name": "새 프록시 주민", "role": "에이전트",
     "color": "#2dd4bf", "skin": "s_14", "adapter_type": "http_proxy",
     "config": {"url": "", "method": "POST", "body_template": {"prompt": "{prompt}", "title": "{title}", "agent": "{agent}"},
                "response_path": "", "timeout_s": 90, "env_var": ""},
     "note": "url과 응답 경로(response_path)를 입력하세요"},
    {"key": "manual-custom", "emoji": "📋", "label": "수동 핸드오프 (직접 입력)", "name": "새 주민", "role": "에이전트",
     "color": "#6ee7b7", "skin": "s_02", "adapter_type": "manual_handoff",
     "config": _manual("외부 AI", ""),
     "note": "어떤 AI든 지시 복사 → 결과 붙여넣기로 함께 작업"},
]


@app.get("/api/presets")
def api_presets():
    return {"presets": PRESETS, "adapter_types": ADAPTER_TYPES, "skins": list(SKINS)}


@app.get("/api/meta")
def api_meta():
    """모델 프리셋과 AI 서비스별 공식 사용량 확인 링크 (가짜 수치는 넣지 않는다)."""
    return {
        "model_presets": MODEL_PRESETS,
        "usage_urls": USAGE_URLS,
        "usage_note": "CLI 주민의 토큰은 입력·출력 글자 수(÷3)로 추정한 값이며, 잔여 크레딧은 API가 제공하지 않으면 표시하지 않습니다.",
    }


# ---------------------------------------------------------------- 주민 (agents)

def _validate_adapter(adapter_type: str) -> None:
    if adapter_type not in ADAPTER_CLASSES:
        raise HTTPException(400, f"알 수 없는 어댑터 형식이에요: {adapter_type}")


def _validate_skin(skin: Optional[str]) -> None:
    if skin and skin not in SKINS:
        raise HTTPException(400, f"알 수 없는 캐릭터 스킨이에요: {skin}")


@app.get("/api/agents")
def api_agents():
    return {"agents": _attach_agent_meta(db.list_agents())}


@app.post("/api/agents")
def api_agent_create(payload: AgentCreate):
    _validate_adapter(payload.adapter_type)
    _validate_skin(payload.skin)
    data = payload.model_dump()
    chief = db.get_chief()
    if not data.get("is_chief") and not data.get("boss_id") and chief:
        data["boss_id"] = chief["id"]
    if not chief:
        data["is_chief"] = True  # 첫 주민은 자동으로 촌장
    try:
        agent = db.create_agent(data)
    except db.ConfigError as exc:
        raise HTTPException(400, str(exc))
    target = db.get_chief() or agent
    _log(target["id"], "system", f"🏠 새 주민 '{agent['name']}' 합류 ({agent['adapter_type']})", role="system")
    bump()
    return _attach_agent_meta([agent])[0]


@app.get("/api/agents/{agent_id}")
def api_agent_get(agent_id: str):
    agent = db.get_agent(agent_id)
    if not agent:
        raise HTTPException(404, "주민을 찾을 수 없어요.")
    return {
        "agent": _attach_agent_meta([agent])[0],
        "boss": db.get_agent(agent.get("boss_id")) if agent.get("boss_id") else None,
        "subordinates": [{"id": a["id"], "name": a["name"], "role": a["role"]} for a in _subordinates(agent_id)],
        "tasks": db.list_tasks(30, to_agent_id=agent_id),
        "messages": db.list_messages(60, agent_id=agent_id),
    }


@app.get("/api/agents/{agent_id}/usage")
def api_agent_usage(agent_id: str):
    """주민 한 명의 오늘·누적 사용량 + 최근 rate-limit 헤더 + quota_error + 공식 확인 링크."""
    agent = db.get_agent(agent_id)
    if not agent:
        raise HTTPException(404, "주민을 찾을 수 없어요.")
    usage = db.get_agent_usage(agent_id)
    info = agent_model_info(agent)
    urls = agent_usage_urls(agent)
    return {
        "agent_id": agent_id,
        "agent_name": agent["name"],
        "adapter_type": agent["adapter_type"],
        "provider": info["provider"],
        "model": info["display"],
        "model_value": info["current"],
        **usage,
        "usage_urls": urls,
        "has_official_usage_page": bool(urls),
        "official_usage_hint": (
            "API에서 잔여 크레딧 미제공 — 공식 페이지에서 확인" if not usage.get("recent_quota") else ""
        ),
    }


@app.get("/api/agents/{agent_id}/messages")
def api_agent_messages(agent_id: str, limit: int = 100):
    """주민 한 명과 주고받은 대화 기록(작업 질문·회신 + 메시지)을 오래된 순으로 돌려준다."""
    agent = db.get_agent(agent_id)
    if not agent:
        raise HTTPException(404, "주민을 찾을 수 없어요.")
    limit = min(max(int(limit), 1), 200)
    tasks = db.list_tasks(limit, to_agent_id=agent_id)
    tasks.reverse()
    messages = db.list_messages(limit, agent_id=agent_id)
    messages.reverse()
    return {"agent_id": agent_id, "tasks": tasks, "messages": messages}


@app.patch("/api/agents/{agent_id}")
def api_agent_update(agent_id: str, payload: AgentUpdate):
    agent = db.get_agent(agent_id)
    if not agent:
        raise HTTPException(404, "주민을 찾을 수 없어요.")
    fields = payload.model_dump(exclude_unset=True)
    # 모델 변경: config.model 이 영구 저장되도록 기존 config 업데이트 경로로 합친다.
    model_given = "model" in fields
    model_value = fields.pop("model", None)
    if model_given:
        if isinstance(fields.get("config"), dict):
            cfg = dict(fields["config"])
            cfg["model"] = str(model_value or "").strip()
            fields["config"] = cfg
        elif fields.get("config") is None:
            cfg = dict(agent.get("config") or {})
            if model_value is None:
                cfg.pop("model", None)
            else:
                cfg["model"] = str(model_value).strip()
            fields["config"] = cfg
    if "adapter_type" in fields and fields["adapter_type"]:
        _validate_adapter(fields["adapter_type"])
    if "skin" in fields:
        _validate_skin(fields["skin"])
    try:
        old_chief = agent["is_chief"]
        updated = db.update_agent(agent_id, fields)
    except db.ConfigError as exc:
        raise HTTPException(400, str(exc))
    if fields.get("is_chief") and not old_chief:
        _log(updated["id"], "system", f"👑 '{updated['name']}'이(가) 새 촌장이 되었어요.")
    elif "boss_id" in fields:
        boss = db.get_agent(updated.get("boss_id"))
        _log(updated["id"], "system", f"🧭 '{updated['name']}'의 상관이 '{boss['name'] if boss else '없음'}'(으)로 바뀌었어요.")
    if model_given:
        info = agent_model_info(updated)
        _log(updated["id"], "system", f"🤖 '{updated['name']}'의 AI 모델이 '{info['display']}'(으)로 바뀌었어요.")
    recompute_status(agent_id)
    bump()
    return _attach_agent_meta([db.get_agent(agent_id)])[0]


@app.delete("/api/agents/{agent_id}")
def api_agent_delete(agent_id: str):
    try:
        removed = db.delete_agent(agent_id)
    except db.ConfigError as exc:
        raise HTTPException(400, str(exc))
    chief = db.get_chief()
    _log(chief["id"] if chief else None, "system", f"🚪 '{removed['name']}'이(가) 마을을 떠났어요.")
    bump()
    return {"ok": True, "deleted": agent_id}


@app.post("/api/agents/{agent_id}/test")
def api_agent_test(agent_id: str):
    agent = db.get_agent(agent_id)
    if not agent:
        raise HTTPException(404, "주민을 찾을 수 없어요.")
    adapter = get_adapter(agent)
    try:
        diag = adapter.diagnose({"bridge": BRIDGE, "db": db})
    except Exception as exc:
        diag = {"ok": False, "summary": f"진단 중 오류: {type(exc).__name__}", "checks": []}
    return {"agent_id": agent_id, "adapter_type": agent["adapter_type"], **diag}


@app.post("/api/agents/{agent_id}/ack")
def api_agent_ack(agent_id: str):
    agent = db.get_agent(agent_id)
    if not agent:
        raise HTTPException(404, "주민을 찾을 수 없어요.")
    db.set_mail_pending(agent_id, False)
    recompute_status(agent_id)
    bump()
    return db.get_agent(agent_id)


@app.post("/api/agents/{agent_id}/chat")
def api_agent_chat(agent_id: str, payload: ChatRequest):
    """1:1 대화창에서 주민에게 직접 질문을 보낸다 (기존 tasks에 meta.mode='chat'으로 기록)."""
    agent = db.get_agent(agent_id)
    if not agent:
        raise HTTPException(404, "주민을 찾을 수 없어요.")
    message = (payload.message or "").strip()
    if not message:
        raise HTTPException(400, "질문 내용을 입력해 주세요.")
    if len(message) > 8000:
        raise HTTPException(400, "메시지는 8000자 이하로 입력해 주세요.")
    task = create_chat_task(agent, message)
    return {"task": task, "agent_id": agent_id}


# ---------------------------------------------------------------- 작업 (tasks)

@app.get("/api/tasks")
def api_tasks(limit: int = 60):
    return {"tasks": db.list_tasks(min(max(limit, 1), 200))}


@app.post("/api/tasks")
def api_task_create(payload: TaskCreate):
    instruction = (payload.instruction or "").strip()
    if not instruction:
        raise HTTPException(400, "지시 내용을 입력해 주세요.")
    to_agent = db.get_agent(payload.to_agent_id)
    if not to_agent:
        raise HTTPException(400, "받는 주민을 찾을 수 없어요.")
    if payload.from_agent_id:
        from_agent = db.get_agent(payload.from_agent_id)
        if not from_agent:
            raise HTTPException(400, "보내는 주민을 찾을 수 없어요.")
    else:
        from_agent = db.get_chief()
    title = _short_title(instruction, payload.title)
    created = create_task_with_cascade(title, instruction, from_agent, to_agent, cascade=payload.cascade)
    return {"task": created[0], "created": [t["id"] for t in created], "tasks": created}


@app.get("/api/tasks/{task_id}")
def api_task_get(task_id: str):
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(404, "작업을 찾을 수 없어요.")
    return task


@app.post("/api/tasks/{task_id}/complete")
def api_task_complete(task_id: str, payload: TaskComplete):
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(404, "작업을 찾을 수 없어요.")
    try:
        done = complete_task(task_id, payload.result or "", source="user")
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return done


@app.post("/api/tasks/{task_id}/cancel")
def api_task_cancel(task_id: str):
    try:
        return cancel_task(task_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


# ---------------------------------------------------------------- 우편함 (bridge)

@app.get("/api/bridge/status")
def api_bridge_status():
    return {"bridge": BRIDGE.status(), "last_sync": db.get_setting("bridge_last_sync")}


@app.post("/api/bridge/sync")
def api_bridge_sync():
    res = sync_bridge(force_git_pull=True)  # 수동 동기화는 쿨다운을 무시하고 바로 pull
    return {"result": res, "bridge": BRIDGE.status(), "last_sync": db.get_setting("bridge_last_sync")}


@app.post("/api/bridge/archive")
def api_bridge_archive(payload: ArchiveRequest):
    res = archive_mailbox_event(payload.file_path)
    if not res.get("ok"):
        raise HTTPException(400, res.get("error") or "보관하지 못했어요.")
    return {"result": res, "bridge": BRIDGE.status()}


# ---------------------------------------------------------------- BGM 플레이어 (유튜브 링크)
# 공식 YouTube IFrame Player API로 브라우저에서 바로 재생한다 (음원 추출·다운로드 없음).
# 서버는 링크 검증·저장·설정만 담당하고, 제목이 비어 있으면 YouTube 공개 oEmbed로 가져온다.

BGM_OEMBED_URL = "https://www.youtube.com/oembed"
BGM_TITLE_TIMEOUT_S = 3.5


def fetch_youtube_title(parsed: dict, timeout: float = BGM_TITLE_TIMEOUT_S) -> str:
    """YouTube 공개 oEmbed로 제목을 가져온다. 실패·오프라인이면 빈 문자열(폴백 제목 사용)."""
    if os.environ.get("VILLAGE_BGM_NO_NETWORK"):
        return ""
    target = str((parsed or {}).get("url") or "").strip()
    if not target:
        return ""
    try:
        oembed = BGM_OEMBED_URL + "?url=" + urllib.parse.quote(target, safe="") + "&format=json"
        req = urllib.request.Request(oembed, headers={
            "User-Agent": "pickle-ai-village-bgm/1.0",
            "Accept": "application/json",
        })
        with urllib.request.urlopen(req, timeout=timeout) as res:
            raw = res.read(65536)
        data = json.loads(raw.decode("utf-8", errors="replace"))
        title = str(data.get("title") or "").strip()
        return title[:120]
    except Exception:
        return ""


@app.get("/api/bgm")
def api_bgm_get():
    return {"tracks": db.list_bgm_tracks(), "settings": db.get_bgm_settings()}


@app.post("/api/bgm/tracks")
def api_bgm_track_create(payload: BgmTrackCreate):
    parsed = db.parse_youtube_url(payload.url)
    title = (payload.title or "").strip()[:120]
    if not title:
        title = fetch_youtube_title(parsed) or db.bgm_fallback_title(
            parsed["kind"], parsed["youtube_id"], parsed["playlist_id"]
        )
    track = db.add_bgm_track(title, parsed)
    return {"track": track, "tracks": db.list_bgm_tracks(), "settings": db.get_bgm_settings()}


@app.delete("/api/bgm/tracks/{track_id}")
def api_bgm_track_delete(track_id: int):
    if not db.delete_bgm_track(track_id):
        raise HTTPException(404, "BGM 트랙을 찾을 수 없어요.")
    return {"ok": True, "tracks": db.list_bgm_tracks(), "settings": db.get_bgm_settings()}


@app.patch("/api/bgm/settings")
def api_bgm_settings_patch(payload: BgmSettingsPatch):
    patch = payload.model_dump(exclude_unset=True)
    settings = db.update_bgm_settings(patch)
    return {"settings": settings}


# ---------------------------------------------------------------- 서버 종료

_TAILSCALE_NET = ipaddress.ip_network("100.64.0.0/10")


def _normalize_host(host: Optional[str]) -> str:
    h = (host or "").strip().lower()
    if h.startswith("[") and h.endswith("]"):
        h = h[1:-1]
    if h.startswith("::ffff:"):  # IPv4-mapped IPv6
        h = h[7:]
    if "%" in h:  # IPv6 zone id (예: fe80::1%eth0)
        h = h.split("%", 1)[0]
    return h


def shutdown_client_allowed(host: Optional[str], bound_host: Optional[str] = None) -> bool:
    """종료 요청을 허용할 클라이언트인지 판별한다.

    허용: 루프백(127.0.0.0/8, ::1), 사설망(10/8·172.16/12·192.168/16·fc00::/7 등),
    Tailscale CGNAT(100.64.0.0/10), 그리고 바인딩한 HOST IP 자체.
    그 외 공인 IP 는 403.
    """
    h = _normalize_host(host)
    if not h:
        return False
    if h == "localhost":
        return True
    if h == "testclient":  # FastAPI TestClient 기본 호스트: 테스트 훅이 있을 때만 허용
        return _shutdown_hook is not None
    try:
        ip = ipaddress.ip_address(h)
    except ValueError:
        return False
    if ip.is_loopback or ip.is_private or ip.is_link_local:
        return True
    if ip.version == 4 and ip in _TAILSCALE_NET:
        return True
    bound = _normalize_host(bound_host if bound_host is not None else os.environ.get("HOST"))
    if bound and bound not in ("0.0.0.0", "::", "*"):
        try:
            if ipaddress.ip_address(bound) == ip:
                return True
        except ValueError:
            pass
    return False


def _write_pid_file() -> None:
    try:
        PID_FILE.write_text(str(os.getpid()), encoding="utf-8")
    except OSError:
        pass


def _remove_pid_file() -> None:
    try:
        if PID_FILE.exists() and PID_FILE.read_text(encoding="utf-8").strip() == str(os.getpid()):
            PID_FILE.unlink()
    except OSError:
        pass


def _shutdown_worker(delay: float = 0.4) -> None:
    """응답을 돌려보낸 뒤 잠시 기다렸다가 서버를 정상 종료하고, 안 되면 강제 종료한다."""
    time.sleep(delay)
    hook = _shutdown_hook
    if hook is not None:
        try:
            hook()
        except Exception:
            pass
        return
    server = _UVICORN_SERVER.get("server")
    if server is not None:
        try:
            server.should_exit = True  # type: ignore[attr-defined]
        except Exception:
            pass
        time.sleep(2.0)  # 정상 종료를 기다린 뒤, 남아 있으면 강제 종료
    _remove_pid_file()
    os._exit(0)


@app.post("/api/shutdown")
def api_shutdown(request: Request):
    client_host = request.client.host if request.client else None
    if not shutdown_client_allowed(client_host, os.environ.get("HOST")):
        raise HTTPException(403, "로컬 또는 사설 네트워크에서만 서버를 종료할 수 있어요.")
    threading.Thread(target=_shutdown_worker, daemon=True, name="village-shutdown").start()
    return {"ok": True, "message": "서버를 종료하는 중입니다."}


# ---------------------------------------------------------------- 오류 처리 / 정적 파일

@app.middleware("http")
async def static_no_cache_middleware(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if (
        path in ("/", "/index.html", "/app.js", "/style.css", "/manifest.json", "/sw.js")
        or path.startswith("/art/")
    ):
        response.headers.setdefault("Cache-Control", "no-cache")
    return response


@app.exception_handler(db.ConfigError)
async def config_error_handler(request: Request, exc: db.ConfigError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(db.BgmError)
async def bgm_error_handler(request: Request, exc: db.BgmError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


if WEB_DIR.is_dir():
    # 일부 Windows/Python 환경에는 .webp MIME 등록이 없어 text/plain으로 나가는 것을 막는다
    mimetypes.add_type("image/webp", ".webp")
    mimetypes.add_type("application/json", ".json")
    app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")


def _ensure_std_streams() -> bool:
    """pythonw.exe 처럼 콘솔이 없어 sys.stdout/sys.stderr 가 None 일 때 data/server.log 로 보낸다.

    uvicorn 로깅 핸들러도 sys.stdout/sys.stderr 를 그대로 쓰므로 main() 에서 uvicorn.Config
    를 만들기 전에 불러야 한다. (콘솔이 있으면 아무 것도 하지 않고 False)
    """
    if sys.stdout is not None and sys.stderr is not None:
        return False
    stream = None
    try:
        SERVER_LOG.parent.mkdir(parents=True, exist_ok=True)
        try:
            if SERVER_LOG.exists() and SERVER_LOG.stat().st_size > SERVER_LOG_MAX_BYTES:
                backup = SERVER_LOG.with_name(SERVER_LOG.name + ".1")
                if backup.exists():
                    backup.unlink()
                SERVER_LOG.rename(backup)
        except OSError:
            pass
        stream = open(SERVER_LOG, "a", encoding="utf-8", errors="replace", buffering=1)
    except OSError:
        stream = open(os.devnull, "w", encoding="utf-8")
    if sys.stdout is None:
        sys.stdout = stream
    if sys.stderr is None:
        sys.stderr = stream
    # C 확장·일부 라이브러리가 __stdout__/__stderr__ 를 직접 쓰는 경우까지 막는다
    if sys.__stdout__ is None:
        sys.__stdout__ = sys.stdout
    if sys.__stderr__ is None:
        sys.__stderr__ = sys.stderr
    return True


def main() -> None:
    hidden_log = _ensure_std_streams()
    import uvicorn

    host = (os.environ.get("HOST") or "127.0.0.1").strip()
    try:
        port = int(os.environ.get("PORT") or 8792)
    except ValueError:
        port = 8792
    url = f"http://{'127.0.0.1' if host in ('0.0.0.0', '::') else host}:{port}"
    print("=" * 60)
    print(f"  🏡 피클 AI 마을  ·  {url}")
    print(f"  · 우편함(BRIDGE_DIR): {'연결됨' if BRIDGE.enabled else '미설정 (선택)'}")
    if BRIDGE.enabled:
        gi = BRIDGE.git_info()
        if gi["active"]:
            print(f"  · 우편함 자동 git 동기화: 켜짐 ({gi['reason']} · pull 쿨다운 {gi['interval_s']:g}초)")
        else:
            print(f"  · 우편함 자동 git 동기화: 꺼짐 ({gi['reason']})")
    if host == "0.0.0.0":
        print("  · 같은 와이파이의 폰에서는 PC의 내부 IP 주소로 접속하세요")
    print("  · 종료: Ctrl+C 또는 화면의 ⏻ 종료 버튼")
    if hidden_log:
        print(f"  · 시작: {time.strftime('%Y-%m-%d %H:%M:%S')}  pid {os.getpid()}  (숨김 실행 로그: data/server.log)")
    print("=" * 60, flush=True)
    if (os.environ.get("VILLAGE_OPEN_BROWSER") or "0") == "1":
        def _open():
            time.sleep(1.2)
            try:
                import webbrowser

                webbrowser.open(url)
            except Exception:
                pass

        threading.Thread(target=_open, daemon=True).start()
    _write_pid_file()
    try:
        server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_level="info"))
        _UVICORN_SERVER["server"] = server
        server.run()
    finally:
        _UVICORN_SERVER["server"] = None
        _remove_pid_file()


if __name__ == "__main__":
    main()
