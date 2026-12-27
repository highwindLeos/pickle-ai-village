"""피클 AI 마을 — SQLite 저장소 (data/village.db)

테이블: agents(주민) · tasks(지시/협업 작업) · messages(대화·로그) ·
        mailbox_events(우편함 동기화 기록) · settings(설정) · bgm_tracks(마을 BGM)
"""
from __future__ import annotations

import json
import math
import os
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "village.db"

AGENT_STATUSES = ("idle", "working", "needs_input")
TASK_STATUSES = ("queued", "working", "waiting_manual", "done", "failed", "cancelled")
ACTIVE_TASK_STATUSES = ("queued", "working", "waiting_manual")

# 마을 월드 크기(논리 px) — web/app.js 의 LW/LH 와 반드시 같아야 한다.
WORLD_W = 480.0
WORLD_H = 320.0

# config 안에 비밀값을 직접 저장하지 못하게 막는다 (.env + env_var 만 허용)
_SECRET_KEY_PATTERN = re.compile(r"(api[_-]?key|apikey|secret|passw|token|authorization|credential)", re.I)
_SECRETISH_ALLOWED = {"env_var", "token_env", "max_tokens", "response_path"}


class ConfigError(ValueError):
    """설정 검증 오류 (API에서는 400으로 변환)."""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def db_path() -> Path:
    custom = os.environ.get("VILLAGE_DB")
    return Path(custom).expanduser() if custom else DEFAULT_DB_PATH


@contextmanager
def get_conn():
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=20)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA = """
CREATE TABLE IF NOT EXISTS agents (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT '',
    adapter_type TEXT NOT NULL DEFAULT 'manual_handoff',
    config TEXT NOT NULL DEFAULT '{}',
    color TEXT NOT NULL DEFAULT '#6ee7b7',
    skin TEXT NOT NULL DEFAULT '',
    is_chief INTEGER NOT NULL DEFAULT 0,
    in_village INTEGER NOT NULL DEFAULT 1,
    home_x REAL,
    home_y REAL,
    boss_id TEXT,
    status TEXT NOT NULL DEFAULT 'idle',
    status_detail TEXT NOT NULL DEFAULT '',
    mail_pending INTEGER NOT NULL DEFAULT 0,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    instruction TEXT NOT NULL DEFAULT '',
    from_agent_id TEXT,
    from_name TEXT NOT NULL DEFAULT '',
    to_agent_id TEXT,
    to_name TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'queued',
    result TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT '',
    parent_id TEXT,
    cascade INTEGER NOT NULL DEFAULT 0,
    meta TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_id TEXT,
    task_id TEXT,
    kind TEXT NOT NULL DEFAULT 'log',
    role TEXT NOT NULL DEFAULT 'system',
    content TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS mailbox_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    direction TEXT NOT NULL,
    folder TEXT NOT NULL DEFAULT '',
    filename TEXT NOT NULL DEFAULT '',
    subject TEXT NOT NULL DEFAULT '',
    from_name TEXT NOT NULL DEFAULT '',
    to_name TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'new',
    file_path TEXT NOT NULL DEFAULT '',
    task_id TEXT,
    agent_id TEXT,
    meta TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    processed_at TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL DEFAULT ''
);

-- 마을 BGM 플레이어: 유튜브 영상/재생목록 링크 (영상 추출·다운로드 없이 IFrame Player API로 재생)
CREATE TABLE IF NOT EXISTS bgm_tracks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT 'video',
    youtube_id TEXT NOT NULL DEFAULT '',
    playlist_id TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

-- 실행 1건마다 기록하는 AI 사용량 (실측 토큰 · 추정 토큰 · API rate-limit 헤더 · quota_error)
CREATE TABLE IF NOT EXISTS usage_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_id TEXT,
    task_id TEXT,
    model TEXT NOT NULL DEFAULT '',
    prompt_tokens INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens INTEGER NOT NULL DEFAULT 0,
    is_estimated INTEGER NOT NULL DEFAULT 0,
    quota_remaining INTEGER,
    quota_limit INTEGER,
    quota_reset TEXT,
    quota_remaining_requests INTEGER,
    quota_limit_requests INTEGER,
    quota_reset_requests TEXT,
    quota_error TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tasks_to ON tasks(to_agent_id, status);
CREATE INDEX IF NOT EXISTS idx_tasks_created ON tasks(created_at);
CREATE INDEX IF NOT EXISTS idx_messages_agent ON messages(agent_id);
CREATE INDEX IF NOT EXISTS idx_messages_created ON messages(created_at);
CREATE INDEX IF NOT EXISTS idx_mailbox_path ON mailbox_events(folder, filename, direction);
CREATE INDEX IF NOT EXISTS idx_usage_agent ON usage_logs(agent_id, created_at);
CREATE INDEX IF NOT EXISTS idx_usage_created ON usage_logs(created_at);
CREATE INDEX IF NOT EXISTS idx_bgm_tracks_created ON bgm_tracks(created_at);
"""


# ---------------------------------------------------------------- helpers

def clean_skin(value) -> str:
    """주민 캐릭터 스킨 id 정리/검증. 빈 값은 '자동 기본 매핑'을 뜻한다."""
    skin = str(value or "").strip().lower()
    if not skin:
        return ""
    if not re.fullmatch(r"[a-z0-9_]{1,24}", skin):
        raise ConfigError("스킨 이름은 영문 소문자·숫자·밑줄(_) 24자 이내로 적어 주세요.")
    return skin


