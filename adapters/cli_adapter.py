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

from .base import (
    AdapterResult,
    AgentAdapter,
    build_usage_record,
    classify_quota_error,
    cli_stem,
    compose_prompt,
    sanitize_error,
    truncate_output,
)


def _hidden_subprocess_kwargs() -> dict:
    """Windows에서 pythonw.exe 실행 시 검은 CMD 콘솔 창이 뜨지 않도록 숨김 옵션을 돌려준다."""
    if os.name != "nt":
        return {}
    kwargs: dict = {
        "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0),
    }
    si_cls = getattr(subprocess, "STARTUPINFO", None)
    if si_cls is not None:
        si = si_cls()
        si.dwFlags |= getattr(subprocess, "STARTF_USESHOWWINDOW", 0)
        si.wShowWindow = getattr(subprocess, "SW_HIDE", 0)
        kwargs["startupinfo"] = si
    return kwargs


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

    def _model(self) -> str:
        return str(self.config.get("model") or "").strip()

    def _inject_model_flag(self, args: list[str], exe: str) -> list[str]:
        """config.model 이 있으면 CLI 종류에 맞는 모델 플래그를 안전하게 끼워 넣는다."""
        model = self._model()
        if not model:
            return args
        stem = cli_stem(exe) or cli_stem(self._command())
        if stem not in ("claude", "codex", "gemini"):
            return args  # 알 수 없는 CLI(예: muse)는 플래그 형식을 모르므로 건드리지 않는다
        if any(str(a) in ("--model", "-m") or str(a).startswith("--model=") for a in args):
            return args  # args에 이미 모델 플래그가 있으면 그대로 둔다
        if stem == "claude":
            return ["--model", model, *args]  # claude --model <m> -p ...
        if stem == "codex":
            if args and args[0] == "exec":
                return [args[0], "-m", model, *args[1:]]  # codex exec -m <m> ...
            return ["-m", model, *args]
        return ["-m", model, *args]  # gemini -m <m> -p ...

    def _build_args(self, prompt: str, resolved: str | None = None) -> tuple[list[str], str | None]:
        cmd = self._command()
        exe = resolved or cmd
        args = _as_args(self.config.get("args"))
        args = self._inject_model_flag(args, exe)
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
        if cwd:
            if not Path(cwd).expanduser().is_dir():
                return AdapterResult(status="failed", error=f"작업 폴더(cwd)가 없어요: {cwd}")
            effective_cwd = os.path.expanduser(cwd)
        else:
            # cwd 미지정 시 프로젝트 전체 파일 목록(200+)이 매번 컨텍스트에 딸려가는 것을 막는다.
            empty_cwd = Path(__file__).resolve().parent.parent / "data" / "cli_cwd"
            empty_cwd.mkdir(parents=True, exist_ok=True)
            effective_cwd = str(empty_cwd)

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
                cwd=effective_cwd,
                env=os.environ.copy(),
                **_hidden_subprocess_kwargs(),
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
            partial = ""
            try:
                out2, err2 = proc.communicate(timeout=3)
                partial = (out2 or "") + (err2 or "")
            except Exception:
                pass
            record = build_usage_record(
                model=self._model(), prompt_text=prompt, completion_text=partial, is_estimated=True,
            )
            return AdapterResult(
                status="failed",
                error=f"CLI가 {int(timeout_s)}초 안에 끝나지 않아 중단했어요. (timeout_s 조정 가능)",
                meta={"timeout": True, "usage_record": record},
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
        model = self._model()
        if proc.returncode == 0:
            output = stdout or stderr or "(출력 없음)"
            # CLI는 공식 잔여 크레딧/토큰 API가 없으므로 글자 수 기반 추정치로 기록한다.
            record = build_usage_record(
                model=model, prompt_text=prompt, completion_text=output if stdout else "", is_estimated=True,
            )
            return AdapterResult(
                status="done",
                output=truncate_output(output),
                meta={"returncode": 0, "model": model, "usage_record": record},
            )
        detail = stderr or stdout or "(출력 없음)"
        quota_error = classify_quota_error(detail)
        record = build_usage_record(
            model=model, prompt_text=prompt, completion_text=stdout, is_estimated=True, quota_error=quota_error,
        )
        return AdapterResult(
            status="failed",
            error=f"CLI가 코드 {proc.returncode}로 끝났어요: {sanitize_error(detail)}",
            output=truncate_output(stdout),
            meta={"returncode": proc.returncode, "model": model, "usage_record": record, "quota_error": quota_error},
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
                    **_hidden_subprocess_kwargs(),
                )
                version = ((out.stdout or out.stderr or "").strip().splitlines() or [""])[0][:80]
            except Exception as exc:
                version = f"버전 확인 실패: {sanitize_error(str(exc), 80)}"
        ok = bool(path)
        model = self._model()
        model_note = f" · 모델 {model}" if model else " · 모델 CLI 기본값"
        summary = (f"CLI 준비됨 · {cmd}" + (f" ({version})" if version else "") + model_note) if ok else f"'{cmd}' CLI가 이 PC에 없어요."
        return {"ok": ok, "summary": summary, "checks": checks, "version": version}
