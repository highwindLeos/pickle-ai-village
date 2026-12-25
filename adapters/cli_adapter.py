"""CLI 어댑터 — 로컬에 설치된 터미널 AI(claude, codex, gemini, muse 등)를 subprocess로 실행.

- shell=False + 리스트 인자만 사용 (명령 주입 방지)
- 프롬프트는 args 템플릿의 `{prompt}` 자리에 들어가거나, 자리가 없으면 stdin으로 전달
- 타임아웃·취소(terminate) 지원
- 비밀값 없음 (CLI 자체의 로그인 세션을 사용)
"""
from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path

from .base import AdapterResult, AgentAdapter, compose_prompt, sanitize_error, truncate_output


def _as_args(raw) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        return [line for line in raw.splitlines() if line.strip()]
    if isinstance(raw, list):
        return [str(a) for a in raw]
    return []


def _resolve_executable(cmd: str) -> str | None:
    """PATH 및 Windows 흔한 설치 경로에서 CLI 실행 파일을 찾는다."""
    found = shutil.which(cmd)
    if found:
        return found
    if os.name == "nt" and not os.path.isabs(cmd):
        base = Path(cmd).stem
        candidates = []
        appdata = os.environ.get("APPDATA")
        local_appdata = os.environ.get("LOCALAPPDATA")
        userprofile = os.environ.get("USERPROFILE")
        if appdata:
            candidates.append(Path(appdata) / "npm" / f"{base}.cmd")
        if userprofile:
            candidates.append(Path(userprofile) / ".local" / "bin" / f"{base}.exe")
            candidates.append(Path(userprofile) / ".npm-global" / f"{base}.cmd")
        if local_appdata:
            candidates.append(Path(local_appdata) / "Programs" / base / f"{base}.exe")
        for cand in candidates:
            if cand.is_file():
                return str(cand)
    return None


class CliAdapter(AgentAdapter):
    type_name = "cli"

    def _command(self) -> str:
        return str(self.config.get("command") or "").strip()

    def _build_args(self, prompt: str, resolved: str | None = None) -> tuple[list[str], str | None]:
        cmd = self._command()
        exe = resolved or cmd
        args = _as_args(self.config.get("args"))
        has_placeholder = any("{prompt}" in a for a in args)
        # Windows .cmd/.bat 래퍼는 줄바꿈·한글·따옴표가 든 인자를 잘라먹거나 깨뜨릴 수 있어 stdin으로 넘긴다.
        is_win_shim = os.name == "nt" and exe.lower().endswith((".cmd", ".bat"))
        if has_placeholder and is_win_shim and any("\n" in prompt or '"' in prompt for _ in [0]):
            stem = Path(exe).stem.lower()
            if stem == "claude":
                return [exe, *[a for a in args if a != "{prompt}"]], prompt
            if stem == "gemini":
                # gemini CLI는 -p 뒤에 인자 값이 필수이므로 빈 문자열을 주고 본문은 stdin으로 넘긴다.
                return [exe, *["" if a == "{prompt}" else a for a in args]], prompt
            if stem == "codex":
                return [exe, *["-" if a == "{prompt}" else a for a in args]], prompt
        if has_placeholder:
            args = [a.replace("{prompt}", prompt) for a in args]
            stdin_text = None
        else:
            stdin_text = prompt
        return [exe, *args], stdin_text

    def run(self, task: dict, context: dict) -> AdapterResult:
        cmd = self._command()
        if not cmd:
            return AdapterResult(status="failed", error="CLI 명령(command)이 설정되지 않았어요.")
        resolved = _resolve_executable(cmd)
        if not resolved:
            return AdapterResult(
                status="failed",
                error=f"'{cmd}' 명령을 찾을 수 없어요. 이 PC에 설치되어 있고 PATH에 있는지 확인해 주세요.",
            )

        prompt = compose_prompt(task, self.agent)
        argv, stdin_text = self._build_args(prompt, resolved=resolved)
        timeout_s = float(self.config.get("timeout_s") or 300)
        cwd = str(self.config.get("cwd") or "").strip() or None
        if cwd and not Path(cwd).expanduser().is_dir():
            return AdapterResult(status="failed", error=f"작업 폴더(cwd)가 없어요: {cwd}")

        cancel_event = context.get("cancel_event")
        register_proc = context.get("register_proc")
        try:
            proc = subprocess.Popen(
                argv,
                shell=False,
                stdin=subprocess.PIPE if stdin_text is not None else subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=os.path.expanduser(cwd) if cwd else None,
                env=os.environ.copy(),
            )
        except OSError as exc:
            return AdapterResult(status="failed", error=f"CLI 실행 실패: {sanitize_error(str(exc))}")

        if register_proc:
            register_proc(proc)

        started = time.monotonic()
        stdout = stderr = ""
        # 취소는 서버가 cancel_event를 세우고 등록된 proc을 terminate() 한다.
        try:
            stdout, stderr = proc.communicate(input=stdin_text, timeout=timeout_s)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.communicate(timeout=3)
            except Exception:
                pass
            return AdapterResult(
                status="failed",
                error=f"CLI가 {int(timeout_s)}초 안에 끝나지 않아 중단했어요. (timeout_s 조정 가능)",
            )
        finally:
            if proc.poll() is None:
                try:
                    proc.kill()
                except Exception:
                    pass
            if register_proc:
                register_proc(None)

        stdout = (stdout or "").strip()
        stderr = (stderr or "").strip()
        if cancel_event is not None and cancel_event.is_set():
            return AdapterResult(status="failed", error="사용자가 작업을 취소했어요.", meta={"cancelled": True})
        if proc.returncode == 0:
            output = stdout or stderr or "(출력 없음)"
            return AdapterResult(status="done", output=truncate_output(output), meta={"returncode": 0})
        detail = stderr or stdout or "(출력 없음)"
        return AdapterResult(
            status="failed",
            error=f"CLI가 코드 {proc.returncode}로 끝났어요: {sanitize_error(detail)}",
            output=truncate_output(stdout),
            meta={"returncode": proc.returncode},
        )

    def diagnose(self, context: dict) -> dict:
        cmd = self._command()
        checks = []
        if not cmd:
            return {"ok": False, "summary": "CLI 명령이 비어 있어요.", "checks": [{"name": "명령", "ok": False, "detail": "command 미설정"}]}
        path = _resolve_executable(cmd)
        checks.append({"name": "설치(PATH)", "ok": bool(path), "detail": path or f"'{cmd}'를 찾을 수 없음"})
        version = ""
        if path:
            try:
                out = subprocess.run(
                    [path, "--version"],
                    shell=False,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=8,
                    env=os.environ.copy(),
                )
                version = ((out.stdout or out.stderr or "").strip().splitlines() or [""])[0][:80]
            except Exception as exc:
                version = f"버전 확인 실패: {sanitize_error(str(exc), 80)}"
        ok = bool(path)
        summary = (f"CLI 준비됨 · {cmd}" + (f" ({version})" if version else "")) if ok else f"'{cmd}' CLI가 이 PC에 없어요."
        return {"ok": ok, "summary": summary, "checks": checks, "version": version}
