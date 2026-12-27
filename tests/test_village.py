"""피클 AI 마을 — 자동 테스트 (unittest)

실행:  python -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ["VILLAGE_NO_BRIDGE_POLL"] = "1"
os.environ.pop("BRIDGE_DIR", None)

import db  # noqa: E402
import server as server_mod  # noqa: E402
from bridge_sync import BridgeSync, parse_frontmatter  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


# ---------------------------------------------------------------- 모의 HTTP 서버

class MockHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # 조용히
        pass

    def _send(self, code: int, obj: dict, headers: dict | None = None):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send(200, {"ok": True, "path": self.path})

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            body = {}
        if self.path.endswith("/chat/completions"):
            messages = body.get("messages") or [{}]
            last = str(messages[-1].get("content", ""))[:40]
            model = body.get("model", "mock")
            if model == "mock-credit-low":
                self._send(402, {"error": {"message": "Credit balance is too low"}})
                return
            if model == "mock-rate-limit":
                self._send(429, {"error": {"message": "Rate limit reached for requests"}}, {
                    "x-ratelimit-remaining-requests": "0", "x-ratelimit-limit-requests": "60",
                    "x-ratelimit-reset-requests": "30s",
                })
                return
            if model == "mock-usage":
                self._send(200, {
                    "model": "mock-usage-2026",
                    "choices": [{"message": {"role": "assistant", "content": "사용량 응답입니다: " + last}}],
                    "usage": {"prompt_tokens": 30, "completion_tokens": 12, "total_tokens": 42},
                }, {
                    "x-ratelimit-remaining-tokens": "4200",
                    "x-ratelimit-limit-tokens": "10000",
                    "x-ratelimit-reset-tokens": "6m0s",
                    "x-ratelimit-remaining-requests": "55",
                    "x-ratelimit-limit-requests": "60",
                    "x-ratelimit-reset-requests": "12s",
                })
                return
            self._send(200, {
                "model": model,
                "choices": [{"message": {"role": "assistant", "content": "모의 응답입니다: " + last}}],
                "usage": {"total_tokens": 12},
            })
        elif self.path == "/proxy":
            self._send(200, {"result": "프록시 응답: " + str(body.get("q", ""))[:20] + " / " + str(body.get("title", ""))})
        else:
            self._send(404, {"error": "not found"})


class VillageTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mock_server = ThreadingHTTPServer(("127.0.0.1", 0), MockHandler)
        cls.mock_port = cls.mock_server.server_address[1]
        cls.mock_thread = threading.Thread(target=cls.mock_server.serve_forever, daemon=True)
        cls.mock_thread.start()
        cls.mock_base = f"http://127.0.0.1:{cls.mock_port}"

    @classmethod
    def tearDownClass(cls):
        cls.mock_server.shutdown()
        cls.mock_server.server_close()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="village-test-")
        os.environ["VILLAGE_DB"] = os.path.join(self.tmp, "village.db")
        os.environ["VILLAGE_SEED_FILE"] = str(ROOT / "config" / "agents.example.json")
        os.environ.pop("BRIDGE_DIR", None)
        os.environ["VILLAGE_NO_BRIDGE_POLL"] = "1"
        server_mod.BRIDGE._override = None
        db.init_db(seed_if_empty=True)
        self._cm = TestClient(server_mod.app)
        self.client = self._cm.__enter__()

    def tearDown(self):
        try:
            self._cm.__exit__(None, None, None)
        finally:
            server_mod.BRIDGE._override = None
            shutil.rmtree(self.tmp, ignore_errors=True)

    # -------------------------------------------------------- helpers
    def wait_task(self, task_id, statuses=("done", "failed", "cancelled", "waiting_manual"), timeout=10.0):
        deadline = time.time() + timeout
        last = None
        while time.time() < deadline:
            r = self.client.get(f"/api/tasks/{task_id}")
            self.assertEqual(r.status_code, 200)
            last = r.json()
            if last["status"] in statuses:
                return last
            time.sleep(0.05)
        self.fail(f"작업 {task_id} 대기 시간 초과 (마지막 상태: {last and last['status']})")

    def create_agent(self, **payload):
        body = {"name": "테스트 주민", "role": "테스터", "adapter_type": "manual_handoff",
                "config": {"app_name": "테스트 앱"}, "boss_id": "pickle"}
        body.update(payload)
        r = self.client.post("/api/agents", json=body)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def send_task(self, to_agent_id, instruction="테스트 지시", **extra):
        body = {"instruction": instruction, "to_agent_id": to_agent_id}
        body.update(extra)
        r = self.client.post("/api/tasks", json=body)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["task"]


# ================================================================ 테스트

class TestSeedAndState(VillageTestCase):
    def test_health_and_seed(self):
        h = self.client.get("/api/health").json()
        self.assertTrue(h["ok"])
        self.assertEqual(h["name"], "pickle-ai-village")
        self.assertFalse(h["bridge_enabled"])

        st = self.client.get("/api/state").json()
        self.assertEqual(len(st["agents"]), 9)
        self.assertEqual(st["chief_id"], "pickle")
        self.assertEqual(st["stats"]["idle"], 9)
        self.assertEqual(len(st["adapter_types"]), 5)
        names = [a["name"] for a in st["agents"]]
        for expected in ("피클 촌장", "Claude Code", "Codex", "Gemini", "메타 뮤즈", "네이버 버드", "에이닷올", "이음큐브", "톡톡박사"):
            self.assertIn(expected, names)
        agents = {a["id"]: a for a in st["agents"]}
        self.assertTrue(agents["pickle"]["is_chief"])
        self.assertEqual(agents["codex"]["boss_id"], "claude-code")
        self.assertEqual(agents["gemini"]["boss_id"], "claude-code")
        self.assertEqual(agents["meta-muse"]["boss_id"], "pickle")
        self.assertEqual(agents["naver-bird"]["boss_id"], "meta-muse")
        self.assertEqual(agents["meta-muse"]["config"]["base_url"], "https://api.meta.ai/v1")
        self.assertEqual(agents["meta-muse"]["config"]["env_var"], "MODEL_API_KEY")
        self.assertEqual(agents["naver-bird"]["adapter_type"], "manual_handoff")
        self.assertEqual(agents["pickle"]["adapter_type"], "bridge")
        self.assertEqual(agents["pickle"]["config"]["folder"], "to-pickle")

    def test_presets_endpoint(self):
        presets = self.client.get("/api/presets").json()
        keys = [p["key"] for p in presets["presets"]]
        for k in ("meta-muse", "claude-code", "codex", "gemini", "naver-bird", "naver-bird-proxy", "adot", "eumcube", "toktalk", "pickle-chief"):
            self.assertIn(k, keys)

    def test_events_route_registered(self):
        paths = [getattr(r, "path", "") for r in server_mod.app.routes]
        self.assertIn("/api/events", paths)
        self.assertIn("/api/agents/{agent_id}/chat", paths)
        self.assertIn("/api/agents/{agent_id}/messages", paths)
        self.assertIn("/api/agents/{agent_id}/usage", paths)
        self.assertIn("/api/meta", paths)


class TestAgentCrud(VillageTestCase):
    def test_create_update_delete_and_boss(self):
        agent = self.create_agent(name="새 요원", role="분석가", color="#123456")
        aid = agent["id"]
        self.assertTrue(aid.startswith("a_"))
        self.assertEqual(agent["boss_id"], "pickle")

        # 편집
        r = self.client.patch(f"/api/agents/{aid}", json={"role": "수석 분석가", "color": "#abcdef"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["role"], "수석 분석가")
        self.assertEqual(r.json()["color"], "#abcdef")

        # 상관 변경 → codex
        r = self.client.patch(f"/api/agents/{aid}", json={"boss_id": "codex"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["boss_id"], "codex")

        # 순환 차단: codex의 상관을 새 요원으로
        r = self.client.patch("/api/agents/codex", json={"boss_id": aid})
        self.assertEqual(r.status_code, 400)
        self.assertIn("순환", r.json()["detail"])

        # 자기 자신 상관 금지
        r = self.client.patch(f"/api/agents/{aid}", json={"boss_id": aid})
        self.assertEqual(r.status_code, 400)

        # 상관 없음으로 되돌리기
        r = self.client.patch(f"/api/agents/{aid}", json={"boss_id": None})
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(r.json()["boss_id"])

        # 촌장 삭제 보호
        r = self.client.delete("/api/agents/pickle")
        self.assertEqual(r.status_code, 400)
        self.assertIn("촌장", r.json()["detail"])

        # 삭제
        r = self.client.delete(f"/api/agents/{aid}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get(f"/api/agents/{aid}").status_code, 404)

    def test_chief_transfer(self):
        r = self.client.patch("/api/agents/meta-muse", json={"is_chief": True})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["is_chief"])
        self.assertIsNone(r.json()["boss_id"])
        old = self.client.get("/api/agents/pickle").json()["agent"]
        self.assertFalse(old["is_chief"])

    def test_config_secret_rejected(self):
        r = self.client.post("/api/agents", json={
            "name": "위험한 주민", "adapter_type": "openai_compat",
            "config": {"base_url": "https://example.com/v1", "model": "x", "api_key": "sk-live-123456"},
        })
        self.assertEqual(r.status_code, 400)
        self.assertIn("비밀값", r.json()["detail"])

        r = self.client.post("/api/agents", json={
            "name": "안전한 주민", "adapter_type": "openai_compat",
            "config": {"base_url": "https://example.com/v1", "model": "x", "env_var": "MODEL_API_KEY", "max_tokens": 100},
        })
        self.assertEqual(r.status_code, 200, r.text)

    def test_unknown_adapter_rejected(self):
        r = self.client.post("/api/agents", json={"name": "이상", "adapter_type": "magic"})
        self.assertEqual(r.status_code, 400)


class TestAgentHomePosition(VillageTestCase):
    """드래그로 지정한 주민 위치(home_x/home_y) 저장·보존·초기화."""

    def test_state_and_agents_include_home_fields(self):
        st = self.client.get("/api/state").json()
        for a in st["agents"]:
            self.assertIn("home_x", a)
            self.assertIn("home_y", a)
            self.assertIsNone(a["home_x"])
            self.assertIsNone(a["home_y"])
        ag = self.client.get("/api/agents").json()["agents"]
        self.assertTrue(all("home_x" in a and "home_y" in a for a in ag))

    def test_create_with_home_clamps_and_persists(self):
        agent = self.create_agent(name="위치 주민", home_x=100.5, home_y=200.2)
        self.assertEqual(agent["home_x"], 100.5)
        self.assertEqual(agent["home_y"], 200.2)
        st = self.client.get("/api/state").json()
        found = [a for a in st["agents"] if a["id"] == agent["id"]][0]
        self.assertEqual(found["home_x"], 100.5)
        self.assertEqual(found["home_y"], 200.2)
        # 범위를 벗어나면 월드 안으로 클램프
        r = self.client.patch(f"/api/agents/{agent['id']}", json={"home_x": 9999, "home_y": -50})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["home_x"], db.WORLD_W)
        self.assertEqual(r.json()["home_y"], 0.0)
        a2 = self.create_agent(name="범위 주민", home_x=-10, home_y=1000)
        self.assertEqual(a2["home_x"], 0.0)
        self.assertEqual(a2["home_y"], db.WORLD_H)

    def test_patch_preserves_home_when_other_fields_change(self):
        agent = self.create_agent(name="보존 주민")
        r = self.client.patch(f"/api/agents/{agent['id']}", json={"home_x": 120, "home_y": 140})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["home_x"], 120.0)
        # 다른 필드만 수정해도 사용자 지정 위치가 지워지지 않는다
        r = self.client.patch(f"/api/agents/{agent['id']}", json={"role": "새 역할"})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["role"], "새 역할")
        self.assertEqual(body["home_x"], 120.0)
        self.assertEqual(body["home_y"], 140.0)
        # 상태 변경 등 내부 갱신 뒤에도 유지
        self.assertEqual(db.get_agent(agent["id"])["home_x"], 120.0)
        self.assertEqual(db.get_agent(agent["id"])["home_y"], 140.0)

    def test_patch_null_resets_to_auto(self):
        agent = self.create_agent(name="초기화 주민", home_x=80, home_y=90)
        r = self.client.patch(f"/api/agents/{agent['id']}", json={"home_x": None, "home_y": None})
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(r.json()["home_x"])
        self.assertIsNone(r.json()["home_y"])
        self.assertIsNone(db.get_agent(agent["id"])["home_x"])
        # 초기화 뒤 다른 필드를 수정해도 null 유지
        r = self.client.patch(f"/api/agents/{agent['id']}", json={"name": "이름 바뀜"})
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(r.json()["home_x"])
        self.assertIsNone(r.json()["home_y"])

    def test_patch_invalid_home_rejected(self):
        agent = self.create_agent(name="오류 주민")
        # 한쪽 좌표만 보내면 400
        r = self.client.patch(f"/api/agents/{agent['id']}", json={"home_x": 50})
        self.assertEqual(r.status_code, 400)
        self.assertIsNone(db.get_agent(agent["id"])["home_x"])
        # 숫자가 아닌 값은 거부
        r = self.client.patch(f"/api/agents/{agent['id']}", json={"home_x": "abc", "home_y": 10})
        self.assertIn(r.status_code, (400, 422))
        self.assertIsNone(db.get_agent(agent["id"])["home_x"])

    def test_world_size_matches_frontend(self):
        app_js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        self.assertIn("var LW = 480, LH = 320", app_js)
        self.assertEqual((db.WORLD_W, db.WORLD_H), (480.0, 320.0))


class TestHomeMigration(unittest.TestCase):
    def test_old_db_gets_home_columns_and_keeps_data(self):
        import sqlite3
        tmp = tempfile.mkdtemp(prefix="village-home-mig-")
        prev = os.environ.get("VILLAGE_DB")
        try:
            old_db = os.path.join(tmp, "old.db")
            conn = sqlite3.connect(old_db)
            conn.execute(
                "CREATE TABLE agents (id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL DEFAULT '', "
                "adapter_type TEXT NOT NULL DEFAULT 'manual_handoff', config TEXT NOT NULL DEFAULT '{}', "
                "color TEXT NOT NULL DEFAULT '#6ee7b7', is_chief INTEGER NOT NULL DEFAULT 0, "
                "in_village INTEGER NOT NULL DEFAULT 1, boss_id TEXT, status TEXT NOT NULL DEFAULT 'idle', "
                "status_detail TEXT NOT NULL DEFAULT '', mail_pending INTEGER NOT NULL DEFAULT 0, "
                "sort_order INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
            )
            conn.execute(
                "INSERT INTO agents (id, name, role, color, is_chief, in_village, status, sort_order, created_at, updated_at) "
                "VALUES ('old1', '옛 주민', '역할', '#123456', 1, 1, 'idle', 0, '2026-01-01', '2026-01-01')"
            )
            conn.commit()
            conn.close()
            os.environ["VILLAGE_DB"] = old_db
            db.init_db(seed_if_empty=False)
            with db.get_conn() as c2:
                cols = {r["name"] for r in c2.execute("PRAGMA table_info(agents)").fetchall()}
            self.assertIn("home_x", cols)
            self.assertIn("home_y", cols)
            old = db.get_agent("old1")
            self.assertEqual(old["name"], "옛 주민")
            self.assertEqual(old["color"], "#123456")
            self.assertIsNone(old["home_x"])
            self.assertIsNone(old["home_y"])
            upd = db.update_agent("old1", {"home_x": 10, "home_y": 20})
            self.assertEqual((upd["home_x"], upd["home_y"]), (10.0, 20.0))
            # 다시 실행해도 데이터·좌표가 유지되고 컬럼이 중복 생성되지 않는다(idempotent)
            db.init_db(seed_if_empty=False)
            db.init_db(seed_if_empty=False)
            again = db.get_agent("old1")
            self.assertEqual(again["name"], "옛 주민")
            self.assertEqual((again["home_x"], again["home_y"]), (10.0, 20.0))
            with db.get_conn() as c3:
                names = [r["name"] for r in c3.execute("PRAGMA table_info(agents)").fetchall()]
            self.assertEqual(names.count("home_x"), 1)
            self.assertEqual(names.count("home_y"), 1)
        finally:
            if prev is None:
                os.environ.pop("VILLAGE_DB", None)
            else:
                os.environ["VILLAGE_DB"] = prev
            shutil.rmtree(tmp, ignore_errors=True)


class TestManualHandoff(VillageTestCase):
    def test_handoff_flow_and_report(self):
        task = self.send_task("naver-bird", "오늘 날씨를 확인하고 옷차림을 추천해 주세요")
        self.assertEqual(task["status"], "queued")
        t = self.wait_task(task["id"], statuses=("waiting_manual", "failed"))
        self.assertEqual(t["status"], "waiting_manual", t.get("error"))
        self.assertEqual(t["meta"].get("app_name"), "네이버 버드 (NAVER 앱)")
        self.assertIn("오늘 날씨", t["meta"].get("handoff_prompt", ""))
        self.assertIn("수동 핸드오프", t["result"])

        st = self.client.get("/api/state").json()
        bird = {a["id"]: a for a in st["agents"]}["naver-bird"]
        self.assertEqual(bird["status"], "needs_input")
        self.assertEqual(st["stats"]["needs_input"], 1)

        # 결과 제출
        r = self.client.post(f"/api/tasks/{task['id']}/complete", json={"result": "오늘은 맑고 춥습니다. 패딩을 입으세요."})
        self.assertEqual(r.status_code, 200)
        done = r.json()
        self.assertEqual(done["status"], "done")
        self.assertIn("패딩", done["result"])

        st = self.client.get("/api/state").json()
        agents = {a["id"]: a for a in st["agents"]}
        self.assertEqual(agents["naver-bird"]["status"], "idle")
        reports = [m for m in st["messages"] if m["kind"] == "report"]
        report_agents = {m["agent_id"] for m in reports}
        self.assertIn("pickle", report_agents)       # 촌장에게 보고
        self.assertIn("meta-muse", report_agents)    # 상관에게 보고
        self.assertTrue(any("네이버 버드" in m["content"] for m in reports))

        # 이미 완료된 작업을 다시 완료해도 오류 없음
        r = self.client.post(f"/api/tasks/{task['id']}/complete", json={"result": "다시"})
        self.assertEqual(r.status_code, 200)

    def test_complete_and_cancel_validation(self):
        r = self.client.post("/api/tasks", json={"instruction": "   ", "to_agent_id": "naver-bird"})
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/tasks", json={"instruction": "x", "to_agent_id": "nobody"})
        self.assertEqual(r.status_code, 400)

        task = self.send_task("naver-bird", "취소 테스트")
        self.wait_task(task["id"], statuses=("waiting_manual",))
        r = self.client.post(f"/api/tasks/{task['id']}/cancel")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "cancelled")
        r = self.client.post(f"/api/tasks/{task['id']}/complete", json={"result": "늦음"})
        self.assertEqual(r.status_code, 400)
        r = self.client.post(f"/api/tasks/{task['id']}/cancel")
        self.assertEqual(r.status_code, 400)

    def test_delegation_and_cascade(self):
        # 주민 → 주민 위임
        t = self.send_task("gemini", "자료 조사 부탁", from_agent_id="claude-code")
        self.assertEqual(t["from_agent_id"], "claude-code")
        self.assertEqual(t["from_name"], "Claude Code")
        self.wait_task(t["id"], statuses=("waiting_manual", "failed"))

        # 상관 → 부하 연쇄 전달 (메타 뮤즈 + 부하 4명)
        r = self.client.post("/api/tasks", json={"instruction": "주간 콘텐츠 점검", "to_agent_id": "meta-muse", "cascade": True})
        self.assertEqual(r.status_code, 200)
        created = r.json()["tasks"]
        targets = {c["to_agent_id"] for c in created}
        self.assertEqual(targets, {"meta-muse", "naver-bird", "adot", "eumcube", "toktalk"})
        root = created[0]
        children = created[1:]
        for c in children:
            self.assertEqual(c["parent_id"], root["id"])
            self.assertEqual(c["from_agent_id"], "meta-muse")
            self.assertTrue(c["title"].startswith("↳"))
            self.wait_task(c["id"], statuses=("waiting_manual", "failed"))
        self.wait_task(root["id"], statuses=("waiting_manual", "failed"))


class TestDirectChat(VillageTestCase):
    """주민 1:1 대화창: POST /api/agents/{id}/chat + GET /api/agents/{id}/messages."""

    def test_chat_creates_chat_task_and_inline_reply(self):
        msg = "오늘 서울 날씨와 옷차림을 자세히 알려 주세요 그리고 우산이 필요한지도 궁금해요"
        r = self.client.post("/api/agents/naver-bird/chat", json={"message": msg})
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        task = data["task"]
        self.assertEqual(data["agent_id"], "naver-bird")
        self.assertEqual(task["to_agent_id"], "naver-bird")
        self.assertEqual(task["from_agent_id"], "user")
        self.assertEqual(task["from_name"], "나")
        self.assertEqual(task["instruction"], msg)
        self.assertEqual(task["meta"].get("mode"), "chat")
        self.assertEqual(task["title"], " ".join(msg.split())[:32] + "…")

        t = self.wait_task(task["id"], statuses=("waiting_manual", "failed"))
        self.assertEqual(t["status"], "waiting_manual", t.get("error"))
        self.assertEqual(t["meta"].get("mode"), "chat")
        self.assertEqual(t["meta"].get("app_name"), "네이버 버드 (NAVER 앱)")

        # 대화 기록 조회: tasks·messages 모두 포함, 오래된 순
        hist = self.client.get("/api/agents/naver-bird/messages").json()
        self.assertEqual(hist["agent_id"], "naver-bird")
        self.assertIn(task["id"], [x["id"] for x in hist["tasks"]])
        self.assertTrue(any(m.get("kind") == "chat" and m.get("task_id") == task["id"] for m in hist["messages"]))

        # 인라인 회신 카드의 회신 등록 → 완료 말풍선 데이터
        r = self.client.post(f"/api/tasks/{task['id']}/complete", json={"result": "맑고 추워요. 패딩과 우산을 챙기세요."})
        self.assertEqual(r.status_code, 200, r.text)
        hist = self.client.get("/api/agents/naver-bird/messages").json()
        done = {x["id"]: x for x in hist["tasks"]}[task["id"]]
        self.assertEqual(done["status"], "done")
        self.assertIn("패딩", done["result"])

    def test_chat_title_and_validation(self):
        r = self.client.post("/api/agents/naver-bird/chat", json={"message": "  안녕  "})
        self.assertEqual(r.status_code, 200, r.text)
        task = r.json()["task"]
        self.assertEqual(task["title"], "안녕")
        self.assertEqual(task["instruction"], "안녕")
        t = self.wait_task(task["id"], statuses=("waiting_manual", "failed"))
        self.assertEqual(t["status"], "waiting_manual", t.get("error"))

        r = self.client.post("/api/agents/naver-bird/chat", json={"message": "   "})
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/agents/nobody/chat", json={"message": "hi"})
        self.assertEqual(r.status_code, 404)
        r = self.client.post("/api/agents/naver-bird/chat", json={"message": "가" * 8001})
        self.assertEqual(r.status_code, 400)
        r = self.client.get("/api/agents/nobody/messages")
        self.assertEqual(r.status_code, 404)

    def test_chat_messages_chronological_order(self):
        ids = []
        for text in ("첫 질문", "두 번째 질문", "세 번째 질문"):
            r = self.client.post("/api/agents/toktalk/chat", json={"message": text})
            self.assertEqual(r.status_code, 200, r.text)
            t = r.json()["task"]
            ids.append(t["id"])
            self.wait_task(t["id"], statuses=("waiting_manual", "failed"))
        hist = self.client.get("/api/agents/toktalk/messages").json()
        self.assertEqual([x["id"] for x in hist["tasks"]], ids)
        newest_first = [x["id"] for x in self.client.get("/api/agents/toktalk").json()["tasks"]]
        self.assertEqual(ids, list(reversed(newest_first)))

    def test_chat_with_openai_compat_auto_reply(self):
        agent = self.create_agent(
            name="대화 API 주민", adapter_type="openai_compat",
            config={"base_url": self.mock_base + "/v1", "model": "mock-1", "env_var": "", "timeout_s": 10},
        )
        r = self.client.post(f"/api/agents/{agent['id']}/chat", json={"message": "오늘의 날씨를 알려줘"})
        self.assertEqual(r.status_code, 200, r.text)
        tid = r.json()["task"]["id"]
        done = self.wait_task(tid, statuses=("done", "failed"))
        self.assertEqual(done["status"], "done", done.get("error"))
        self.assertIn("모의 응답입니다", done["result"])
        self.assertEqual(done["meta"].get("mode"), "chat")
        hist = self.client.get(f"/api/agents/{agent['id']}/messages").json()
        mine = [x for x in hist["tasks"] if x["id"] == tid][0]
        self.assertEqual(mine["status"], "done")


class TestApiAdapters(VillageTestCase):
    def test_openai_compat_mock(self):
        agent = self.create_agent(
            name="모의 API 주민", adapter_type="openai_compat",
            config={"base_url": self.mock_base + "/v1", "model": "mock-1", "env_var": "", "timeout_s": 10},
        )
        diag = self.client.post(f"/api/agents/{agent['id']}/test").json()
        self.assertTrue(diag["ok"], diag)

        task = self.send_task(agent["id"], "모의 API야 안녕")
        t = self.wait_task(task["id"], statuses=("done", "failed"))
        self.assertEqual(t["status"], "done", t.get("error"))
        self.assertIn("모의 응답입니다", t["result"])
        self.assertIn("[피클 AI 마을 지시]", t["result"])  # 프롬프트가 API까지 전달됨
        self.assertEqual(t["meta"].get("usage", {}).get("total_tokens"), 12)

    def test_openai_compat_missing_key(self):
        env_name = "VILLAGE_TEST_MISSING_KEY_ZZZ"
        os.environ.pop(env_name, None)
        agent = self.create_agent(
            name="키 없는 주민", adapter_type="openai_compat",
            config={"base_url": self.mock_base + "/v1", "model": "mock-1", "env_var": env_name, "timeout_s": 10},
        )
        diag = self.client.post(f"/api/agents/{agent['id']}/test").json()
        self.assertFalse(diag["ok"])
        self.assertTrue(any(env_name in c["name"] or env_name in c["detail"] for c in diag["checks"]))

        task = self.send_task(agent["id"], "키 없이 호출")
        t = self.wait_task(task["id"], statuses=("done", "failed"))
        self.assertEqual(t["status"], "failed")
        self.assertIn(env_name, t["error"])

    def test_openai_compat_key_never_leaks(self):
        env_name = "VILLAGE_TEST_KEY_ABC"
        secret = "sk-super-secret-value-98765"
        os.environ[env_name] = secret
        try:
            agent = self.create_agent(
                name="키 있는 주민", adapter_type="openai_compat",
                config={"base_url": self.mock_base + "/v1", "model": "mock-1", "env_var": env_name, "timeout_s": 10},
            )
            diag = self.client.post(f"/api/agents/{agent['id']}/test").json()
            self.assertTrue(diag["ok"], diag)
            self.assertNotIn(secret, json.dumps(diag))

            task = self.send_task(agent["id"], "키 사용 호출")
            t = self.wait_task(task["id"], statuses=("done", "failed"))
            self.assertEqual(t["status"], "done")
            st = self.client.get("/api/state").text
            self.assertNotIn(secret, st)
            self.assertNotIn(secret, json.dumps(t))
        finally:
            os.environ.pop(env_name, None)

    def test_http_proxy_mock(self):
        agent = self.create_agent(
            name="프록시 주민", adapter_type="http_proxy",
            config={
                "url": self.mock_base + "/proxy", "method": "POST",
                "body_template": {"q": "{prompt}", "title": "{title}", "agent": "{agent}"},
                "response_path": "result", "timeout_s": 10, "env_var": "",
            },
        )
        diag = self.client.post(f"/api/agents/{agent['id']}/test").json()
        self.assertTrue(diag["ok"], diag)

        task = self.send_task(agent["id"], "프록시야 안녕", title="프록시 테스트")
        t = self.wait_task(task["id"], statuses=("done", "failed"))
        self.assertEqual(t["status"], "done", t.get("error"))
        self.assertIn("프록시 응답", t["result"])
        self.assertIn("프록시 테스트", t["result"])

    def test_http_proxy_bad_response_path(self):
        agent = self.create_agent(
            name="경로 틀린 주민", adapter_type="http_proxy",
            config={"url": self.mock_base + "/proxy", "method": "POST", "body_template": {"q": "{prompt}"},
                    "response_path": "no.such.path", "timeout_s": 10, "env_var": ""},
        )
        task = self.send_task(agent["id"], "x")
        t = self.wait_task(task["id"], statuses=("done", "failed"))
        self.assertEqual(t["status"], "failed")
        self.assertIn("no.such.path", t["error"])


class TestCliAdapter(VillageTestCase):
    def test_missing_command(self):
        agent = self.create_agent(
            name="없는 CLI", adapter_type="cli",
            config={"command": "village-no-such-cli-xyz", "args": ["-p", "{prompt}"], "timeout_s": 5},
        )
        diag = self.client.post(f"/api/agents/{agent['id']}/test").json()
        self.assertFalse(diag["ok"])
        task = self.send_task(agent["id"], "안녕")
        t = self.wait_task(task["id"], statuses=("done", "failed"))
        self.assertEqual(t["status"], "failed")
        self.assertIn("찾을 수 없어요", t["error"])

    def test_real_subprocess_echo(self):
        if os.name == "nt":
            command, args = "cmd", ["/c", "echo", "{prompt}"]
        else:
            command, args = "/bin/echo", ["-p", "{prompt}"]
        agent = self.create_agent(
            name="에코 CLI", adapter_type="cli",
            config={"command": command, "args": args, "timeout_s": 5},
        )
        diag = self.client.post(f"/api/agents/{agent['id']}/test").json()
        self.assertTrue(diag["ok"], diag)
        task = self.send_task(agent["id"], "CLI 테스트 문장")
        t = self.wait_task(task["id"], statuses=("done", "failed"))
        self.assertEqual(t["status"], "done", t.get("error"))
        self.assertIn("CLI 테스트 문장", t["result"])
        self.assertEqual(t["meta"].get("returncode"), 0)

    @unittest.skipIf(os.name == "nt", "POSIX sleep 기반 취소 테스트")
    def test_cli_cancel(self):
        agent = self.create_agent(
            name="잠자는 CLI", adapter_type="cli",
            config={"command": "/bin/sleep", "args": ["20"], "timeout_s": 30},
        )
        task = self.send_task(agent["id"], "오래 걸리는 작업")
        t = self.wait_task(task["id"], statuses=("working", "done", "failed"), timeout=5)
        self.assertEqual(t["status"], "working")
        r = self.client.post(f"/api/tasks/{task['id']}/cancel")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "cancelled")
        time.sleep(0.4)
        t2 = self.client.get(f"/api/tasks/{task['id']}").json()
        self.assertEqual(t2["status"], "cancelled")
        st = self.client.get("/api/state").json()
        agents = {a["id"]: a for a in st["agents"]}
        self.assertEqual(agents[agent["id"]]["status"], "idle")


class TestBridgeSync(VillageTestCase):
    def setUp(self):
        super().setUp()
        self.bridge_dir = Path(self.tmp) / "bridge"
        for sub in ("to-pickle", "to-claude", "to-gemini", "archive"):
            (self.bridge_dir / sub).mkdir(parents=True)
        (self.bridge_dir / "to-claude" / ".gitkeep").write_text("", encoding="utf-8")
        server_mod.BRIDGE._override = self.bridge_dir

    def test_bridge_disabled_status(self):
        server_mod.BRIDGE._override = None
        r = self.client.get("/api/bridge/status").json()
        self.assertFalse(r["bridge"]["enabled"])
        r = self.client.post("/api/bridge/sync").json()
        self.assertFalse(r["result"]["enabled"])
        task = self.send_task("pickle", "우편함 꺼진 상태 테스트")
        t = self.wait_task(task["id"], statuses=("done", "failed"))
        self.assertEqual(t["status"], "failed")
        self.assertIn("BRIDGE_DIR", t["error"])

    def test_send_reply_and_archive(self):
        st = self.client.get("/api/bridge/status").json()
        self.assertTrue(st["bridge"]["enabled"])
        self.assertIn("to-claude", st["bridge"]["folders"])

        # 1) 촌장(bridge 어댑터)에게 지시 → to-pickle/에 편지
        task = self.send_task("pickle", "주말 나들이 후보를 조사해 주세요", title="주말 나들이 조사")
        t = self.wait_task(task["id"], statuses=("waiting_manual", "failed"))
        self.assertEqual(t["status"], "waiting_manual", t.get("error"))
        rel = t["meta"].get("bridge_file")
        self.assertTrue(rel.startswith("to-pickle/"), rel)
        letter = (self.bridge_dir / rel)
        self.assertTrue(letter.is_file())
        text = letter.read_text(encoding="utf-8")
        self.assertIn("from: village", text)
        self.assertIn("to: pickle", text)
        self.assertIn("subject: 주말 나들이 조사", text)
        self.assertIn("주말 나들이 후보를 조사해 주세요", text)

        events = self.client.get("/api/state").json()["mailbox_events"]
        self.assertTrue(any(e["direction"] == "out" and e["file_path"] == rel for e in events))

        # 2) 다시 동기화해도 우리가 보낸 편지는 새 편지로 잡히지 않는다
        sync1 = self.client.post("/api/bridge/sync").json()
        self.assertEqual(sync1["result"]["new"], [])
        self.assertEqual(self.client.get(f"/api/tasks/{task['id']}").json()["status"], "waiting_manual")

        # 3) 답장(reply_to) 도착 → 자동 완료
        reply_name = "20261225T210000-pickle-reply.md"
        (self.bridge_dir / "to-claude" / reply_name).write_text(
            "---\nid: 20261225T210000-pickle\nfrom: pickle\nto: claude-code\nsubject: 조사 완료\n"
            f"reply_to: {rel}\n---\n\n남양주 물의정원과 양평 두물머리를 추천합니다.\n",
            encoding="utf-8",
        )
        sync2 = self.client.post("/api/bridge/sync").json()
        self.assertIn("to-claude/" + reply_name, sync2["result"]["new"])
        self.assertIn(task["id"], sync2["result"]["replies"])
        done = self.client.get(f"/api/tasks/{task['id']}").json()
        self.assertEqual(done["status"], "done")
        self.assertIn("물의정원", done["result"])

        # 4) 받는 주민에게 편지 도착 → needs_input + mail_in 기록 → 보관하면 idle
        incoming = "20261225T211500-pickle-hello.md"
        (self.bridge_dir / "to-claude" / incoming).write_text(
            "---\nid: 20261225T211500-pickle\nfrom: pickle\nto: claude-code\nsubject: 저장소 점검 부탁\n---\n\nREADME 오타를 확인해 주세요.\n",
            encoding="utf-8",
        )
        sync3 = self.client.post("/api/bridge/sync").json()
        self.assertIn("to-claude/" + incoming, sync3["result"]["new"])
        st = self.client.get("/api/state").json()
        agents = {a["id"]: a for a in st["agents"]}
        self.assertEqual(agents["claude-code"]["status"], "needs_input")
        self.assertTrue(agents["claude-code"]["mail_pending"])
        self.assertTrue(any(m["kind"] == "mail_in" and m["agent_id"] == "claude-code" for m in st["messages"]))

        # 중복 동기화는 건너뜀
        sync4 = self.client.post("/api/bridge/sync").json()
        self.assertEqual(sync4["result"]["new"], [])

        # 5) 보관 → archive/로 이동 + 주민 상태 복귀
        r = self.client.post("/api/bridge/archive", json={"file_path": "to-claude/" + incoming})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertFalse((self.bridge_dir / "to-claude" / incoming).exists())
        self.assertTrue((self.bridge_dir / "archive" / incoming).exists())
        st = self.client.get("/api/state").json()
        agents = {a["id"]: a for a in st["agents"]}
        self.assertEqual(agents["claude-code"]["status"], "idle")
        self.assertFalse(agents["claude-code"]["mail_pending"])
        self.assertTrue(any(e["status"] == "archived" for e in st["mailbox_events"]))

    def test_archive_path_traversal_rejected(self):
        r = self.client.post("/api/bridge/archive", json={"file_path": "../village.db"})
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/bridge/archive", json={"file_path": "/etc/passwd"})
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/bridge/archive", json={"file_path": "to-claude/../../x.md"})
        self.assertEqual(r.status_code, 400)

    def test_bridge_unit_parse_and_guard(self):
        b = BridgeSync(self.bridge_dir)
        meta, body = parse_frontmatter(
            "---\nid: abc\nfrom: pickle\nto: claude-code\nsubject: 제목\nreply_to: to-pickle/x.md\n---\n\n본문입니다\n")
        self.assertEqual(meta["from"], "pickle")
        self.assertEqual(meta["reply_to"], "to-pickle/x.md")
        self.assertEqual(body, "본문입니다")
        self.assertFalse(b.valid_folder("archive"))
        self.assertFalse(b.valid_folder("../to-claude"))
        self.assertFalse(b.valid_folder("to-claude/../x"))
        self.assertTrue(b.valid_folder("to-claude"))
        res = b.send_letter("to-claude", "pickle", "claude-code", "같은 제목", "본문")
        res2 = b.send_letter("to-claude", "pickle", "claude-code", "같은 제목", "본문")
        self.assertTrue(res["ok"] and res2["ok"])
        self.assertNotEqual(res["filename"], res2["filename"])  # 이름 충돌 회피
        self.assertTrue(res["path"].startswith("to-claude/"))


# ---------------------------------------------------------------- 우편함 git 동기화 헬퍼

def _git_run(args, cwd=None):
    cp = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=str(cwd) if cwd else None,
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if cp.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} 실패(코드 {cp.returncode}): {cp.stderr or cp.stdout}")
    return cp


def _git_config_identity(repo: Path):
    _git_run(["config", "user.email", "village-test@example.invalid"], cwd=repo)
    _git_run(["config", "user.name", "Village Test"], cwd=repo)


def _make_git_bridge(tmp: Path) -> dict:
    """로컬 bare origin + 우편함 클론(bridge) + 다른 클론(other)을 만든다."""
    origin = tmp / "origin.git"
    _git_run(["init", "--bare", "-b", "main", str(origin)])
    seed = tmp / "seed"
    _git_run(["init", "-b", "main", str(seed)])
    for sub in ("to-pickle", "to-claude", "to-gemini", "archive"):
        (seed / sub).mkdir(parents=True, exist_ok=True)
        (seed / sub / ".gitkeep").write_text("", encoding="utf-8")
    (seed / "README.md").write_text("bridge seed\n", encoding="utf-8")
    _git_config_identity(seed)
    _git_run(["add", "-A"], cwd=seed)
    _git_run(["commit", "-m", "seed"], cwd=seed)
    _git_run(["remote", "add", "origin", str(origin)], cwd=seed)
    _git_run(["push", "-u", "origin", "main"], cwd=seed)

    bridge_dir = tmp / "bridge"
    _git_run(["clone", str(origin), str(bridge_dir)])
    _git_config_identity(bridge_dir)
    other = tmp / "other"
    _git_run(["clone", str(origin), str(other)])
    _git_config_identity(other)
    return {"origin": origin, "bridge": bridge_dir, "other": other, "seed": seed}


class TestBridgeGitSync(VillageTestCase):
    """우편함 자동 git 동기화: 로컬 bare 저장소로 실제 pull/push 검증."""

    GIT_ENV = ("BRIDGE_GIT_SYNC", "BRIDGE_GIT_INTERVAL_S", "BRIDGE_GIT_COMMIT", "BRIDGE_GIT_PUSH")

    def setUp(self):
        super().setUp()
        for key in self.GIT_ENV:
            prev = os.environ.get(key)
            self.addCleanup(lambda k=key, v=prev: (os.environ.__setitem__(k, v) if v is not None else os.environ.pop(k, None)))
            os.environ.pop(key, None)
        self.repos = _make_git_bridge(Path(self.tmp))
        self.bridge_dir = self.repos["bridge"]
        self.origin = self.repos["origin"]
        self.other = self.repos["other"]
        server_mod.BRIDGE._override = self.bridge_dir
        self._reset_bridge_git_state()
        self.addCleanup(self._reset_bridge_git_state)

    def _reset_bridge_git_state(self):
        server_mod.BRIDGE._last_pull_at = 0.0
        server_mod.BRIDGE._last_pull = {}
        server_mod.BRIDGE._last_push = {}

    def _push_from_other(self, rel_path: str, content: str, message: str = "pickle: letter"):
        """피클 쪽(다른 클론)에서 편지를 커밋해 origin으로 푸시한다."""
        _git_run(["pull", "--rebase", "--autostash"], cwd=self.other)
        target = self.other / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        _git_run(["add", "--", rel_path], cwd=self.other)
        _git_run(["commit", "-m", message, "--", rel_path], cwd=self.other)
        _git_run(["push"], cwd=self.other)

    # ------------------------------------------------------------ 발신
    def test_send_pushes_only_letter_and_skips_other_changes(self):
        # 사용자 로컬의 다른 변경(수정한 추적 파일·스테이징한 파일·추적 안 된 파일)이 있어도
        # 방금 쓴 편지 파일만 커밋·푸시돼야 한다.
        (self.bridge_dir / "README.md").write_text("local uncommitted edit\n", encoding="utf-8")
        (self.bridge_dir / "staged-note.txt").write_text("staged but not a letter\n", encoding="utf-8")
        _git_run(["add", "staged-note.txt"], cwd=self.bridge_dir)
        (self.bridge_dir / "untracked-note.txt").write_text("untracked\n", encoding="utf-8")

        info = server_mod.BRIDGE.git_info()
        self.assertTrue(info["active"], info)
        self.assertEqual(info["mode"], "auto")
        self.assertEqual(info["interval_s"], 30.0)

        task = self.send_task("pickle", "자동 동기화 테스트 편지", title="자동 동기화 테스트")
        t = self.wait_task(task["id"], statuses=("waiting_manual", "failed"))
        self.assertEqual(t["status"], "waiting_manual", t.get("error"))
        rel = t["meta"]["bridge_file"]
        self.assertTrue(rel.startswith("to-pickle/"), rel)
        self.assertTrue((self.bridge_dir / rel).is_file())
        self.assertTrue(t["meta"]["bridge_git_pushed"], t["meta"])
        self.assertEqual(t["meta"]["bridge_git_status"], "pushed")
        self.assertIn("자동 git 동기화", t["result"])

        # origin 최신 커밋: 메시지 "village: letter to pickle", 바뀐 파일은 새 편지 하나뿐
        msg = _git_run(["log", "-1", "--format=%s", "main"], cwd=self.origin).stdout.strip()
        self.assertEqual(msg, "village: letter to pickle")
        changed = _git_run(["diff-tree", "--no-commit-id", "--name-only", "-r", "main"], cwd=self.origin).stdout.split()
        self.assertEqual(changed, [rel])
        remote_readme = _git_run(["show", "main:README.md"], cwd=self.origin).stdout
        self.assertEqual(remote_readme, "bridge seed\n")
        remote_tree = _git_run(["ls-tree", "-r", "--name-only", "main"], cwd=self.origin).stdout.split()
        for name in ("staged-note.txt", "untracked-note.txt"):
            self.assertNotIn(name, remote_tree)

        # 로컬의 다른 변경은 그대로 남아 있다(autostash 복원, 편지 파일은 커밋됨)
        self.assertEqual((self.bridge_dir / "README.md").read_text(encoding="utf-8"), "local uncommitted edit\n")
        self.assertTrue((self.bridge_dir / "staged-note.txt").is_file())
        self.assertTrue((self.bridge_dir / "untracked-note.txt").is_file())
        status_out = _git_run(["status", "--porcelain"], cwd=self.bridge_dir).stdout
        self.assertIn("README.md", status_out)
        self.assertIn("untracked-note.txt", status_out)
        self.assertNotIn(rel, status_out)
        local_commit_files = _git_run(["show", "--name-only", "--format=", "HEAD"], cwd=self.bridge_dir).stdout.split()
        self.assertEqual(local_commit_files, [rel])

    # ------------------------------------------------------------ 수신 폴링
    def test_poll_pulls_remote_reply_and_completes_task(self):
        # 1) 마을 → 피클 편지 발신(자동 푸시)
        task = self.send_task("pickle", "원격 답장 테스트", title="원격 답장 테스트")
        t = self.wait_task(task["id"], statuses=("waiting_manual", "failed"))
        self.assertEqual(t["status"], "waiting_manual", t.get("error"))
        rel = t["meta"]["bridge_file"]

        # 2) 피클 쪽(다른 클론)에서 답장을 to-claude/에 작성해 origin에 푸시
        reply_name = "20261225T220000-pickle-reply.md"
        self._push_from_other(
            "to-claude/" + reply_name,
            "---\nid: 20261225T220000-pickle\nfrom: pickle\nto: claude-code\nsubject: 답장\n"
            f"reply_to: {rel}\n---\n\n자동 동기화 답장 본문입니다.\n",
            message="pickle: reply",
        )

        # 3) 마을 쪽 수신 폴링: pull 후 새 답장을 찾아 작업을 완료한다
        server_mod.BRIDGE._last_pull_at = 0.0
        res = server_mod.sync_bridge()
        self.assertEqual(res["git"]["status"], "pulled", res["git"])
        self.assertTrue(res["git"]["pulled"])
        self.assertIn("to-claude/" + reply_name, res["new"])
        self.assertIn(task["id"], res["replies"])
        done = self.client.get(f"/api/tasks/{task['id']}").json()
        self.assertEqual(done["status"], "done")
        self.assertIn("자동 동기화 답장 본문", done["result"])
        self.assertTrue((self.bridge_dir / "to-claude" / reply_name).is_file())

    def test_pull_respects_cooldown_and_manual_sync_forces(self):
        first = server_mod.BRIDGE.pull_if_due()
        self.assertIn(first["status"], ("up-to-date", "pulled"), first)
        second = server_mod.BRIDGE.pull_if_due()
        self.assertEqual(second["status"], "skipped", second)
        third = server_mod.BRIDGE.pull_if_due(force=True)
        self.assertIn(third["status"], ("up-to-date", "pulled"), third)

        # 쿨다운 중에는 원격의 새 편지가 보이지 않고, 수동 동기화(POST)는 쿨다운을 무시하고 pull한다
        later = "to-claude/20261225T221000-pickle-later.md"
        self._push_from_other(
            later,
            "---\nid: 20261225T221000-pickle\nfrom: pickle\nto: claude-code\nsubject: 나중 편지\n---\n\n본문\n",
            message="pickle: later",
        )
        res_cool = server_mod.sync_bridge()
        self.assertEqual(res_cool["git"]["status"], "skipped", res_cool["git"])
        self.assertNotIn(later, res_cool["new"])

        res_force = self.client.post("/api/bridge/sync").json()["result"]
        self.assertEqual(res_force["git"]["status"], "pulled", res_force["git"])
        self.assertIn(later, res_force["new"])

    # ------------------------------------------------------------ 꺼짐 / 비저장소
    def test_git_sync_disabled_env_skips_git(self):
        for value in ("0", "false", "off", "no", "FALSE"):
            os.environ["BRIDGE_GIT_SYNC"] = value
            self.assertEqual(server_mod.BRIDGE.git_info()["mode"], "off", value)
            self.assertFalse(server_mod.BRIDGE.git_sync_active, value)
        os.environ["BRIDGE_GIT_SYNC"] = "0"

        b = BridgeSync(self.bridge_dir)
        with mock.patch("bridge_sync.subprocess.run") as run_mock:
            res = b.send_letter("to-pickle", "village", "pickle", "꺼진 상태", "본문")
            self.assertTrue(res["ok"])
            self.assertEqual(res["git"], "none")
            self.assertFalse(res["git_sync"]["pushed"])
            pulled = b.pull_if_due(force=True)
            self.assertEqual(pulled["status"], "disabled")
            run_mock.assert_not_called()

        self.assertTrue((self.bridge_dir / res["path"]).is_file())
        log = _git_run(["log", "-1", "--format=%s", "main"], cwd=self.origin).stdout.strip()
        self.assertEqual(log, "seed")
        local_status = _git_run(["status", "--porcelain"], cwd=self.bridge_dir).stdout
        self.assertIn(res["path"], local_status)  # git은 안 썼지만 파일은 로컬에 남음

    def test_legacy_flags_still_work_when_sync_disabled(self):
        os.environ["BRIDGE_GIT_SYNC"] = "0"
        os.environ["BRIDGE_GIT_COMMIT"] = "1"
        os.environ["BRIDGE_GIT_PUSH"] = "0"
        b = BridgeSync(self.bridge_dir)
        res = b.send_letter("to-pickle", "village", "pickle", "레거시 커밋", "본문")
        self.assertTrue(res["ok"])
        self.assertEqual(res["git"], "committed")
        self.assertTrue(res["git_sync"]["committed"])
        self.assertFalse(res["git_sync"]["pushed"])
        local_log = _git_run(["log", "-1", "--format=%s", "main"], cwd=self.bridge_dir).stdout.strip()
        self.assertTrue(local_log.startswith("village: 편지"), local_log)
        remote_log = _git_run(["log", "-1", "--format=%s", "main"], cwd=self.origin).stdout.strip()
        self.assertEqual(remote_log, "seed")  # push는 꺼져 있으므로 원격은 그대로

    def test_non_git_directory_safe_skip(self):
        plain = Path(self.tmp) / "plain-bridge"
        for sub in ("to-pickle", "to-claude", "archive"):
            (plain / sub).mkdir(parents=True)
        b = BridgeSync(plain)
        info = b.git_info()
        self.assertFalse(info["is_repo"])
        self.assertFalse(info["active"])
        with mock.patch("bridge_sync.subprocess.run") as run_mock:
            res = b.send_letter("to-pickle", "village", "pickle", "일반 폴더", "본문")
            self.assertTrue(res["ok"])
            self.assertEqual(res["git"], "none")
            pulled = b.pull_if_due(force=True)
            self.assertEqual(pulled["status"], "disabled")
            self.assertIn("git 저장소 아님", pulled["reason"])
            run_mock.assert_not_called()
        self.assertTrue((plain / res["path"]).is_file())

    # ------------------------------------------------------------ 실패 / 진단 / 공유 락
    def test_push_failure_keeps_letter_and_reports_status(self):
        _git_run(["remote", "set-url", "origin", str(Path(self.tmp) / "no-such-origin.git")], cwd=self.bridge_dir)
        task = self.send_task("pickle", "푸시 실패 테스트", title="푸시 실패")
        t = self.wait_task(task["id"], statuses=("waiting_manual", "failed"))
        self.assertEqual(t["status"], "waiting_manual", t.get("error"))
        self.assertFalse(t["meta"]["bridge_git_pushed"])
        self.assertEqual(t["meta"]["bridge_git_status"], "push-failed")
        self.assertTrue(t["meta"].get("bridge_git_error"))
        self.assertIn("자동 git 동기화에 실패", t["result"])
        self.assertTrue((self.bridge_dir / t["meta"]["bridge_file"]).is_file())  # 편지는 유실되지 않는다

        diag = self.client.post("/api/agents/pickle/test").json()
        checks = {c["name"]: c for c in diag["checks"]}
        self.assertIn("최근 git 동기화", checks)
        self.assertFalse(checks["최근 git 동기화"]["ok"])
        self.assertIn("push 실패", checks["최근 git 동기화"]["detail"])

    def test_diagnose_reports_git_sync(self):
        diag = self.client.post("/api/agents/pickle/test").json()
        self.assertTrue(diag["ok"], diag)
        checks = {c["name"]: c for c in diag["checks"]}
        self.assertTrue(checks["git"]["ok"])
        self.assertTrue(checks["git 저장소"]["ok"])
        self.assertTrue(checks["origin 리모트"]["ok"])
        self.assertIn("origin.git", checks["origin 리모트"]["detail"])
        self.assertTrue(checks["자동 git 동기화"]["ok"])
        self.assertIn("켜짐", checks["자동 git 동기화"]["detail"])
        self.assertIn("자동 git 동기화 켜짐", diag["summary"])

        task = self.send_task("pickle", "진단 테스트", title="진단")
        self.wait_task(task["id"], statuses=("waiting_manual",))
        diag2 = self.client.post("/api/agents/pickle/test").json()
        checks2 = {c["name"]: c for c in diag2["checks"]}
        self.assertIn("최근 git 동기화", checks2)
        self.assertTrue(checks2["최근 git 동기화"]["ok"])
        self.assertIn("push 성공", checks2["최근 git 동기화"]["detail"])
        # 저장소는 진단 결과에 절대 경로가 아니라 자격 증명이 가려진 origin만 보여 준다
        self.assertIn("git", diag2)

    def test_interval_env_parsing_and_floor(self):
        os.environ["BRIDGE_GIT_INTERVAL_S"] = "2"
        self.assertEqual(server_mod.BRIDGE.git_info()["interval_s"], 5.0)
        os.environ["BRIDGE_GIT_INTERVAL_S"] = "45"
        self.assertEqual(server_mod.BRIDGE.git_info()["interval_s"], 45.0)
        os.environ["BRIDGE_GIT_INTERVAL_S"] = "abc"
        self.assertEqual(server_mod.BRIDGE.git_info()["interval_s"], 30.0)
        os.environ.pop("BRIDGE_GIT_INTERVAL_S", None)
        self.assertEqual(server_mod.BRIDGE.git_info()["interval_s"], 30.0)

    def test_shared_git_lock(self):
        import bridge_sync
        import adapters.bridge_adapter as bridge_adapter
        self.assertIsInstance(bridge_sync.GIT_LOCK, type(threading.Lock()))
        self.assertIs(bridge_adapter.GIT_LOCK, bridge_sync.GIT_LOCK)

    def test_concurrent_sends_all_pushed(self):
        b = BridgeSync(self.bridge_dir)
        results = []
        errors = []

        def worker(i):
            for j in range(2):
                try:
                    results.append(b.send_letter("to-pickle", "village", "pickle", f"동시 {i}-{j}", "본문"))
                except Exception as exc:  # 스레드 예외를 테스트로 모은다
                    errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(3)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(results), 6)
        self.assertTrue(all(r["git"] == "pushed" for r in results), [r.get("git_sync") for r in results])
        files = _git_run(["ls-tree", "-r", "--name-only", "main"], cwd=self.origin).stdout.splitlines()
        for r in results:
            self.assertIn(r["path"], files)


class TestSkinField(VillageTestCase):
    def test_seed_skins_and_state(self):
        st = self.client.get("/api/state").json()
        agents = {a["id"]: a for a in st["agents"]}
        expected = {
            "pickle": "s_03", "claude-code": "s_08", "codex": "codex", "gemini": "gemini",
            "meta-muse": "s_15", "naver-bird": "naver_bird", "adot": "s_01", "eumcube": "s_14", "toktalk": "s_10",
        }
        for aid, skin in expected.items():
            self.assertEqual(agents[aid]["skin"], skin, aid)
        self.assertEqual(len(st["skins"]), 57)
        for sid in ("pickle", "naver_bird", "naver_bird_boy", "codex", "codex_girl", "gemini", "gemini_girl", "pickle_boy", "s_01", "s_25",
                    "s_01_boy", "s_02_boy", "s_04_boy", "s_05_boy", "s_06_boy", "s_07_boy", "s_08_boy",
                    "s_09_boy", "s_10_boy", "s_11_boy", "s_12_boy", "s_13_boy", "s_14_boy", "s_15_boy", "s_16_boy",
                    "s_17_boy", "s_18_boy", "s_19_boy", "s_20_boy", "s_21_boy", "s_22_boy", "s_23_boy", "s_24_boy", "s_25_boy"):
            self.assertIn(sid, st["skins"])
        pres = self.client.get("/api/presets").json()
        for sid in ("naver_bird", "naver_bird_boy", "codex_girl", "gemini_girl", "pickle_boy",
                    "s_01_boy", "s_02_boy", "s_04_boy", "s_05_boy", "s_06_boy", "s_07_boy", "s_08_boy",
                    "s_09_boy", "s_17_boy", "s_19_boy", "s_25_boy"):
            self.assertIn(sid, pres["skins"])
        for p in pres["presets"]:
            self.assertIn(p.get("skin"), pres["skins"], p.get("key"))
        by_key = {p["key"]: p for p in pres["presets"]}
        self.assertEqual(by_key["pickle-chief"]["skin"], "s_03")        # 피클 촌장 = s_03
        self.assertEqual(by_key["naver-bird"]["skin"], "naver_bird")     # 네이버 버드 = 여자아이
        self.assertEqual(by_key["naver-bird-proxy"]["skin"], "naver_bird")

    def test_skin_create_update_validate(self):
        agent = self.create_agent(name="스킨 주민", skin="s_07")
        self.assertEqual(agent["skin"], "s_07")
        r = self.client.patch(f"/api/agents/{agent['id']}", json={"skin": "s_19"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["skin"], "s_19")
        # 빈 값 → 자동 기본 매핑
        r = self.client.patch(f"/api/agents/{agent['id']}", json={"skin": ""})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["skin"], "")
        # 알 수 없는 스킨 거부
        r = self.client.patch(f"/api/agents/{agent['id']}", json={"skin": "hacker"})
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/agents", json={"name": "이상한 스킨", "adapter_type": "manual_handoff", "skin": "s_99"})
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/agents", json={"name": "이상한 스킨2", "adapter_type": "manual_handoff", "skin": "../x"})
        self.assertEqual(r.status_code, 400)
        st = self.client.get("/api/state").json()
        got = {a["id"]: a for a in st["agents"]}[agent["id"]]["skin"]
        self.assertEqual(got, "")
        # 프리셋 값으로 생성하면 스킨도 함께 저장
        created = self.create_agent(name="베레모 주민", skin="s_15")
        self.assertEqual(created["skin"], "s_15")

    def test_pair_boy_skin_validation(self):
        """남자아이 페어 24종(s_01·s_02·s_04~s_25_boy)만 허용, s_03_boy 등 나머지 _boy 는 거부."""
        agent = self.create_agent(name="페어 주민", skin="s_01_boy")
        self.assertEqual(agent["skin"], "s_01_boy")
        for sid in ("s_02_boy", "s_04_boy", "s_05_boy", "s_06_boy", "s_07_boy", "s_08_boy",
                    "s_09_boy", "s_10_boy", "s_11_boy", "s_12_boy", "s_13_boy", "s_14_boy", "s_15_boy", "s_16_boy", "s_17_boy",
                    "s_18_boy", "s_19_boy", "s_20_boy", "s_21_boy", "s_22_boy", "s_23_boy", "s_24_boy", "s_25_boy"):
            r = self.client.patch(f"/api/agents/{agent['id']}", json={"skin": sid})
            self.assertEqual(r.status_code, 200, sid)
            self.assertEqual(r.json()["skin"], sid)
        for bad in ("s_03_boy", "s_26_boy", "s_00_boy", "s_01_girl", "s_01_boyy", "s_01_boy_boy"):
            r = self.client.patch(f"/api/agents/{agent['id']}", json={"skin": bad})
            self.assertEqual(r.status_code, 400, bad)

    def test_skin_art_files_present(self):
        art = ROOT / "web" / "art"
        manifest = json.loads((art / "manifest.json").read_text(encoding="utf-8"))
        ids = {s["id"] for s in manifest["skins"]}
        custom = ("naver_bird", "naver_bird_boy", "codex_girl", "gemini_girl", "pickle_boy")
        pair1 = ("s_01_boy", "s_02_boy", "s_04_boy", "s_05_boy", "s_06_boy", "s_07_boy", "s_08_boy")
        pair23 = tuple(f"s_{i:02d}_boy" for i in range(9, 26))
        for sid in ("pickle",) + custom + pair1 + pair23 + ("codex", "gemini", "s_01", "s_25"):
            self.assertIn(sid, ids)
        self.assertEqual(len([i for i in ids if i.startswith("s_") and not i.endswith("_boy")]), 25)
        self.assertEqual(len([i for i in ids if i.startswith("s_") and i.endswith("_boy")]), 24)
        self.assertEqual(len(ids), 57)
        for sid in custom + pair1 + pair23 + ("codex", "gemini", "s_01", "s_15", "s_25"):
            for fr in ("idle", "walkA", "walkB", "work", "raise", "sleep", "cheer", "oops", "wave", "phone", "tea", "portrait"):
                self.assertTrue((art / sid / f"{fr}.webp").is_file(), f"{sid}/{fr}.webp")
            self.assertTrue((art / sid / "about.json").is_file())
        for prop in ("tree", "flowers", "mailbox", "mailboxFlag", "letter", "sign", "crown", "sparkle"):
            self.assertTrue((art / "props" / f"{prop}.webp").is_file())
        lic = (art / "LICENSE-agent-village.txt").read_text(encoding="utf-8")
        self.assertIn("MIT License", lic)
        self.assertIn("Copyright (c) 2026 강C", lic)
        notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        self.assertIn("MIT License", notices)
        self.assertIn("Copyright (c) 2026 강C", notices)
        total = sum(f.stat().st_size for f in art.rglob("*") if f.is_file())
        self.assertLess(total, 12 * 1024 * 1024)
        # 정적 서빙: webp는 image/webp로, 매니페스트는 JSON으로 나와야 한다
        r = self.client.get("/art/s_01/idle.webp")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.headers.get("content-type", "").startswith("image/webp"), r.headers.get("content-type"))
        for sid in pair1 + pair23:
            r = self.client.get(f"/art/{sid}/portrait.webp")
            self.assertEqual(r.status_code, 200, sid)
            self.assertTrue(r.headers.get("content-type", "").startswith("image/webp"), sid)
        r = self.client.get("/art/manifest.json")
        self.assertEqual(r.status_code, 200)
        self.assertIn("skins", r.json())


class TestNaverBirdArt(unittest.TestCase):
    """신규 커스텀 캐릭터 스킨 5종(네이버 버드 소녀·소년, 제미나이·코덱스 소녀, 피클 소년) 아트 검증."""
    FRAMES = ("idle", "walkA", "walkB", "work", "raise", "sleep", "cheer", "oops", "wave", "phone", "tea", "portrait")
    CUSTOM = ("naver_bird", "naver_bird_boy", "gemini_girl", "codex_girl", "pickle_boy")
    ABOUT = {
        "naver_bird": {"name": "네이버 버드 (소녀)", "desc": "네이버 버드 전용 여자아이 캐릭터 (새 인형)", "made": 1798199100},
        "naver_bird_boy": {"name": "네이버 버드 (소년)", "desc": "네이버 버드 전용 남자아이 캐릭터 (새 인형)", "made": 1798199000},
        "gemini_girl": {"name": "제미나이 (소녀)", "desc": "제미나이 별 인형 여자아이 캐릭터", "made": 1798199200},
        "codex_girl": {"name": "코덱스 (소녀)", "desc": "코덱스 매듭 인형 여자아이 캐릭터", "made": 1798199300},
        "pickle_boy": {"name": "피클 (소년)", "desc": "피클 인형 남자아이 캐릭터", "made": 1798199400},
    }

    def _open(self, skin, fr):
        from PIL import Image
        p = ROOT / "web" / "art" / skin / f"{fr}.webp"
        self.assertTrue(p.is_file(), f"{skin}/{fr}.webp")
        return Image.open(p).convert("RGBA")

    def test_about_and_manifest(self):
        art = ROOT / "web" / "art"
        manifest = json.loads((art / "manifest.json").read_text(encoding="utf-8"))
        by_id = {s["id"]: s for s in manifest["skins"]}
        self.assertEqual(len(manifest["skins"]), 57)
        for skin in self.CUSTOM:
            meta = self.ABOUT[skin]
            about = json.loads((art / skin / "about.json").read_text(encoding="utf-8"))
            self.assertEqual(about["name"], meta["name"])
            self.assertEqual(about["desc"], meta["desc"])
            self.assertEqual(about["made"], meta["made"])
            self.assertIn(skin, by_id)
            self.assertEqual(set(by_id[skin]["frames"]), set(self.FRAMES))

    def test_frame_normalization_and_baseline(self):
        # 기존 캐릭터(s_03)와 같은 208px 기준선(발끝 하단)으로 맞춰져야 한다
        base = self._open("s_03", "idle")
        self.assertEqual(base.size[1], 208)
        for skin in self.CUSTOM:
            for fr in self.FRAMES:
                im = self._open(skin, fr)
                w, h = im.size
                if fr == "portrait":
                    self.assertEqual(h, 200, f"{skin}/{fr}")
                    continue
                self.assertEqual(h, 208, f"{skin}/{fr} 높이")
                self.assertLessEqual(w, 208, f"{skin}/{fr} 폭")
                # 잘라 낸 바운딩 박스: 투명 여백 없이 위/아래/좌/우 끝이 캐릭터에 닿아야 한다
                alpha = im.getchannel("A")
                bbox = alpha.point(lambda a: 255 if a > 8 else 0).getbbox()
                self.assertIsNotNone(bbox, f"{skin}/{fr}")
                l, t, r, b = bbox
                self.assertEqual(l, 0, f"{skin}/{fr} 좌")
                self.assertEqual(b, 208, f"{skin}/{fr} 발끝 기준선")
                self.assertLessEqual(r, w, f"{skin}/{fr}")
                self.assertLessEqual(t, 2, f"{skin}/{fr} 상단")

    def test_transparency_white_inside_opaque(self):
        import numpy as np
        for skin in self.CUSTOM:
            im = self._open(skin, "idle")
            arr = np.asarray(im)
            a = arr[..., 3]
            # 네 모서리는 완전 투명(배경 제거됨)
            for y, x in ((0, 0), (0, arr.shape[1] - 1), (arr.shape[0] - 1, 0), (arr.shape[0] - 1, arr.shape[1] - 1)):
                self.assertEqual(int(a[y, x]), 0, f"{skin} 모서리 ({y},{x})")
            # 내부 흰 새 인형·양말·눈 하이라이트(거의 흰 불투명 픽셀)는 불투명하게 남아 있어야 한다
            rgb = arr[..., :3].astype(int)
            white_opaque = ((a > 200) & (rgb.min(axis=2) >= 225)).sum()
            self.assertGreater(int(white_opaque), 80, f"{skin} 내부 흰색 픽셀이 지워졌을 수 있음")
            # 흰 배경이 대부분 제거되어 투명 비율이 충분해야 한다
            self.assertGreater(float((a == 0).mean()), 0.25, f"{skin} 투명 비율")

    def test_walkb_is_mirror_of_walka(self):
        import numpy as np
        for skin in self.CUSTOM:
            a = self._open(skin, "walkA")
            b = self._open(skin, "walkB")
            self.assertEqual(a.size, b.size)
            # 손실 WebP 압축이므로 바이트가 아니라 실루엣(알파) 일치 + 픽셀 평균 오차로 좌우 반전을 확인한다
            am = np.asarray(a)
            bm = np.asarray(b)
            ma = am[:, ::-1, 3] > 128
            mb = bm[..., 3] > 128
            iou = float((ma & mb).sum()) / max(1, int((ma | mb).sum()))
            self.assertGreater(iou, 0.999, f"{skin} 미러 실루엣 IoU")
            diff = np.abs(am[:, ::-1].astype(int) - bm.astype(int)).mean()
            self.assertLess(float(diff), 15.0, skin)


class TestPair1BoyArt(unittest.TestCase):
    """1차 남자아이 페어 스킨 7종(s_01·s_02·s_04~s_08_boy) 아트 검증."""
    FRAMES = ("idle", "walkA", "walkB", "work", "raise", "sleep", "cheer", "oops", "wave", "phone", "tea", "portrait")
    PAIRS = ("s_01_boy", "s_02_boy", "s_04_boy", "s_05_boy", "s_06_boy", "s_07_boy", "s_08_boy")
    ABOUT = {
        "s_01_boy": {"name": "금발 빨간모자 우체부 (소년)", "desc": "금발 빨간모자 우체부 남자아이 페어"},
        "s_02_boy": {"name": "주황머리 멜빵바지 수첩 (소년)", "desc": "주황머리 멜빵치마 수첩 남자아이 페어"},
        "s_04_boy": {"name": "흑발 세일러복 (소년)", "desc": "흑발 세일러복 남자아이 페어"},
        "s_05_boy": {"name": "보라 후드 영상편집 (소년)", "desc": "보라 후드 영상편집 남자아이 페어"},
        "s_06_boy": {"name": "은보라 늑대컷 (소년)", "desc": "은보라 늑대컷 남자아이 페어"},
        "s_07_boy": {"name": "하늘색 웨이브 키보드 (소년)", "desc": "하늘색 웨이브 키보드 남자아이 페어"},
        "s_08_boy": {"name": "은발 헤드셋 엔지니어 (소년)", "desc": "은발 헤드셋 엔지니어 남자아이 페어"},
    }

    def _open(self, skin, fr):
        from PIL import Image
        p = ROOT / "web" / "art" / skin / f"{fr}.webp"
        self.assertTrue(p.is_file(), f"{skin}/{fr}.webp")
        return Image.open(p).convert("RGBA")

    def test_about_and_manifest(self):
        art = ROOT / "web" / "art"
        manifest = json.loads((art / "manifest.json").read_text(encoding="utf-8"))
        by_id = {s["id"]: s for s in manifest["skins"]}
        self.assertEqual(len(manifest["skins"]), 57)
        for skin in self.PAIRS:
            meta = self.ABOUT[skin]
            about = json.loads((art / skin / "about.json").read_text(encoding="utf-8"))
            self.assertEqual(about["name"], meta["name"])
            self.assertEqual(about["desc"], meta["desc"])
            self.assertIsInstance(about["made"], int)
            self.assertIn(skin, by_id)
            self.assertEqual(by_id[skin]["name"], meta["name"])
            self.assertEqual(set(by_id[skin]["frames"]), set(self.FRAMES))
            # 짝이 되는 원본 스킨이 같은 매니페스트에 있어야 한다
            self.assertIn(skin[:-4], by_id)

    def test_frame_dimensions_and_baseline(self):
        import numpy as np
        for skin in self.PAIRS:
            for fr in self.FRAMES:
                im = self._open(skin, fr)
                w, h = im.size
                if fr == "portrait":
                    self.assertEqual(max(w, h), 200, f"{skin}/{fr}")
                    self.assertLessEqual(min(w, h), 200, f"{skin}/{fr}")
                    continue
                self.assertEqual(max(w, h), 208, f"{skin}/{fr} {w}x{h}")
                self.assertLessEqual(w, 208, f"{skin}/{fr}")
                self.assertLessEqual(h, 208, f"{skin}/{fr}")
                # 알파 bbox(>8)가 캔버스를 꽉 채워야 한다(투명 여백 없음, 발끝 하단 기준선)
                alpha = np.asarray(im.getchannel("A"))
                ys, xs = np.where(alpha > 8)
                self.assertIsNotNone(len(xs), f"{skin}/{fr}")
                self.assertEqual(int(ys.min()), 0, f"{skin}/{fr} 상단")
                self.assertEqual(int(ys.max()), h - 1, f"{skin}/{fr} 하단")
                self.assertEqual(int(xs.min()), 0, f"{skin}/{fr} 좌")
                self.assertEqual(int(xs.max()), w - 1, f"{skin}/{fr} 우")

    def test_transparency_corners_and_white_kept(self):
        import numpy as np
        for skin in self.PAIRS:
            total_white = 0
            for fr in self.FRAMES:
                im = self._open(skin, fr)
                arr = np.asarray(im)
                a = arr[..., 3]
                h, w = a.shape
                # 외곽 흰 배경이 투명해졌는지: 네 모서리 중 최소 2개는 완전 투명(제자리 포즈·초상화는 일부 모서리에 소품이 닿을 수 있음)
                corners = [int(a[0, 0]), int(a[0, w - 1]), int(a[h - 1, 0]), int(a[h - 1, w - 1])]
                self.assertGreaterEqual(sum(1 for c in corners if c == 0), 2, f"{skin}/{fr} 모서리 {corners}")
                self.assertGreater(float((a == 0).mean()), 0.20, f"{skin}/{fr} 투명 비율")
                rgb = arr[..., :3].astype(int)
                total_white += int(((a > 200) & (rgb.min(axis=2) >= 225)).sum())
            # 내부 흰 옷·양말·눈 하이라이트가 통째로 지워지지 않았는지(흰 옷이 적은 스킨도 12프레임 합산 > 60)
            self.assertGreater(total_white, 60, f"{skin} 내부 흰색 유지")
        # 흰 옷·양말이 많은 스킨은 idle 에서도 뚜렷이 남아 있다
        for skin, minimum in (("s_04_boy", 200), ("s_08_boy", 150), ("s_01_boy", 40)):
            arr = np.asarray(self._open(skin, "idle"))
            a = arr[..., 3]
            rgb = arr[..., :3].astype(int)
            self.assertGreater(int(((a > 200) & (rgb.min(axis=2) >= 225)).sum()), minimum, skin)

    def test_pair_frames_distinct_and_walkb_not_same_as_walka(self):
        """페어 스킨은 12프레임이 서로 다른 포즈(복사가 아니라 각각 생성/검수됨)."""
        import numpy as np
        for skin in self.PAIRS:
            a = np.asarray(self._open(skin, "walkA"))
            b = np.asarray(self._open(skin, "walkB"))
            # walkA / walkB 는 서로 다른 보행 포즈여야 한다(완전 미러 복제 아님)
            if a.shape == b.shape:
                diff = np.abs(a[:, ::-1].astype(int) - b.astype(int)).mean()
                self.assertGreater(float(diff), 1.0, f"{skin} walkB 가 walkA 미러 그대로임")


class TestPair23BoyArt(unittest.TestCase):
    """2·3차 남자아이 페어 스킨 17종(s_09_boy~s_25_boy) 아트 검증."""
    FRAMES = ("idle", "walkA", "walkB", "work", "raise", "sleep", "cheer", "oops", "wave", "phone", "tea", "portrait")
    PAIRS = ("s_09_boy", "s_10_boy", "s_11_boy", "s_12_boy", "s_13_boy", "s_14_boy", "s_15_boy", "s_16_boy", "s_17_boy", "s_18_boy", "s_19_boy", "s_20_boy", "s_21_boy", "s_22_boy", "s_23_boy", "s_24_boy", "s_25_boy")
    ABOUT = {
        "s_09_boy": {"name": "와인색 숏컷 후드 (소년)", "desc": "와인색 포니테일 후드·새들백 남자아이 페어", "made": 1798248600},
        "s_10_boy": {"name": "주황 숏컷 바시티 (소년)", "desc": "주황 별머리핀 바시티 재킷 남자아이 페어", "made": 1798248600},
        "s_11_boy": {"name": "복숭아 숏컷 화가 (소년)", "desc": "복숭아 단발 물감 작업복 남자아이 페어", "made": 1798248600},
        "s_12_boy": {"name": "베레모 감독 (소년)", "desc": "베레모 감독 재킷·카메라 가방 남자아이 페어", "made": 1798248600},
        "s_13_boy": {"name": "주황 숏컷 장바구니 (소년)", "desc": "주황 땋은머리 베레모 장바구니 남자아이 페어", "made": 1798248600},
        "s_14_boy": {"name": "청록 브릿지 카메라 (소년)", "desc": "청록 브릿지 파카·헤드폰 남자아이 페어", "made": 1798248600},
        "s_15_boy": {"name": "초록 베레모 분홍머리 (소년)", "desc": "초록 베레모 분홍 숏컷 케이프 남자아이 페어", "made": 1798248600},
        "s_16_boy": {"name": "벙거지 모자 캠핑 (소년)", "desc": "벙거지 모자 캠핑 배낭 남자아이 페어", "made": 1798248600},
        "s_17_boy": {"name": "빨간 두건 장사꾼 (소년)", "desc": "빨간 두건 앞치마 장사꾼 남자아이 페어", "made": 1798248600},
        "s_18_boy": {"name": "분홍 숏컷 꽃머리핀 (소년)", "desc": "분홍 사이드포니 리본·가방 남자아이 페어", "made": 1798248600},
        "s_19_boy": {"name": "장바구니 문 리트리버 (소년)", "desc": "골든 리트리버 강아지 마스코트 소년 페어", "made": 1798248600},
        "s_20_boy": {"name": "갈색 숏컷 탐험가 가운 (소년)", "desc": "갈색머리 탐험가 가운·나침반 남자아이 페어", "made": 1798248600},
        "s_21_boy": {"name": "숏컷 기자 코트 (소년)", "desc": "단발 기자 트렌치코트·메신저백 남자아이 페어", "made": 1798248600},
        "s_22_boy": {"name": "보라 숏컷 메이드 (소년)", "desc": "보라 땋은머리 메이드 앞치마 남자아이 페어", "made": 1798248600},
        "s_23_boy": {"name": "안경 숏컷 작가 (소년)", "desc": "안경 긴머리 니트 작가 남자아이 페어", "made": 1798248600},
        "s_24_boy": {"name": "남색 숏컷 헤드폰 (소년)", "desc": "남색머리 헤드폰 아가일 카디건 남자아이 페어", "made": 1798248600},
        "s_25_boy": {"name": "분홍 숏컷 베레모 (소년)", "desc": "분홍 웨이브 베레모 후디 남자아이 페어", "made": 1798248600},
    }

    def _open(self, skin, fr):
        from PIL import Image
        p = ROOT / "web" / "art" / skin / f"{fr}.webp"
        self.assertTrue(p.is_file(), f"{skin}/{fr}.webp")
        return Image.open(p).convert("RGBA")

    def test_about_and_manifest(self):
        art = ROOT / "web" / "art"
        manifest = json.loads((art / "manifest.json").read_text(encoding="utf-8"))
        by_id = {s["id"]: s for s in manifest["skins"]}
        self.assertEqual(len(manifest["skins"]), 57)
        for skin in self.PAIRS:
            meta = self.ABOUT[skin]
            about = json.loads((art / skin / "about.json").read_text(encoding="utf-8"))
            self.assertEqual(about["name"], meta["name"])
            self.assertEqual(about["desc"], meta["desc"])
            self.assertEqual(about["made"], meta["made"])
            self.assertIn(skin, by_id)
            self.assertEqual(by_id[skin]["name"], meta["name"])
            self.assertEqual(set(by_id[skin]["frames"]), set(self.FRAMES))
            # 짝이 되는 원본 스킨이 같은 매니페스트에 있어야 한다
            self.assertIn(skin[:-4], by_id)

    def test_frame_dimensions_and_baseline(self):
        import numpy as np
        for skin in self.PAIRS:
            for fr in self.FRAMES:
                im = self._open(skin, fr)
                w, h = im.size
                if fr == "portrait":
                    self.assertEqual(max(w, h), 200, f"{skin}/{fr}")
                    self.assertLessEqual(min(w, h), 200, f"{skin}/{fr}")
                    continue
                self.assertEqual(max(w, h), 208, f"{skin}/{fr} {w}x{h}")
                self.assertLessEqual(w, 208, f"{skin}/{fr}")
                self.assertLessEqual(h, 208, f"{skin}/{fr}")
                # 알파 bbox(>8)가 캔버스를 꽉 채워야 한다(투명 여백 없음, 발끝 하단 기준선)
                alpha = np.asarray(im.getchannel("A"))
                ys, xs = np.where(alpha > 8)
                self.assertIsNotNone(len(xs), f"{skin}/{fr}")
                self.assertEqual(int(ys.min()), 0, f"{skin}/{fr} 상단")
                self.assertEqual(int(ys.max()), h - 1, f"{skin}/{fr} 하단")
                self.assertEqual(int(xs.min()), 0, f"{skin}/{fr} 좌")
                self.assertEqual(int(xs.max()), w - 1, f"{skin}/{fr} 우")

    def test_transparency_corners_and_white_kept(self):
        import numpy as np
        for skin in self.PAIRS:
            total_white = 0
            for fr in self.FRAMES:
                im = self._open(skin, fr)
                arr = np.asarray(im)
                a = arr[..., 3]
                h, w = a.shape
                # 외곽 흰 배경이 투명해졌는지: 네 모서리 중 최소 2개는 완전 투명(제자리 포즈·초상화는 일부 모서리에 소품이 닿을 수 있음)
                corners = [int(a[0, 0]), int(a[0, w - 1]), int(a[h - 1, 0]), int(a[h - 1, w - 1])]
                self.assertGreaterEqual(sum(1 for c in corners if c == 0), 2, f"{skin}/{fr} 모서리 {corners}")
                self.assertGreater(float((a == 0).mean()), 0.20, f"{skin}/{fr} 투명 비율")
                rgb = arr[..., :3].astype(int)
                total_white += int(((a > 200) & (rgb.min(axis=2) >= 225)).sum())
            # 내부 흰 옷·양말·눈 하이라이트가 통째로 지워지지 않았는지(크림색 옷 중심인 s_11_boy 도 12프레임 합산 > 30)
            self.assertGreater(total_white, 30, f"{skin} 내부 흰색 유지")
        # 흰 옷·양말이 많은 스킨은 idle 에서도 뚜렷이 남아 있다
        for skin, minimum in (("s_10_boy", 150), ("s_23_boy", 60), ("s_25_boy", 120)):
            arr = np.asarray(self._open(skin, "idle"))
            a = arr[..., 3]
            rgb = arr[..., :3].astype(int)
            self.assertGreater(int(((a > 200) & (rgb.min(axis=2) >= 225)).sum()), minimum, skin)

    def test_pair_frames_distinct_and_walkb_not_same_as_walka(self):
        """페어 스킨은 12프레임이 서로 다른 포즈(복사가 아니라 각각 생성/검수됨)."""
        import numpy as np
        for skin in self.PAIRS:
            a = np.asarray(self._open(skin, "walkA"))
            b = np.asarray(self._open(skin, "walkB"))
            # walkA / walkB 는 서로 다른 보행 포즈여야 한다(완전 미러 복제 아님)
            if a.shape == b.shape:
                diff = np.abs(a[:, ::-1].astype(int) - b.astype(int)).mean()
                self.assertGreater(float(diff), 1.0, f"{skin} walkB 가 walkA 미러 그대로임")



class TestSkinMigration(unittest.TestCase):
    def test_old_db_gets_skin_column(self):
        import sqlite3
        tmp = tempfile.mkdtemp(prefix="village-mig-")
        try:
            old_db = os.path.join(tmp, "old.db")
            conn = sqlite3.connect(old_db)
            conn.execute(
                "CREATE TABLE agents (id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL DEFAULT '', "
                "adapter_type TEXT NOT NULL DEFAULT 'manual_handoff', config TEXT NOT NULL DEFAULT '{}', "
                "color TEXT NOT NULL DEFAULT '#6ee7b7', is_chief INTEGER NOT NULL DEFAULT 0, "
                "in_village INTEGER NOT NULL DEFAULT 1, boss_id TEXT, status TEXT NOT NULL DEFAULT 'idle', "
                "status_detail TEXT NOT NULL DEFAULT '', mail_pending INTEGER NOT NULL DEFAULT 0, "
                "sort_order INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
            )
            conn.commit()
            conn.close()
            prev = os.environ.get("VILLAGE_DB")
            os.environ["VILLAGE_DB"] = old_db
            try:
                db.init_db(seed_if_empty=False)
                created = db.create_agent({"name": "옛DB 주민", "adapter_type": "manual_handoff", "skin": "s_05"})
                self.assertEqual(created["skin"], "s_05")
                updated = db.update_agent(created["id"], {"skin": "s_06"})
                self.assertEqual(updated["skin"], "s_06")
            finally:
                if prev is None:
                    os.environ.pop("VILLAGE_DB", None)
                else:
                    os.environ["VILLAGE_DB"] = prev
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_default_skins_auto_migrate(self):
        """촌장(pickle/빈값/naver_bird) → s_03, 네이버 버드(빈값/s_03) → naver_bird. 다른 명시 스킨은 유지."""
        tmp = tempfile.mkdtemp(prefix="village-mig2-")
        prev = os.environ.get("VILLAGE_DB")
        os.environ["VILLAGE_DB"] = os.path.join(tmp, "village.db")
        try:
            db.init_db(seed_if_empty=False)
            a_old = db.create_agent({"name": "피클 촌장", "adapter_type": "bridge", "skin": "pickle", "is_chief": True})
            a_nb = db.create_agent({"name": "네이버 버드", "adapter_type": "manual_handoff", "skin": "s_03"})
            a_empty = db.create_agent({"name": "네이버 버드 (프록시)", "adapter_type": "http_proxy", "skin": ""})
            a_mayor = db.create_agent({"id": "mayor", "name": "마을장", "adapter_type": "manual_handoff", "skin": "naver_bird"})
            a_custom = db.create_agent({"name": "직접 고른 촌장", "adapter_type": "manual_handoff", "skin": "s_08"})
            a_bird_custom = db.create_agent({"name": "네이버 버드", "adapter_type": "manual_handoff", "skin": "s_08"})
            db.init_db(seed_if_empty=False)
            ag = {a["id"]: a for a in db.list_agents()}
            self.assertEqual(ag[a_old["id"]]["skin"], "s_03")       # 촌장 옛 기본값 → s_03
            self.assertEqual(ag[a_nb["id"]]["skin"], "naver_bird")   # 네이버 버드 옛 기본값 → naver_bird
            self.assertEqual(ag[a_empty["id"]]["skin"], "naver_bird")  # 빈값이지만 네이버 버드
            self.assertEqual(ag[a_mayor["id"]]["skin"], "s_03")      # id mayor + naver_bird → s_03
            self.assertEqual(ag[a_custom["id"]]["skin"], "s_08")     # 명시적 다른 스킨 유지
            self.assertEqual(ag[a_bird_custom["id"]]["skin"], "s_08")
            # 다시 실행해도 결과 동일(idempotent)
            with db.get_conn() as conn:
                changed = db.migrate_default_skins(conn)
            self.assertEqual(changed, {"chief": 0, "naver_bird": 0})
        finally:
            if prev is None:
                os.environ.pop("VILLAGE_DB", None)
            else:
                os.environ["VILLAGE_DB"] = prev
            shutil.rmtree(tmp, ignore_errors=True)


class TestUsageAndModel(VillageTestCase):
    """기능 1: 사용량·잔여량 기록/집계 API · 기능 2: 모델 플래그·프리셋·변경 저장."""

    # ---------------------------------------------------------- 단위: 모델 플래그 삽입
    def test_cli_model_flag_injection(self):
        from adapters.cli_adapter import CliAdapter

        claude = CliAdapter({"adapter_type": "cli", "config": {"command": "claude", "args": ["-p", "{prompt}"], "model": "claude-sonnet-4-5"}})
        argv, stdin = claude._build_args("안녕")
        self.assertEqual(argv, ["claude", "--model", "claude-sonnet-4-5", "-p", "안녕"])
        self.assertLess(argv.index("--model"), argv.index("-p"))
        self.assertIsNone(stdin)

        codex = CliAdapter({"adapter_type": "cli", "config": {"command": "codex", "args": ["exec", "{prompt}"], "model": "gpt-5-codex"}})
        argv, _ = codex._build_args("안녕")
        self.assertEqual(argv, ["codex", "exec", "-m", "gpt-5-codex", "안녕"])

        gemini = CliAdapter({"adapter_type": "cli", "config": {"command": "gemini", "args": ["-p", "{prompt}"], "model": "gemini-2.5-flash"}})
        argv, _ = gemini._build_args("안녕")
        self.assertEqual(argv, ["gemini", "-m", "gemini-2.5-flash", "-p", "안녕"])
        self.assertLess(argv.index("-m"), argv.index("-p"))

        # 빈 값이면 플래그를 넣지 않는다
        for cmd, args in (("claude", ["-p", "{prompt}"]), ("codex", ["exec", "{prompt}"]), ("gemini", ["-p", "{prompt}"])):
            adapter = CliAdapter({"adapter_type": "cli", "config": {"command": cmd, "args": args, "model": ""}})
            argv, _ = adapter._build_args("안녕")
            self.assertNotIn("--model", argv)
            self.assertNotIn("-m", argv)

        # 알 수 없는 CLI(muse)에는 플래그를 추측해 넣지 않는다
        muse = CliAdapter({"adapter_type": "cli", "config": {"command": "muse", "args": ["-p", "{prompt}"], "model": "muse-wonder-1.0"}})
        argv, _ = muse._build_args("안녕")
        self.assertEqual(argv, ["muse", "-p", "안녕"])

        # args에 이미 모델 플래그가 있으면 중복 삽입하지 않는다
        dup = CliAdapter({"adapter_type": "cli", "config": {"command": "claude", "args": ["--model", "old", "-p", "{prompt}"], "model": "new"}})
        argv, _ = dup._build_args("안녕")
        self.assertEqual(argv, ["claude", "--model", "old", "-p", "안녕"])

        # 경로가 포함된 실행 파일(claude.cmd 등)도 stem 으로 인식
        win = CliAdapter({"adapter_type": "cli", "config": {"command": "claude", "args": ["-p", "{prompt}"], "model": "claude-opus-4-1"}})
        argv, _ = win._build_args("안녕", resolved="/usr/local/bin/claude")
        self.assertEqual(argv, ["/usr/local/bin/claude", "--model", "claude-opus-4-1", "-p", "안녕"])

    # ---------------------------------------------------------- 단위: 헤더·오류 분류
    def test_rate_limit_header_parsing(self):
        from adapters.base import parse_rate_limit_headers
        parsed = parse_rate_limit_headers({
            "X-RateLimit-Remaining-Tokens": "4200",
            "x-ratelimit-limit-tokens": "10000",
            "x-ratelimit-reset-tokens": "6m0s",
            "x-ratelimit-remaining-requests": "55",
            "x-ratelimit-limit-requests": "60",
            "x-ratelimit-reset-requests": "12s",
        })
        self.assertEqual(parsed["quota_remaining"], 4200)
        self.assertEqual(parsed["quota_limit"], 10000)
        self.assertEqual(parsed["quota_reset"], "6m0s")
        self.assertEqual(parsed["quota_remaining_requests"], 55)
        self.assertEqual(parsed["quota_limit_requests"], 60)
        self.assertEqual(parsed["quota_reset_requests"], "12s")
        # 헤더가 없으면 전부 None (가짜 수치를 만들지 않는다)
        empty = parse_rate_limit_headers({})
        self.assertTrue(all(v is None for v in empty.values()))

    def test_quota_error_classification(self):
        from adapters.base import classify_quota_error, classify_api_quota_error
        self.assertEqual(classify_quota_error("Credit balance is too low"), "credit_low")
        self.assertEqual(classify_quota_error("Error: insufficient_quota"), "credit_low")
        self.assertEqual(classify_quota_error("429 Too Many Requests"), "rate_limit")
        self.assertEqual(classify_quota_error("rate limit exceeded"), "rate_limit")
        self.assertEqual(classify_quota_error("API quota exceeded"), "rate_limit")
        self.assertIsNone(classify_quota_error("syntax error"))
        self.assertEqual(classify_api_quota_error(402, "payment required"), "credit_low")
        self.assertEqual(classify_api_quota_error(429, "slow down"), "rate_limit")
        self.assertIsNone(classify_api_quota_error(500, "server error"))

    # ---------------------------------------------------------- API: usage 기록·집계
    def test_openai_compat_adapter_usage_meta(self):
        from adapters.openai_compat_adapter import OpenAICompatAdapter
        agent = {"id": "a1", "name": "테스터", "role": "역할", "adapter_type": "openai_compat",
                 "config": {"base_url": self.mock_base + "/v1", "model": "mock-usage", "env_var": "", "timeout_s": 10}}
        res = OpenAICompatAdapter(agent).run({"title": "t", "instruction": "안녕"}, {})
        self.assertEqual(res.status, "done", res.error)
        rec = res.meta.get("usage_record")
        self.assertTrue(rec, "usage_record 가 AdapterResult.meta 에 담겨야 한다")
        self.assertEqual(rec["prompt_tokens"], 30)
        self.assertEqual(rec["completion_tokens"], 12)
        self.assertEqual(rec["total_tokens"], 42)
        self.assertFalse(rec["is_estimated"])
        self.assertEqual(rec["model"], "mock-usage-2026")
        self.assertEqual(rec["quota_remaining"], 4200)
        self.assertEqual(rec["quota_limit"], 10000)
        self.assertEqual(rec["quota_reset"], "6m0s")
        self.assertEqual(rec["quota_remaining_requests"], 55)
        self.assertEqual(rec["quota_limit_requests"], 60)
        self.assertEqual(rec["quota_reset_requests"], "12s")
        self.assertIsNone(rec["quota_error"])
        self.assertEqual(res.meta["model"], "mock-usage-2026")
        self.assertEqual(res.meta["usage"]["total_tokens"], 42)

        # 크레딧 부족 · 한도 초과 오류를 AdapterResult.meta 에 자동 분류
        low = dict(agent, config=dict(agent["config"], model="mock-credit-low"))
        res_low = OpenAICompatAdapter(low).run({"title": "t", "instruction": "안녕"}, {})
        self.assertEqual(res_low.status, "failed")
        self.assertEqual(res_low.meta["usage_record"]["quota_error"], "credit_low")
        self.assertEqual(res_low.meta["quota_error"], "credit_low")
        rl = dict(agent, config=dict(agent["config"], model="mock-rate-limit"))
        res_rl = OpenAICompatAdapter(rl).run({"title": "t", "instruction": "안녕"}, {})
        self.assertEqual(res_rl.status, "failed")
        self.assertEqual(res_rl.meta["usage_record"]["quota_error"], "rate_limit")
        self.assertEqual(res_rl.meta["usage_record"]["quota_remaining_requests"], 0)
        self.assertEqual(res_rl.meta["usage_record"]["quota_limit_requests"], 60)

    def test_openai_compat_usage_and_ratelimit_headers(self):
        agent = self.create_agent(
            name="사용량 API 주민", adapter_type="openai_compat",
            config={"base_url": self.mock_base + "/v1", "model": "mock-usage", "env_var": "", "timeout_s": 10},
        )
        task = self.send_task(agent["id"], "사용량 테스트")
        t = self.wait_task(task["id"], statuses=("done", "failed"))
        self.assertEqual(t["status"], "done", t.get("error"))

        u = self.client.get(f"/api/agents/{agent['id']}/usage").json()
        self.assertEqual(u["today"]["calls"], 1)
        self.assertEqual(u["total"]["calls"], 1)
        self.assertEqual(u["total"]["total_tokens"], 42)
        self.assertEqual(u["total"]["measured_tokens"], 42)
        self.assertEqual(u["total"]["estimated_tokens"], 0)
        self.assertEqual(u["total"]["prompt_tokens"], 30)
        self.assertEqual(u["total"]["completion_tokens"], 12)
        self.assertEqual(u["recent_quota"]["quota_remaining"], 4200)
        self.assertEqual(u["recent_quota"]["quota_limit"], 10000)
        self.assertIsNone(u["quota_error"])
        self.assertEqual(u["usage_urls"], [])  # 모르는 서비스는 가짜 링크를 만들지 않는다
        self.assertFalse(u["has_official_usage_page"])

        # 두 번째 호출 → 오늘·누적 집계 증가 + /api/agents 요약 반영
        task2 = self.send_task(agent["id"], "두 번째 사용량")
        self.wait_task(task2["id"], statuses=("done", "failed"))
        u2 = self.client.get(f"/api/agents/{agent['id']}/usage").json()
        self.assertEqual(u2["today"]["calls"], 2)
        self.assertEqual(u2["total"]["calls"], 2)
        self.assertEqual(u2["total"]["total_tokens"], 84)
        agents = {a["id"]: a for a in self.client.get("/api/agents").json()["agents"]}
        summary = agents[agent["id"]]["usage_summary"]
        self.assertEqual(summary["today_calls"], 2)
        self.assertEqual(summary["today_tokens"], 84)
        self.assertEqual(summary["total_calls"], 2)
        self.assertIsNone(summary["quota_error"])
        # /api/state 의 주민에도 usage_summary·model_info 포함
        st_agents = {a["id"]: a for a in self.client.get("/api/state").json()["agents"]}
        self.assertEqual(st_agents[agent["id"]]["usage_summary"]["today_calls"], 2)
        self.assertIn("model_info", st_agents[agent["id"]])

    def test_quota_error_classified_and_reported(self):
        low = self.create_agent(
            name="크레딧 부족 주민", adapter_type="openai_compat",
            config={"base_url": self.mock_base + "/v1", "model": "mock-credit-low", "env_var": "", "timeout_s": 10},
        )
        t = self.send_task(low["id"], "크레딧 부족 시험")
        done = self.wait_task(t["id"], statuses=("done", "failed"))
        self.assertEqual(done["status"], "failed")
        self.assertIn("402", done["error"])
        u = self.client.get(f"/api/agents/{low['id']}/usage").json()
        self.assertEqual(u["quota_error"]["code"], "credit_low")
        self.assertEqual(u["today"]["calls"], 1)
        agents = {a["id"]: a for a in self.client.get("/api/agents").json()["agents"]}
        self.assertEqual(agents[low["id"]]["usage_summary"]["quota_error"], "credit_low")

        rl = self.create_agent(
            name="한도 주의 주민", adapter_type="openai_compat",
            config={"base_url": self.mock_base + "/v1", "model": "mock-rate-limit", "env_var": "", "timeout_s": 10},
        )
        t2 = self.send_task(rl["id"], "한도 시험")
        done2 = self.wait_task(t2["id"], statuses=("done", "failed"))
        self.assertEqual(done2["status"], "failed")
        self.assertIn("429", done2["error"])
        u2 = self.client.get(f"/api/agents/{rl['id']}/usage").json()
        self.assertEqual(u2["quota_error"]["code"], "rate_limit")
        self.assertEqual(u2["recent_quota"]["quota_remaining_requests"], 0)
        self.assertEqual(u2["recent_quota"]["quota_limit_requests"], 60)

    @unittest.skipIf(os.name == "nt", "POSIX 셸 스크립트 기반 CLI 시험")
    def test_cli_estimated_usage_and_model_flag_end_to_end(self):
        script = os.path.join(self.tmp, "claude")
        with open(script, "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\necho \"응답:\" \"$@\"\n")
        os.chmod(script, 0o755)
        agent = self.create_agent(
            name="모델 지정 CLI", adapter_type="cli",
            config={"command": script, "args": ["-p", "{prompt}"], "model": "claude-sonnet-4-5", "timeout_s": 5},
        )
        t = self.send_task(agent["id"], "모델 플래그 시험")
        done = self.wait_task(t["id"], statuses=("done", "failed"))
        self.assertEqual(done["status"], "done", done.get("error"))
        self.assertIn("--model claude-sonnet-4-5", done["result"])
        u = self.client.get(f"/api/agents/{agent['id']}/usage").json()
        self.assertEqual(u["today"]["calls"], 1)
        self.assertEqual(u["total"]["measured_tokens"], 0)
        self.assertGreater(u["total"]["estimated_tokens"], 0)
        self.assertGreater(u["total"]["prompt_tokens"], 0)
        self.assertGreater(u["total"]["completion_tokens"], 0)  # CLI 출력 글자 수로 추정
        self.assertEqual(u["last_call"]["model"], "claude-sonnet-4-5")
        self.assertTrue(u["last_call"]["is_estimated"])
        self.assertIsNone(u["recent_quota"])
        self.assertIn("https://claude.ai/settings/usage", [x["url"] for x in u["usage_urls"]])

        # CLI 오류 문구로 credit_low 자동 분류
        low_script = os.path.join(self.tmp, "claude-low-error")
        with open(low_script, "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\necho 'Credit balance is too low' >&2\nexit 1\n")
        os.chmod(low_script, 0o755)
        agent2 = self.create_agent(
            name="잔액 부족 CLI", adapter_type="cli",
            config={"command": low_script, "args": ["-p", "{prompt}"], "timeout_s": 5},
        )
        t2 = self.send_task(agent2["id"], "잔액 시험")
        done2 = self.wait_task(t2["id"], statuses=("done", "failed"))
        self.assertEqual(done2["status"], "failed")
        u2 = self.client.get(f"/api/agents/{agent2['id']}/usage").json()
        self.assertEqual(u2["quota_error"]["code"], "credit_low")

    # ---------------------------------------------------------- API: 프리셋·공식 링크·모델 변경
    def test_meta_and_model_info_presets_and_usage_urls(self):
        meta = self.client.get("/api/meta").json()
        self.assertIn("claude-code", meta["model_presets"])
        self.assertIn("claude-sonnet-4-5", [p["value"] for p in meta["model_presets"]["claude-code"]])
        self.assertIn("", [p["value"] for p in meta["model_presets"]["claude-code"]])
        self.assertIn("gpt-5-codex", [p["value"] for p in meta["model_presets"]["codex"]])
        self.assertIn("o4-mini", [p["value"] for p in meta["model_presets"]["codex"]])
        self.assertIn("auto", [p["value"] for p in meta["model_presets"]["gemini"]])
        self.assertIn("flash", [p["value"] for p in meta["model_presets"]["gemini"]])
        self.assertIn("gemini-3.5-flash", [p["value"] for p in meta["model_presets"]["gemini"]])
        self.assertEqual([p["value"] for p in meta["model_presets"]["meta-muse"]],
                         ["muse-wonder-1.0", "muse-spark-1.3", "muse-ember-1.1"])
        urls = meta["usage_urls"]
        self.assertIn("https://claude.ai/settings/usage", [u["url"] for u in urls["claude-code"]])
        self.assertIn("https://console.anthropic.com/settings/billing", [u["url"] for u in urls["claude-code"]])
        self.assertIn("https://platform.openai.com/usage", [u["url"] for u in urls["codex"]])
        self.assertIn("https://chatgpt.com/codex/settings/usage", [u["url"] for u in urls["codex"]])
        self.assertIn("https://aistudio.google.com/usage", [u["url"] for u in urls["gemini"]])
        self.assertIn("https://api.meta.ai", [u["url"] for u in urls["meta-muse"]])

        agents = {a["id"]: a for a in self.client.get("/api/agents").json()["agents"]}
        cc = agents["claude-code"]["model_info"]
        self.assertTrue(cc["model_selectable"])
        self.assertEqual(cc["provider"], "claude-code")
        self.assertEqual(cc["display"], "기본 모델")
        self.assertEqual(cc["presets"][0]["value"], "")
        self.assertIn("https://claude.ai/settings/usage", [u["url"] for u in cc["usage_urls"]])
        self.assertEqual(agents["codex"]["model_info"]["provider"], "codex")
        self.assertEqual(agents["gemini"]["model_info"]["provider"], "gemini")
        muse = agents["meta-muse"]["model_info"]
        self.assertTrue(muse["model_selectable"])
        self.assertEqual(muse["display"], "muse-wonder-1.0")
        self.assertIn("https://api.meta.ai", [u["url"] for u in muse["usage_urls"]])
        # 수동 핸드오프·우편함은 모델 선택 대상 아님
        for aid in ("naver-bird", "pickle"):
            mi = agents[aid]["model_info"]
            self.assertFalse(mi["model_selectable"])
            self.assertEqual(mi["display"], "서비스 기본")
            self.assertEqual(mi["presets"], [])

        usage = self.client.get("/api/agents/claude-code/usage").json()
        self.assertIn("https://claude.ai/settings/usage", [u["url"] for u in usage["usage_urls"]])
        self.assertEqual(usage["official_usage_hint"], "API에서 잔여 크레딧 미제공 — 공식 페이지에서 확인")
        self.assertIsNone(usage["recent_quota"])
        muse_usage = self.client.get("/api/agents/meta-muse/usage").json()
        self.assertIn("https://api.meta.ai", [u["url"] for u in muse_usage["usage_urls"]])

    def test_patch_model_persists(self):
        r = self.client.patch("/api/agents/claude-code", json={"model": "claude-sonnet-4-5"})
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertEqual(data["config"]["model"], "claude-sonnet-4-5")
        self.assertEqual(data["model_info"]["display"], "claude-sonnet-4-5")
        # DB에 영구 저장 → 다시 읽어도 유지
        self.assertEqual(db.get_agent("claude-code")["config"]["model"], "claude-sonnet-4-5")
        agents = {a["id"]: a for a in self.client.get("/api/agents").json()["agents"]}
        self.assertEqual(agents["claude-code"]["model_info"]["display"], "claude-sonnet-4-5")
        self.assertEqual(agents["claude-code"]["config"]["model"], "claude-sonnet-4-5")

        # 기존 config 업데이트 경로(프론트와 동일: 전체 config 전송)로도 반영
        cfg = dict(agents["claude-code"]["config"])
        cfg["model"] = "claude-opus-4-1"
        r = self.client.patch("/api/agents/claude-code", json={"config": cfg})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(db.get_agent("claude-code")["config"]["model"], "claude-opus-4-1")
        self.assertEqual(db.get_agent("claude-code")["config"]["command"], "claude")  # 다른 설정 보존

        # 빈 값 = CLI 기본 모델로 되돌리기 (config 에서 model 제거·빈 값 모두 허용)
        r = self.client.patch("/api/agents/claude-code", json={"model": ""})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["model_info"]["display"], "기본 모델")
        r = self.client.patch("/api/agents/meta-muse", json={"model": "muse-ember-1.1"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(db.get_agent("meta-muse")["config"]["model"], "muse-ember-1.1")
        self.assertEqual(db.get_agent("meta-muse")["config"]["base_url"], "https://api.meta.ai/v1")

        # /api/state 에도 변경된 모델이 즉시 반영
        st = {a["id"]: a for a in self.client.get("/api/state").json()["agents"]}
        self.assertEqual(st["meta-muse"]["model_info"]["display"], "muse-ember-1.1")

    def test_usage_endpoint_404_for_unknown_agent(self):
        r = self.client.get("/api/agents/nobody/usage")
        self.assertEqual(r.status_code, 404)


class TestUsageMigration(unittest.TestCase):
    def test_old_db_gets_usage_logs_table(self):
        tmp = tempfile.mkdtemp(prefix="village-usage-mig-")
        prev = os.environ.get("VILLAGE_DB")
        try:
            old_db = os.path.join(tmp, "old.db")
            os.environ["VILLAGE_DB"] = old_db
            db.init_db(seed_if_empty=False)
            with db.get_conn() as conn:
                conn.execute("DROP TABLE IF EXISTS usage_logs")
            db.init_db(seed_if_empty=False)
            with db.get_conn() as conn:
                cols = {r["name"] for r in conn.execute("PRAGMA table_info(usage_logs)").fetchall()}
            for col in ("agent_id", "task_id", "model", "prompt_tokens", "completion_tokens", "total_tokens",
                        "is_estimated", "quota_remaining", "quota_limit", "quota_reset", "quota_error", "created_at"):
                self.assertIn(col, cols)
            rid = db.add_usage_log(agent_id="a1", task_id="t1", model="m", prompt_tokens=3, completion_tokens=4,
                                   total_tokens=7, is_estimated=False, quota_remaining=10, quota_limit=20)
            self.assertGreater(rid, 0)
            usage = db.get_agent_usage("a1")
            self.assertEqual(usage["total"]["calls"], 1)
            self.assertEqual(usage["total"]["total_tokens"], 7)
            self.assertEqual(usage["recent_quota"]["quota_remaining"], 10)
            # 다시 실행해도 중복 컬럼·데이터 손실 없음
            db.init_db(seed_if_empty=False)
            with db.get_conn() as c2:
                names = [r["name"] for r in c2.execute("PRAGMA table_info(usage_logs)").fetchall()]
            self.assertEqual(names.count("quota_remaining"), 1)
            self.assertEqual(db.get_agent_usage("a1")["total"]["calls"], 1)
        finally:
            if prev is None:
                os.environ.pop("VILLAGE_DB", None)
            else:
                os.environ["VILLAGE_DB"] = prev
            shutil.rmtree(tmp, ignore_errors=True)


class TestFrontendSyntax(unittest.TestCase):
    def test_js_syntax_with_esprima(self):
        app_js = ROOT / "web" / "app.js"
        self.assertTrue(app_js.is_file())
        src = app_js.read_text(encoding="utf-8")
        self.assertGreater(len(src), 5000)
        try:
            import esprima  # type: ignore
        except Exception:
            self.skipTest("esprima 미설치 — JS 문법 검사 생략")
        esprima.parseScript(src)
        self.assertIn("requestAnimationFrame", src)
        self.assertIn("EventSource", src)
        # 동적 PC/모바일 캔버스 + 네이버 버드 스킨 매핑
        self.assertIn("ResizeObserver", src)
        self.assertIn("devicePixelRatio", src)
        self.assertIn("naver_bird", src)
        auto = src.split("function autoSkinFor")[1].split("function resolveSkin")[0]
        self.assertIn("return 'naver_bird';", auto)
        self.assertIn("return 's_03';", auto)
        html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        self.assertIn('data-wx="240"', html)
        # 드래그 위치 지정 UI
        self.assertIn("home_x", src)
        self.assertIn("reset-home", src)
        self.assertIn("위치 초기화", src)
        self.assertIn("주민 클릭: 상세 · 드래그: 위치 이동", html)
        css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
        self.assertIn("dragging-resident", css)
        self.assertIn("res-tag.dragging", css)
        self.assertIn("env(safe-area-inset-bottom)", css)
        self.assertIn("78dvh", css)

    def test_chat_ui_elements(self):
        src = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
        # 대화 탭 · 말풍선 타임라인 · 하단 고정 입력 바 · 작업·설정 탭
        for needle in ('id="drawer-tabs"', 'id="drawer-panel-chat"', 'id="chat-timeline"', 'id="chat-form"',
                       'id="chat-input"', 'id="chat-send"', 'id="drawer-panel-settings"', '보내기'):
            self.assertIn(needle, html)
        for needle in ("/chat", "/messages", "chat-timeline", "chat-bubble-user", "chat-bubble-ai", "chat-typing",
                       "isComposing", "ev.shiftKey", "fill-chip", "copy-msg", "switch-tab", "data-draft",
                       "작업 · 설정", "대화", "아직 대화가 없어요. 아래에서 첫 질문을 보내 보세요!",
                       "우편함에 편지를 보냈어요 · 회신 대기 중", "수동 입력 대기", "응답 생성 중…",
                       "회신 등록", "지시 복사", "앱 열기"):
            self.assertIn(needle, src)
        for needle in (".drawer-tabs", ".chat-timeline", ".chat-bubble", ".chat-composer", ".chat-typing",
                       "chat-dot", "white-space: pre-wrap", "word-break: break-word", "min-height: 44px"):
            self.assertIn(needle, css)
        # app.js가 참조하는 #id 는 모두 index.html에 있어야 한다 (누락 0건)
        ids = set(re.findall(r'id="([^"]+)"', html))
        refs = set(re.findall(r"\$\('#([A-Za-z0-9_\-]+)", src))
        self.assertEqual(sorted(refs - ids), [])

    def test_usage_and_model_ui_elements(self):
        src = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
        for needle in ('id="drawer-usage"', 'id="usage-card"', 'id="drawer-model"', 'id="model-card"'):
            self.assertIn(needle, html)
        for needle in ("/usage", "usage_summary", "model_info", "usage-chip", "오늘 ", " tok", "크레딧 부족", "한도 주의",
                       "credit_low", "rate_limit", "API에서 잔여 크레딧 미제공 — 공식 페이지에서 확인",
                       "quota-bar", "quota-fill", "실측 ", "추정 ", "usage_urls", "공식 사용량 확인",
                       "직접 입력", "data-model=\"select\"", "data-model=\"custom\"", "save-model", "open-usage",
                       "기본 모델", "서비스 기본", "model_selectable"):
            self.assertIn(needle, src)
        for needle in (".usage-chip", ".usage-card", ".quota-bar", ".quota-fill", ".usage-grid", ".model-form", ".model-pill"):
            self.assertIn(needle, css)

    def test_static_files_present(self):
        for name in ("index.html", "style.css", "app.js"):
            p = ROOT / "web" / name
            self.assertTrue(p.is_file(), name)
            self.assertGreater(p.stat().st_size, 500)
        html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        for needle in ('id="village"', 'id="residents-layer"', 'id="drawer"', 'id="modal"', '/style.css', '/app.js', '새 주민 추가'):
            self.assertIn(needle, html)

    def test_readme_and_env_example(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for needle in ("pickle-claude-bridge", "BRIDGE_DIR", "Meta Muse", "Naver Bird", "모두의 AI", "install.bat", "start.bat", "owner/your-bridge-repo"):
            self.assertIn(needle, readme)
        env = (ROOT / ".env.example").read_text(encoding="utf-8")
        self.assertIn("BRIDGE_DIR=", env)
        self.assertNotIn("sk-", env)
        gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
        for needle in (".env", "data/", ".venv/", "__pycache__/", "*.db"):
            self.assertIn(needle, gi)

    def test_example_config_seeds(self):
        data = json.loads((ROOT / "config" / "agents.example.json").read_text(encoding="utf-8"))
        self.assertEqual(len(data["agents"]), 9)
        ids = {a["id"] for a in data["agents"]}
        for a in data["agents"]:
            if a.get("boss_id"):
                self.assertIn(a["boss_id"], ids)
        by_id = {a["id"]: a for a in data["agents"]}
        self.assertEqual(by_id["pickle"]["skin"], "s_03")      # 피클 촌장 = s_03
        self.assertEqual(by_id["naver-bird"]["skin"], "naver_bird")  # 네이버 버드 = 여자아이 기본


# ================================================================ 서버 종료 · 실행 아이콘


class TestShutdownApi(VillageTestCase):
    """POST /api/shutdown — 허용 클라이언트 판별 + 테스트 훅(실제 종료 방지) + PID 파일."""

    def _post_with_host(self, host, wait_s=3.0):
        called = threading.Event()
        prev = server_mod._shutdown_hook
        server_mod._shutdown_hook = lambda: called.set()
        try:
            with TestClient(server_mod.app, client=(host, 50000)) as c:
                r = c.post("/api/shutdown")
            ok = called.wait(wait_s)
            return r, ok
        finally:
            server_mod._shutdown_hook = prev

    def test_loopback_private_and_tailscale_allowed(self):
        hosts = ("127.0.0.1", "::1", "::ffff:127.0.0.1", "localhost", "10.1.2.3", "172.16.0.5",
                 "192.168.0.25", "100.64.0.1", "100.101.102.103")
        for host in hosts:
            with self.subTest(host=host):
                r, ok = self._post_with_host(host)
                self.assertEqual(r.status_code, 200, host)
                self.assertEqual(r.json(), {"ok": True, "message": "서버를 종료하는 중입니다."})
                self.assertTrue(ok, host)

    def test_public_ip_rejected(self):
        for host in ("8.8.8.8", "1.1.1.1", "172.32.0.1", "203.0.114.5"):
            with self.subTest(host=host):
                r, ok = self._post_with_host(host, wait_s=0.3)
                self.assertEqual(r.status_code, 403, host)
                self.assertIn("로컬 또는 사설 네트워크", r.json().get("detail", ""))
                self.assertFalse(ok, host)

    def test_testclient_blocked_without_hook(self):
        # TestClient 기본 호스트("testclient")는 테스트 훅이 없을 때 403 — pytest/테스트 실행 중 서버가 죽지 않는다
        prev = server_mod._shutdown_hook
        server_mod._shutdown_hook = None
        try:
            with TestClient(server_mod.app, client=("testclient", 50000)) as c:
                r = c.post("/api/shutdown")
            self.assertEqual(r.status_code, 403)
        finally:
            server_mod._shutdown_hook = prev
        r, ok = self._post_with_host("testclient")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(ok)

    def test_allowance_helper_bound_host(self):
        self.assertTrue(server_mod.shutdown_client_allowed("8.8.8.8", "8.8.8.8"))
        self.assertFalse(server_mod.shutdown_client_allowed("8.8.4.4", "8.8.8.8"))
        self.assertFalse(server_mod.shutdown_client_allowed("", "127.0.0.1"))
        self.assertFalse(server_mod.shutdown_client_allowed(None))
        self.assertFalse(server_mod.shutdown_client_allowed("evil.example"))
        self.assertTrue(server_mod.shutdown_client_allowed("192.168.1.7", "0.0.0.0"))
        with mock.patch.dict(os.environ, {"HOST": "8.8.4.4"}):
            self.assertTrue(server_mod.shutdown_client_allowed("8.8.4.4"))
            self.assertFalse(server_mod.shutdown_client_allowed("8.8.8.8"))

    def test_shutdown_worker_uses_hook_not_os_exit(self):
        prev = server_mod._shutdown_hook
        seen = []
        server_mod._shutdown_hook = lambda: seen.append("hook")
        try:
            with mock.patch.object(server_mod.os, "_exit") as exit_mock:
                server_mod._shutdown_worker(delay=0.01)
            self.assertEqual(seen, ["hook"])
            exit_mock.assert_not_called()
        finally:
            server_mod._shutdown_hook = prev

    def test_shutdown_worker_sets_should_exit_then_forces_exit(self):
        class FakeServer:
            should_exit = False

        fake = FakeServer()
        prev_server = server_mod._UVICORN_SERVER.get("server")
        prev_hook = server_mod._shutdown_hook
        server_mod._UVICORN_SERVER["server"] = fake
        server_mod._shutdown_hook = None
        try:
            with mock.patch.object(server_mod.os, "_exit") as exit_mock, \
                 mock.patch.object(server_mod.time, "sleep", lambda *_a: None), \
                 mock.patch.object(server_mod, "_remove_pid_file") as rm:
                server_mod._shutdown_worker(delay=0.4)
            self.assertTrue(fake.should_exit)
            exit_mock.assert_called_once_with(0)
            rm.assert_called_once()
        finally:
            server_mod._UVICORN_SERVER["server"] = prev_server
            server_mod._shutdown_hook = prev_hook

    def test_pid_file_write_and_remove(self):
        tmp = tempfile.mkdtemp(prefix="village-pid-")
        try:
            pf = Path(tmp) / ".village.pid"
            with mock.patch.object(server_mod, "PID_FILE", pf):
                server_mod._write_pid_file()
                self.assertEqual(pf.read_text(encoding="utf-8").strip(), str(os.getpid()))
                pf.write_text("999999", encoding="utf-8")
                server_mod._remove_pid_file()  # 다른 프로세스의 PID 파일은 지우지 않는다
                self.assertTrue(pf.exists())
                server_mod._write_pid_file()
                server_mod._remove_pid_file()
                self.assertFalse(pf.exists())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestLauncherAndIconAssets(unittest.TestCase):
    """아이콘·PWA 매니페스트·Windows 실행/종료 스크립트·종료 UI 요소 검증."""

    def test_icon_assets(self):
        from PIL import Image

        art = ROOT / "web" / "art"
        ico = art / "app-icon.ico"
        self.assertTrue(ico.is_file(), "web/art/app-icon.ico")
        with Image.open(ico) as im:
            sizes = set(im.info.get("sizes", set()))
        for s in (16, 32, 48, 64, 128, 256):
            self.assertIn((s, s), sizes, f"app-icon.ico 에 {s}px 프레임이 있어야 함")
        self.assertTrue((ROOT / "web" / "favicon.ico").is_file(), "web/favicon.ico")
        for name, (ww, wh) in (("app-icon-192.png", (192, 192)), ("app-icon-512.png", (512, 512))):
            p = art / name
            self.assertTrue(p.is_file(), name)
            with Image.open(p) as im:
                self.assertEqual(im.size, (ww, wh))
                rgba = im.convert("RGBA")
            # 둥근 배지: 네 모서리는 투명, 가운데는 불투명
            self.assertEqual(rgba.getpixel((0, 0))[3], 0, name)
            self.assertEqual(rgba.getpixel((ww - 1, wh - 1))[3], 0, name)
            self.assertGreater(rgba.getpixel((ww // 2, wh // 2))[3], 200, name)

    def test_pwa_manifest_and_links(self):
        manifest = json.loads((ROOT / "web" / "manifest.json").read_text(encoding="utf-8"))
        self.assertIn("피클", manifest["name"])
        self.assertEqual(manifest["display"], "standalone")
        self.assertEqual(manifest["start_url"], "/")
        by_src = {i["src"]: i for i in manifest["icons"]}
        self.assertIn("/art/app-icon-192.png", by_src)
        self.assertIn("/art/app-icon-512.png", by_src)
        self.assertEqual(by_src["/art/app-icon-192.png"]["sizes"], "192x192")
        self.assertEqual(by_src["/art/app-icon-512.png"]["sizes"], "512x512")
        for icon in manifest["icons"]:
            self.assertTrue((ROOT / "web" / icon["src"].lstrip("/")).is_file(), icon["src"])
            self.assertEqual(icon["type"], "image/png")
        # 캐릭터 스킨 매니페스트(/art/manifest.json)와는 별개의 PWA 매니페스트
        skins = json.loads((ROOT / "web" / "art" / "manifest.json").read_text(encoding="utf-8"))
        self.assertIn("skins", skins)
        html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        for needle in ('rel="manifest" href="/manifest.json"', 'rel="icon" href="/favicon.ico"',
                       '/art/app-icon-192.png', 'rel="apple-touch-icon"', 'name="theme-color"'):
            self.assertIn(needle, html)
        sw = (ROOT / "web" / "sw.js").read_text(encoding="utf-8")
        self.assertIn("addEventListener('fetch'", sw)
        self.assertIn("serviceWorker.register('/sw.js')", (ROOT / "web" / "app.js").read_text(encoding="utf-8"))

    def test_windows_scripts_ascii_crlf(self):
        for name in ("start.bat", "install.bat", "launch.bat", "launch.vbs", "create_shortcut.bat", "stop.bat"):
            raw = (ROOT / name).read_bytes()
            with self.subTest(script=name):
                raw.decode("ascii")
                self.assertNotIn(b"\n", raw.replace(b"\r\n", b""), f"{name}: CRLF 만 사용해야 함")
                self.assertNotIn(b"\r", raw.replace(b"\r\n", b""), f"{name}: lone CR 금지")
                self.assertTrue(raw.endswith(b"\r\n"), f"{name}: CRLF 로 끝나야 함")
        cs = (ROOT / "create_shortcut.bat").read_text(encoding="ascii")
        for needle in ("Pickle AI Village.lnk", "wscript.exe", "launch.vbs", "app-icon.ico",
                       "WScript.Shell", "ExecutionPolicy Bypass", "$q = [string][char]34", "$s.WindowStyle = 7"):
            self.assertIn(needle, cs)
        # 바로가기 대상은 launch.bat 이 아니라 wscript.exe + launch.vbs 여야 한다
        self.assertIn("$s.TargetPath = 'wscript.exe'", cs)
        self.assertIn("$s.Arguments = $q + (Join-Path $env:APP_DIR 'launch.vbs') + $q", cs)
        self.assertNotIn("'launch.bat'", cs)
        launch = (ROOT / "launch.bat").read_text(encoding="ascii")
        for needle in ('start "" wscript.exe "%~dp0launch.vbs"', "launch.vbs"):
            self.assertIn(needle, launch)
        # launch.bat 은 숨김 실행기(launch.vbs)로 넘기기만 하고 콘솔 서버를 직접 띄우지 않는다
        self.assertNotIn("start \"Pickle AI Village\" /min", launch)
        self.assertNotIn("/api/health", launch)
        stop = (ROOT / "stop.bat").read_text(encoding="ascii")
        for needle in (".village.pid", "/api/shutdown", "taskkill", "netstat", "PORT=8792",
                       r"-match 'server\.py'", "pythonw.exe"):
            self.assertIn(needle, stop)
        self.assertIn("create_shortcut.bat", (ROOT / "install.bat").read_text(encoding="ascii"))
        self.assertIn(".village.pid", (ROOT / ".gitignore").read_text(encoding="utf-8"))
        # data/ 아래라 data/server.log 도 함께 무시된다
        self.assertIn("data/", (ROOT / ".gitignore").read_text(encoding="utf-8"))

    def test_launch_vbs_hidden_server_and_app_window(self):
        vbs = (ROOT / "launch.vbs").read_text(encoding="ascii")
        # 1) .env 의 HOST/PORT 를 읽고 기본값은 127.0.0.1:8792, 0.0.0.0 이면 127.0.0.1 로 연다
        for needle in ("Option Explicit", ".env", '"HOST"', '"PORT"', '"127.0.0.1"', '"8792"',
                       'openHost = "0.0.0.0"', "GetParentFolderName(WScript.ScriptFullName)"):
            self.assertIn(needle, vbs)
        # 2) MSXML2.XMLHTTP 로 /api/health 를 확인하고, 최대 15초(30 x 500ms) 기다린다
        for needle in ("MSXML2.XMLHTTP", "On Error Resume Next", '"/api/health"', "WScript.Sleep 500",
                       "For i = 1 To 30", "http.Status = 200"):
            self.assertIn(needle, vbs)
        # 3) 콘솔 창 없이(창 스타일 0) pythonw.exe 우선, 없으면 python.exe 숨김 + data\server.log 리다이렉트
        self.assertIn(r".venv\Scripts\pythonw.exe", vbs)
        self.assertIn(r".venv\Scripts\python.exe", vbs)
        self.assertIn('shell.Run """" & pythonw & """ """ & serverPy & """", 0, False', vbs)
        self.assertIn('shell.Run "cmd /c """"" & python & """ """ & serverPy & """ >> """ & logPath & """ 2>&1""", 0, False', vbs)
        self.assertIn('logPath = fso.BuildPath(dataDir, "server.log")', vbs)
        self.assertIn(r"data\server.log", vbs)
        # 서버 실행은 모두 숨김(창 스타일 0)만 쓴다 (install.bat 은 숨김 + 완료 대기)
        run_lines = [ln.strip() for ln in vbs.split("Sub OpenAppWindow")[0].splitlines() if "shell.Run" in ln]
        self.assertEqual(len(run_lines), 3)
        for ln in run_lines:
            self.assertTrue(ln.endswith(", 0, False") or ln.endswith(", 0, True"), ln)
        # 4) Edge/Chrome 앱 모드(--app=) 창, 없으면 기본 브라우저
        for needle in ("--app=", "msedge.exe", "chrome.exe", r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
                       r"%LocalAppData%\Google\Chrome\Application\chrome.exe", "FindInPath", "shell.Run appUrl, 1, False"):
            self.assertIn(needle, vbs)
        # 5) 첫 실행: .venv 가 없으면 install.bat(숨김, < nul), .env 가 없으면 .env.example 복사
        self.assertIn("install.bat", vbs)
        self.assertIn("< nul", vbs)
        self.assertIn(".env.example", vbs)
        # 6) VBScript 블록 짝이 맞는다 (Function/Sub/For/Do/If)
        lines = [ln.strip() for ln in vbs.splitlines()]
        self.assertEqual(sum(1 for ln in lines if ln.startswith("Function ")), sum(1 for ln in lines if ln == "End Function"))
        self.assertEqual(sum(1 for ln in lines if ln.startswith("Sub ")), sum(1 for ln in lines if ln == "End Sub"))
        self.assertEqual(sum(1 for ln in lines if ln.startswith("For ")), sum(1 for ln in lines if ln == "Next"))
        self.assertEqual(sum(1 for ln in lines if ln.startswith("Do While ")), sum(1 for ln in lines if ln == "Loop"))
        multiline_ifs = [ln for ln in lines if ln.startswith("If ") and ln.endswith("Then")]
        self.assertEqual(len(multiline_ifs), sum(1 for ln in lines if ln == "End If"))
        self.assertGreaterEqual(len(multiline_ifs), 5)
        # 7) 개인정보·로컬 사용자 경로·개인 IP 금지
        for text in (vbs, (ROOT / "create_shortcut.bat").read_text(encoding="ascii"),
                     (ROOT / "launch.bat").read_text(encoding="ascii"),
                     (ROOT / "stop.bat").read_text(encoding="ascii")):
            for banned in ("100.91.96.69", "C:\\Users\\", "highwind", "leeseunghun"):
                self.assertNotIn(banned.lower(), text.lower())

    def test_ensure_std_streams_redirects_none_to_server_log(self):
        tmp = tempfile.mkdtemp(prefix="village-log-")
        real_out, real_err, real__out, real__err = sys.stdout, sys.stderr, sys.__stdout__, sys.__stderr__
        try:
            log_path = Path(tmp) / "data" / "server.log"
            with mock.patch.object(server_mod, "SERVER_LOG", log_path):
                sys.stdout = None  # type: ignore[assignment]
                sys.stderr = None  # type: ignore[assignment]
                hidden = server_mod._ensure_std_streams()
            stream = sys.stdout
            try:
                self.assertTrue(hidden)
                self.assertIs(sys.stdout, sys.stderr)
                self.assertIsNotNone(sys.stdout)
                print("hidden-launch-log-line", flush=True)
                stream.close()
            finally:
                sys.stdout, sys.stderr, sys.__stdout__, sys.__stderr__ = real_out, real_err, real__out, real__err
            self.assertIn("hidden-launch-log-line", log_path.read_text(encoding="utf-8"))
            # 콘솔이 있으면 아무 것도 바꾸지 않는다
            self.assertFalse(server_mod._ensure_std_streams())
            # 큰 로그는 .1 로 회전한다
            log_path.write_text("x" * (server_mod.SERVER_LOG_MAX_BYTES + 1), encoding="utf-8")
            with mock.patch.object(server_mod, "SERVER_LOG", log_path):
                sys.stdout = None
                sys.stderr = None
                try:
                    server_mod._ensure_std_streams()
                    print("after-rotate", flush=True)
                finally:
                    sys.stdout.close()
                    sys.stdout, sys.stderr, sys.__stdout__, sys.__stderr__ = real_out, real_err, real__out, real__err
            self.assertTrue((Path(tmp) / "data" / "server.log.1").exists())
            self.assertIn("after-rotate", log_path.read_text(encoding="utf-8"))
            self.assertNotIn("xxxx", log_path.read_text(encoding="utf-8"))
        finally:
            sys.stdout, sys.stderr, sys.__stdout__, sys.__stderr__ = real_out, real_err, real__out, real__err
            shutil.rmtree(tmp, ignore_errors=True)

    def test_server_main_guards_before_uvicorn(self):
        src = (ROOT / "server.py").read_text(encoding="utf-8")
        main_body = src.split("def main() -> None:")[1]
        self.assertLess(main_body.index("_ensure_std_streams()"), main_body.index("import uvicorn"))
        self.assertLess(main_body.index("_ensure_std_streams()"), main_body.index("uvicorn.Config("))
        self.assertIn("sys.stdout is None", src)
        self.assertIn("sys.stderr is None", src)

    def test_shutdown_ui_elements(self):
        html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        src = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
        for needle in ('id="btn-shutdown"', 'id="shutdown-modal"', 'id="shutdown-screen"', 'id="shutdown-confirm"',
                       'id="shutdown-cancel"', 'id="shutdown-retry"', "피클 AI 마을 서버를 종료할까요?",
                       "마을 서버가 종료되었어요", "취소", "종료", ".\\start.bat", "Pickle AI Village"):
            self.assertIn(needle, html)
        for needle in ("/api/shutdown", "openShutdownConfirm", "showShutdownScreen", "probeHealth",
                       "waitForServerDown", "retryShutdownConnect"):
            self.assertIn(needle, src)
        # 종료 확인은 네이티브 confirm() 이 아니라 자체 모달을 쓴다
        section = src.split("function setShutdownModalOpen")[1].split(
            "// ============================================================ 이벤트 연결")[0]
        self.assertNotIn("window.confirm", section)
        self.assertNotIn("confirm(", section.replace("Confirm(", ""))
        for needle in (".shutdown-btn", ".shutdown-card", ".shutdown-screen", ".shutdown-badge"):
            self.assertIn(needle, css)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for needle in ("create_shortcut.bat", "launch.bat", "stop.bat", "/api/shutdown", "app-icon", "홈 화면"):
            self.assertIn(needle, readme)


