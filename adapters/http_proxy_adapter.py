"""HTTP 프록시 / 웹훅 어댑터 — 사용자 지정 REST 엔드포인트.

예) 비공식 Naver Bird 로컬 프록시(Birdomation) http://127.0.0.1:8095/v1/chat/completions,
    사내 웹훅, 자체 에이전트 서버 등.
- body_template 안의 {prompt} {title} {agent} {task_id} {instruction} 자리를 실제 값으로 바꿔 보낸다.
- response_path(점 표기, 예: choices.0.message.content 또는 result)로 응답에서 결과 문자열을 꺼낸다.
- 토큰이 필요하면 env_var에 환경변수 이름만 적으면 Bearer 헤더로 붙인다 (값은 저장·노출 안 함).
"""
from __future__ import annotations

import os

import httpx

from .base import AdapterResult, AgentAdapter, compose_prompt, sanitize_error, truncate_output


def _substitute(obj, values: dict):
    if isinstance(obj, str):
        out = obj
        for key, val in values.items():
            out = out.replace("{" + key + "}", str(val))
        return out
    if isinstance(obj, list):
        return [_substitute(v, values) for v in obj]
    if isinstance(obj, dict):
        return {k: _substitute(v, values) for k, v in obj.items()}
    return obj


def _extract(data, path: str):
    if not path:
        return data
    cur = data
    for part in path.split("."):
        if isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except Exception:
                return None
        elif isinstance(cur, dict):
            if part not in cur:
                return None
            cur = cur[part]
        else:
            return None
    return cur


class HttpProxyAdapter(AgentAdapter):
    type_name = "http_proxy"

    def _url(self) -> str:
        return str(self.config.get("url") or "").strip()

    def _headers(self) -> tuple[dict, str]:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        extra = self.config.get("headers")
        if isinstance(extra, dict):
            for k, v in extra.items():
                if isinstance(v, str):
                    headers[str(k)] = v
        env_var = str(self.config.get("env_var") or "").strip()
        secret = ""
        if env_var:
            secret = (os.environ.get(env_var) or "").strip()
            if secret:
                headers["Authorization"] = f"Bearer {secret}"
        return headers, secret

    def run(self, task: dict, context: dict) -> AdapterResult:
        url = self._url()
        if not url.startswith(("http://", "https://")):
            return AdapterResult(status="failed", error="url이 http(s) 주소가 아니에요.")
        method = str(self.config.get("method") or "POST").upper()
        if method not in ("GET", "POST", "PUT", "PATCH"):
            method = "POST"

        env_var = str(self.config.get("env_var") or "").strip()
        if env_var and not (os.environ.get(env_var) or "").strip():
            return AdapterResult(status="failed", error=f"환경변수 {env_var}가 설정되지 않았어요. (.env 확인)")

        headers, secret = self._headers()
        prompt = compose_prompt(task, self.agent)
        values = {
            "prompt": prompt,
            "instruction": task.get("instruction") or "",
            "title": task.get("title") or "",
            "agent": self.agent.get("name", ""),
            "task_id": task.get("id", ""),
        }
        template = self.config.get("body_template")
        if template is None:
            template = {"prompt": "{prompt}", "title": "{title}", "agent": "{agent}"}
        body = _substitute(template, values)

        timeout_s = float(self.config.get("timeout_s") or 90)
        cancel_event = context.get("cancel_event")
        try:
            with httpx.Client(timeout=timeout_s) as client:
                if method == "GET":
                    resp = client.get(url, headers=headers, params={k: str(v) for k, v in body.items()} if isinstance(body, dict) else None)
                else:
                    resp = client.request(method, url, headers=headers, json=body)
        except httpx.HTTPError as exc:
            if cancel_event is not None and cancel_event.is_set():
                return AdapterResult(status="failed", error="사용자가 작업을 취소했어요.", meta={"cancelled": True})
            msg = str(exc)
            if secret:
                msg = msg.replace(secret, "***")
            return AdapterResult(status="failed", error=f"프록시 연결 실패: {sanitize_error(msg)}")

        if resp.status_code >= 400:
            txt = resp.text[:300]
            if secret:
                txt = txt.replace(secret, "***")
            return AdapterResult(status="failed", error=f"프록시 오류 {resp.status_code}: {sanitize_error(txt)}")

        path = str(self.config.get("response_path") or "").strip()
        text = ""
        try:
            data = resp.json()
            picked = _extract(data, path)
            if picked is None:
                return AdapterResult(status="failed", error=f"응답에서 '{path}' 경로를 찾지 못했어요: {sanitize_error(resp.text[:200])}")
            if isinstance(picked, (dict, list)):
                import json

                text = json.dumps(picked, ensure_ascii=False)
            else:
                text = str(picked)
        except Exception:
            # 응답이 JSON이 아니면 본문 텍스트를 그대로 쓴다
            text = resp.text or ""
        return AdapterResult(status="done", output=truncate_output(text.strip() or "(빈 응답)"), meta={"status": resp.status_code})

    def diagnose(self, context: dict) -> dict:
        checks = []
        url = self._url()
        url_ok = url.startswith(("http://", "https://"))
        checks.append({"name": "url", "ok": url_ok, "detail": url or "비어 있음"})
        env_var = str(self.config.get("env_var") or "").strip()
        secret = ""
        if env_var:
            secret = (os.environ.get(env_var) or "").strip()
            checks.append({"name": f"환경변수 {env_var}", "ok": bool(secret),
                           "detail": "설정됨 (값은 표시하지 않음)" if secret else ".env에 아직 없음"})
        reachable = False
        reach_detail = "확인 안 함"
        if url_ok:
            try:
                with httpx.Client(timeout=4.0) as client:
                    r = client.get(url)
                reachable = r.status_code < 500
                reach_detail = f"HTTP {r.status_code}" + (" · 응답 받음" if reachable else " · 서버 오류")
            except httpx.HTTPError as exc:
                msg = str(exc)
                if secret:
                    msg = msg.replace(secret, "***")
                reach_detail = "연결 안 됨: " + sanitize_error(msg, 120)
        checks.append({"name": "연결 확인", "ok": reachable, "detail": reach_detail})
        ok = all(c["ok"] for c in checks)
        summary = ("프록시 연결됨 · " + url) if ok else ("프록시에 닿지 못했어요: " + reach_detail)
        return {"ok": ok, "summary": summary, "checks": checks}
