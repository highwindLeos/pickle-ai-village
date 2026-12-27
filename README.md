# 🏡 pickle-ai-village — 피클 AI 마을

**피클(Pickle)이 촌장(허브)**이 되어, Claude Code · Codex · Gemini · 메타 뮤즈(Meta Muse) · 네이버 버드(Naver Bird) · 모두의 AI(에이닷올 · 이음큐브 · 톡톡박사) 같은 여러 AI 에이전트가 **한 마을에서 지시·협업·보고**를 주고받는 **PC용 독립 웹앱**입니다.

- 따뜻한 도트/RPG 스타일 마을 화면 (자체 Canvas 픽셀아트 배경 · 외부 CDN 0)
- **캐릭터 스킨 57종** — agent-village 아트(MIT) 27종(`codex`·`gemini`·`s_01`~`s_25`), 커스텀 남/여 캐릭터 5종(`naver_bird`·`naver_bird_boy`·`codex_girl`·`gemini_girl`·`pickle_boy`), 남자아이 페어 24종(1차 `s_01_boy`·`s_02_boy`·`s_04_boy`~`s_08_boy` 7종 + 2·3차 `s_09_boy`~`s_25_boy` 17종), 자체 민트 도트 **피클 촌장(`pickle`)** + 마을 소품(나무·꽃·우체통·간판·왕관·편지·반짝이)
- **낮/밤 테마 전환** — 낮에는 서 있는 `idle`, 밤에는 `sleep` + `zZ`(자는 모습)로 바뀌는 마을
- 모든 모션(걷기·작업·손들기·점프 등)의 크기를 각 스킨의 `sleep`(자는 모습) 면적에 맞춰 자동 통일 (`0.85~1.45배`)
- 주민 상태: 🟢 **일하는 중**(이동·작업 애니메이션) · 🔴 **확인/수동 입력 필요**(손들기) · ⚪ **쉬는 중**
- 주민을 클릭하면 상세 패널: 도트/캐릭터 초상화 · 역할 · 어댑터 · 연결 진단 · **1:1 대화 탭(기본)** · 작업·설정 탭(지시 보내기 · 협업 요청 · 수동 핸드오프 · 스킨 · 위치 초기화 · 상관/부하 설정)
- 주민을 **마우스·터치로 드래그**해 마을 안 원하는 자리에 배치 — 위치는 SQLite(`data/village.db`)에 영구 저장되고 재시작 후에도 유지, `위치 초기화`로 자동 배치 복귀
- **모바일 · PC 동적 반응형 UI** — 창 크기에 맞춰 캔버스가 실시간으로 다시 그려지고, PC는 넓은 마을 + 우측 드로어, 모바일(≤768px)은 광장 중심 줌 + 하단 바텀시트
- 기본 포트 `127.0.0.1:8792` (에이전트빌리지 기본 8791과 충돌 방지, `.env`로 변경)
- Windows 우선 지원 + macOS/Linux 호환 · 같은 와이파이의 폰에서도 열 수 있음
- **전용 앱 아이콘 · 바탕 화면 바로가기** — 피클 촌장(`s_03`) 얼굴로 만든 둥근 배지 아이콘(`web/art/app-icon.ico` · `app-icon-192.png` · `app-icon-512.png`)으로 Windows 바탕 화면 아이콘(`Pickle AI Village`)과 Android Chrome · Samsung Internet 홈 화면 아이콘까지 지원
- **터미널 창 없는 숨김 실행 + 앱 창** — 바탕 화면 아이콘은 `wscript.exe launch.vbs` 로 서버를 콘솔 창 없이(`pythonw.exe`, 창 스타일 0) 띄우고, Edge/Chrome **앱 모드 창**(`--app=`, 주소창·탭 없음, 작업 표시줄·제목 표시줄에 피클 AI 마을 아이콘)으로 엽니다
- **화면에서 바로 종료** — 상단 `⏻ 종료` 버튼 → 확인 모달 → 서버 종료(`POST /api/shutdown`), 또는 `.\stop.bat` 으로 깔끔하게 종료

---

## ⚡ 빠른 시작

### Windows (권장)