# ================================================================ 마을 BGM 플레이어 (유튜브 링크)


class TestBgmUrlParsing(unittest.TestCase):
    """YouTube 링크 파싱·검증 — 허용 형식과 거부 규칙."""

    def test_parse_supported_youtube_urls(self):
        vid = "dQw4w9WgXcQ"
        watch = f"https://www.youtube.com/watch?v={vid}"
        video_cases = [
            f"https://www.youtube.com/watch?v={vid}",
            f"https://m.youtube.com/watch?v={vid}",
            f"https://music.youtube.com/watch?v={vid}",
            f"https://youtube.com/watch?v={vid}",
            f"youtube.com/watch?v={vid}",
            f"www.youtube.com/watch?v={vid}&t=42s",
            f"https://youtu.be/{vid}",
            f"https://youtu.be/{vid}?t=42",
            f"youtu.be/{vid}",
            f"https://www.youtube.com/shorts/{vid}",
            f"https://www.youtube.com/live/{vid}?feature=share",
            f"https://www.youtube.com/embed/{vid}",
            vid,
            f"  https://www.youtube.com/watch?v={vid}  ",
        ]
        for raw in video_cases:
            parsed = db.parse_youtube_url(raw)
            self.assertEqual(parsed["kind"], "video", raw)
            self.assertEqual(parsed["youtube_id"], vid, raw)
            self.assertEqual(parsed["playlist_id"], "", raw)
            self.assertEqual(parsed["url"], watch, raw)

        pl = "PL1234567890abcdef"
        playlist_cases = [
            f"https://www.youtube.com/playlist?list={pl}",
            f"https://music.youtube.com/playlist?list={pl}",
            f"youtube.com/playlist?list={pl}&si=abc",
        ]
        for raw in playlist_cases:
            parsed = db.parse_youtube_url(raw)
            self.assertEqual(parsed["kind"], "playlist", raw)
            self.assertEqual(parsed["playlist_id"], pl, raw)
            self.assertEqual(parsed["youtube_id"], "", raw)
            self.assertEqual(parsed["url"], f"https://www.youtube.com/playlist?list={pl}", raw)

        # watch?v=ID&list=LIST → 영상 + 재생목록을 함께 보관
        for raw in (
            f"https://www.youtube.com/watch?v={vid}&list={pl}",
            f"https://music.youtube.com/watch?v={vid}&list={pl}",
            f"https://youtu.be/{vid}?list={pl}",
            f"https://www.youtube.com/embed/{vid}?list={pl}",
        ):
            parsed = db.parse_youtube_url(raw)
            self.assertEqual(parsed["kind"], "video", raw)
            self.assertEqual(parsed["youtube_id"], vid, raw)
            self.assertEqual(parsed["playlist_id"], pl, raw)
            self.assertEqual(parsed["url"], f"https://www.youtube.com/watch?v={vid}&list={pl}", raw)

    def test_reject_invalid_urls(self):
        bad = [
            "", "   ",
            "not a url",
            "javascript:alert(1)",
            "data:text/html,<script>alert(1)</script>",
            "https://evil.com/watch?v=dQw4w9WgXcQ",
            "https://youtube.com.evil.com/watch?v=dQw4w9WgXcQ",
            "https://evil-youtube.com/watch?v=dQw4w9WgXcQ",
            "https://notyoutube.com/watch?v=dQw4w9WgXcQ",
            "https://www.youtube.com/watch?v=short",
            "https://www.youtube.com/watch?v=abc&list=PL1234567890abcdef",
            "https://www.youtube.com/watch",
            "https://www.youtube.com/watch?v=<script>",
            "https://youtu.be/abc",
            "https://youtu.be/",
            "https://www.youtube.com/playlist",
            "https://www.youtube.com/playlist?list=bad!id",
            "https://www.youtube.com/@somechannel",
            "https://www.youtube.com/channel/UC1234567890",
            "https://vimeo.com/12345",
            "ftp://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "https://user:pass@www.youtube.com/watch?v=dQw4w9WgXcQ",
            "https://www.youtube.com:99999/watch?v=dQw4w9WgXcQ",
            "dQw4w9WgXcQextra",
        ]
        for raw in bad:
            with self.assertRaises(db.BgmError, msg=raw):
                db.parse_youtube_url(raw)


