# 코드 리뷰 기록

단계마다 구현과 검사가 끝나면, 구현에 참여하지 않은 별도 리뷰어(AI 에이전트)가 코드만 보고 리뷰한다.
리뷰어는 확인한 문제를 **CONFIRMED**(직접 재현함)와 **PLAUSIBLE**(가능성 있음)로 나눠 보고하고, 처리 결과는 아래에 남긴다.

## 1·2단계 — `device.py`, `project.py` (2026-12-10)

리뷰 범위: 기기 제어, 트리 데이터·편집·되돌리기·저장, 검사 파일. 발견 6건, 모두 수정.

| # | 판정 | 문제 | 상황 | 수정 | 검사 |
|---|---|---|---|---|---|
| 1 | CONFIRMED · 데이터 손실 | `project.json` 이 없는 폴더를 열면 캡처를 전부 지움 | 파일을 잃어버렸거나 폴더를 잘못 고르면 `shots/` 가 빈 트리 기준으로 정리됨 | 트리를 읽어 온 경우에만 캡처 정리 | `test_open_folder_safely` |
| 2 | CONFIRMED | 지워진 화면의 경로를 구하면 무한 루프 | 지운 뒤 예전 노드의 이름표를 그리면 UI 가 멈춤 | 트리에 없으면 오류를 냄 | `test_stale_node` |
| 3 | CONFIRMED | 되돌리기 뒤 예전 노드를 고치면 반영 안 되는데 저장된 척함 | `add` 가 dict 를 돌려줘 UI 가 들고 있다가 고치기 쉬움 | 편집 메서드가 **id** 를 받도록 변경 (설계의 "UI 는 id 를 든다"와 일치) | `test_stale_node` |
| 4 | PLAUSIBLE | 저장 실패 시 메모리와 파일이 어긋남 | 백신·OneDrive 가 파일을 잡고 있으면 `os.replace` 실패 | 저장 실패 시 편집 전으로 되돌리고 오류를 넘김 (되돌리기도 동일) | `test_save_failure_rolls_back` |
| 5 | PLAUSIBLE | adb 실행 실패(`OSError`)가 `DeviceError` 로 감싸지지 않음 | 콘솔 없는 exe 에서 stdin 문제, adb 파일 손상 | `stdin=DEVNULL`, `OSError` → `DeviceError` | 기기 연결 후 수동 확인 예정 |
| 6 | PLAUSIBLE | 깨진 `project.json` 이 처리 안 된 예외로 나감 | 손으로 고치다 깨지거나 동기화 충돌 | 한국어 메시지로 오류, 파일은 덮어쓰지 않음 | `test_open_folder_safely` |

리뷰어가 확인하고 문제없다고 본 것: `adb devices` 파싱(CRLF, 데몬 시작 문구), 여러 기기일 때 serial 지정, 빈 캡처 처리, 끝 좌표(1.0) 탭, 삭제·되돌리기 후 번호, 되돌리기 후 캡처 연결, 원자적 저장, 한글 저장, 메인 화면 보호.