def clean_home_coord(value, limit: float, label: str) -> float:
    """주민이 서 있는 월드 좌표(0~limit)로 검증하고 범위를 벗어나면 클램프한다."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{label} 좌표는 숫자여야 해요.")
    v = float(value)
    if not math.isfinite(v):
        raise ConfigError(f"{label} 좌표가 올바르지 않아요.")
    return round(max(0.0, min(float(limit), v)), 1)


def clean_home_pair(home_x, home_y):
    """(home_x, home_y) 쌍 정리. 둘 다 None 이면 자동 배치(null), 한쪽만 있으면 오류."""
    if home_x is None and home_y is None:
        return None, None
    if home_x is None or home_y is None:
        raise ConfigError("주민 위치는 가로·세로 좌표를 함께 지정해 주세요.")
    return clean_home_coord(home_x, WORLD_W, "가로"), clean_home_coord(home_y, WORLD_H, "세로")


# ---------------------------------------------------------------- 기본 스킨 마이그레이션
CHIEF_DEFAULT_SKIN = "s_03"            # 피클 촌장 기본 = 연두머리 초록 인형
NAVER_BIRD_DEFAULT_SKIN = "naver_bird"  # 네이버 버드 전용 새 인형 캐릭터
_OLD_CHIEF_SKINS = ("", "pickle", "naver_bird")
_OLD_NAVER_BIRD_SKINS = ("", "s_03")


def _is_naver_bird_agent(agent_id, name) -> bool:
    aid = str(agent_id or "").strip().lower()
    nm = str(name or "").strip()
    if aid == "naver-bird" or aid.startswith("naver-bird") or aid.startswith("naverbird"):
        return True
    return nm == "네이버 버드" or nm.startswith("네이버 버드")


def migrate_default_skins(conn) -> dict:
    """기본 스킨 자동 교정 (재시작마다 idempotent).

    - 촌장(is_chief=1 또는 id 가 pickle-mayor/mayor)이고 skin 이 '', 'pickle', 'naver_bird' → 's_03'
    - 네이버 버드(id/name 이 naver-bird 또는 '네이버 버드')이고 skin 이 '', 's_03' → 'naver_bird'
    사용자가 명시적으로 다른 스킨(s_08 등)을 고른 주민은 건드리지 않는다.
    """
    changed = {"chief": 0, "naver_bird": 0}
    rows = conn.execute("SELECT id, name, skin, is_chief FROM agents").fetchall()
    for row in rows:
        aid = str(row["id"] or "")
        aid_l = aid.strip().lower()
        name = str(row["name"] or "")
        skin = str(row["skin"] or "").strip().lower()
        is_mayor = bool(row["is_chief"]) or aid_l in ("pickle-mayor", "mayor")
        if is_mayor and skin in _OLD_CHIEF_SKINS:
            conn.execute("UPDATE agents SET skin = ? WHERE id = ?", (CHIEF_DEFAULT_SKIN, aid))
            changed["chief"] += 1
            continue
        if _is_naver_bird_agent(aid, name) and skin in _OLD_NAVER_BIRD_SKINS:
            conn.execute("UPDATE agents SET skin = ? WHERE id = ?", (NAVER_BIRD_DEFAULT_SKIN, aid))
            changed["naver_bird"] += 1
    return changed


def validate_config(config) -> dict:
    """config dict 검증: 비밀값 직접 저장 금지."""
    if config is None:
        return {}
    if not isinstance(config, dict):
        raise ConfigError("config는 JSON 객체여야 합니다.")

    def walk(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                kl = str(k).lower()
                if kl not in _SECRETISH_ALLOWED and _SECRET_KEY_PATTERN.search(kl):
                    if isinstance(v, str) and v.strip():
                        raise ConfigError(
                            f"'{k}'에 비밀값을 직접 넣을 수 없어요. .env에 환경변수로 넣고 env_var에 변수 이름만 적어 주세요."
                        )
                    if isinstance(v, (dict, list)) and v:
                        raise ConfigError(
                            f"'{k}'에 비밀값을 직접 넣을 수 없어요. .env에 환경변수로 넣고 env_var에 변수 이름만 적어 주세요."
                        )
                walk(v)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(config)
    return config


def _agent_row(row) -> dict:
    d = dict(row)
    try:
        d["config"] = json.loads(d.get("config") or "{}")
    except Exception:
        d["config"] = {}
    d["is_chief"] = bool(d.get("is_chief"))
    d["in_village"] = bool(d.get("in_village"))
    d["mail_pending"] = bool(d.get("mail_pending"))
    # 사용자가 지정한 위치(없으면 자동 슬롯 배치)
    d["home_x"] = float(d["home_x"]) if d.get("home_x") is not None else None
    d["home_y"] = float(d["home_y"]) if d.get("home_y") is not None else None
    return d


def _task_row(row) -> dict:
    d = dict(row)
    try:
        d["meta"] = json.loads(d.get("meta") or "{}")
    except Exception:
        d["meta"] = {}
    d["cascade"] = bool(d.get("cascade"))
    return d


def _msg_row(row) -> dict:
    return dict(row)


def _event_row(row) -> dict:
    d = dict(row)
    try:
        d["meta"] = json.loads(d.get("meta") or "{}")
    except Exception:
        d["meta"] = {}
    return d


# ---------------------------------------------------------------- agents

def list_agents() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM agents ORDER BY sort_order ASC, created_at ASC").fetchall()
    return [_agent_row(r) for r in rows]


def get_agent(agent_id: str) -> dict | None:
    if not agent_id:
        return None
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM agents WHERE id = ?", (agent_id,)).fetchone()
    return _agent_row(row) if row else None


def get_chief() -> dict | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM agents WHERE is_chief = 1 ORDER BY sort_order LIMIT 1").fetchone()
        if row is None:
            row = conn.execute("SELECT * FROM agents ORDER BY sort_order LIMIT 1").fetchone()
    return _agent_row(row) if row else None


def _would_cycle(agent_id: str, boss_id: str | None) -> bool:
    """boss_id를 상관으로 두면 순환(자기 자신/부하가 상관)이 되는지 확인."""
    seen = set()
    cur = boss_id
    guard = 0
    while cur and guard < 64:
        if cur == agent_id:
            return True
        if cur in seen:
            return True
        seen.add(cur)
        a = get_agent(cur)
        if not a:
            break
        cur = a.get("boss_id")
        guard += 1
    return False


def create_agent(data: dict, *, internal: bool = False) -> dict:
    name = (data.get("name") or "").strip()
    if not name:
        raise ConfigError("주민 이름을 입력해 주세요.")
    adapter_type = (data.get("adapter_type") or "manual_handoff").strip()
    config = validate_config(data.get("config") or {})
    skin = clean_skin(data.get("skin"))
    agent_id = (data.get("id") or "").strip() or "a_" + uuid.uuid4().hex[:8]
    if not re.fullmatch(r"[A-Za-z0-9_\-가-힣]{1,48}", agent_id):
        raise ConfigError("주민 id는 영문·숫자·-_·한글 48자 이내로 해 주세요.")
    boss_id = data.get("boss_id") or None
    if boss_id:
        if boss_id == agent_id:
            raise ConfigError("자기 자신을 상관으로 지정할 수 없어요.")
        if not get_agent(boss_id):
            raise ConfigError("상관으로 지정한 주민을 찾을 수 없어요.")
    if data.get("is_chief") and boss_id:
        boss_id = None  # 촌장은 최상위
    home_x, home_y = clean_home_pair(data.get("home_x"), data.get("home_y"))

    now = now_iso()
    with get_conn() as conn:
        if agent_id and conn.execute("SELECT 1 FROM agents WHERE id = ?", (agent_id,)).fetchone():
            raise ConfigError("같은 id의 주민이 이미 있어요.")
        if data.get("is_chief"):
            conn.execute("UPDATE agents SET is_chief = 0")
        if data.get("sort_order") is None:
            row = conn.execute("SELECT COALESCE(MAX(sort_order), -1) + 1 AS nxt FROM agents").fetchone()
            sort_order = int(row["nxt"])
        else:
            sort_order = int(data["sort_order"])
        conn.execute(
            """INSERT INTO agents
               (id, name, role, adapter_type, config, color, skin, is_chief, in_village, home_x, home_y, boss_id,
                status, status_detail, mail_pending, sort_order, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'idle', '', 0, ?, ?, ?)""",
            (
                agent_id,
                name,
                (data.get("role") or "").strip(),
                adapter_type,
                json.dumps(config, ensure_ascii=False),
                data.get("color") or "#6ee7b7",
                skin,
                1 if data.get("is_chief") else 0,
                1 if data.get("in_village", True) else 0,
                home_x,
                home_y,
                boss_id,
                sort_order,
                now,
                now,
            ),
        )
    return get_agent(agent_id)


def update_agent(agent_id: str, fields: dict) -> dict:
    agent = get_agent(agent_id)
    if not agent:
        raise ConfigError("주민을 찾을 수 없어요.")
    fields = dict(fields)
    has_boss_field = "boss_id" in fields
    boss_value = fields.pop("boss_id", None)
    # home_x/home_y 는 null 이 "자동 배치로 초기화" 라는 뜻이 있어 보낸 경우에만 갱신한다.
    has_home_field = "home_x" in fields or "home_y" in fields
    home_x_raw = fields.pop("home_x", None)
    home_y_raw = fields.pop("home_y", None)
    allowed = ("name", "role", "adapter_type", "config", "color", "skin", "is_chief",
               "in_village", "sort_order", "status", "status_detail", "mail_pending")
    updates: dict = {}
    for key in allowed:
        if key in fields and fields[key] is not None:
            updates[key] = fields[key]
    if has_home_field:
        hx, hy = clean_home_pair(home_x_raw, home_y_raw)
        updates["home_x"] = hx
        updates["home_y"] = hy
    if "name" in updates:
        updates["name"] = str(updates["name"]).strip()
        if not updates["name"]:
            raise ConfigError("주민 이름을 비울 수 없어요.")
    if "config" in updates:
        updates["config"] = json.dumps(validate_config(updates["config"]), ensure_ascii=False)
    if "skin" in updates:
        updates["skin"] = clean_skin(updates["skin"])
    if has_boss_field:
        boss_id = boss_value or None
        if boss_id == agent_id:
            raise ConfigError("자기 자신을 상관으로 지정할 수 없어요.")
        if boss_id and not get_agent(boss_id):
            raise ConfigError("상관으로 지정한 주민을 찾을 수 없어요.")
        if boss_id and _would_cycle(agent_id, boss_id):
            raise ConfigError("부하를 상관으로 지정하면 조직도가 순환해요.")
        updates["boss_id"] = boss_id
    if updates.get("is_chief"):
        updates["boss_id"] = None
    for bool_key in ("is_chief", "in_village", "mail_pending"):
        if bool_key in updates:
            updates[bool_key] = 1 if updates[bool_key] else 0

    now = now_iso()
    with get_conn() as conn:
        if updates.get("is_chief"):
            conn.execute("UPDATE agents SET is_chief = 0 WHERE id != ?", (agent_id,))
        sets = ", ".join(f"{k} = ?" for k in updates) + ", updated_at = ?"
        conn.execute(f"UPDATE agents SET {sets} WHERE id = ?", (*updates.values(), now, agent_id))
    return get_agent(agent_id)


def delete_agent(agent_id: str) -> dict:
    agent = get_agent(agent_id)
    if not agent:
        raise ConfigError("주민을 찾을 수 없어요.")
    if agent["is_chief"]:
        raise ConfigError("촌장은 삭제할 수 없어요. 다른 주민을 촌장으로 지정한 뒤 삭제해 주세요.")
    chief = get_chief()
    fallback = agent.get("boss_id") or (chief["id"] if chief and chief["id"] != agent_id else None)
    with get_conn() as conn:
        conn.execute("UPDATE agents SET boss_id = ? WHERE boss_id = ?", (fallback, agent_id))
        conn.execute("DELETE FROM agents WHERE id = ?", (agent_id,))
    return agent


def set_agent_status(agent_id: str, status: str, detail: str | None = None, mail_pending: bool | None = None) -> None:
    if status not in AGENT_STATUSES:
        return
    with get_conn() as conn:
        if detail is None and mail_pending is None:
            conn.execute("UPDATE agents SET status = ?, updated_at = ? WHERE id = ?", (status, now_iso(), agent_id))
        else:
            sets = ["status = ?", "updated_at = ?"]
            vals: list = [status, now_iso()]
            if detail is not None:
                sets.append("status_detail = ?")
                vals.append(detail)
            if mail_pending is not None:
                sets.append("mail_pending = ?")
                vals.append(1 if mail_pending else 0)
            vals.append(agent_id)
            conn.execute(f"UPDATE agents SET {', '.join(sets)} WHERE id = ?", vals)


def set_mail_pending(agent_id: str, pending: bool) -> None:
    with get_conn() as conn:
        conn.execute("UPDATE agents SET mail_pending = ?, updated_at = ? WHERE id = ?",
                     (1 if pending else 0, now_iso(), agent_id))


# ---------------------------------------------------------------- tasks

def create_task(data: dict) -> dict:
    task_id = "t_" + uuid.uuid4().hex[:10]
    meta = data.get("meta") or {}
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO tasks
               (id, title, instruction, from_agent_id, from_name, to_agent_id, to_name,
                status, result, error, parent_id, cascade, meta, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, '', '', ?, ?, ?, ?)""",
            (
                task_id,
                data["title"],
                data.get("instruction") or "",
                data.get("from_agent_id"),
                data.get("from_name") or "",
                data.get("to_agent_id"),
                data.get("to_name") or "",
                data.get("status") or "queued",
                data.get("parent_id"),
                1 if data.get("cascade") else 0,
                json.dumps(meta, ensure_ascii=False),
                now_iso(),
            ),
        )
    return get_task(task_id)