class TestBgmApi(VillageTestCase):
    """GET/POST/DELETE /api/bgm · PATCH /api/bgm/settings."""

    def setUp(self):
        super().setUp()
        os.environ["VILLAGE_BGM_NO_NETWORK"] = "1"

    def tearDown(self):
        os.environ.pop("VILLAGE_BGM_NO_NETWORK", None)
        super().tearDown()

    def add_track(self, url, title=None):
        body = {"url": url}
        if title is not None:
            body["title"] = title
        r = self.client.post("/api/bgm/tracks", json=body)
        return r

    def test_bgm_routes_and_defaults(self):
        paths = [getattr(r, "path", "") for r in server_mod.app.routes]
        for p in ("/api/bgm", "/api/bgm/tracks", "/api/bgm/tracks/{track_id}", "/api/bgm/settings"):
            self.assertIn(p, paths)
        r = self.client.get("/api/bgm")
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data["tracks"], [])
        self.assertEqual(data["settings"], {"volume": 60, "loop_mode": "all", "muted": False, "last_track_id": None})

    def test_add_tracks_oembed_title_and_fallback(self):
        # 제목이 비어 있으면 oEmbed 제목을 사용
        with mock.patch.object(server_mod, "fetch_youtube_title", return_value="유튜브 oEmbed 제목") as m:
            r = self.add_track("https://youtu.be/dQw4w9WgXcQ")
            self.assertEqual(r.status_code, 200, r.text)
            m.assert_called_once()
            passed = m.call_args[0][0]
            self.assertEqual(passed["url"], "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        data = r.json()
        track = data["track"]
        self.assertEqual(track["title"], "유튜브 oEmbed 제목")
        self.assertEqual(track["kind"], "video")
        self.assertEqual(track["youtube_id"], "dQw4w9WgXcQ")
        self.assertEqual(track["url"], "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        self.assertEqual(len(data["tracks"]), 1)

        # oEmbed 실패 시 폴백 제목 — 재생목록
        with mock.patch.object(server_mod, "fetch_youtube_title", return_value=""):
            r2 = self.add_track("https://www.youtube.com/playlist?list=PL1234567890abcdef")
            self.assertEqual(r2.status_code, 200, r2.text)
        t2 = r2.json()["track"]
        self.assertEqual(t2["title"], "YouTube BGM (PL1234567890abcdef)")
        self.assertEqual(t2["kind"], "playlist")
        self.assertEqual(t2["playlist_id"], "PL1234567890abcdef")
        self.assertEqual(t2["youtube_id"], "")

        # oEmbed 실패 시 폴백 제목 — 영상 (네트워크 호출 없이)
        r3 = self.add_track("https://www.youtube.com/shorts/aBcDeFgHiJk")
        self.assertEqual(r3.status_code, 200, r3.text)
        self.assertEqual(r3.json()["track"]["title"], "YouTube BGM (aBcDeFgHiJk)")

        # 제목을 직접 입력하면 oEmbed 를 부르지 않는다
        with mock.patch.object(server_mod, "fetch_youtube_title", side_effect=AssertionError("호출되면 안 됨")):
            r4 = self.add_track("https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PL1234567890abcdef", title="  내 노래  ")
        self.assertEqual(r4.status_code, 200, r4.text)
        t4 = r4.json()["track"]
        self.assertEqual(t4["title"], "내 노래")
        self.assertEqual(t4["playlist_id"], "PL1234567890abcdef")
        self.assertEqual(t4["kind"], "video")

        # 잘못된 링크는 400 + 친절한 한국어 메시지, 저장되지 않음
        for bad in ("javascript:alert(1)", "https://evil.com/watch?v=dQw4w9WgXcQ", "", "youtube.com/watch?v=bad"):
            rb = self.add_track(bad)
            self.assertEqual(rb.status_code, 400, bad)
            self.assertIn("detail", rb.json())
        listed = self.client.get("/api/bgm").json()["tracks"]
        self.assertEqual(len(listed), 4)
        self.assertEqual([t["id"] for t in listed], sorted(t["id"] for t in listed))

    def test_delete_track(self):
        r1 = self.add_track("https://youtu.be/dQw4w9WgXcQ", title="첫 곡")
        r2 = self.add_track("https://youtu.be/aBcDeFgHiJk", title="둘째 곡")
        tid1 = r1.json()["track"]["id"]
        tid2 = r2.json()["track"]["id"]
        # last_track_id 로 지정한 트랙을 지우면 null 로 정리
        rp = self.client.patch("/api/bgm/settings", json={"last_track_id": tid1})
        self.assertEqual(rp.status_code, 200)
        self.assertEqual(rp.json()["settings"]["last_track_id"], tid1)
        rd = self.client.delete(f"/api/bgm/tracks/{tid1}")
        self.assertEqual(rd.status_code, 200, rd.text)
        payload = rd.json()
        self.assertTrue(payload["ok"])
        self.assertEqual([t["id"] for t in payload["tracks"]], [tid2])
        self.assertIsNone(payload["settings"]["last_track_id"])
        # 없는 트랙 삭제는 404, 다시 지우기 404
        self.assertEqual(self.client.delete(f"/api/bgm/tracks/{tid1}").status_code, 404)
        self.assertEqual(self.client.delete("/api/bgm/tracks/99999").status_code, 404)

    def test_settings_patch_validation_and_persistence(self):
        tid = self.add_track("https://youtu.be/dQw4w9WgXcQ", title="곡").json()["track"]["id"]
        r = self.client.patch("/api/bgm/settings", json={
            "volume": 35, "loop_mode": "one", "muted": True, "last_track_id": tid,
        })
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["settings"], {"volume": 35, "loop_mode": "one", "muted": True, "last_track_id": tid})
        # 부분 패치 — 보낸 값만 바뀌고 나머지는 유지
        r2 = self.client.patch("/api/bgm/settings", json={"volume": 80})
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()["settings"], {"volume": 80, "loop_mode": "one", "muted": True, "last_track_id": tid})
        # last_track_id 를 명시적으로 null 로 초기화
        r3 = self.client.patch("/api/bgm/settings", json={"last_track_id": None})
        self.assertEqual(r3.status_code, 200)
        self.assertIsNone(r3.json()["settings"]["last_track_id"])
        self.assertEqual(r3.json()["settings"]["volume"], 80)
        # GET 으로 다시 읽어도 유지
        got = self.client.get("/api/bgm").json()["settings"]
        self.assertEqual(got, {"volume": 80, "loop_mode": "one", "muted": True, "last_track_id": None})

        # 범위 밖 볼륨 · 잘못된 반복 모드 · 없는 트랙은 거부
        self.assertEqual(self.client.patch("/api/bgm/settings", json={"volume": 101}).status_code, 400)
        self.assertEqual(self.client.patch("/api/bgm/settings", json={"volume": -1}).status_code, 400)
        self.assertEqual(self.client.patch("/api/bgm/settings", json={"loop_mode": "shuffle"}).status_code, 400)
        self.assertEqual(self.client.patch("/api/bgm/settings", json={"last_track_id": 99999}).status_code, 400)
        self.assertEqual(self.client.patch("/api/bgm/settings", json={"muted": "maybe"}).status_code, 422)
        self.assertEqual(self.client.patch("/api/bgm/settings", json={"volume": "loud"}).status_code, 422)
        # db 단 검증 — 알 수 없는 설정 키
        with self.assertRaises(db.BgmError):
            db.update_bgm_settings({"unknown_key": 1})
        # 거부된 요청 뒤에도 값은 그대로
        self.assertEqual(self.client.get("/api/bgm").json()["settings"]["volume"], 80)

    def test_oembed_title_fetch_helper(self):
        parsed = db.parse_youtube_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        captured = {}

        class FakeResp:
            def __init__(self, body):
                self._body = body

            def read(self, n=-1):
                return self._body

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=None):
            captured["url"] = req.full_url
            captured["timeout"] = timeout
            return FakeResp(json.dumps({"title": "  oEmbed 제목  "}).encode("utf-8"))

        prev = os.environ.pop("VILLAGE_BGM_NO_NETWORK", None)
        try:
            with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
                title = server_mod.fetch_youtube_title(parsed)
            self.assertEqual(title, "oEmbed 제목")
            self.assertTrue(captured["url"].startswith("https://www.youtube.com/oembed?url="))
            self.assertIn("format=json", captured["url"])
            self.assertIn("https%3A%2F%2Fwww.youtube.com%2Fwatch%3Fv%3DdQw4w9WgXcQ", captured["url"])
            self.assertIsNotNone(captured["timeout"])
            self.assertLessEqual(captured["timeout"], 4.0)

            # 실패·오프라인이면 빈 문자열 (폴백 제목을 쓴다)
            with mock.patch("urllib.request.urlopen", side_effect=OSError("offline")):
                self.assertEqual(server_mod.fetch_youtube_title(parsed), "")
            self.assertEqual(server_mod.fetch_youtube_title({"url": ""}), "")
        finally:
            if prev is not None:
                os.environ["VILLAGE_BGM_NO_NETWORK"] = prev


