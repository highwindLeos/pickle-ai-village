"""pickle-claude-bridge 우편함 동기화.

우편함 저장소(로컬 클론) 구조:
    to-pickle/   → 피클(촌장)에게 오는 편지
    to-claude/   → Claude Code에게 가는 편지
    to-gemini/   → Gemini에게 가는 편지 (to-<이름>/ 폴더는 자유롭게 추가 가능)
    archive/     → 처리 끝난 편지

- `BRIDGE_DIR` 환경변수에 로컬 클론 경로를 넣으면 활성화된다. 비어 있으면 graceful disabled.
- 이 모듈은 파일만 다룬다. DB 기록·상태 반영은 server.py의 sync_bridge()가 맡는다.
- 기본은 파일만 쓰고 git 작업은 하지 않는다 (BRIDGE_GIT_COMMIT=1 이면 로컬 커밋, BRIDGE_GIT_PUSH=1 이면 push까지).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
FOLDER_RE = re.compile(r"^to-[A-Za-z0-9_\-]{1,32}$")
MAX_LETTER_BYTES = 512 * 1024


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

        git_note = self._maybe_git(folder, filename, subject)
        return {"ok": True, "path": f"{folder}/{filename}", "filename": filename, "git": git_note}

    def _maybe_git(self, folder: str, filename: str, subject: str) -> str:
        commit = (os.environ.get("BRIDGE_GIT_COMMIT") or "0") == "1"
        push = (os.environ.get("BRIDGE_GIT_PUSH") or "0") == "1"
        if not (commit or push) or not self.enabled:
            return "none"
        base = self.base_dir
        rel = f"{folder}/{filename}"

        def run(args: list[str], timeout: int = 20) -> subprocess.CompletedProcess:
            return subprocess.run(["git", "-C", str(base), *args], shell=False, capture_output=True,
                                  text=True, timeout=timeout, env=os.environ.copy())

        try:
            run(["add", rel])
            c = run(["commit", "-m", f"village: 편지 {folder}/{subject or filename}"[:120]])
            if c.returncode != 0:
                return "commit-failed"
            if push:
                run(["pull", "--rebase", "--autostash"], timeout=40)
                p = run(["push"], timeout=40)
                return "pushed" if p.returncode == 0 else "push-failed"
            return "committed"
        except Exception:
            return "git-error"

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
                "message": "BRIDGE_DIR 미설정 · .env에 pickle-claude-bridge 로컬 경로를 넣으면 우편함이 연결돼요.",
            }
        letters = self.list_incoming()
        return {
            "enabled": True,
            "dir": str(base),
            "folders": self.folders(),
            "letters": len(letters),
            "message": f"우편함 연결됨 · 폴더 {len(self.folders())}개 · 편지 {len(letters)}통",
        }