def get_task(task_id: str) -> dict | None:
    if not task_id:
        return None
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return _task_row(row) if row else None


def list_tasks(limit: int = 60, to_agent_id: str | None = None, status: str | None = None) -> list[dict]:
    q = "SELECT * FROM tasks"
    where, vals = [], []
    if to_agent_id:
        where.append("to_agent_id = ?")
        vals.append(to_agent_id)
    if status:
        where.append("status = ?")
        vals.append(status)
    if where:
        q += " WHERE " + " AND ".join(where)
    q += " ORDER BY created_at DESC, rowid DESC LIMIT ?"
    vals.append(int(limit))
    with get_conn() as conn:
        rows = conn.execute(q, vals).fetchall()
    return [_task_row(r) for r in rows]


def active_tasks_for_agent(agent_id: str) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM tasks WHERE to_agent_id = ? AND status IN ('queued','working','waiting_manual') "
            "ORDER BY created_at ASC",
            (agent_id,),
        ).fetchall()
    return [_task_row(r) for r in rows]


def waiting_bridge_tasks() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM tasks WHERE status = 'waiting_manual' ORDER BY created_at ASC").fetchall()
    out = [_task_row(r) for r in rows]
    return [t for t in out if (t.get("meta") or {}).get("bridge_file")]


def update_task(task_id: str, fields: dict) -> dict:
    allowed = ("title", "status", "result", "error", "meta", "started_at", "finished_at", "cascade", "to_agent_id", "to_name")
    updates = {}
    for k in allowed:
        if k in fields and fields[k] is not None:
            updates[k] = fields[k]
    if "meta" in updates:
        updates["meta"] = json.dumps(updates["meta"], ensure_ascii=False)
    if "cascade" in updates:
        updates["cascade"] = 1 if updates["cascade"] else 0
    if not updates:
        return get_task(task_id)
    sets = ", ".join(f"{k} = ?" for k in updates)
    with get_conn() as conn:
        conn.execute(f"UPDATE tasks SET {sets} WHERE id = ?", (*updates.values(), task_id))
    return get_task(task_id)


