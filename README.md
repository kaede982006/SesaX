# SesaX (새싹이) Discord Bot

문서(새싹이_초안.pdf)의 개념을 따라, 디스코드 서버 상태를 **RootNode 디렉토리 트리**로 동기화하고,
관리 기능을 **`$` 프리픽스 명령**으로 제공합니다.

## 요구 사항
- Python 3.11+ (이 레포는 3.14에서도 동작 확인 대상)
- `discord.py==2.6.4`
- Discord Developer Portal에서 봇 설정:
  - **MESSAGE CONTENT INTENT** 활성화 (프리픽스 명령용)
  - **SERVER MEMBERS INTENT** 활성화 (멤버 목록/가입시간/xkick/xban용)

## 설치
```bash
python -m venv .venv
./.venv/bin/pip install -r requirements.txt
```

## 실행
```bash
export DISCORD_TOKEN="..."
export SAESSAK_ROOT=./data/RootNode
export SAESSAK_REQUEST_SECRET="..."
export SAESSAK_DANGER_THRESHOLD=5
export SAESSAK_REQUEST_POLL_SECONDS=2

./.venv/bin/python -m sesax
```

또는 기존대로 `main.py`를 실행해도 됩니다:
```bash
./.venv/bin/python main.py
```

## 관리자 전용
모든 `$` 명령은 **관리자(Administrator)** 또는 **서버 오너**만 실행할 수 있습니다.
- DM에서는 실행할 수 없습니다.

## RootNode 디렉토리 구조
기본 위치는 `./data/RootNode` 입니다. 길드(서버)별로 분리됩니다.

예:
```
./data/RootNode/<guild_id>/
  RootNode/
    Roots/
    Roles/
    Users/
    Categories/
      OverridedRole/
      <category_id>/
    Channels/
  .sprintd/
    requests/
      pending/
      needs_confirm/
      applied/
      failed/
```

## 명령어(문서 명령 집합)
### User
- `$kick <@user|user_id> [reason...]`
- `$ban <@user|user_id> [reason...]`
- `$xkick <pattern|*> [-t "YYYY-MM-DD HH:MM:SS"] [reason...]`
- `$xban <pattern|*> [-t "YYYY-MM-DD HH:MM:SS"] [reason...]`
  - `*` 는 “관리자 제외 전체”
  - 대상이 `SAESSAK_DANGER_THRESHOLD`보다 많거나 `*`면 채팅에서 `yes` 확인이 필요합니다.
- `$user`
- `$ruser <@user|user_id> <enable|disable> <@role|role_id>`

### Role
- `$role` (목록)
- `$role -a <name>` (생성)
- `$role -d <@role|role_id>` (삭제)
- `$rrole <@role|role_id> <perm_key> <true|false>`

### Category
- `$cat` (목록)
- `$cat -a <name>` (생성)
- `$cat -d <category_id>` (삭제)
- `$acat <category_id> <@role|role_id> <perm_key> <true|false|null>`

### Channel
- `$chn` (목록)
- `$chn -a <name> [-c <category_id>] [-t text|voice|stage]` (생성, 기본 text)
- `$chn -d <#channel|channel_id>` (삭제)
- `$mchn <#channel|channel_id> <category_id|none>` (카테고리 이동)
- `$achn <#channel|channel_id> <@role|role_id> <perm_key> <true|false|null>`

### Sync/운영
- `$sync` : 서버→파일 동기화(resync) 요청 + 요청 큐 상태 요약

## sprintd 요청 큐(JSON) (파일→Discord)
요청 파일을 `./data/RootNode/<guild_id>/.sprintd/requests/pending/`에 넣으면 봇이 처리합니다.

### 공통 필드
- `version`: `1`
- `type`: 요청 타입
- `guild_id`: 문자열 guild id
- `created_at`: ISO8601 문자열
- `secret`: `SAESSAK_REQUEST_SECRET`와 동일해야 함
- `payload`: 타입별 데이터

### 예시: ban
`pending/ban_001.json`
```json
{
  "version": 1,
  "type": "ban",
  "guild_id": "1234567890",
  "created_at": "2026-02-19T00:00:00+09:00",
  "secret": "change-me",
  "payload": { "user_id": 111111111111111111, "reason": "spam" }
}
```

### needs_confirm 흐름 (xkick/xban)
대상 수가 많거나 `pattern="*"`이면 요청이 `needs_confirm/`로 이동하며,
파일에 `confirm_code`가 추가됩니다. 동일 파일에 `"confirm": "<confirm_code>"`를 넣고
다시 `pending/`에 넣으면 실행됩니다.

## License
GNU GPL v3.0 — `LICENSE` 참고.