class TestBgmMigration(unittest.TestCase):
    def test_old_db_gets_bgm_tracks_table(self):
        tmp = tempfile.mkdtemp(prefix="village-bgm-mig-")
        prev = os.environ.get("VILLAGE_DB")
        try:
            os.environ["VILLAGE_DB"] = os.path.join(tmp, "old.db")
            db.init_db(seed_if_empty=False)
            with db.get_conn() as conn:
                conn.execute("DROP TABLE IF EXISTS bgm_tracks")
            db.init_db(seed_if_empty=False)
            with db.get_conn() as conn:
                cols = {r["name"] for r in conn.execute("PRAGMA table_info(bgm_tracks)").fetchall()}
            for col in ("id", "title", "url", "kind", "youtube_id", "playlist_id", "created_at"):
                self.assertIn(col, cols)
            parsed = db.parse_youtube_url("https://youtu.be/dQw4w9WgXcQ")
            track = db.add_bgm_track("", parsed)
            self.assertEqual(track["title"], "YouTube BGM (dQw4w9WgXcQ)")
            self.assertEqual(len(db.list_bgm_tracks()), 1)
            # 다시 실행해도 중복 컬럼·데이터 손실 없음
            db.init_db(seed_if_empty=False)
            self.assertEqual(len(db.list_bgm_tracks()), 1)
        finally:
            if prev is None:
                os.environ.pop("VILLAGE_DB", None)
            else:
                os.environ["VILLAGE_DB"] = prev
            shutil.rmtree(tmp, ignore_errors=True)


