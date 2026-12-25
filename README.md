# 🏡 pickle-ai-village — 피클 AI 마을

**피클(Pickle)이 촌장(허브)**이 되어, Claude Code · Codex · Gemini · Meta Muse · Naver Bird · 모두의 AI(에이닷올 · 이음큐브 · 톡톡박사) 같은 여러 AI 에이전트가 **한 마을에서 지시·협업·보고**를 주고받는 **PC용 독립 웹앱**입니다.

- 2D 도트/RPG 스타일 마을 화면 (자체 Canvas 픽셀아트 배경 · 외부 CDN 0)
- **캐릭터 스킨 28종**: 강C님 `agent-village` 아트(MIT)의 캐릭터 27종(`codex`·`gemini`·`s_01`~`s_25`)과 자체 민트 도트 **피클 촌장(`pickle`)**, 마을 소품(나무·꽃·우체통·간판·왕관·편지·반짝이)
- 주민 상태: 🟢 **일하는 중**(이동·작업 애니메이션) · 🔴 **확인/수동 입력 필요**(손들기) · ⚪ **쉬는 중**(수면 zZ)
- 낮/밤 마을 전환 토글 · 조직도 보기 · 좌하단 `마을 밖` 트레이 · 우편함 뱃지
- 주민을 클릭하면 상세 패널: 도트/캐릭터 초상화 · 역할 · 어댑터 · 연결 진단 · 작업/대화 이력 · **지시 보내기** · **협업 요청** · **수동 핸드오프 결과 붙여넣기** · **캐릭터 스킨 변경** · **상관/부하 설정**
- 주민을 **드래그**해 마을 안 원하는 자리에 배치(위치 저장·재시작 후에도 유지), 상세 패널의 `위치 초기화`로 자동 배치로 복귀
- 기본 포트 `127.0.0.1:8792` (에이전트빌리지 기본 8791과 충돌 방지, `.env`로 변경)
- Windows 우선 지원 + macOS/Linux 호환 · 모바일(같은 와이파이)에서도 열 수 있는 반응형 레이아웃

---

## ⚡ 빠른 시작

### Windows (권장)