# ---------------------------------------------------------------- messages

def add_message(agent_id: str | None, kind: str, content: str, task_id: str | None = None, role: str = "system") -> int:
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO messages (agent_id, task_id, kind, role, content, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (agent_id, task_id, kind, role, (content or "")[:8000], now_iso()),
        )
        return int(cur.lastrowid)


def list_messages(limit: int = 80, agent_id: str | None = None, task_id: str | None = None) -> list[dict]:
    q = "SELECT * FROM messages"
    where, vals = [], []
    if agent_id:
        where.append("agent_id = ?")
        vals.append(agent_id)
    if task_id:
        where.append("task_id = ?")
        vals.append(task_id)
    if where:
        q += " WHERE " + " AND ".join(where)
    q += " ORDER BY id DESC LIMIT ?"
    vals.append(int(limit))
    with get_conn() as conn:
        rows = conn.execute(q, vals).fetchall()
    return [_msg_row(r) for r in rows]


# ---------------------------------------------------------------- mailbox events

def add_mailbox_event(direction: str, folder: str, filename: str, subject: str = "", from_name: str = "",
                      to_name: str = "", status: str = "new", file_path: str = "", task_id: str | None = None,
                      agent_id: str | None = None, meta: dict | None = None) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            """INSERT INTO mailbox_events
               (direction, folder, filename, subject, from_name, to_name, status, file_path, task_id, agent_id, meta, created_at, processed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (direction, folder, filename, subject, from_name, to_name, status, file_path, task_id, agent_id,
             json.dumps(meta or {}, ensure_ascii=False), now_iso(),
             now_iso() if status in ("delivered", "sent", "archived") else None),
        )
        return int(cur.lastrowid)


def mailbox_event_exists(direction: str, folder: str, filename: str) -> bool:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT 1 FROM mailbox_events WHERE direction = ? AND folder = ? AND filename = ? LIMIT 1",
            (direction, folder, filename),
        ).fetchone()
    return row is not None


def mailbox_event_by_path(file_path: str) -> dict | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM mailbox_events WHERE file_path = ? ORDER BY id DESC LIMIT 1", (file_path,)
        ).fetchone()
    return _event_row(row) if row else None


def update_mailbox_event(event_id: int, **fields) -> None:
    if not fields:
        return
    if "meta" in fields:
        fields["meta"] = json.dumps(fields["meta"], ensure_ascii=False)
    sets = ", ".join(f"{k} = ?" for k in fields)
    with get_conn() as conn:
        conn.execute(f"UPDATE mailbox_events SET {sets} WHERE id = ?", (*fields.values(), event_id))


def list_mailbox_events(limit: int = 40) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM mailbox_events ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()
    return [_event_row(r) for r in rows]


# ---------------------------------------------------------------- settings

def get_setting(key: str, default: str = "") -> str:
    with get_conn() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


# ---------------------------------------------------------------- BGM (유튜브 링크 플레이어)

BGM_KINDS = ("video", "playlist")
BGM_LOOP_MODES = ("off", "all", "one")
BGM_SETTINGS_KEY = "bgm_settings"
BGM_DEFAULT_SETTINGS = {"volume": 60, "loop_mode": "all", "muted": False, "last_track_id": None}

_YOUTUBE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
_YOUTUBE_PLAYLIST_RE = re.compile(r"^[A-Za-z0-9_-]{2,128}$")
_YOUTUBE_HOSTS = {
    "youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com",
    "youtu.be", "www.youtu.be", "youtube-nocookie.com", "www.youtube-nocookie.com",
}


class BgmError(ValueError):
    """BGM 링크·설정 검증 오류 (API에서는 400으로 변환)."""


def parse_youtube_url(value) -> dict:
    """유튜브 영상·재생목록 링크(또는 11자리 영상 ID)를 검증해 종류·ID·표준 링크를 돌려준다.

    허용: youtube.com/watch?v=ID · youtu.be/ID · /shorts/ID · /live/ID · /embed/ID ·
          youtube.com/playlist?list=LIST · watch?v=ID&list=LIST · 11자리 영상 ID 직접 입력.
    그 외 도메인·형식은 BgmError 로 거부한다 (XSS·잘못된 링크 차단).
    """
    if not isinstance(value, str):
        raise BgmError("유튜브 영상이나 재생목록 링크를 입력해 주세요.")
    raw = value.strip()
    if not raw:
        raise BgmError("유튜브 영상이나 재생목록 링크를 입력해 주세요.")
    if len(raw) > 2048:
        raise BgmError("링크가 너무 길어요. 유튜브 영상·재생목록 링크만 넣어 주세요.")
    if _YOUTUBE_ID_RE.match(raw):
        return {
            "kind": "video", "youtube_id": raw, "playlist_id": "",
            "url": f"https://www.youtube.com/watch?v={raw}",
        }
    s = raw
    if "://" not in s:
        if s.startswith("//"):
            s = "https:" + s
        elif re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", s):
            raise BgmError("유튜브(http/https) 링크만 추가할 수 있어요.")
        else:
            s = "https://" + s
    try:
        parts = urlsplit(s)
        host = (parts.hostname or "").lower().rstrip(".")
        _ = parts.port  # 잘못된 포트 형식이면 ValueError
    except ValueError:
        raise BgmError("링크 형식이 올바르지 않아요.")
    if parts.scheme.lower() not in ("http", "https") or host not in _YOUTUBE_HOSTS:
        raise BgmError("YouTube 링크만 추가할 수 있어요. (youtube.com · youtu.be)")
    if parts.username or parts.password:
        raise BgmError("링크 형식이 올바르지 않아요.")
    segs = [seg for seg in (parts.path or "/").split("/") if seg]
    query = parse_qs(parts.query or "", keep_blank_values=False)

    def first(name: str) -> str:
        vals = query.get(name) or []
        return vals[0].strip() if vals else ""

    raw_list = first("list")
    playlist_id = ""
    if raw_list:
        playlist_id = raw_list if _YOUTUBE_PLAYLIST_RE.match(raw_list) else ""
        if not playlist_id:
            raise BgmError("재생목록 ID가 올바르지 않아요. 링크를 다시 확인해 주세요.")

    video_id = ""
    if host in ("youtu.be", "www.youtu.be"):
        if segs:
            video_id = segs[0] if _YOUTUBE_ID_RE.match(segs[0]) else ""
            if not video_id:
                raise BgmError("유튜브 영상 ID를 찾을 수 없어요. 링크를 다시 확인해 주세요.")
        elif not playlist_id:
            raise BgmError("유튜브 영상 ID를 찾을 수 없어요. 링크를 다시 확인해 주세요.")
    else:
        head = segs[0].lower() if segs else ""
        if head == "watch":
            raw_v = first("v")
            if raw_v:
                video_id = raw_v if _YOUTUBE_ID_RE.match(raw_v) else ""
                if not video_id:
                    raise BgmError("유튜브 영상 ID가 올바르지 않아요. 링크를 다시 확인해 주세요.")
            if not video_id and not playlist_id:
                raise BgmError("유튜브 영상 ID가 없어요. 영상이나 재생목록 링크를 붙여넣어 주세요.")
        elif head in ("shorts", "live", "embed", "v"):
            if len(segs) >= 2:
                video_id = segs[1] if _YOUTUBE_ID_RE.match(segs[1]) else ""
            if not video_id:
                raise BgmError("유튜브 영상 ID를 찾을 수 없어요. 링크를 다시 확인해 주세요.")
        elif head == "playlist":
            if not playlist_id:
                raise BgmError("재생목록 ID(list)가 없어요. 재생목록 링크를 다시 확인해 주세요.")
        else:
            raise BgmError("지원하지 않는 YouTube 주소예요. 영상·Shorts·재생목록 링크를 붙여넣어 주세요.")

    if video_id:
        url = f"https://www.youtube.com/watch?v={video_id}"
        if playlist_id:
            url += f"&list={playlist_id}"
        return {"kind": "video", "youtube_id": video_id, "playlist_id": playlist_id, "url": url}
    return {
        "kind": "playlist", "youtube_id": "", "playlist_id": playlist_id,
        "url": f"https://www.youtube.com/playlist?list={playlist_id}",
    }


def bgm_fallback_title(kind: str, youtube_id: str, playlist_id: str) -> str:
    ident = youtube_id or playlist_id or "unknown"
    return f"YouTube BGM ({ident})"


def _bgm_row(row) -> dict:
    return {
        "id": row["id"],
        "title": row["title"],
        "url": row["url"],
        "kind": row["kind"],
        "youtube_id": row["youtube_id"],
        "playlist_id": row["playlist_id"],
        "created_at": row["created_at"],
    }


def list_bgm_tracks() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM bgm_tracks ORDER BY id ASC").fetchall()
    return [_bgm_row(r) for r in rows]


def get_bgm_track(track_id: int) -> dict | None:
    try:
        tid = int(track_id)
    except (TypeError, ValueError):
        return None
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM bgm_tracks WHERE id = ?", (tid,)).fetchone()
    return _bgm_row(row) if row else None


def add_bgm_track(title: str, parsed: dict) -> dict:
    kind = parsed.get("kind") if parsed.get("kind") in BGM_KINDS else "video"
    youtube_id = parsed.get("youtube_id") or ""
    playlist_id = parsed.get("playlist_id") or ""
    url = parsed.get("url") or ""
    clean_title = str(title or "").strip()[:120] or bgm_fallback_title(kind, youtube_id, playlist_id)
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO bgm_tracks (title, url, kind, youtube_id, playlist_id, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (clean_title, url, kind, youtube_id, playlist_id, now_iso()),
        )
        row = conn.execute("SELECT * FROM bgm_tracks WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _bgm_row(row)


def delete_bgm_track(track_id: int) -> bool:
    try:
        tid = int(track_id)
    except (TypeError, ValueError):
        return False
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM bgm_tracks WHERE id = ?", (tid,))
        if cur.rowcount:
            # 이 트랙을 가리키던 last_track_id 는 null 로 정리
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (BGM_SETTINGS_KEY,)).fetchone()
            try:
                stored = json.loads(row["value"]) if row and row["value"] else {}
            except Exception:
                stored = {}
            if isinstance(stored, dict) and stored.get("last_track_id") == tid:
                stored["last_track_id"] = None
                conn.execute(
                    "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (BGM_SETTINGS_KEY, json.dumps(stored, ensure_ascii=False)),
                )
        return bool(cur.rowcount)


def _clean_bgm_settings(raw) -> dict:
    out = dict(BGM_DEFAULT_SETTINGS)
    if not isinstance(raw, dict):
        return out
    vol = raw.get("volume")
    if isinstance(vol, (int, float)) and not isinstance(vol, bool):
        out["volume"] = max(0, min(100, int(vol)))
    if raw.get("loop_mode") in BGM_LOOP_MODES:
        out["loop_mode"] = raw["loop_mode"]
    if isinstance(raw.get("muted"), bool):
        out["muted"] = raw["muted"]
    lt = raw.get("last_track_id")
    if isinstance(lt, int) and not isinstance(lt, bool):
        out["last_track_id"] = lt
    return out


def get_bgm_settings() -> dict:
    raw_text = get_setting(BGM_SETTINGS_KEY, "")
    try:
        raw = json.loads(raw_text) if raw_text else {}
    except Exception:
        raw = {}
    settings = _clean_bgm_settings(raw)
    if settings["last_track_id"] is not None and not get_bgm_track(settings["last_track_id"]):
        settings["last_track_id"] = None
    return settings


def update_bgm_settings(patch: dict) -> dict:
    if not isinstance(patch, dict):
        raise BgmError("설정 형식이 올바르지 않아요.")
    allowed = {"volume", "loop_mode", "muted", "last_track_id"}
    unknown = [k for k in patch if k not in allowed]
    if unknown:
        raise BgmError(f"알 수 없는 BGM 설정이에요: {', '.join(sorted(map(str, unknown)))}")
    current = get_bgm_settings()
    if "volume" in patch:
        v = patch["volume"]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or float(v) != int(v):
            raise BgmError("볼륨은 0~100 사이의 숫자여야 해요.")
        vi = int(v)
        if vi < 0 or vi > 100:
            raise BgmError("볼륨은 0~100 사이여야 해요.")
        current["volume"] = vi
    if "loop_mode" in patch:
        lm = patch["loop_mode"]
        if lm not in BGM_LOOP_MODES:
            raise BgmError("반복 모드는 off · all · one 중 하나여야 해요.")
        current["loop_mode"] = lm
    if "muted" in patch:
        m = patch["muted"]
        if not isinstance(m, bool):
            raise BgmError("muted 는 true 또는 false 여야 해요.")
        current["muted"] = m
    if "last_track_id" in patch:
        lt = patch["last_track_id"]
        if lt is None:
            current["last_track_id"] = None
        else:
            if isinstance(lt, bool) or not isinstance(lt, int):
                raise BgmError("last_track_id 는 정수 또는 null 이어야 해요.")
            if not get_bgm_track(lt):
                raise BgmError("존재하지 않는 BGM 트랙이에요.")
            current["last_track_id"] = lt
    set_setting(BGM_SETTINGS_KEY, json.dumps(current, ensure_ascii=False))
    return current


# ---------------------------------------------------------------- usage logs

USAGE_QUOTA_COLUMNS = (
    "quota_remaining", "quota_limit", "quota_reset",
    "quota_remaining_requests", "quota_limit_requests", "quota_reset_requests",
)


def _today_start_iso() -> str:
    """서버 로컬 기준 오늘 00:00을 created_at과 같은 UTC ISO 형식으로 돌려준다."""
    local_now = datetime.now().astimezone()
    start = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
    return start.astimezone(timezone.utc).isoformat(timespec="seconds")


def _opt_int(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        s = str(value).strip()
        if not s:
            return None
        return int(float(s))
    except (TypeError, ValueError):
        return None


def _opt_str(value):
    if value is None:
        return None
    s = str(value).strip()
    return s or None


def add_usage_log(*, agent_id: str, task_id: str | None = None, model: str = "", prompt_tokens: int = 0,
                  completion_tokens: int = 0, total_tokens: int = 0, is_estimated: bool = False,
                  quota_remaining=None, quota_limit=None, quota_reset=None,
                  quota_remaining_requests=None, quota_limit_requests=None, quota_reset_requests=None,
                  quota_error=None) -> int:
    """실행 1건의 사용량 기록을 저장하고 id를 돌려준다."""
    p = max(0, int(_opt_int(prompt_tokens) or 0))
    c = max(0, int(_opt_int(completion_tokens) or 0))
    t = max(0, int(_opt_int(total_tokens) or 0))
    if t == 0 and (p or c):
        t = p + c
    with get_conn() as conn:
        cur = conn.execute(
            """INSERT INTO usage_logs
               (agent_id, task_id, model, prompt_tokens, completion_tokens, total_tokens, is_estimated,
                quota_remaining, quota_limit, quota_reset, quota_remaining_requests, quota_limit_requests,
                quota_reset_requests, quota_error, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                agent_id, task_id, str(model or ""), p, c, t, 1 if is_estimated else 0,
                _opt_int(quota_remaining), _opt_int(quota_limit), _opt_str(quota_reset),
                _opt_int(quota_remaining_requests), _opt_int(quota_limit_requests), _opt_str(quota_reset_requests),
                _opt_str(quota_error), now_iso(),
            ),
        )
        return int(cur.lastrowid)


