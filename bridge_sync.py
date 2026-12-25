"""pickle-claude-bridge 우편함 동기화.

우편함 저장소(로컬 클론) 구조:
    to-pickle/   → 피클(촌장)에게 오는 편지
    to-claude/   → Claude Code에게 가는 편지
    to-gemini/   → Gemini에게 가는 편지 (to-<이름>/ 폴더는 자유롭게 추가 가능)
    archive/     → 처리 끝난 편지

- `BRIDGE_DIR` 환경변수에 로컬 클론 경로를 넣으면 활성화된다. 비어 있으면 graceful disabled.
- 이 모듈은 파일만 다룬다. DB 기록·상태 반영은 server.py의 sync_bridge()가 맡는다.
- 자동 git 동기화: `BRIDGE_DIR`이 origin 리모트가 있는 git 저장소이면 기본으로 켜진다.
  - 발신: 편지 파일만 `git add` → `git commit -m "village: letter to <to>"` → `git push`
    (앞에 `git pull --rebase --autostash`로 원격 변경을 먼저 받아온다)
  - 수신 폴링: `BRIDGE_GIT_INTERVAL_S`(기본 30초, 최소 5초) 쿨다운마다 `git pull --rebase --autostash`
  - `BRIDGE_GIT_SYNC=0`(false/off/no)으로 끌 수 있다. 끈 상태에서는 예전 수동 플래그
    (`BRIDGE_GIT_COMMIT=1`, `BRIDGE_GIT_PUSH=1`)만 동작한다.
  - git 작업은 프로세스 전체에서 공유 락(`GIT_LOCK`)으로 직렬화한다(수신 폴링 ↔ 발신).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
FOLDER_RE = re.compile(r"^to-[A-Za-z0-9_\-]{1,32}$")
MAX_LETTER_BYTES = 512 * 1024

DEFAULT_GIT_INTERVAL_S = 30.0
MIN_GIT_INTERVAL_S = 5.0
GIT_TIMEOUT_S = 30

# 우편함 git 작업(발신 시 pull/commit/push, 수신 폴링 pull)은 프로세스 전체에서 하나씩만 실행한다.
# bridge_sync 백그라운드 폴링과 adapters.bridge_adapter의 발신 경로가 이 락을 공유한다.
GIT_LOCK = threading.Lock()

_TRUE = {"1", "true", "yes", "on", "y"}
_FALSE = {"0", "false", "no", "off", "n"}
_SECRET_ENV_HINT = re.compile(r"(TOKEN|SECRET|PASSWORD|PASSWD|KEY|PWD)", re.I)


def _env_bool(name: str) -> bool | None:
    raw = os.environ.get(name)
    if raw is None:
        return None
    v = raw.strip().lower()
    if not v:
        return None
    if v in _TRUE:
        return True
    if v in _FALSE:
        return False
    return None


def _git_interval_s() -> float:
    raw = (os.environ.get("BRIDGE_GIT_INTERVAL_S") or "").strip()
    try:
        value = float(raw) if raw else DEFAULT_GIT_INTERVAL_S
    except ValueError:
        value = DEFAULT_GIT_INTERVAL_S
    if value <= 0:
        value = DEFAULT_GIT_INTERVAL_S
    return max(MIN_GIT_INTERVAL_S, value)


def _now_iso() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def _sanitize_git_text(text: str, limit: int = 300) -> str:
    """git 오류 출력 정리: 자격 증명·비밀 환경변수 값을 가리고 한 줄로 줄인다."""
    t = (text or "").strip().replace("\r", " ")
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"://[^/@\s]+@", "://***@", t)  # URL 안 user:token@ 가리기
    for key, val in os.environ.items():
        if val and len(val) >= 8 and _SECRET_ENV_HINT.search(key) and val in t:
            t = t.replace(val, "***")
    if len(t) > limit:
        t = t[:limit] + "…"
    return t


def _sanitize_remote(url: str) -> str:
    return _sanitize_git_text(url, limit=200)


def _has_git_dir(base: Path | None) -> bool:
    try:
        return bool(base) and base.is_dir() and (base / ".git").exists()
    except OSError:
        return False


def _read_origin_url(base: Path | None) -> str:
    """`.git/config`에서 origin 리모트 URL을 읽는다(서브프로세스 없이)."""
    if not _has_git_dir(base):
        return ""
    cfg = base / ".git" / "config"
    try:
        text = cfg.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    in_origin = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            in_origin = s.lower().replace(" ", "") == '[remote"origin"]'
            continue
        if in_origin and "=" in s:
            k, v = s.split("=", 1)
            if k.strip().lower() == "url":
                return v.strip()
    return ""


def _rebase_in_progress(base: Path) -> bool:
    gitdir = base / ".git"
    if not gitdir.is_dir():
        return False
    return (gitdir / "rebase-merge").exists() or (gitdir / "rebase-apply").exists()


def _run_git(base: Path, args: list[str], timeout: int = GIT_TIMEOUT_S) -> dict:
    """git 명령을 shell=False로 실행하고 결과를 dict로 돌려준다(Windows 호환)."""
    exe = shutil.which("git")
    if not exe:
        msg = "git 실행 파일을 찾을 수 없어요 (Git 설치 필요)"
        return {"ok": False, "returncode": -1, "stdout": "", "stderr": msg, "error": msg}
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"  # 자격 증명 입력 대기로 멈추지 않도록
    env["GIT_MERGE_AUTOEDIT"] = "no"
    env.setdefault("GIT_EDITOR", "true")
    kwargs = dict(
        shell=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        env=env,
        cwd=str(base),
    )
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        cp = subprocess.run([exe, "-C", str(base), "-c", "core.quotepath=false", *args], **kwargs)
    except subprocess.TimeoutExpired:
        msg = f"git {args[0] if args else ''} 시간 초과 ({timeout}초)"
        return {"ok": False, "returncode": -2, "stdout": "", "stderr": msg, "error": msg}
    except Exception as exc:
        msg = f"git 실행 오류: {type(exc).__name__}: {_sanitize_git_text(str(exc), 160)}"
        return {"ok": False, "returncode": -3, "stdout": "", "stderr": msg, "error": msg}
    stderr = _sanitize_git_text(cp.stderr)
    stdout = (cp.stdout or "").strip()
    err = "" if cp.returncode == 0 else (stderr or f"git {args[0]} 실패 (코드 {cp.returncode})")
    return {"ok": cp.returncode == 0, "returncode": cp.returncode, "stdout": stdout, "stderr": stderr, "error": err}


def _slug(text: str, limit: int = 32) -> str:
    t = (text or "").strip().replace(" ", "-")
    t = re.sub(r'[\\/:*?"<>|\r\n\t]+', "", t)
    t = re.sub(r"-{2,}", "-", t).strip("-._")
    return (t[:limit].strip("-._")) or "letter"


def parse_frontmatter(raw: str) -> tuple[dict, str]:
    """`---` 머리말(key: value)과 본문을 나눈다."""
    text = (raw or "").lstrip("\ufeff")
    meta: dict = {}
    body = text
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                for line in lines[1:i]:
                    if ":" in line:
                        k, v = line.split(":", 1)
                        meta[k.strip().lower()] = v.strip().strip('"').strip("'")
                body = "\n".join(lines[i + 1:]).strip()
                break
    return meta, body


class BridgeSync:
    def __init__(self, base_dir: str | os.PathLike | None = None):
        self._override = Path(base_dir).expanduser() if base_dir else None
        self._last_pull_at: float = 0.0
        self._last_pull: dict = {}
        self._last_push: dict = {}

    # ---------------------------------------------------------- 경로
    @property
    def base_dir(self) -> Path | None:
        if self._override is not None:
            return self._override
        raw = (os.environ.get("BRIDGE_DIR") or "").strip()
        if not raw:
            return None
        return Path(raw).expanduser()

    @property
    def enabled(self) -> bool:
        d = self.base_dir
        try:
            return bool(d) and d.is_dir()
        except OSError:
            return False

    def valid_folder(self, folder: str) -> bool:
        return bool(FOLDER_RE.fullmatch(folder or ""))

    def folder_exists(self, folder: str) -> bool:
        return self.enabled and self.valid_folder(folder) and (self.base_dir / folder).is_dir()

    def folders(self) -> list[str]:
        if not self.enabled:
            return []
        out = []
        try:
            for p in sorted(self.base_dir.iterdir()):
                if p.is_dir() and FOLDER_RE.fullmatch(p.name):
                    out.append(p.name)
        except OSError:
            return []
        return out

    def _safe_file(self, rel_path: str) -> Path | None:
        """우편함 밖으로 나가는 경로(.., 절대경로, 심볼릭 링크) 거부."""
        if not rel_path or rel_path.startswith("/") or "\\" in rel_path:
            return None
        parts = rel_path.split("/")
        if len(parts) != 2:
            return None
        folder, filename = parts
        if not self.valid_folder(folder) or not filename or filename.startswith("."):
            return None
        if ".." in filename or not filename.endswith(".md"):
            return None
        base = self.base_dir
        if base is None:
            return None
        target = (base / folder / filename).resolve()
        try:
            target.relative_to(base.resolve())
        except ValueError:
            return None
        return target

    # ---------------------------------------------------------- git 동기화
    @property
    def git_mode(self) -> str:
        """auto(BRIDGE_GIT_SYNC 미설정) | on(1) | off(0)"""
        flag = _env_bool("BRIDGE_GIT_SYNC")
        if flag is False:
            return "off"
        return "on" if flag is True else "auto"

    def git_info(self) -> dict:
        """우편함의 git 저장소·origin·자동 동기화 상태와 최근 pull/push 결과."""
        base = self.base_dir
        mode = self.git_mode
        git_exe = shutil.which("git")
        is_repo = _has_git_dir(base)
        origin_url = _read_origin_url(base) if is_repo else ""
        has_origin = bool(origin_url)
        if mode == "off":
            active, reason = False, "BRIDGE_GIT_SYNC=0 (환경변수로 끔)"
        elif not self.enabled:
            active, reason = False, "BRIDGE_DIR 미설정 또는 폴더 없음"
        elif not is_repo:
            active, reason = False, "git 저장소 아님 (파일만 사용)"
        elif not has_origin:
            active, reason = False, "origin 리모트 없음"
        elif not git_exe:
            active, reason = False, "git 실행 파일을 찾을 수 없음"
        else:
            active = True
            reason = "자동 (git 저장소 감지)" if mode == "auto" else "BRIDGE_GIT_SYNC=1"
        return {
            "mode": mode,
            "active": active,
            "reason": reason,
            "git_installed": bool(git_exe),
            "git_path": git_exe or "",
            "is_repo": is_repo,
            "has_origin": has_origin,
            "origin": _sanitize_remote(origin_url),
            "interval_s": _git_interval_s(),
            "last_pull": dict(self._last_pull),
            "last_push": dict(self._last_push),
        }

    @property
    def git_sync_active(self) -> bool:
        return bool(self.git_info()["active"])

    def _do_pull_locked(self, base: Path) -> dict:
        """GIT_LOCK을 잡은 상태에서 `git pull --rebase --autostash` 실행."""
        before = _run_git(base, ["rev-parse", "HEAD"], timeout=10)
        had_rebase = _rebase_in_progress(base)
        res = _run_git(base, ["pull", "--rebase", "--autostash"], timeout=GIT_TIMEOUT_S)
        if not res["ok"] and not had_rebase and _rebase_in_progress(base):
            # 충돌로 멈춘 rebase를 남겨 두면 이후 동기화가 계속 실패하므로 되돌린다
            _run_git(base, ["rebase", "--abort"], timeout=10)
        after = _run_git(base, ["rev-parse", "HEAD"], timeout=10) if res["ok"] else {"ok": False, "stdout": ""}
        changed = bool(res["ok"] and before.get("ok") and after.get("ok") and before["stdout"] != after["stdout"])
        stamp = _now_iso()
        if res["ok"]:
            status = "pulled" if changed else "up-to-date"
            err = ""
        else:
            status = "failed"
            err = res["error"]
        self._last_pull = {
            "status": status, "at": stamp, "error": err, "pulled": changed,
            "head": (after["stdout"] or "")[:10],
        }
        return {"status": status, "pulled": changed, "at": stamp, "error": err, "ok": res["ok"]}

    def pull_if_due(self, force: bool = False) -> dict:
        """수신 폴링용: 쿨다운(BRIDGE_GIT_INTERVAL_S)을 지켜 원격 변경을 받아온다.

        실패해도 예외를 던지지 않고 결과 dict만 돌려준다(로컬 스캔은 계속).
        """
        info = self.git_info()
        if not info["active"]:
            return {"status": "disabled", "pulled": False, "reason": info["reason"], "at": _now_iso(), "error": ""}
        now = time.time()
        interval = info["interval_s"]
        if not force and self._last_pull_at and (now - self._last_pull_at) < interval:
            return {"status": "skipped", "pulled": False, "reason": f"쿨다운 ({interval:g}초)",
                    "at": _now_iso(), "error": ""}
        base = self.base_dir
        with GIT_LOCK:
            self._last_pull_at = time.time()
            return self._do_pull_locked(base)

    # ---------------------------------------------------------- 읽기
    def parse_letter(self, path: Path) -> dict:
        raw = path.read_text(encoding="utf-8", errors="replace")
        meta, body = parse_frontmatter(raw)
        return {
            "meta": meta,
            "body": body,
            "id": meta.get("id", ""),
            "from": meta.get("from", ""),
            "to": meta.get("to", ""),
            "subject": meta.get("subject", "") or path.stem,
            "created": meta.get("created", ""),
            "reply_to": meta.get("reply_to", ""),
            "from_session": meta.get("from_session", ""),
            "from_name": meta.get("from_name", ""),
            "to_session": meta.get("to_session", ""),
        }

    def list_incoming(self) -> list[dict]:
        """to-* 폴더의 모든 편지(.md) 목록. (읽기만 하며 파일을 옮기지 않는다)"""
        if not self.enabled:
            return []
        base = self.base_dir
        letters: list[dict] = []
        for folder in self.folders():
            fdir = base / folder
            try:
                entries = sorted(fdir.iterdir(), key=lambda p: p.name)
            except OSError:
                continue
            for p in entries:
                if not p.is_file() or p.name.startswith(".") or p.suffix.lower() != ".md":
                    continue
                try:
                    if p.stat().st_size > MAX_LETTER_BYTES:
                        continue
                    parsed = self.parse_letter(p)
                except OSError:
                    continue
                rel = f"{folder}/{p.name}"
                letters.append({
                    "folder": folder,
                    "filename": p.name,
                    "path": rel,
                    "mtime": p.stat().st_mtime,
                    **{k: parsed[k] for k in ("meta", "body", "id", "from", "to", "subject", "created",
                                              "reply_to", "from_session", "from_name", "to_session")},
                })
        return letters

    # ---------------------------------------------------------- 쓰기
    def send_letter(self, folder: str, from_name: str, to_name: str, subject: str, body: str,
                    reply_to: str = "", task_id: str = "", from_agent_id: str = "") -> dict:
        if not self.enabled:
            return {"ok": False, "error": "우편함(BRIDGE_DIR)이 설정되지 않았어요."}
        if not self.valid_folder(folder):
            return {"ok": False, "error": f"폴더 이름이 올바르지 않아요: {folder} (예: to-claude)"}
        base = self.base_dir
        fdir = base / folder
        try:
            fdir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            return {"ok": False, "error": f"우편함 폴더를 만들지 못했어요: {exc}"}

        now = datetime.now(KST)
        stamp = now.strftime("%Y%m%dT%H%M%S")
        sender = _slug(from_name or "village", 24)
        stem = f"{stamp}-{sender}-{_slug(subject, 36)}"
        filename = f"{stem}.md"
        n = 2
        while (fdir / filename).exists():
            filename = f"{stem}-{n}.md"
            n += 1
        front = [
            "---",
            f"id: {stamp}-{sender}",
            f"from: {from_name or 'village'}",
            f"to: {to_name or ''}",
            f"created: {now.isoformat(timespec='seconds')}",
            f"subject: {subject or ''}",
            f"reply_to: {reply_to or ''}",
            f"task_id: {task_id or ''}",
            f"from_agent_id: {from_agent_id or ''}",
            "---",
            "",
            (body or "").rstrip(),
            "",
        ]
        target = fdir / filename
        try:
            target.write_text("\n".join(front), encoding="utf-8")
        except OSError as exc:
            return {"ok": False, "error": f"편지를 쓰지 못했어요: {exc}"}

        git_note = self._maybe_git(folder, filename, subject, to_name)
        return {
            "ok": True,
            "path": f"{folder}/{filename}",
            "filename": filename,
            "git": git_note.get("status", "none"),
            "git_sync": git_note,
        }

    def _record_push(self, result: dict, rel: str) -> None:
        self._last_push = {
            "status": result.get("status", "none"),
            "at": result.get("at", _now_iso()),
            "error": result.get("error", ""),
            "pushed": bool(result.get("pushed")),
            "file": rel,
        }

    def _sync_letter_locked(self, base: Path, rel: str, to_name: str) -> dict:
        """자동 동기화: pull --rebase --autostash → 방금 쓴 편지만 add/commit → push."""
        stamp = _now_iso()
        result = {"status": "none", "pushed": False, "committed": False, "at": stamp,
                  "error": "", "pull": "", "file": rel}
        pull = self._do_pull_locked(base)
        result["pull"] = pull["status"]
        if not pull["ok"]:
            # pull이 실패해도 로컬 커밋은 남기고 push에서 최종 결과를 기록한다
            result["error"] = pull["error"]

        add = _run_git(base, ["add", "--", rel], timeout=GIT_TIMEOUT_S)
        if not add["ok"]:
            result.update(status="add-failed", error=add["error"] or result["error"])
            self._record_push(result, rel)
            return result

        # 다른 로컬 변경(수정·스테이징된 타 파일)은 건드리지 않도록 편지 경로만 커밋한다
        msg = f"village: letter to {to_name or 'pickle'}"[:120]
        commit = _run_git(base, ["commit", "-m", msg, "--", rel], timeout=GIT_TIMEOUT_S)
        if not commit["ok"]:
            result.update(status="commit-failed", error=commit["error"] or result["error"])
            self._record_push(result, rel)
            return result
        result["committed"] = True

        push = _run_git(base, ["push"], timeout=GIT_TIMEOUT_S)
        if not push["ok"]:
            # 그사이 원격이 앞서갔을 수 있으니 한 번만 rebase 후 재시도
            retry_pull = self._do_pull_locked(base)
            result["pull"] = retry_pull["status"]
            if retry_pull["ok"]:
                push = _run_git(base, ["push"], timeout=GIT_TIMEOUT_S)
        if push["ok"]:
            result.update(status="pushed", pushed=True, error="")
        else:
            result.update(status="push-failed", error=push["error"] or result["error"])
        self._record_push(result, rel)
        return result

    def _legacy_git(self, rel: str, subject: str) -> dict:
        """예전 수동 플래그(BRIDGE_GIT_COMMIT / BRIDGE_GIT_PUSH) — 자동 동기화가 꺼졌을 때만."""
        commit_flag = _env_bool("BRIDGE_GIT_COMMIT") is True
        push_flag = _env_bool("BRIDGE_GIT_PUSH") is True
        empty = {"status": "none", "pushed": False, "committed": False, "at": _now_iso(), "error": ""}
        if not (commit_flag or push_flag):
            return empty
        base = self.base_dir
        out = {"status": "git-error", "pushed": False, "committed": False, "at": _now_iso(), "error": ""}
        with GIT_LOCK:
            add = _run_git(base, ["add", "--", rel], timeout=GIT_TIMEOUT_S)
            if not add["ok"]:
                out.update(status="add-failed", error=add["error"])
                self._record_push(out, rel)
                return out
            folder = rel.split("/", 1)[0]
            fname = rel.rsplit("/", 1)[-1]
            c = _run_git(base, ["commit", "-m", f"village: 편지 {folder}/{subject or fname}"[:120], "--", rel],
                         timeout=GIT_TIMEOUT_S)
            if not c["ok"]:
                out.update(status="commit-failed", error=c["error"])
                self._record_push(out, rel)
                return out
            out["committed"] = True
            if push_flag:
                _run_git(base, ["pull", "--rebase", "--autostash"], timeout=40)
                p = _run_git(base, ["push"], timeout=40)
                if p["ok"]:
                    out.update(status="pushed", pushed=True, error="")
                else:
                    out.update(status="push-failed", error=p["error"])
            else:
                out.update(status="committed", error="")
        self._record_push(out, rel)
        return out

    def _maybe_git(self, folder: str, filename: str, subject: str, to_name: str = "") -> dict:
        empty = {"status": "none", "pushed": False, "committed": False, "at": _now_iso(), "error": ""}
        if not self.enabled:
            return empty
        rel = f"{folder}/{filename}"
        if self.git_sync_active:
            base = self.base_dir
            with GIT_LOCK:
                return self._sync_letter_locked(base, rel, to_name)
        return self._legacy_git(rel, subject)

    def archive(self, rel_path: str) -> dict:
        """처리한 편지를 archive/로 옮긴다."""
        target = self._safe_file(rel_path)
        if target is None or not target.is_file():
            return {"ok": False, "error": "편지 파일을 찾을 수 없어요."}
        base = self.base_dir
        archive_dir = base / "archive"
        try:
            archive_dir.mkdir(exist_ok=True)
            dest = archive_dir / target.name
            if dest.exists():
                stamp = datetime.now(KST).strftime("%Y%m%dT%H%M%S")
                dest = archive_dir / f"{target.stem}-{stamp}{target.suffix}"
            shutil.move(str(target), str(dest))
        except OSError as exc:
            return {"ok": False, "error": f"보관함으로 옮기지 못했어요: {exc}"}
        return {"ok": True, "path": f"archive/{dest.name}"}

    # ---------------------------------------------------------- 상태
    def status(self) -> dict:
        base = self.base_dir
        if not self.enabled:
            return {
                "enabled": False,
                "dir": str(base) if base else "",
                "folders": [],
                "letters": 0,
                "git": self.git_info(),
                "message": "BRIDGE_DIR 미설정 · .env에 pickle-claude-bridge 로컬 경로를 넣으면 우편함이 연결돼요.",
            }
        letters = self.list_incoming()
        info = self.git_info()
        git_msg = f" · 자동 git 동기화 켜짐({info['interval_s']:g}s)" if info["active"] else ""
        return {
            "enabled": True,
            "dir": str(base),
            "folders": self.folders(),
            "letters": len(letters),
            "git": info,
            "message": f"우편함 연결됨 · 폴더 {len(self.folders())}개 · 편지 {len(letters)}통{git_msg}",
        }