1. [Python 3.10+](https://www.python.org/downloads/) 와 [Git](https://git-scm.com/) 설치 (설치 시 **Add Python to PATH** 체크)
2. 저장소 받기
   ```bat
   git clone https://github.com/YOUR_USER/pickle-ai-village.git
   cd pickle-ai-village
   ```
3. 설치
   ```bat
   install.bat
   ```
4. 실행
   ```bat
   start.bat
   ```
   → 브라우저가 `http://127.0.0.1:8792` 로 자동으로 열립니다.

### macOS / Linux

```bash
git clone https://github.com/YOUR_USER/pickle-ai-village.git
cd pickle-ai-village
./install.sh
./start.sh
```

### 설정 (.env)

`install` 이 `.env.example` → `.env` 로 복사합니다. 필요할 때만 열어 고치세요.

| 변수 | 기본 | 설명 |
|---|---|---|
| `HOST` | `127.0.0.1` | 접속 주소. 같은 와이파이의 폰에서 보려면 `0.0.0.0` |
| `PORT` | `8792` | 포트 |
| `BRIDGE_DIR` | (빈 값) | GitHub 우편함 저장소(`pickle-claude-bridge` 등) 로컬 클론 경로. 비우면 우편함 기능만 꺼짐 |
| `BRIDGE_GIT_SYNC` | (비움 = 자동) | 우편함 자동 git 동기화. `BRIDGE_DIR`이 origin 리모트가 있는 git 저장소면 자동 켜짐. `0`/`false`/`off`/`no`로 끔 |
| `BRIDGE_GIT_INTERVAL_S` | `30` | 수신 폴링에서 `git pull` 하는 최소 간격(초). 안전 최소 5초 |
| `BRIDGE_GIT_COMMIT` / `BRIDGE_GIT_PUSH` | `0` | (예전 수동 플래그) `BRIDGE_GIT_SYNC=0`으로 자동 동기화를 끈 경우에만 로컬 commit / push |
| `BRIDGE_POLL_S` | `60` | 우편함 자동 폴링 주기(초) |
| `MODEL_API_KEY` 등 | (없음) | API 키. **주민 설정에는 키가 아니라 변수 이름(`env_var`)만 저장** |

---

## 🖥 화면 사용법

1. **상단 HUD** — 나무 프레임 마을 현황판(🟢 일하는 중 / 🔴 확인 필요 / ⚪ 쉬는 중 / 우편함 뱃지), 우측 액션 바(`🌙/☀️ 낮·밤 전환`, `조직도 보기`, `목록·로그 토글`, `우편함 동기화`, `＋ 새 주민 추가`)
2. **마을 캔버스** — 중앙 민트 돌바닥 광장의 촌장 우체국 앞에 **피클 촌장**이 있고, 나머지 주민은 각자 스킨 캐릭터로 광장에 모여 있습니다. 주민 이름표 또는 캐릭터를 누르면 오른쪽 **상세 패널**이 열리고, 주민을 **드래그**하면 그 자리로 이동해 위치가 저장됩니다(`위치 초기화`로 자동 배치 복귀).
   - 상태별 애니메이션: 일하는 중 `walkA↔walkB`/`work` · 확인 필요 `raise`(점프) · 쉬는 중 `sleep`+`zZ` · 완료 직후 `cheer` · 실패 `oops` · 편지 전달 `phone`
   - 우편함에 새 편지가 있으면 우체통 깃발이 올라가고 반짝입니다. 작업을 보내면 주민 사이로 편지가 날아갑니다.
3. **상세 패널** (주민을 누르면 열리고, 기본은 💬 **대화** 탭 · ⚙️ **작업 · 설정** 탭)
   - 💬 **대화 탭 (기본)** — 주민에게 직접 질문하고 말풍선 타임라인으로 회신을 주고받습니다. `Enter` 전송 · `Shift+Enter` 줄바꿈(한글 IME 조합 중 Enter는 전송하지 않음), 긴 답변도 줄바꿈 그대로 보여 주며 `질문 복사`·`답변 복사`가 됩니다. 새로고침해도 `tasks`·`messages` 기록을 되읽어 대화가 그대로 남습니다.
     - `working`/`queued` 상태는 점 3개(…) 대기 말풍선과 `응답 생성 중…` 배지로 표시됩니다.
     - **수동 핸드오프 주민(네이버 버드·모두의 AI 3사)** — 대화창 안의 인라인 회신 카드에서 `📋 지시 복사` → `앱 열기` → 결과를 붙여넣고 `✅ 회신 등록`을 누르면 바로 왼쪽 AI 말풍선으로 바뀝니다(입력 중인 내용은 자동 갱신에도 보존).
     - **피클 촌장(우편함)** — `우편함에 편지를 보냈어요 · 회신 대기 중` 안내 말풍선이 뜨고, 답장 편지가 도착하면 자동으로 완료됩니다.
     - 대화가 없으면 `아직 대화가 없어요. 아래에서 첫 질문을 보내 보세요!` 안내와 추천 질문 칩이 나오며, 칩을 누르면 입력창에 채워집니다.
   - ⚙️ **작업 · 설정 탭** — 연결 진단, 진행 중인 작업, 지시 보내기, 협업 요청, 활동 이력, 편집·스킨·위치 초기화·삭제
     - 🩺 **연결 진단** — CLI 설치 여부, API 키 환경변수 설정 여부, 프록시 연결 상태를 값 노출 없이 확인
   - ✋ **진행 중인 작업** — 수동 핸드오프 카드의 `📋 지시 복사` → 해당 AI에 붙여넣기 → 결과를 붙여넣고 `✅ 결과 제출 · 완료 보고` → 촌장·상관에게 자동 보고
   - 📨 **지시 보내기** — 보내는 사람(기본 촌장) 선택, `부하에게도 연쇄 전달` 체크 시 조직도 아래 부하들에게도 같은 지시가 전달됩니다
   - 🤝 **다른 주민에게 협업 요청** — 주민 → 주민 위임 작업
   - 🎨 **캐릭터 스킨** — `✏️ 편집` 모달에서 스킨 갤러리(33종)를 눌러 원하는 캐릭터로 바로 변경
   - ✏️ **편집 / 🗑 삭제** — 이름·역할·색·스킨·상관·마을 안팎·어댑터 설정. 촌장은 다른 주민을 촌장으로 지정하기 전에는 삭제할 수 없습니다
4. **최근 작업 / 실시간 활동 로그 / 우편함**
   - 작업 상태: ⏳ 대기 · 🟢 진행 중 · ✋ 입력 대기 · ✅ 완료 · ❌ 실패 · 🚫 취소
   - 우편함: 받은 편지 📥 · 보낸 편지 📤, `보관`을 누르면 저장소의 `archive/`로 이동
5. **PC / 모바일 동적 UI** — 캔버스가 창 크기(`ResizeObserver` + `devicePixelRatio`)에 맞춰 실시간 리사이즈됩니다.
   - **PC 와이드 화면**: 마을이 화면 전체를 채우고(좌우는 잔디·숲으로 자연스럽게 연장) 좌상단 현황판 · 우상단 액션 바 · 우측 슬라이드 상세 드로어
   - **모바일(≤768px)**: 광장 중심 자동 줌 + 빈 땅 한 손가락 드래그 패닝(주민 위를 드래그하면 주민 이동), 컴팩트 HUD(버튼 가로 스크롤·44px 터치), 상세 패널은 하단 바텀시트 드로어
6. **모바일 접속** — PC의 `.env`에서 `HOST=0.0.0.0` 으로 바꾸고 재시작한 뒤, 폰에서 `http://<PC 내부 IP>:8792` 접속 (집 와이파이 안에서만 사용하세요)

---

## 🎨 캐릭터 스킨과 아트 출처

- 기본 매핑: 피클 촌장 `s_03`(연두머리 초록 인형 + `crown.webp`) · Claude Code `s_08` · Codex `codex` · Gemini `gemini` · 메타 뮤즈 `s_15` · 네이버 버드 `naver_bird`(소녀) · 에이닷올 `s_01` · 이음큐브 `s_14` · 톡톡박사 `s_10`
- `skin` 값은 `pickle`(민트 도트 폴백) · `naver_bird`(네이버 버드 소녀) · `naver_bird_boy`(네이버 버드 소년) · `codex` · `codex_girl` · `gemini` · `gemini_girl` · `pickle_boy` · `s_01` ~ `s_25` 중 하나이며 비워 두면 비슷한 기본 캐릭터가 자동 배정됩니다.
- 새 커스텀 캐릭터 5종(`naver_bird`, `naver_bird_boy`, `codex_girl`, `gemini_girl`, `pickle_boy`)은 흰 배경을 가장자리 BFS flood-fill 로 지워 투명 WebP 12프레임으로 만들었습니다(내부 흰색은 불투명 유지, 높이 208px·발끝 하단 기준선 통일).
- 기존 DB의 옛 기본 스킨(촌장 `pickle`, 네이버 버드 `s_03`)은 서버를 다시 시작할 때 자동으로 `s_03` / `naver_bird` 로 이동합니다(사용자가 직접 고른 다른 스킨은 유지).
- 아트 파일은 `web/art/<skin>/<frame>.webp` 와 `web/art/props/` 에 있습니다. (idle · walkA · walkB · work · raise · sleep · cheer · oops · wave · phone · tea · portrait)
- 캐릭터·소품 이미지 출처: **agent-village — 강C (MIT License, Copyright (c) 2026 강C)**. 원본 PNG를 WebP로 축소·재인코딩해 포함했습니다.
  - 라이선스 원문: [`web/art/LICENSE-agent-village.txt`](web/art/LICENSE-agent-village.txt)
  - 전체 고지: [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)
- 이미지 로딩에 실패하면 자동으로 도트 캐릭터 폴백으로 그려 화면이 깨지지 않습니다.

---

## 🤖 AI별 실제 연동 방식 (2026-12 기준)

| AI | 어댑터 | 실제 연동 방식 | 현재 한계 · 준비물 |
|---|---|---|---|
| **피클 촌장** | `bridge` | `pickle-claude-bridge` 우편함의 `to-pickle/`에 편지를 씀. 새 편지가 오면 🔴으로 깜빡이고 `reply_to` 답장으로 자동 완료 | `BRIDGE_DIR` 설정 필요. 피클 앱은 몇 분 간격으로 우편함을 읽는 비동기 편지 방식 |
| **Claude Code** | `cli` | 이 PC의 `claude -p "{prompt}"` 실행 (또는 `bridge`로 `to-claude/`에 편지) | `claude` CLI 설치·로그인 필요 |
| **Codex** | `cli` | `codex exec "{prompt}"` 실행 | `codex` CLI 설치 필요 |
| **Gemini** | `cli` | `gemini -p "{prompt}"` 실행 (`agy` 등 다른 명령은 편집에서 변경) | CLI 설치 필요 |
| **Muse Code** | `cli` | `muse -p "{prompt}"` (프리셋) | CLI 인자 형식은 `muse --help`로 확인 후 수정 (**미검증**) |
| **Meta Muse (메타 뮤즈)** | `openai_compat` | Meta 공식 Model API `https://api.meta.ai/v1` — OpenAI 호환 `/chat/completions`, 모델 `muse-wonder-1.0`(예시) | `.env`에 `MODEL_API_KEY` 필요. 실제 호출은 유료 키로만 검증 가능 (**미검증**) |
| **Naver Bird (네이버 버드)** | `manual_handoff` (기본) | 지시 복사 → NAVER 앱 '버드'에서 작업 → 결과 붙여넣기 | **공식 외부 연동 API 아직 없음**(내년 초 예정) |
| ↳ Naver Bird (비공식) | `http_proxy` | 오픈소스 로컬 프록시(예: Birdomation `http://127.0.0.1:8095/v1/chat/completions`)를 사용자가 직접 켰을 때 연동 | 비공식 · 사용자가 로컬에서 직접 실행해야 함 |
| **모두의 AI · 에이닷올(SKT)** | `manual_handoff` | `ai4all.go.kr` 또는 에이닷에서 지시 복사 → 결과 붙여넣기 | **공개 호출 API 없음** — 추후 공식 API가 열리면 `openai_compat`/`http_proxy`로 교체 |
| **모두의 AI · 이음큐브(KT)** | `manual_handoff` | 위와 동일 | 위와 동일 |
| **모두의 AI · 톡톡박사(카카오)** | `manual_handoff` | 위와 동일 | 위와 동일 |
| Ollama / OpenAI / OpenRouter / vLLM 등 | `openai_compat` | OpenAI Chat Completions 호환 서버 | `base_url`·`model`·`env_var` 지정. Ollama는 키 불필요 |
| 사내 웹훅 · 자체 에이전트 서버 | `http_proxy` | JSON 템플릿(`{prompt}` `{title}` `{agent}`)으로 요청 → `response_path`로 응답 추출 | 엔드포인트 필요 |

> **메모** — 네이버 버드·모두의 AI 3사는 공식 API가 없어 기본 프리셋이 **수동 핸드오프 카드**입니다. 나중에 공식 API가 공개되면 주민 편집에서 어댑터만 `openai_compat`/`http_proxy`로 바꾸면 됩니다(프리셋 슬롯이 준비되어 있음).

### 기본 주민 조직도 (편집 가능)

```
피클 촌장 (👑)
├─ Claude Code ── Codex
│                └─ Gemini
└─ 메타 뮤즈 ── 네이버 버드
                ├─ 에이닷올
                ├─ 이음큐브
                └─ 톡톡박사
```

- `상관`을 바꾸면 즉시 조직도가 바뀌고, 순환(부하를 상관으로 지정 등)은 자동으로 막힙니다.
- `부하에게도 연쇄 전달`을 체크해 지시하면 상관 → 부하 → 손자의 순서로 같은 지시가 전달됩니다.

---

## 🏡 pickle-claude-bridge 우편함 연결

1. 우편함 저장소를 PC에 클론합니다 (예: `git clone https://github.com/owner/your-bridge-repo.git pickle-claude-bridge`).
2. `.env` 에 `BRIDGE_DIR` 경로를 적습니다.
   ```env
   BRIDGE_DIR=C:\Users\YOUR_USER\pickle-claude-bridge
   ```
3. 앱을 다시 시작하면 상단 `📮 우편함 연결` 이 켜집니다. (60초마다 자동 폴링, `POST /api/bridge/sync`로 수동 동기화)

### 자동 Git 동기화 (기본 켜짐)

`BRIDGE_DIR`이 **origin 리모트가 있는 git 저장소**이고 PC에 `git`이 있으면 별도 설정 없이 자동으로 켜집니다. (끄려면 `.env`에 `BRIDGE_GIT_SYNC=0`, 최소 pull 간격은 `BRIDGE_GIT_INTERVAL_S`, 기본 30초)

- **발신 시 (편지를 쓴 직후)** — 공유 락 안에서 `git pull --rebase --autostash` → **방금 쓴 편지 파일만** `git add` → `git commit -m "village: letter to <받는이>"` → `git push`. 사용자의 다른 로컬 변경(미커밋·스테이징된 파일)은 스테이징·커밋하지 않습니다.
- **수신 폴링 시** — `BRIDGE_POLL_S` 폴링에서 `BRIDGE_GIT_INTERVAL_S` 쿨다운마다 `git pull --rebase --autostash`. 실패해도 로그·진단에만 남기고 로컬 편지 스캔은 계속합니다. 충돌로 멈춘 rebase는 자동으로 `rebase --abort` 합니다. `POST /api/bridge/sync` 수동 동기화는 쿨다운을 무시하고 바로 pull합니다.
- **실패해도 편지는 안전** — push가 실패하면 편지는 로컬에 남고 작업은 `✋ 확인 대기` 상태를 유지하며, 안내 메타(`bridge_git_pushed`, `bridge_git_status`, `bridge_git_error`)에 결과가 기록됩니다. 주민 상세의 `🩺 연결 진단`에서 git 저장소·origin·자동 동기화 활성 여부와 최근 pull/push 상태·오류를 확인할 수 있습니다.
- **전제 조건 (PC에서 한 번만)** — PC에 Git 설치 + `git push`가 프롬프트 없이 되도록 자격 증명 준비:
  - Windows: Git for Windows에 포함된 **Git Credential Manager**가 첫 push 때 브라우저 로그인으로 토큰을 저장합니다.
  - macOS: **Keychain** 자격 증명 또는 SSH 키.
  - SSH 리모트(`git@github.com:...`)라면 **SSH 키가 ssh-agent에 등록**돼 있어야 합니다.
  - 앱은 자격 증명 입력에서 멈추지 않도록 `GIT_TERMINAL_PROMPT=0`으로 git을 실행하므로, 로그인이 안 돼 있으면 push가 실패로 기록됩니다. 로컬 클론에서 `git pull` / `git push`가 한 번 성공하는지 확인한 뒤 사용하세요.

### 우편함 규칙

- 폴더: `to-pickle/`(피클), `to-claude/`(Claude Code), `to-gemini/`(Gemini), `to-<이름>/`(자유), `archive/`
- 편지 파일: `{YYYYMMDD}T{HHMMSS}-{보낸이}-{제목}.md`, 머리말
  ```
  ---
  id: 20261225T194500-pickle
  from: pickle
  to: claude-code
  created: 2026-12-25T19:45:00+09:00
  subject: 제목
  reply_to: to-claude/20261225T194000-pickle-질문.md
  task_id: t_xxxxxxxxxx
  ---

  본문...
  ```
- **들어오는 편지**: `folder`가 주민의 `config.folder`와 같은 주민에게 📮 알림이 가고 상태가 🔴 확인 필요가 됩니다. (예: `to-claude/` → Claude Code, `to-pickle/` → 피클 촌장)
- **답장 자동 완료**: 대기 중인 `bridge` 작업의 편지 경로와 `reply_to`가 같으면 그 작업이 자동으로 완료 처리되고 촌장·상관에게 보고됩니다.
- **보내는 편지**: 주민의 어댑터를 `bridge`(우편함 편지)로 두면 지시를 편지로 써서 해당 폴더에 넣습니다.
- 이미 동기화한 편지는 중복 처리하지 않고, 앱이 보낸 편지(발신 기록 있음)도 다시 읽지 않습니다. 앱은 편지를 고치거나 지우지 않습니다 — `보관`만 `archive/`로 옮깁니다.
- git 자동 동기화는 `BRIDGE_DIR`이 origin 리모트가 있는 git 저장소이면 **기본 켜짐**입니다. 끄려면 `.env`에 `BRIDGE_GIT_SYNC=0`을 넣으세요(그때는 예전처럼 `BRIDGE_GIT_COMMIT=1`/`BRIDGE_GIT_PUSH=1`로 로컬 커밋·push만 수동으로 켤 수 있습니다).

---

## 👥 새 에이전트(주민) 추가하기

### UI에서
`＋ 새 주민 추가` → 프리셋 칩 중 하나를 고르면 이름·역할·색·어댑터 설정이 자동으로 채워집니다.
(프리셋: Meta Muse · Claude Code · Codex · Gemini · Muse Code CLI · Naver Bird 수동/로컬 프록시 · 모두의 AI 3사 · 피클 촌장 · Ollama · OpenAI 호환 · CLI · HTTP 프록시 · 수동 핸드오프)

직접 입력할 수 있는 항목:
- **CLI**: `command`, `args`(한 줄에 하나, `{prompt}` 자리에 지시문), `cwd`, `timeout_s`, `folder`(우편함 받는 폴더, 선택)
- **OpenAI 호환 API**: `base_url`, `model`, `env_var`(키 환경변수 **이름**), `temperature`, `max_tokens`, `timeout_s`, `system_prompt`
- **HTTP 프록시**: `url`, `method`, `body_template`(JSON), `response_path`, `env_var`(Bearer 토큰 환경변수 이름), `timeout_s`
- **수동 핸드오프**: `app_name`, `app_url`, `steps`(한 줄에 하나)
- **우편함 편지**: `folder`, `bridge_from`, `bridge_to`, `app_name`

### API로

```bash
curl -X POST http://127.0.0.1:8792/api/agents -H "Content-Type: application/json" -d '{
  "name": "로컬 올라마", "role": "로컬 LLM", "adapter_type": "openai_compat", "color": "#94a3b8",
  "boss_id": "pickle",
  "config": {"base_url": "http://127.0.0.1:11434/v1", "model": "qwen2.5:7b", "env_var": ""}
}'
```

`config/agents.example.json` 은 DB가 비어 있을 때 자동으로 채워지는 **기본 주민 프리셋**입니다. 직접 채우고 싶으면 파일을 고친 뒤 `data/village.db`를 지우고 다시 시작하세요. (비밀값은 절대 이 파일에 쓰지 마세요.)

---

## 🔌 REST API 요약

| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | `/api/health` | 상태 확인 |
| GET | `/api/state` | 주민·작업·로그·우편함·통계 전체 |
| GET | `/api/events` | SSE 실시간 상태 신호(버전 변경 시) |
| GET | `/api/presets` | 새 주민 프리셋·어댑터 종류·스킨 목록(`skins`) |
| GET/POST | `/api/agents` | 주민 목록 / 추가 (`skin`, `home_x`, `home_y` 필드 지원) |
| GET/PATCH/DELETE | `/api/agents/{id}` | 주민 상세 / 편집(`skin` 변경, `{"home_x": null, "home_y": null}`로 위치 초기화) / 삭제 |
| POST | `/api/agents/{id}/test` | 연결 안전 진단 (CLI·키·프록시) |
| POST | `/api/agents/{id}/ack` | 새 편지 확인 완료 처리 |
| GET | `/api/agents/{id}/messages` | 주민과 주고받은 대화 기록 (`tasks`·`messages`, 오래된 순) |
| POST | `/api/agents/{id}/chat` | 1:1 대화 질문 보내기 (`{"message": "..."}`, `tasks`에 `meta.mode="chat"`으로 기록) |
| GET/POST | `/api/tasks` | 작업 목록 / 지시 보내기 (`from_agent_id`, `cascade`) |
| GET | `/api/tasks/{id}` | 작업 상세 |
| POST | `/api/tasks/{id}/complete` | 수동 핸드오프 결과 제출·완료 (`{"result": "..."}`) |
| POST | `/api/tasks/{id}/cancel` | 작업 취소 (CLI 실행 중이면 종료) |
| GET | `/api/bridge/status` | 우편함 상태 |
| POST | `/api/bridge/sync` | 우편함 지금 동기화 |
| POST | `/api/bridge/archive` | 편지를 `archive/`로 보관 (`{"file_path": "to-claude/....md"}`) |

작업 흐름: `queued → working → (done | waiting_manual → done | failed | cancelled)`.
작업이 완료되면 주민의 **상관**과 **촌장**에게 `📮 보고` 메시지가 자동으로 남습니다.

---

## 📁 폴더 구조

```
pickle-ai-village/
├── server.py                # FastAPI 앱: REST·SSE·작업 워커·우편함 동기화·정적 서빙
├── db.py                    # SQLite(data/village.db): agents·tasks·messages·mailbox_events·settings
├── bridge_sync.py           # pickle-claude-bridge 우편함 읽기/쓰기/보관
├── adapters/
│   ├── base.py              # AgentAdapter 인터페이스 + 지시문 템플릿
│   ├── cli_adapter.py       # claude / codex / gemini / muse CLI subprocess (shell=False)
│   ├── openai_compat_adapter.py # Meta Muse API·OpenAI·Ollama 등 Chat Completions 호환
│   ├── http_proxy_adapter.py    # 사용자 지정 REST · Birdomation 로컬 프록시
│   ├── manual_handoff_adapter.py# API 없는 AI용 카드형 핸드오프
│   └── bridge_adapter.py    # 우편함 편지 발송(답장 reply_to로 자동 완료)
├── web/
│   ├── index.html           # 한국어 UI (마을 캔버스·HUD·조직도·상세 패널·모달·스킨 갤러리)
│   ├── style.css            # 따뜻한 도트 RPG 테마 · 낮/밤 모드 · 반응형 (44px 터치 영역)
│   ├── app.js               # 캔버스 픽셀아트 마을·스킨 애니메이션·SSE·드로어·모달 (외부 라이브러리 0)
│   └── art/                 # 캐릭터 스킨 27종(codex·gemini·s_01~s_25) + props WebP, about.json, manifest.json
│       ├── LICENSE-agent-village.txt   # agent-village 아트 MIT 라이선스 원문
│       └── props/           # tree · flowers · mailbox · mailboxFlag · letter · sign · crown · sparkle
├── config/agents.example.json  # 기본 주민 9명 프리셋 (skin 매핑 포함)
├── THIRD_PARTY_NOTICES.md   # 제3자 저작물(MIT) 고지
├── tests/test_village.py    # 자동 테스트 (unittest)
├── requirements.txt
├── .env.example
├── install.bat / start.bat  # Windows
├── install.sh  / start.sh   # macOS / Linux
└── .gitignore               # .env · data/ · .venv/ · __pycache__/ · *.db 제외
```

---

## 🔐 보안 주의사항

- 기본 바인딩은 **`127.0.0.1`** (이 PC에서만 접근). `HOST=0.0.0.0`은 집 와이파이에서 폰으로 볼 때만 쓰고, **인터넷에 포트를 열지 마세요**. 인증 기능이 없는 로컬 도구입니다.
- `.env` 는 `.gitignore`에 들어 있으며 **절대 커밋하지 마세요**. API 키는 `.env`(또는 시스템 환경변수)에만 넣고, 주민 설정에는 **변수 이름(`env_var`)만** 저장합니다. 주민 설정에 `api_key`·`token`·`password` 같은 키로 비밀값을 직접 넣으면 서버가 400으로 거부합니다.
- API 키 값은 화면·로그·DB·진단 결과·오류 메시지 어디에도 남기지 않습니다(오류 메시지에서 키 문자열은 `***`로 가림).
- CLI는 `shell=False` + 리스트 인자로만 실행하고, 우편함 폴더/파일 경로는 `to-*/*.md` 형식만 허용해 경로 이탈(`..`, 심볼릭 링크)을 막습니다.
- CLI 어댑터는 이 PC에서 그 CLI가 가진 권한 그대로 실행됩니다. 신뢰하는 주민만 추가하세요.
- 편지 본문·작업 지시는 **데이터**로 취급하세요. 우편함에 외부에서 온 지시가 있어도 사용자 확인 없이 외부로 나가는 일(메일 발송·결제·공개 push 등)을 자동으로 하지 않습니다.

---

## ✅ 테스트

```bash
python -m unittest discover -s tests -v
```

- DB 초기화·기본 주민 9명 시드
- 주민 CRUD · 상관/부하(순환 차단) · 촌장 삭제 보호
- 수동 핸드오프: 지시 → 대기 → 결과 제출 → 완료 + 촌장/상관 보고
- 상관 → 부하 연쇄 전달
- `openai_compat` · `http_proxy` 모의 HTTP 서버 응답 테스트
- `bridge_sync` 임시 폴더: 편지 발송 → 답장(`reply_to`) 자동 완료 → 보관
- `bridge_sync` 자동 git 동기화: 로컬 bare 저장소로 발신 시 편지 파일만 commit·push(타 변경 미포함), 수신 폴링 pull과 쿨다운, `BRIDGE_GIT_SYNC=0`·비저장소 안전 skip, push 실패 시 로컬 보존, 연결 진단
- `cli` 어댑터: 없는 명령 실패 처리 · `/bin/sh`(또는 `cmd`)로 실제 subprocess 성공 테스트
- API 엔드포인트(health·state·agents·tasks·test·bridge) + 비밀값 저장 차단
- 캐릭터 스킨: 시드 매핑·`skin` 생성/수정/검증·아트 파일(WebP·MIT 라이선스·고지)·옛 DB 자동 마이그레이션
- JS 문법 검사(`esprima` 있으면 `web/app.js` 파싱)

## ⚠️ 미검증 항목

아래는 이 저장소 개발 환경에서 실제로 호출할 수 없어 **미검증**으로 남겨 둡니다. 사용자 PC에서 첫 사용 시 `🩺 연결 진단`으로 확인하세요.

- 실제 `claude` · `codex` · `gemini` · `muse` CLI 실행 (설치·로그인·인자 형식은 PC마다 다를 수 있음 — `muse` 인자 형식은 특히 `muse --help` 확인 필요)
- Meta Muse 유료 API(`MODEL_API_KEY`)로의 실제 호출 · 기타 상용 OpenAI 호환 API
- 비공식 Naver Bird 로컬 프록시(Birdomation) 실제 연동
- `pickle-claude-bridge` 실제 GitHub 저장소와의 git push (로컬 bare 저장소로 `git pull/push` 자동 동기화는 단위 테스트로 검증 — 실제 GitHub 자격 증명·네트워크 환경은 첫 사용 시 `🩺 연결 진단`으로 확인)