def _usage_row(row) -> dict:
    d = dict(row)
    d["is_estimated"] = bool(d.get("is_estimated"))
    return d


def _new_usage_bucket() -> dict:
    return {
        "calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0,
        "measured_calls": 0, "measured_tokens": 0, "estimated_calls": 0, "estimated_tokens": 0,
    }


def _accumulate_usage(bucket: dict, row) -> None:
    p = int(row["prompt_tokens"] or 0)
    c = int(row["completion_tokens"] or 0)
    total = int(row["total_tokens"] or 0) or (p + c)
    bucket["calls"] += 1
    bucket["prompt_tokens"] += p
    bucket["completion_tokens"] += c
    bucket["total_tokens"] += total
    if row["is_estimated"]:
        bucket["estimated_calls"] += 1
        bucket["estimated_tokens"] += total
    else:
        bucket["measured_calls"] += 1
        bucket["measured_tokens"] += total


def get_agent_usage(agent_id: str) -> dict:
    """주민 한 명의 오늘·누적 사용량, 최근 quota 헤더, 마지막 호출의 quota_error 상태."""
    today = _today_start_iso()
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM usage_logs WHERE agent_id = ? ORDER BY id DESC", (agent_id,)
        ).fetchall()
    rows = [_usage_row(r) for r in rows]
    today_bucket = _new_usage_bucket()
    total_bucket = _new_usage_bucket()
    for r in rows:
        _accumulate_usage(total_bucket, r)
        if (r.get("created_at") or "") >= today:
            _accumulate_usage(today_bucket, r)

    last_call = None
    last_quota = None
    quota_error = None
    if rows:
        newest = rows[0]
        last_call = {
            "at": newest["created_at"], "model": newest["model"],
            "is_estimated": newest["is_estimated"], "quota_error": newest["quota_error"],
            "task_id": newest.get("task_id"),
        }
        # 마지막 호출이 오류면 그 상태를 보여 준다. 이후 성공 호출이 있으면 자동으로 해지된다.
        if newest.get("quota_error"):
            quota_error = {
                "code": newest["quota_error"], "at": newest["created_at"], "model": newest["model"],
            }
        for r in rows:
            if any(r.get(col) is not None for col in USAGE_QUOTA_COLUMNS):
                last_quota = {
                    "quota_remaining": r.get("quota_remaining"),
                    "quota_limit": r.get("quota_limit"),
                    "quota_reset": r.get("quota_reset"),
                    "quota_remaining_requests": r.get("quota_remaining_requests"),
                    "quota_limit_requests": r.get("quota_limit_requests"),
                    "quota_reset_requests": r.get("quota_reset_requests"),
                    "model": r["model"], "at": r["created_at"],
                }
                break
    return {
        "agent_id": agent_id,
        "today_start": today,
        "today": today_bucket,
        "total": total_bucket,
        "last_call": last_call,
        "recent_quota": last_quota,
        "quota_error": quota_error,
    }