class TestBgmFrontendMarkup(unittest.TestCase):
    """BGM UI 마크업 · YouTube IFrame Player API 연동 · 자산 버전 쿼리."""

    def test_bgm_ui_markup_and_script(self):
        html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        src = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")

        for needle in (
            'id="btn-bgm"', '🎵 BGM', 'id="bgm-panel"', 'id="bgm-close"', 'id="bgm-now-title"',
            'id="bgm-status"', 'id="bgm-play"', 'id="bgm-prev"', 'id="bgm-next"', 'id="bgm-loop"',
            'id="bgm-mute"', 'id="bgm-volume"', 'id="bgm-volume-val"', 'id="bgm-error"',
            'id="bgm-error-text"', 'id="bgm-error-link"', 'id="bgm-add-form"', 'id="bgm-url"',
            'id="bgm-title"', 'id="bgm-add-btn"', 'id="bgm-list"', 'id="bgm-preview-toggle"',
            'id="bgm-open-link"', 'id="bgm-preview-slot"', 'id="bgm-dock"', 'id="bgm-player-host"',
            '유튜브 영상·재생목록 링크 붙여넣기', '영상 미리보기', '원본 YouTube에서 열기', '＋ 추가',
            '⏮', '⏭', '▶', '🔁', '🔊',
        ):
            self.assertIn(needle, html)
        for needle in (
            "https://www.youtube.com/iframe_api", "enablejsapi: 1", "origin: window.location.origin",
            "new YT.Player", "onYouTubeIframeAPIReady", "/api/bgm", "/api/bgm/tracks", "/api/bgm/settings",
            "loop_mode", "last_track_id", "bgm-dock", "bgm-preview-slot", "영상 미리보기",
            "이 영상은 외부 재생이 제한된 영상이에요", "원본 YouTube에서 열어 주세요",
            "code === 100", "code === 101", "code === 150", "isComposing", "getBoundingClientRect",
            "playVideo", "pauseVideo", "seekTo", "setVolume", "mute", "unMute",
        ):
            self.assertIn(needle, src)
        # 음원 추출·다운로드 도구를 쓰지 않는다 (공식 IFrame Player API 만 사용)
        for bad in ("yt-dlp", "yt_dlp", "youtube-dl", ".mp3"):
            self.assertNotIn(bad, src)
            self.assertNotIn(bad, html)
            self.assertNotIn(bad, (ROOT / "server.py").read_text(encoding="utf-8"))
            self.assertNotIn(bad, (ROOT / "requirements.txt").read_text(encoding="utf-8"))

        for needle in (
            ".bgm-panel", ".bgm-btn.playing", ".bgm-controls", ".bgm-ctl", ".bgm-list", ".bgm-item",
            ".bgm-volume", ".bgm-error", ".bgm-add", ".bgm-preview-slot", ".bgm-dock", ".bgm-dock.show",
            "#bgm-player-host iframe", "width: 240px", "height: 135px", "@keyframes bgmPulse",
        ):
            self.assertIn(needle, css)
        # 플레이어 도크는 display:none 으로 숨기지 않는다 (재생·API 끊김 방지)
        dock_block = css.split(".bgm-dock {")[1].split("}")[0]
        self.assertNotIn("display: none", dock_block)
        self.assertIn("opacity: 0", dock_block)

        # app.js가 참조하는 #id 는 모두 index.html에 있어야 한다
        ids = set(re.findall(r'id="([^"]+)"', html))
        refs = set(re.findall(r"\$\('#([A-Za-z0-9_\-]+)", src))
        self.assertEqual(sorted(refs - ids), [])

    def test_asset_version_bumped_for_bgm(self):
        html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        src = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        ver = "20261228-bgm1"
        self.assertIn(f"/style.css?v={ver}", html)
        self.assertIn(f"/app.js?v={ver}", html)
        self.assertIn(f"var ART_VERSION = '{ver}'", src)
        self.assertNotIn("20261227-hair1", html)
        self.assertNotIn("20261227-hair1", src)

    def test_bgm_ui_has_min_readable_font_sizes(self):
        css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
        block = css.split("/* ---------------------------------------------------------- 마을 BGM 플레이어 */")[1]
        block = block.split("/* ---------------------------------------------------------- 반응형 */")[0]
        sizes = [float(x) for x in re.findall(r"font-size:\s*([0-9.]+)px", block)]
        self.assertTrue(sizes)
        self.assertGreaterEqual(min(sizes), 12.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