1. [Python 3.10+](https://www.python.org/downloads/) 와 [Git](https://git-scm.com/) 설치 (Python 설치 시 **Add Python to PATH** 체크)
2. PowerShell을 열고 저장소 받기
   ```powershell
   git clone https://github.com/highwindLeos/pickle-ai-village.git
   cd pickle-ai-village
   ```
3. 설치
   ```powershell
   .\install.bat
   ```
4. 실행
   ```powershell
   .\start.bat
   ```
   → 브라우저가 `http://127.0.0.1:8792` 로 자동으로 열립니다.

> **PowerShell에서는 앞의 `.\` 를 꼭 붙이세요.** PowerShell은 현재 폴더의 실행 파일을 이름만으로는 실행하지 않기 때문에 `install.bat` 이 아니라 `.\install.bat`, `.\start.bat` 로 입력해야 합니다. (명령 프롬프트 `cmd`에서는 `install.bat` / `start.bat` 로 실행됩니다.)

5. (선택) 바탕 화면 아이콘 만들기
   ```powershell
   .\create_shortcut.bat
   ```
   → 바탕 화면에 **Pickle AI Village** 아이콘이 생깁니다. 두 번 누르면 서버가 꺼져 있을 때는 **cmd·PowerShell·파이썬 콘솔 창 없이** 조용히 시작해 앱 창(Edge/Chrome 앱 모드, 아이콘은 피클 AI 마을)으로 열고, 이미 켜져 있으면 앱 창만 엽니다(`launch.vbs`, `.env`의 `HOST`·`PORT` 사용). 끄기는 화면 상단의 `⏻ 종료` 버튼 또는 `.\stop.bat`. (`git pull` 로 업데이트했으면 `create_shortcut.bat` 을 한 번 다시 실행하세요)

### macOS

Windows용 바탕 화면 아이콘·숨김 실행 스크립트(`create_shortcut.bat` · `launch.vbs` · `launch.bat` · `stop.bat`)는 macOS에서 지원되지 않습니다. macOS에서는 터미널에서 `install.sh` · `start.sh` 로 설치·실행합니다.

1. **사전 준비** — Python 3.10+ 와 Git을 확인합니다.
   ```bash
   python3 --version
   git --version
   ```
   없으면 [Homebrew](https://brew.sh/)로 설치합니다.
   ```bash
   brew install python git
   ```
2. **저장소 받기 & 설치**
   ```bash
   cd ~/Documents
   git clone https://github.com/highwindLeos/pickle-ai-village.git
   cd pickle-ai-village
   chmod +x install.sh start.sh
   ./install.sh
   ```
   `install.sh` 가 가상환경(`.venv`) 생성 → `requirements.txt` 패키지 설치 → `.env.example`을 `.env`로 복사(이미 있으면 그대로 유지)까지 자동으로 합니다. 저장소에는 실행 권한이 저장돼 있지 않아 처음 한 번 `chmod +x install.sh start.sh` 가 필요합니다(`install.sh` 도 끝에서 두 스크립트에 실행 권한을 다시 부여합니다).
3. **(선택) `.env` 설정** — 기본값으로도 바로 동작합니다. 피클 우편함(`pickle-claude-bridge`)을 연결할 때만 `.env` 의 `BRIDGE_DIR` 에 로컬 클론 경로를 적으세요.
   ```env
   BRIDGE_DIR=/Users/<내계정명>/Documents/pickle-claude-bridge
   ```
   비워 둬도 우편함 외 모든 기능은 정상 동작합니다. `HOST`·`PORT`·API 키 등 나머지 항목은 아래 **설정 (.env)** 표를 참고하세요.
4. **기동**
   ```bash
   ./start.sh
   ```
   → 브라우저가 `http://127.0.0.1:8792` 로 자동으로 열립니다(`VILLAGE_OPEN_BROWSER=1`). `.venv` 가 없으면 `install.sh` 를 먼저 실행하고, `.env` 가 없으면 `.env.example` 을 복사합니다.
5. **종료 · 업데이트**
   - 종료: 화면 상단의 `⏻ 종료` 버튼 → 확인 모달에서 `종료`, 또는 실행 중인 터미널에서 `Ctrl + C`.
   - 업데이트: 종료 후 `git pull` → 다시 `./start.sh`. 브라우저 화면이 그대로면 `Cmd + Shift + R` 로 새로고침합니다.

> **macOS에서 독립 창으로 쓰기** — Chrome·Edge에서 `http://127.0.0.1:8792` 를 연 뒤 주소창 오른쪽의 **앱 설치** 아이콘을 누르면 주소창·탭 없는 독립 창처럼 쓸 수 있습니다(아래 "바탕 화면 · 모바일 홈 화면 아이콘"의 PWA 설치와 같습니다).

### Linux

```bash
git clone https://github.com/highwindLeos/pickle-ai-village.git
cd pickle-ai-village
chmod +x install.sh start.sh
./install.sh
./start.sh
```

- `python3 -m venv` 가 없는 배포판(예: Debian/Ubuntu)에서는 `python3-venv` 패키지를 먼저 설치하세요(예: `sudo apt install python3 python3-venv git`).

### 설정 (.env)

`install` 이 `.env.example` → `.env` 로 복사합니다. 필요할 때만 열어 고치세요.

| 변수 | 기본 | 설명 |
|---|---|---|
| `HOST` | `127.0.0.1` | 접속 주소. 같은 와이파이의 폰에서 보려면 `0.0.0.0` |
| `PORT` | `8792` | 포트 |
| `BRIDGE_DIR` | (빈 값) | GitHub 우편함 저장소(`pickle-claude-bridge` 등) 로컬 클론 경로. 비우면 우편함 기능만 꺼짐 |
| `BRIDGE_GIT_SYNC` | `1` (비우면 자동) | 우편함 자동 git 동기화(pull/push). `BRIDGE_DIR`이 origin 리모트가 있는 git 저장소면 켜짐. `0`/`false`/`off`/`no`로 끔 |
| `BRIDGE_GIT_INTERVAL_S` | `30` | 수신 폴링에서 `git pull` 하는 최소 간격(초). 안전 최소 5초 |
| `BRIDGE_GIT_COMMIT` / `BRIDGE_GIT_PUSH` | `0` | (예전 수동 플래그) `BRIDGE_GIT_SYNC=0`으로 자동 동기화를 끈 경우에만 로컬 commit / push |
| `BRIDGE_POLL_S` | `60` | 우편함 자동 폴링 주기(초) |
| `MODEL_API_KEY` 등 | (없음) | API 키. **주민 설정에는 키가 아니라 변수 이름(`env_var`)만 저장** |

### 바탕 화면 · 모바일 홈 화면 아이콘과 종료

**Windows 바탕 화면 아이콘**
- `.\create_shortcut.bat` 를 한 번 실행하면 바탕 화면에 **Pickle AI Village** 바로가기(`Pickle AI Village.lnk`)가 생깁니다. 대상은 `wscript.exe`, 인자는 `"<저장소>\launch.vbs"`, 아이콘은 `web\art\app-icon.ico` 입니다.
- `launch.vbs` 는 `.env`의 `HOST`·`PORT`(기본 `127.0.0.1:8792`, `HOST=0.0.0.0`이면 `127.0.0.1` 로 접속)를 읽어 `/api/health` 로 서버 상태를 확인하고, 꺼져 있으면 `.venv\Scripts\pythonw.exe server.py` 를 **창 스타일 0(완전 숨김)** 으로 실행합니다(`pythonw.exe` 가 없으면 `.venv\Scripts\python.exe` 를 숨김 창으로 실행하며 출력은 `data\server.log` 로 append). 콘솔이 없는 실행에서는 `server.py` 가 `sys.stdout`/`sys.stderr` 가 `None` 인 것을 감지해 직접 `data\server.log` 로 로그를 남깁니다.
- 서버가 응답(`/api/health` 200)할 때까지 최대 15초 기다린 뒤, **Edge `msedge.exe --app=<url>`**(없으면 Chrome `chrome.exe --app=<url>`, 둘 다 없으면 기본 브라우저)으로 열어 주소창·탭 없는 전용 앱 창으로 보여 줍니다. 앱 창의 작업 표시줄·제목 표시줄 아이콘은 페이지 파비콘(`web/favicon.ico`, `web/art/app-icon.ico` 와 같은 아이콘)을 따릅니다.
- 첫 실행이라 `.venv`가 없으면 `install.bat` 을 숨김으로 먼저 실행하고, `.env`가 없으면 `.env.example` 을 복사합니다. 실행 로그는 `data\server.log` 에서 볼 수 있습니다(`data/` 는 `.gitignore` 대상).
- `.\launch.bat` 을 직접 실행해도 같은 `launch.vbs` 로 넘겨 숨김 실행 + 앱 창으로 엽니다. 콘솔 로그를 보며 디버깅할 때는 지금처럼 `.\start.bat` 을 쓰면 됩니다(열린 콘솔 창에서 `server.py` 실행).
- 기존처럼 `.\start.bat` 으로 직접 켜고 끄던 방식도 그대로 동작합니다.

**종료 방법**
- 화면 상단 오른쪽의 `⏻ 종료` 버튼 → “피클 AI 마을 서버를 종료할까요?” 확인 모달에서 `종료` → “마을 서버가 종료되었어요” 안내 화면(다시 시작: 바탕 화면 아이콘 또는 `.\start.bat`).
- PowerShell·바로가기에서 끌 때는 `.\stop.bat` — 서버가 남긴 `.village.pid` 의 PID로 정상 종료(`POST /api/shutdown`)를 요청하고, 응답이 없으면 해당 PID·포트 점유 프로세스를 종료합니다.
- `POST /api/shutdown` 은 **이 PC(루프백)·사설망(10/8·172.16/12·192.168/16 등)·Tailscale(100.64.0.0/10)·바인딩한 `HOST` IP** 에서 온 요청만 허용하고, 공인 IP 에서는 403을 돌려줍니다. `.village.pid` 는 런타임 파일이라 `.gitignore`에 있어 커밋되지 않습니다.

**모바일 홈 화면 아이콘 (Android Chrome · Samsung Internet)**
- PC의 `.env`를 `HOST=0.0.0.0` 으로 두고 폰에서 `http://<PC 내부 IP>:8792` 를 연 뒤, Chrome 메뉴 `홈 화면에 추가`(또는 Samsung Internet `현재 페이지 추가`)를 고르면 `web/manifest.json` 의 이름·아이콘(192·512px)으로 홈 화면 아이콘이 생깁니다. (집 와이파이 안에서만 사용하세요)
- PC의 Chrome·Edge 에서도 `http://127.0.0.1:8792` 를 열고 주소창의 설치 아이콘으로 앱처럼 설치할 수 있습니다. (`web/sw.js` 는 캐시 없는 최소 서비스 워커로 PWA 설치 요건만 채웁니다)

---

## 🖥 화면 사용법

1. **상단 HUD** — 나무 프레임 마을 현황판(🟢 일하는 중 / 🔴 확인 필요 / ⚪ 쉬는 중 / 우편함 뱃지), 우측 액션 바(`🌙/☀️ 낮·밤 전환`, `🎵 BGM`, `조직도`, `목록·로그`, `우편함 동기화`, `＋ 새 주민 추가`, `⏻ 종료`(서버 종료))
2. **마을 캔버스** — 중앙 민트 돌바닥 광장의 촌장 우체국 앞에 **피클 촌장**이 있고, 나머지 주민은 각자 스킨 캐릭터로 광장에 모여 있습니다. 주민 이름표 또는 캐릭터를 누르면 오른쪽 **상세 패널**이 열리고, 주민을 **마우스·터치로 드래그**하면 그 자리로 이동해 위치가 SQLite에 저장됩니다(`위치 초기화`로 자동 배치 복귀).
   - **낮/밤 테마** — 기본은 낮(`day`)이며, 낮에는 쉬는 주민이 `idle`(서 있는 모습), 밤에는 `sleep` + `zZ`(자는 모습)로 표시됩니다. 선택한 테마는 브라우저에 기억됩니다.
   - 상태별 애니메이션: 일하는 중 `walkA↔walkB`/`work` · 확인 필요 `raise` · 쉬는 중 `idle`/`sleep`+`zZ` · 완료 직후 `cheer` · 실패 `oops` · 편지 전달 `phone` · 휴식 `tea`
   - 모든 모션 프레임은 각 스킨의 `sleep`(자는 모습) 면적 기준으로 크기가 자동 통일됩니다(`0.85~1.45배` 범위로 보정).
   - 우편함에 새 편지가 있으면 우체통 깃발이 올라가고 반짝입니다. 작업을 보내면 주민 사이로 편지가 날아갑니다.
3. **상세 패널** (주민을 누르면 열림 · 기본은 💬 **대화** 탭, ⚙️ **작업 · 설정** 탭은 분리)
   - 💬 **대화 탭 (기본)** — 주민에게 직접 질문하고 **말풍선 타임라인**으로 회신을 주고받습니다. `Enter` 전송 · `Shift+Enter` 줄바꿈(한글 IME 조합 중 Enter는 전송하지 않음), 긴 답변도 줄바꿈 그대로 보여 주며 `질문 복사`·`답변 복사` 버튼이 있습니다. 새로고침해도 `tasks`·`messages` 기록을 되읽어 대화가 그대로 남습니다.
     - 대기 상태는 **점 3개(…) 대기 애니메이션**과 `응답 생성 중…` / `차례를 기다리는 중…` 배지로 표시됩니다.
     - **수동 핸드오프 주민(네이버 버드·모두의 AI 3사)** — 대화창 안의 **인라인 핸드오프 카드**에서 `지시 복사` → `앱 열기` → 결과를 붙여넣고 `회신 등록`을 누르면 바로 왼쪽 AI 말풍선으로 바뀝니다(입력 중인 내용은 자동 갱신에도 보존).
     - **피클 촌장(우편함)** — `우편함에 편지를 보냈어요 · 회신 대기 중` 안내 말풍선이 뜨고, 답장 편지가 도착하면 자동으로 완료됩니다.
     - 대화가 없으면 `아직 대화가 없어요. 아래에서 첫 질문을 보내 보세요!` 안내와 **추천 질문 칩**이 나오며, 칩을 누르면 입력창에 채워집니다.
   - ⚙️ **작업 · 설정 탭** — 연결 진단, 진행 중인 작업, 지시 보내기, 협업 요청, 활동 이력, 편집·스킨·위치 초기화·삭제
     - 🩺 **연결 진단** — CLI 설치 여부, API 키 환경변수 설정 여부, 프록시 연결 상태, 우편함의 git 저장소·origin·자동 동기화 상태를 값 노출 없이 확인
   - ✋ **진행 중인 작업** — 수동 핸드오프 카드의 `지시 복사` → 해당 AI에 붙여넣기 → 결과를 붙여넣고 `결과 제출 · 완료 보고` → 촌장·상관에게 자동 보고
   - 📨 **지시 보내기** — 보내는 사람(기본 촌장) 선택, `부하 주민에게도 연쇄 전달` 체크 시 조직도 아래 부하들에게도 같은 지시가 전달됩니다
   - 🤝 **다른 주민에게 협업 요청** — 주민 → 주민 위임 작업
   - 🎨 **캐릭터 스킨** — 스킨 버튼 또는 `편집` 모달의 스킨 갤러리(57종 + 자동 배정)를 눌러 원하는 캐릭터로 바로 변경
   - ✏️ **편집 / 🗑 삭제** — 이름·역할·색·스킨·상관·마을 안팎·어댑터 설정. 촌장은 다른 주민을 촌장으로 지정하기 전에는 삭제할 수 없습니다
4. **최근 작업 / 실시간 활동 로그 / 우편함**
   - 작업 상태: ⏳ 대기 · 🟢 진행 중 · ✋ 입력 대기 · ✅ 완료 · ❌ 실패 · 🚫 취소
   - 우편함: 받은 편지 📥 · 보낸 편지 📤, `보관`을 누르면 저장소의 `archive/`로 이동
5. **PC / 모바일 동적 반응형 UI** — 캔버스가 창 크기(`ResizeObserver` + `devicePixelRatio`)에 맞춰 실시간 리사이즈됩니다.
   - **PC 와이드 화면**: 마을이 화면 전체를 채우고(좌우는 잔디·숲으로 자연스럽게 연장) 좌상단 현황판 · 우상단 액션 바 · 우측 슬라이드 상세 드로어
   - **모바일(≤768px)**: 광장 중심 자동 줌 + 빈 땅 한 손가락 드래그 패닝(주민 위를 드래그하면 주민 이동), 컴팩트 HUD(버튼 가로 스크롤·44px 터치 영역), 상세 패널은 하단 바텀시트 드로어
6. **모바일 접속** — PC의 `.env`에서 `HOST=0.0.0.0` 으로 바꾸고 재시작한 뒤, 폰에서 `http://<PC 내부 IP>:8792` 접속 (집 와이파이 안에서만 사용하세요)

---

## 🎵 마을 BGM 플레이어 (유튜브 링크)

상단 HUD의 **`🎵 BGM`** 버튼으로 마을 배경음악 플레이어를 열 수 있습니다. 음원 추출·다운로드 없이 **공식 YouTube IFrame Player API**(`https://www.youtube.com/iframe_api`)로 브라우저에서 바로 재생합니다.

- **링크 추가** — `youtube.com/watch?v=ID` · `m.youtube.com` · `music.youtube.com` · `youtu.be/ID` · `youtube.com/shorts/ID` · `live/ID` · `embed/ID` · `youtube.com/playlist?list=...` · `watch?v=ID&list=...`(영상+재생목록) · 11자리 영상 ID 직접 입력. 허용 도메인(youtube.com·youtu.be) 외에는 서버가 거부합니다.
- **제목 자동 입력** — 제목을 비우면 YouTube 공개 oEmbed(`youtube.com/oembed`)로 가져오고 실패하면 `YouTube BGM (영상ID)`로 저장합니다.
- **컨트롤** — `⏮ 이전` · `▶/⏸ 재생·일시정지` · `⏭ 다음` · `🔁 반복 모드(전체 → 한 곡 → 끔)` · `🔊 음소거` · `볼륨(0~100)` · 저장된 목록(클릭 재생, `✕` 삭제). 설정은 SQLite에 저장됩니다.
- **패널을 닫아도 음악은 계속** — 플레이어는 화면 안의 투명 도크(`#bgm-dock`)에 살아 있어 마을을 보거나 1:1 대화를 하는 동안에도 끊기지 않습니다. **`영상 미리보기`**를 켜면 패널 안에 240×135 영상이 보입니다.
- **재생 제한 안내** — 임베드가 막힌 영상(오류 100·101·150 등)은 실패하면 `이 영상은 외부 재생이 제한된 영상이에요. 원본 YouTube에서 열어 주세요.` 안내와 원본 링크 버튼을 보여 줍니다.
- **API** — `GET /api/bgm` · `POST /api/bgm/tracks` · `DELETE /api/bgm/tracks/{id}` · `PATCH /api/bgm/settings`

---

## 🎨 캐릭터 스킨과 아트 출처

- **총 57종** — agent-village 아트 27종(`codex`·`gemini`·`s_01`~`s_25`) + 커스텀 남/여 페어 5종(`naver_bird` 소녀 · `naver_bird_boy` 소년 · `codex_girl` · `gemini_girl` · `pickle_boy`) + **1차 남자아이 페어 7종**(`s_01_boy` 금발 빨간모자 우체부 (소년) · `s_02_boy` 주황머리 멜빵바지 수첩 (소년) · `s_04_boy` 흑발 세일러복 (소년) · `s_05_boy` 보라 후드 영상편집 (소년) · `s_06_boy` 은보라 늑대컷 (소년) · `s_07_boy` 하늘색 웨이브 키보드 (소년) · `s_08_boy` 은발 헤드셋 엔지니어 (소년)) + **2·3차 남자아이 페어 17종**(`s_09_boy` 와인색 숏컷 후드 (소년) · `s_10_boy` 주황 숏컷 바시티 (소년) · `s_11_boy` 복숭아 숏컷 화가 (소년) · `s_12_boy` 베레모 감독 (소년) · `s_13_boy` 주황 숏컷 장바구니 (소년) · `s_14_boy` 청록 브릿지 카메라 (소년) · `s_15_boy` 초록 베레모 분홍머리 (소년) · `s_16_boy` 벙거지 모자 캠핑 (소년) · `s_17_boy` 빨간 두건 장사꾼 (소년) · `s_18_boy` 분홍 숏컷 꽃머리핀 (소년) · `s_19_boy` 장바구니 문 리트리버 (소년) · `s_20_boy` 갈색 숏컷 탐험가 가운 (소년) · `s_21_boy` 숏컷 기자 코트 (소년) · `s_22_boy` 보라 숏컷 메이드 (소년) · `s_23_boy` 안경 숏컷 작가 (소년) · `s_24_boy` 남색 숏컷 헤드폰 (소년) · `s_25_boy` 분홍 숏컷 베레모 (소년)) + 피클 촌장 민트 도트(`pickle`, 폴백)
- 기본 매핑: 피클 촌장 `s_03`(연두머리 초록 인형 + `crown.webp`) · Claude Code `s_08` · Codex `codex` · Gemini `gemini` · 메타 뮤즈 `s_15` · 네이버 버드 `naver_bird`(소녀) · 에이닷올 `s_01` · 이음큐브 `s_14` · 톡톡박사 `s_10`
- `skin` 값은 `pickle` · `naver_bird` · `naver_bird_boy` · `codex` · `codex_girl` · `gemini` · `gemini_girl` · `pickle_boy` · `s_01` ~ `s_25` · `s_01_boy` · `s_02_boy` · `s_04_boy` ~ `s_25_boy` 중 하나이며, 비워 두면 어댑터·역할에 맞는 기본 캐릭터가 자동 배정됩니다.
- 새 커스텀 캐릭터 5종과 남자아이 페어 24종(1차 7종 + 2·3차 17종)은 흰 배경을 가장자리 BFS flood-fill 로 지워 투명 WebP 12프레임으로 만들었습니다(내부 흰 옷·양말·하이라이트는 불투명 유지, 다리 사이 같은 갇힌 배경 구멍도 제거, 높이 208px·발끝 하단 기준선 통일). 남자아이 페어는 소녀 원본과 같은 포즈·의상 모티프·색감을 유지한 소년 버전입니다(`s_19_boy` 는 골든 리트리버 강아지 마스코트의 소년 페어).
- 기존 DB의 옛 기본 스킨(촌장 `pickle`, 네이버 버드 `s_03`)은 서버를 다시 시작할 때 자동으로 `s_03` / `naver_bird` 로 이동합니다(사용자가 직접 고른 다른 스킨은 유지).
- 아트 파일은 `web/art/<skin>/<frame>.webp` 와 `web/art/props/` 에 있습니다. (idle · walkA · walkB · work · raise · sleep · cheer · oops · wave · phone · tea · portrait)
- 캐릭터·소품 이미지 출처: **agent-village — 강C (MIT License, Copyright (c) 2026 강C)**. 원본 PNG를 WebP로 축소·재인코딩해 포함했습니다.
  - 라이선스 원문: [`web/art/LICENSE-agent-village.txt`](web/art/LICENSE-agent-village.txt)
  - 전체 고지: [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)
- 이미지 로딩에 실패하면 자동으로 도트 캐릭터 폴백으로 그려 화면이 깨지지 않습니다.

---

## 🤖 AI별 실제 연동 현황 (2026-12 기준)

| AI | 어댑터 | 실제 연동 방식 | 준비물 · 현재 한계 |
|---|---|---|---|
| **Claude Code** | `cli` | 이 PC의 로컬 CLI 직접 실행 — 기본 프리셋 `claude -p "{prompt}"` | `claude` CLI 설치 + **로그인 필요**(`claude` → `/login`), **API 크레딧 충전 또는 Claude 구독 계정** 필요 |
| **Codex** | `cli` | 로컬 CLI 직접 실행 — 기본 프리셋 `codex exec "{prompt}"` (Windows `.cmd` 래퍼 + 여러 줄/따옴표 프롬프트는 `codex exec -` + 표준입력) | `codex` CLI 설치·로그인. `%USERPROFILE%\.codex\config.toml` 문법 오류 주의 |
| **Gemini** | `cli` | 로컬 CLI 직접 실행 — 기본 프리셋 `gemini -p "{prompt}"` (Windows `.cmd` 래퍼 + 여러 줄/따옴표 프롬프트는 `gemini -p ""` + 표준입력) | `gemini` CLI 설치·로그인. 다른 명령(`agy` 등)은 편집에서 변경 |
| **메타 뮤즈 (Meta Muse)** | `openai_compat` | Meta 공식 Model API **`https://api.meta.ai/v1`** 직접 호출 — OpenAI 호환 `/chat/completions`, 모델 `muse-wonder-1.0`(예시) | `.env`의 **`MODEL_API_KEY`** 필요. 실제 호출은 유료 키로만 검증 가능 (**미검증**) |
| **피클 촌장 (Pickle)** | `bridge` | `pickle-claude-bridge` 우편함에 편지 작성(`to-pickle/`). **자동 `git pull` / `push` 동기화**(`BRIDGE_GIT_SYNC`, 기본 30초 쿨다운)로 원격 저장소와 주고받고, 상대가 `to-claude/` 등에 `reply_to` 답장을 남기면 작업 자동 완료 → 촌장·상관에게 보고 | `BRIDGE_DIR`(우편함 저장소 로컬 클론) 설정 + git 자격 증명. 피클 앱은 몇 분 간격으로 우편함을 읽는 비동기 편지 방식 |
| **네이버 버드 (Naver Bird)** | `manual_handoff` (기본) | 공식 외부 호출 API 미제공 → **인라인 수동 핸드오프**(대화창 카드에서 지시 복사 → NAVER 앱 '버드' 실행 → 결과 붙여넣고 회신 등록) | 공식 API 없음(내년 초 예정). 비공식 **`Birdomation` 로컬 프록시**(`http://127.0.0.1:8095/v1/chat/completions`, `http_proxy`)를 직접 켰을 때만 선택 연동 |
| **모두의 AI · 에이닷올 (SKT)** | `manual_handoff` | 공식 외부 호출 API 미제공 → **인라인 수동 핸드오프** (`ai4all.go.kr` 또는 에이닷) | 공개 호출 API 없음 — 추후 공식 API가 열리면 `openai_compat`/`http_proxy`로 교체 |
| **모두의 AI · 이음큐브 (KT)** | `manual_handoff` | 공식 외부 호출 API 미제공 → **인라인 수동 핸드오프** (`ai4all.go.kr` 또는 KT 서비스) | 공개 호출 API 없음 |
| **모두의 AI · 톡톡박사 (카카오)** | `manual_handoff` | 공식 외부 호출 API 미제공 → **인라인 수동 핸드오프** (카카오톡 채널 또는 `ai4all.go.kr`) | 공개 호출 API 없음 |
| Muse Code | `cli` | `muse -p "{prompt}"` (프리셋) | CLI 인자 형식은 `muse --help`로 확인 후 수정 (**미검증**) |
| Ollama / OpenAI / OpenRouter / vLLM 등 | `openai_compat` | OpenAI Chat Completions 호환 서버 | `base_url`·`model`·`env_var` 지정. Ollama는 키 불필요 |
| 사내 웹훅 · 자체 에이전트 서버 | `http_proxy` | JSON 템플릿(`{prompt}` `{title}` `{agent}`)으로 요청 → `response_path`로 응답 추출 | 엔드포인트 필요 |

> **메모** — 네이버 버드·모두의 AI 3사는 공개 호출 API가 없어 기본 프리셋이 **인라인 수동 핸드오프 카드**입니다. 나중에 공식 API가 공개되면 주민 편집에서 어댑터만 `openai_compat`/`http_proxy`로 바꾸면 됩니다(프리셋 슬롯이 준비되어 있음).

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
3. 앱을 다시 시작하면 상단 `우편함` 상태가 켜집니다. (`BRIDGE_POLL_S` 기본 60초마다 자동 폴링, 헤더 `우편함` 버튼 또는 `POST /api/bridge/sync`로 수동 동기화)

### 자동 Git 동기화 (기본 켜짐)

`BRIDGE_DIR`이 **origin 리모트가 있는 git 저장소**이고 PC에 `git`이 있으면 별도 설정 없이 자동으로 켜집니다. (끄려면 `.env`에 `BRIDGE_GIT_SYNC=0`, 최소 pull 간격은 `BRIDGE_GIT_INTERVAL_S`, 기본 30초·최소 5초)

- **발신 시 (편지를 쓴 직후)** — 공유 락 안에서 `git pull --rebase --autostash` → **방금 쓴 편지 파일만** `git add` → `git commit -m "village: letter to <받는이>"` → `git push`(그사이 원격이 앞서갔으면 한 번 더 pull 후 재시도). 사용자의 다른 로컬 변경(미커밋·스테이징된 파일)은 스테이징·커밋하지 않습니다.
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
  ```markdown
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

## 🛠 Windows 설치·실행 & 자주 겪는 문제 해결

### 1) PowerShell에서 `.\install.bat` / `.\start.bat`

- PowerShell은 현재 폴더를 실행 경로로 보지 않으므로 반드시 앞에 `.\` 를 붙입니다: `.\install.bat`, `.\start.bat`, `.\create_shortcut.bat`, `.\stop.bat`.
- `install.bat` 은 Python 3.10+ 를 확인하고 `.venv` 생성 → `requirements.txt` 설치 → `.env.example`을 `.env`로 복사합니다. 이미 `.env`가 있으면 덮어쓰지 않습니다.
- 설치·실행 오류를 보려면 파일을 더블클릭하기보다 **열려 있는 PowerShell 창에서** `.\install.bat` / `.\start.bat` 을 직접 실행하세요. 창이 바로 닫히지 않아 오류 메시지를 읽을 수 있습니다. (`.bat`은 PowerShell 실행 정책의 영향을 받지 않습니다)

### 2) 업데이트(`git pull`) 후 예전 화면이 그대로일 때

1. 서버 창에서 `Ctrl+C`(또는 화면의 `⏻ 종료` 버튼 / `.\stop.bat`)로 멈춘 뒤 `.\start.bat` 이나 바탕 화면 아이콘으로 다시 시작합니다. (파이썬 서버는 시작할 때 코드를 읽으므로 재시작이 필요합니다)
2. 브라우저에서 **`Ctrl+F5`** (Mac은 `Cmd+Shift+R`)로 새로고침해 `app.js`·`style.css` 캐시를 비웁니다.
3. 새 환경변수가 생겼으면 `.env.example`과 `.env`를 비교해 필요한 줄을 옮겨 적습니다.

### 3) CLI를 못 찾거나 한글·줄바꿈 프롬프트가 깨질 때

- Windows `.cmd` 래퍼 자동 탐색 — CLI 어댑터는 먼저 `shutil.which`(PATH)로 찾고, 없으면 Windows에서 `%APPDATA%\npm\<명령>.cmd`, `%USERPROFILE%\.local\bin\<명령>.exe`, `%USERPROFILE%\.npm-global\<명령>.cmd`, `%LOCALAPPDATA%\Programs\<명령>\<명령>.exe` 순으로 찾습니다. 그래도 못 찾으면 CLI를 설치하고 PATH에 잡히게 하거나 주민 편집의 `command`에 전체 경로를 적으세요.
- 한글·줄바꿈 stdin 자동 전달 — Windows에서 실행 파일이 `.cmd`/`.bat` 래퍼이고 프롬프트에 줄바꿈이나 따옴표가 있으면, 인자로 잘라먹히지 않도록 프롬프트를 표준입력으로 넘깁니다: `claude -p` + stdin, `codex exec -`, `gemini -p ""` + stdin. (`d00621f`, `e34b06f`) 편집에서 `args`를 고칠 때는 `{prompt}` 자리를 남겨 두거나, 자리를 빼면 항상 stdin으로 전달됩니다.

### 4) Claude Code 오류

- **`Not logged in · Please run /login`** — PowerShell에서 `claude` 를 실행 → 프롬프트에 `/login` 입력 후 Enter → 열린 브라우저에서 로그인합니다. 브라우저가 자동으로 안 열리면 **`c`** 키로 로그인 URL을 복사하거나, 터미널에서 **Shift+드래그**로 링크를 복사해 브라우저에 붙여넣으세요. 로그인 후 `claude`를 종료하고 마을에서 다시 지시합니다.
- **`Credit balance is too low`** — Anthropic API 크레딧이 떨어진 상태입니다. Anthropic Console에서 **API 크레딧을 충전**하거나, Claude Code 사용이 포함된 **구독 계정으로 다시 로그인**하세요(`claude` → `/login`).

### 5) Codex 오류 — `config.toml` TOML 구문 오류

- 설정 파일은 **`%USERPROFILE%\.codex\config.toml`** 입니다(개인 PC의 실제 경로는 문서·이슈에 적지 말고 이 일반 표기로 확인하세요).
- TOML에서는 **`[desktop]` 같은 `[테이블]` 머리글 뒤의 키는 모두 그 테이블에 속합니다.** `sandbox_mode` · `approval_policy` · `model` 같은 최상위 키를 `[desktop]` 아래에 잘못 배치하면 "unknown field" 또는 구문 오류가 납니다. 최상위 키는 첫 `[테이블]` 머리글 **위**에 두세요.
- 키 이름 오타(예: 키 이름 자리에 `toml` 같은 잘못된 단어가 들어간 경우), 문자열 따옴표(`"..."`), 불리언(`true`/`false` 소문자)을 확인하세요. PowerShell에서 `codex --version` 또는 `codex exec "ping"`이 정상으로 도는지 먼저 확인하면 설정 문제를 빠르게 가릴 수 있습니다.

### 6) 피클 우편함 자동 동기화가 안 될 때

- `.env`의 `BRIDGE_GIT_SYNC`(기본 자동 활성, 끄려면 `0`/`false`/`off`/`no`), `BRIDGE_GIT_INTERVAL_S`(기본 30초, 최소 5초)를 확인합니다.
- 앱은 `GIT_TERMINAL_PROMPT=0`으로 git을 실행하므로 **로그인 입력 창을 기다리지 않고 곧바로 실패**합니다. 우편함 폴더에서 PowerShell로 `git pull` · `git push`가 한 번 성공하는지 확인하세요(Windows는 Git Credential Manager 로그인, SSH 리모트는 ssh-agent 등록).
- 주민 상세의 **`연결 진단`** 에서 git 설치 여부 · git 저장소 여부 · origin 리모트 · 자동 git 동기화 켜짐/꺼짐 · 최근 pull/push 성공 여부와 오류 메시지를 확인합니다.
- **업데이트 전 확인** — 로그인·네트워크 문제로 push되지 않고 로컬에만 남은 편지가 있는지 우편함 폴더에서 `git status`로 확인하고, 있으면 `git pull` → `git push`(또는 앱의 `우편함` 동기화 버튼)로 먼저 올린 뒤 업데이트하세요. pull 중 충돌이 나면 앱이 자동으로 `rebase --abort` 하고 진단에 오류를 남깁니다.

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

`config/agents.example.json` 은 DB가 비어 있을 때 자동으로 채워지는 **기본 주민 9명 프리셋**입니다. 직접 채우고 싶으면 파일을 고친 뒤 `data/village.db`를 지우고 다시 시작하세요. (비밀값은 절대 이 파일에 쓰지 마세요.)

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
| POST | `/api/agents/{id}/test` | 연결 안전 진단 (CLI·키·프록시·우편함 git 동기화) |
| POST | `/api/agents/{id}/ack` | 새 편지 확인 완료 처리 |
| GET | `/api/agents/{id}/messages` | 주민과 주고받은 대화 기록 (`tasks`·`messages`, 오래된 순) |
| POST | `/api/agents/{id}/chat` | 1:1 대화 질문 보내기 (`{"message": "..."}`, `tasks`에 `meta.mode="chat"`으로 기록) |
| GET/POST | `/api/tasks` | 작업 목록 / 지시 보내기 (`from_agent_id`, `cascade`) |
| GET | `/api/tasks/{id}` | 작업 상세 |
| POST | `/api/tasks/{id}/complete` | 수동 핸드오프 결과 제출·완료 (`{"result": "..."}`) |
| POST | `/api/tasks/{id}/cancel` | 작업 취소 (CLI 실행 중이면 종료) |
| GET | `/api/bridge/status` | 우편함 상태 |
| POST | `/api/bridge/sync` | 우편함 지금 동기화 (쿨다운 무시, git pull 포함) |
| POST | `/api/bridge/archive` | 편지를 `archive/`로 보관 (`{"file_path": "to-claude/....md"}`) |
| POST | `/api/shutdown` | 서버 종료 (`{"ok": true, "message": "서버를 종료하는 중입니다."}`). 루프백·사설망·Tailscale·바인딩 HOST 만 허용(그 외 403), 응답 후 약 0.4초 뒤 정상 종료 |
| GET | `/api/bgm` | 저장된 BGM 목록(`tracks`) + 설정(`volume`·`loop_mode`·`muted`·`last_track_id`) |
| POST | `/api/bgm/tracks` | 유튜브 링크 추가 (`{"url": "...", "title": "선택"}`, 제목 비우면 oEmbed 또는 폴백 제목, 잘못된 링크는 400) |
| DELETE | `/api/bgm/tracks/{id}` | BGM 트랙 삭제 (없는 트랙은 404) |
| PATCH | `/api/bgm/settings` | BGM 설정 저장 (`volume` 0~100 · `loop_mode` `off`/`all`/`one` · `muted` · `last_track_id`) |

작업 흐름: `queued → working → (done | waiting_manual → done | failed | cancelled)`.
작업이 완료되면 주민의 **상관**과 **촌장**에게 `📮 보고` 메시지가 자동으로 남습니다.

---

## 📁 폴더 구조

```
pickle-ai-village/
├── server.py                # FastAPI 앱: REST·SSE·작업 워커·우편함 동기화·정적 서빙
├── db.py                    # SQLite(data/village.db): agents·tasks·messages·mailbox_events·settings·bgm_tracks (주민 위치 home_x/home_y 포함)
├── bridge_sync.py           # pickle-claude-bridge 우편함 읽기/쓰기/보관 + 자동 git pull/push 동기화
├── adapters/
│   ├── base.py              # AgentAdapter 인터페이스 + 지시문 템플릿
│   ├── cli_adapter.py       # claude / codex / gemini / muse CLI subprocess (shell=False, Windows .cmd 탐색·stdin 전달)
│   ├── openai_compat_adapter.py # Meta Muse API·OpenAI·Ollama 등 Chat Completions 호환
│   ├── http_proxy_adapter.py    # 사용자 지정 REST · Birdomation 로컬 프록시
│   ├── manual_handoff_adapter.py# API 없는 AI용 카드형 핸드오프
│   └── bridge_adapter.py    # 우편함 편지 발송(답장 reply_to로 자동 완료, 자동 git 동기화)
├── web/
│   ├── index.html           # 한국어 UI (마을 캔버스·HUD·조직도·대화/작업·설정 탭·모달·스킨 갤러리·종료 확인/안내)
│   ├── style.css            # 따뜻한 도트 RPG 테마 · 낮/밤 모드 · 반응형 (44px 터치 영역)
│   ├── app.js               # 캔버스 픽셀아트 마을·모션 크기 통일·드래그 배치·대화 타임라인·SSE·서버 종료 (외부 라이브러리 0)
│   ├── manifest.json        # PWA 매니페스트 (앱 이름·아이콘 192/512·standalone)
│   ├── sw.js                # 최소 서비스 워커 (PWA 설치 요건용, 캐시 없음)
│   ├── favicon.ico          # 파비콘 (app-icon.ico 와 같은 멀티사이즈 ICO)
│   └── art/                 # 스킨 57종(agent-village 27종 + 커스텀 5종 + 남자아이 페어 24종 webp) + props WebP, about.json, manifest.json
│       ├── app-icon.ico     # 앱 아이콘 16/32/48/64/128/256 멀티사이즈 ICO
│       ├── app-icon-192.png / app-icon-512.png  # PWA·홈 화면 아이콘 (피클 촌장 s_03 초상화)
│       ├── LICENSE-agent-village.txt   # agent-village 아트 MIT 라이선스 원문
│       └── props/           # tree · flowers · mailbox · mailboxFlag · letter · sign · crown · sparkle
├── config/agents.example.json  # 기본 주민 9명 프리셋 (skin 매핑 포함)
├── THIRD_PARTY_NOTICES.md   # 제3자 저작물(MIT) 고지
├── tests/test_village.py    # 자동 테스트 93개 (unittest)
├── requirements.txt
├── .env.example
├── install.bat / start.bat  # Windows 설치 / 실행 (start.bat = 콘솔 로그 보며 디버그용)
├── launch.vbs               # 바탕 화면 아이콘용 숨김 실행 (wscript.exe · pythonw.exe 창 스타일 0 · Edge/Chrome --app 앱 창)
├── launch.bat               # launch.vbs 로 넘기는 숨김 실행 래퍼
├── create_shortcut.bat      # 바탕 화면에 "Pickle AI Village" 바로가기 생성 (wscript.exe + launch.vbs + app-icon.ico)
├── stop.bat                 # 실행 중인 서버 종료 (.village.pid 또는 포트 점유 PID, pythonw.exe 포함)
├── install.sh  / start.sh   # macOS / Linux
└── .gitignore               # .env · data/ · .venv/ · __pycache__/ · *.db · .village.pid 제외 (data/server.log 포함)
```

---

## 🔐 보안 주의사항

- 기본 바인딩은 **`127.0.0.1`** (이 PC에서만 접근). `HOST=0.0.0.0`은 집 와이파이에서 폰으로 볼 때만 쓰고, **인터넷에 포트를 열지 마세요**. 인증 기능이 없는 로컬 도구입니다.
- `.env` 는 `.gitignore`에 들어 있으며 **절대 커밋하지 마세요**. API 키는 `.env`(또는 시스템 환경변수)에만 넣고, 주민 설정에는 **변수 이름(`env_var`)만** 저장합니다. 주민 설정에 `api_key`·`token`·`password` 같은 키로 비밀값을 직접 넣으면 서버가 400으로 거부합니다.
- API 키 값은 화면·로그·DB·진단 결과·오류 메시지 어디에도 남기지 않습니다(오류 메시지에서 키 문자열은 `***`로 가림).
- CLI는 `shell=False` + 리스트 인자로만 실행하고, 우편함 폴더/파일 경로는 `to-*/*.md` 형식만 허용해 경로 이탈(`..`, 심볼릭 링크)을 막습니다.
- CLI 어댑터는 이 PC에서 그 CLI가 가진 권한 그대로 실행됩니다. 신뢰하는 주민만 추가하세요.
- 편지 본문·작업 지시는 **데이터**로 취급하세요. 우편함에 외부에서 온 지시가 있어도 사용자 확인 없이 외부로 나가는 일(메일 발송·결제·공개 push 등)을 자동으로 하지 않습니다.
- 우편함 git 동기화는 **방금 쓴 편지 파일만** add·commit하며, 사용자의 다른 로컬 변경은 건드리지 않습니다. 앱은 git 자격 증명을 저장하지 않고 PC의 Git Credential Manager·SSH에 맡깁니다.
- `POST /api/shutdown` 과 `.\stop.bat` 은 이 PC·사설망·Tailscale 주소에서만 동작합니다. `HOST=0.0.0.0` 으로 열어 두면 같은 와이파이의 기기도 서버를 끌 수 있으니 신뢰하는 네트워크에서만 사용하세요.

---

## ✅ 테스트

```bash
python3 -m unittest discover -s tests -v
```

- 총 **104개** 테스트 (모두 통과)
- DB 초기화·기본 주민 9명 시드
- 주민 CRUD · 상관/부하(순환 차단) · 촌장 삭제 보호 · 위치(`home_x`/`home_y`) 저장·초기화·검증
- 수동 핸드오프: 지시 → 대기 → 결과 제출 → 완료 + 촌장/상관 보고
- 상관 → 부하 연쇄 전달
- 1:1 대화: `/api/agents/{id}/chat`·`/messages` 기록 순서·인라인 회신·대화 UI 요소(대화 탭·말풍선·대기 점·IME 보호·복사·추천 칩)
- `openai_compat` · `http_proxy` 모의 HTTP 서버 응답 테스트
- `bridge_sync` 임시 폴더: 편지 발송 → 답장(`reply_to`) 자동 완료 → 보관
- `bridge_sync` 자동 git 동기화: 로컬 bare 저장소로 발신 시 편지 파일만 commit·push(타 변경 미포함), 수신 폴링 pull과 쿨다운, `BRIDGE_GIT_SYNC=0`·비저장소 안전 skip, push 실패 시 로컬 보존, 연결 진단 보고
- `cli` 어댑터: 없는 명령 실패 처리 · `/bin/sh`(또는 `cmd`)로 실제 subprocess 성공 테스트
- API 엔드포인트(health·state·agents·tasks·test·bridge) + 비밀값 저장 차단
- 캐릭터 스킨: 시드 매핑·`skin` 생성/수정/검증·아트 파일(WebP·MIT 라이선스·고지)·옛 DB 자동 마이그레이션·모션 크기 통일
- JS 문법 검사(`esprima` 있으면 `web/app.js` 파싱)
- `POST /api/shutdown`: 루프백·사설망·Tailscale·바인딩 HOST 허용 / 공인 IP·테스트 훅 없는 TestClient 403 / 테스트 훅으로 실제 프로세스 종료 없이 검증 / `should_exit` 정상 종료·강제 종료 폴백 / `.village.pid` 쓰기·삭제
- 앱 아이콘(ICO 멀티사이즈 16~256 · PNG 192/512 · 투명 모서리) · PWA 매니페스트·링크·서비스 워커 · Windows 스크립트 ASCII/CRLF 및 핵심 명령 · 종료 UI 요소(모달·안내 화면·네이티브 confirm 미사용)
- 숨김 실행기 `launch.vbs`: ASCII/CRLF · VBScript 블록 짝 · `.env` HOST/PORT 읽기 · `MSXML2.XMLHTTP /api/health` 확인과 15초 폴링 · `pythonw.exe`/`python.exe` 창 스타일 0 숨김 실행과 `data\server.log` · Edge/Chrome `--app=` 앱 창과 기본 브라우저 폴백 · 바로가기(`wscript.exe` + `launch.vbs` + `app-icon.ico`) · 개인정보·로컬 경로·개인 IP 미포함
- `server.py` 숨김 실행 가드: `sys.stdout`/`sys.stderr` 가 `None` 일 때 `data/server.log` 로 리다이렉트(로그 회전 포함), `main()` 이 uvicorn 생성 전에 호출
- 마을 BGM: YouTube URL 파싱(watch·youtu.be·shorts·live·embed·music·playlist·영상+목록·11자리 ID·잘못된 URL/도메인 거부) · `/api/bgm` CRUD·oEmbed 제목·폴백 제목·설정 검증·`last_track_id` 정리·옛 DB `bgm_tracks` 마이그레이션 · BGM UI 마크업·IFrame API 연동·자산 버전 쿼리(`20261228-bgm1`)·최소 12px 글자 크기

## ⚠️ 미검증 항목

아래는 이 저장소 개발 환경에서 실제로 호출할 수 없어 **미검증**으로 남겨 둡니다. 사용자 PC에서 첫 사용 시 `🩺 연결 진단`으로 확인하세요.

- 실제 `claude` · `codex` · `gemini` · `muse` CLI 실행 (설치·로그인·인자 형식은 PC마다 다를 수 있음 — `muse` 인자 형식은 특히 `muse --help` 확인 필요)
- Meta Muse 유료 API(`MODEL_API_KEY`)로의 실제 호출 · 기타 상용 OpenAI 호환 API
- 비공식 Naver Bird 로컬 프록시(Birdomation) 실제 연동
- Windows 실기에서의 `create_shortcut.bat`(바로가기 `.lnk` 생성) · `launch.vbs`(wscript 숨김 실행 + Edge/Chrome `--app` 앱 창) · `launch.bat` · `stop.bat` 실행 (스크립트 문법·ASCII/CRLF·핵심 명령은 단위 테스트로 검증, 실제 Windows 셸 실행은 미검증)
- `pickle-claude-bridge` 실제 GitHub 저장소와의 git push (로컬 bare 저장소로 `git pull/push` 자동 동기화는 단위 테스트로 검증 — 실제 GitHub 자격 증명·네트워크 환경은 첫 사용 시 `🩺 연결 진단`으로 확인)
- Windows Edge/Chrome 에서의 실제 YouTube BGM 소리 재생·자동재생 정책·임베드 제한 영상 오류 표시(링크 검증·API·UI 마크업은 단위 테스트로 검증, 실제 브라우저 재생은 미검증)