def empty_usage_summary() -> dict:
    return {
        "today_calls": 0, "today_tokens": 0, "today_measured_tokens": 0, "today_estimated_tokens": 0,
        "total_calls": 0, "total_tokens": 0, "last_call_at": None, "is_estimated": False,
        "quota_error": None, "quota_remaining": None, "quota_limit": None,
        "quota_remaining_requests": None, "quota_limit_requests": None,
    }


def usage_summaries() -> dict:
    """모든 주민의 가벼운 사용량 요약 (GET /api/agents·/api/state 배지용)."""
    today = _today_start_iso()
    out: dict[str, dict] = {}
    with get_conn() as conn:
        agg_rows = conn.execute(
            """SELECT agent_id,
                      COUNT(*) AS total_calls,
                      COALESCE(SUM(total_tokens), 0) AS total_tokens,
                      COALESCE(SUM(CASE WHEN created_at >= ? THEN 1 ELSE 0 END), 0) AS today_calls,
                      COALESCE(SUM(CASE WHEN created_at >= ? THEN total_tokens ELSE 0 END), 0) AS today_tokens,
                      COALESCE(SUM(CASE WHEN created_at >= ? AND is_estimated = 0 THEN total_tokens ELSE 0 END), 0) AS today_measured_tokens,
                      COALESCE(SUM(CASE WHEN created_at >= ? AND is_estimated = 1 THEN total_tokens ELSE 0 END), 0) AS today_estimated_tokens
               FROM usage_logs GROUP BY agent_id""",
            (today, today, today, today),
        ).fetchall()
        latest_rows = conn.execute(
            """SELECT u.agent_id, u.model, u.is_estimated, u.quota_error, u.created_at
               FROM usage_logs u
               JOIN (SELECT agent_id, MAX(id) AS mid FROM usage_logs GROUP BY agent_id) m ON u.id = m.mid"""
        ).fetchall()
        quota_rows = conn.execute(
            """SELECT u.* FROM usage_logs u
               JOIN (SELECT agent_id, MAX(id) AS mid FROM usage_logs
                     WHERE quota_remaining IS NOT NULL OR quota_limit IS NOT NULL
                        OR quota_remaining_requests IS NOT NULL OR quota_limit_requests IS NOT NULL
                     GROUP BY agent_id) m ON u.id = m.mid"""
        ).fetchall()
    for r in agg_rows:
        s = empty_usage_summary()
        s.update({
            "today_calls": int(r["today_calls"] or 0),
            "today_tokens": int(r["today_tokens"] or 0),
            "today_measured_tokens": int(r["today_measured_tokens"] or 0),
            "today_estimated_tokens": int(r["today_estimated_tokens"] or 0),
            "total_calls": int(r["total_calls"] or 0),
            "total_tokens": int(r["total_tokens"] or 0),
        })
        out[r["agent_id"]] = s
    for r in latest_rows:
        s = out.setdefault(r["agent_id"], empty_usage_summary())
        s["last_call_at"] = r["created_at"]
        s["is_estimated"] = bool(r["is_estimated"])
        s["quota_error"] = r["quota_error"] or None
    for r in quota_rows:
        s = out.setdefault(r["agent_id"], empty_usage_summary())
        s["quota_remaining"] = r["quota_remaining"]
        s["quota_limit"] = r["quota_limit"]
        s["quota_remaining_requests"] = r["quota_remaining_requests"]
        s["quota_limit_requests"] = r["quota_limit_requests"]
    return out


