# HUD_PPT — 모바일 게임 메뉴(HUD) 구조 기록 → PPT

게임 QA에서 자주 하는 "메뉴를 하나씩 눌러 캡처하고 PPT에 붙여 HUD 구조 문서 만들기"를 줄이는 Windows 도구입니다.
에뮬레이터(또는 실기기)의 화면을 adb로 캡처하고, 캡처 위에 버튼을 찍어 메뉴 트리를 기록하면 **클릭해서 이동할 수 있는 PPT**를 만들어 줍니다.

- 기획 → 결정 → 구현 → 리뷰의 모든 과정을 문서로 남겼습니다: [기획서](docs/PLAN.md) · [설계서](docs/DESIGN.md) · [코드 리뷰 기록](docs/REVIEW.md) · [AI 협업 프롬프트 기록](PROMPTS.md)
- Claude Code(AI)와 함께 만들었습니다. 요청·결정은 사람이, 구현·검사·리뷰는 AI가 하고 그 과정을 PROMPTS.md에 그대로 기록했습니다.

## 시연 영상

[![시연 영상](https://img.youtube.com/vi/cB9pKDVx9iI/hqdefault.jpg)](https://youtu.be/cB9pKDVx9iI)

[YouTube에서 보기](https://youtu.be/cB9pKDVx9iI) — Shattered Pixel Dungeon의 메뉴를 기록하고 PPT를 만드는 과정

## 화면

기록 창: 왼쪽은 메뉴 트리, 오른쪽은 지금 화면의 캡처와 기록한 버튼(빨간 원). 작은 버튼은 누르는 자리(점)와 번호 원을 떼어 놓을 수 있습니다.

![기록 창](docs/images/app.png)

만들어진 PPT: 메뉴 트리 목록, 화면마다 클릭용 장(원을 누르면 그 화면으로), 항목별 설명 장(들어가는 위치 → 열린 화면).

![PPT](docs/images/ppt.png)

## 할 수 있는 것

- **기록:** 캡처 위를 우클릭 → [버튼 만들기]. 더블클릭하면 게임에서 그 자리를 실제로 누르고, 열린 화면을 캡처해 한 단계 아래로 내려갑니다.
- **닫기 기록:** 화면마다 위로 닫기(파란 X 또는 뒤로 키)와 메인으로 닫기(초록 M). [메인으로]는 M 자리를 눌러 한 번에 메인으로 돌아갑니다. 트리에서 항목을 누르면 앱의 지금 위치를 그 화면으로 옮깁니다 (게임은 누르지 않으므로 게임도 같은 화면에 맞춰 둡니다).
- **팝업·탭·스크롤:** 팝업과 탭은 한 단계 아래 화면으로, 스크롤은 끌어서 방향을 정하는 스크롤 버튼으로 기록합니다 (스크롤이 멈춘 뒤 캡처).
- **편집:** 이름 바꾸기, 끌어서 위치 옮기기, 번호 바꾸기, 삭제, 되돌리기(Ctrl+Z). 모든 편집은 바로 저장됩니다.
- **변화 없는 버튼:** 눌러도 화면이 바뀌지 않는 버튼, 누르면 안 되는 버튼(구매 등)도 표시만 해 둘 수 있습니다.
- **PPT:** [PPT 만들기] 한 번으로 표지, 트리 목록, 클릭용 장, 설명 장을 만듭니다. 번호(1, 1-2 …)는 트리 순서로 자동으로 매겨집니다.

## 사용법

### 준비

1. [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools)(adb)를 설치하고 PATH에 추가합니다.
2. 에뮬레이터(LDPlayer, Android Studio 에뮬레이터 등)를 켜거나 USB 디버깅을 켠 기기를 연결합니다. `adb devices`에 기기가 보이면 됩니다.
3. [Releases](../../releases)에서 `HUD_PPT.zip`을 받아 압축을 풀고 `HUD_PPT.exe`를 실행합니다. (Python 설치 필요 없음. 기록이 exe 옆에 저장되므로 Program Files 가 아닌 쓰기 가능한 폴더에 풀어 주세요)

### 기록하기

1. [새 프로젝트] → 게임 이름 입력. 기록은 exe 옆 `projects\게임 이름\`에 저장됩니다.
2. 기기 목록에서 기기를 고르고, 게임을 메인 화면에 둔 채 [기록 시작] → 메인 화면이 캡처됩니다.
3. 캡처에서 버튼 자리를 우클릭 → [버튼 만들기] → 이름 입력 후 Enter.
4. 버튼을 더블클릭(또는 [들어가기]) → 게임에서 그 버튼이 눌리고, 캡처 확인 창에서 [캡처].
5. 열린 화면의 닫기 버튼 자리를 우클릭 → [위로 닫기 (파란 X)] (뒤로 키로 닫히면 [위로 닫기 = 뒤로 키]).
6. [닫기 (위로)]로 돌아와 다음 버튼을 기록합니다. 3~6을 반복합니다.
7. [PPT 만들기] → 프로젝트 폴더에 `hud.pptx`가 만들어지고 열립니다. 슬라이드 쇼에서 원·목록을 누르면 그 화면으로 이동합니다.

창 아래 줄에 마우스 조작 도움말이 나옵니다. 캡처를 막는 게임은 검은 화면이 찍히고 경고가 뜹니다 (그런 게임은 기록할 수 없음).

## 소스에서 실행·빌드

Python 3.13에서 만들고 확인했습니다.

```powershell
pip install -r requirements.txt
python app.py
```

```powershell
python test_hudppt.py
```

```powershell
pip install pyinstaller
pyinstaller --noconfirm --onedir --windowed --name HUD_PPT --exclude-module numpy app.py
```

빌드 결과는 `dist\HUD_PPT\` 폴더입니다. 폴더째 zip으로 묶어 배포합니다.

| 파일 | 하는 일 |
|---|---|
| `app.py` | 기록 창 (tkinter) |
| `project.py` | 메뉴 트리 데이터: 번호 계산, 편집, 되돌리기, 자동 저장 |
| `device.py` | adb: 기기 목록, 캡처, 탭, 스와이프, 뒤로 키 |
| `ppt.py` | PPT 만들기 (python-pptx) |
| `test_hudppt.py` | 데이터·PPT 자동 검사 |

## 샘플 게임 출처

화면 예시와 시연 영상은 오픈소스 게임 [Shattered Pixel Dungeon](https://github.com/00-Evan/shattered-pixel-dungeon)(Evan Debenham, GPL-3.0)으로 만들었습니다. 상용 게임 화면은 저장소에 넣지 않았습니다.