# ---------------------------------------------------------------- init / seed

def init_db(seed_if_empty: bool = True) -> bool:
    """테이블 생성. 주민이 하나도 없으면 config/agents.example.json으로 기본 주민을 채운다."""
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        # 예전 DB에는 skin·home_x·home_y 컬럼이 없으므로 자동으로 추가(마이그레이션, idempotent)
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(agents)").fetchall()}
        if "skin" not in cols:
            conn.execute("ALTER TABLE agents ADD COLUMN skin TEXT NOT NULL DEFAULT ''")
        if "home_x" not in cols:
            conn.execute("ALTER TABLE agents ADD COLUMN home_x REAL")
        if "home_y" not in cols:
            conn.execute("ALTER TABLE agents ADD COLUMN home_y REAL")
        # usage_logs 도 예전 DB에 자동 생성·보강 (idempotent)
        usage_cols = {r["name"] for r in conn.execute("PRAGMA table_info(usage_logs)").fetchall()}
        for col, ddl in (
            ("model", "TEXT NOT NULL DEFAULT ''"),
            ("prompt_tokens", "INTEGER NOT NULL DEFAULT 0"),
            ("completion_tokens", "INTEGER NOT NULL DEFAULT 0"),
            ("total_tokens", "INTEGER NOT NULL DEFAULT 0"),
            ("is_estimated", "INTEGER NOT NULL DEFAULT 0"),
            ("quota_remaining", "INTEGER"),
            ("quota_limit", "INTEGER"),
            ("quota_reset", "TEXT"),
            ("quota_remaining_requests", "INTEGER"),
            ("quota_limit_requests", "INTEGER"),
            ("quota_reset_requests", "TEXT"),
            ("quota_error", "TEXT"),
        ):
            if col not in usage_cols:
                conn.execute(f"ALTER TABLE usage_logs ADD COLUMN {col} {ddl}")
    seeded = False
    if seed_if_empty and not list_agents():
        seed_file = Path(os.environ.get("VILLAGE_SEED_FILE") or (BASE_DIR / "config" / "agents.example.json"))
        if seed_file.exists():
            data = json.loads(seed_file.read_text(encoding="utf-8"))
            for i, raw in enumerate(data.get("agents", [])):
                item = dict(raw)
                item.setdefault("sort_order", i)
                create_agent(item)
                seeded = True
    # 기존 DB의 옛 기본 스킨(촌장 pickle / 네이버 버드 s_03)도 재시작 시 자동으로 바로잡는다
    with get_conn() as conn:
        migrate_default_skins(conn)
    return seeded
