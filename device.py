"""adb로 Android 기기를 다룬다: 기기 목록, 캡처, 탭, 스와이프, 뒤로 키.

좌표는 화면 비율(0~1)로 받는다. 기기 해상도는 마지막 캡처의 크기로 안다 (회전도 반영됨).

수동 확인 (기기를 켜 두고):
  python device.py              캡처해서 capture.png 로 저장
  python device.py tap 0.5 0.5  화면 가운데를 탭
  python device.py swipe 0.5 0.7 0.5 0.3   가운데를 위로 밀기 (아래로 스크롤)
  python device.py back         뒤로 키
"""
import io
import shutil
import subprocess
import sys

from PIL import Image

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # exe 로 묶었을 때 adb 마다 검은 창이 뜨지 않게


class DeviceError(Exception):
    pass


def adb(*args, serial=None, timeout=15):
    """adb 명령을 실행하고 표준 출력(바이트)을 돌려준다."""
    exe = shutil.which("adb")
    if not exe:
        raise DeviceError("adb 를 찾을 수 없습니다. Android SDK Platform-Tools 를 설치하고 PATH 에 추가하세요.")
    cmd = [exe] + (["-s", serial] if serial else []) + list(args)
    try:
        # stdin 을 막는다: 콘솔 없는 exe 에서 물려받은 stdin 때문에 실행이 실패하는 경우가 있다
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise DeviceError(f"adb 응답 없음 ({timeout}초): {' '.join(args)}")
    except OSError as e:
        raise DeviceError(f"adb 를 실행할 수 없습니다: {e}")
    if r.returncode:
        raise DeviceError(r.stderr.decode(errors="replace").strip() or f"adb 실패: {' '.join(args)}")
    return r.stdout


def devices():
    """연결된 기기의 serial 목록 (사용할 수 있는 상태만)."""
    lines = adb("devices").decode().splitlines()[1:]
    return [line.split()[0] for line in lines if line.endswith("\tdevice")]


def is_black(image):
    """거의 검은 화면인가 (캡처가 막힌 앱이면 검게 찍힌다)."""
    return image.convert("L").getextrema()[1] < 16


class Device:
    def __init__(self, serial):
        self.serial = serial
        self.size = None  # (폭, 높이) 픽셀. 마지막 캡처에서 얻는다

    def capture(self):
        data = adb("exec-out", "screencap", "-p", serial=self.serial)
        try:
            image = Image.open(io.BytesIO(data))
            image.load()
        except Exception:
            raise DeviceError("캡처 이미지를 읽을 수 없습니다.")
        self.size = image.size
        return image

    def tap(self, x, y):
        """비율 좌표 (x, y) 를 탭한다."""
        if self.size is None:
            self.capture()
        w, h = self.size
        adb("shell", "input", "tap", str(min(int(x * w), w - 1)), str(min(int(y * h), h - 1)), serial=self.serial)

    def swipe(self, x1, y1, x2, y2, ms=800):
        """비율 좌표 (x1, y1) → (x2, y2) 로 민다. 천천히(ms) 밀어 손을 뗀 뒤 관성으로 더 가지 않게."""
        if self.size is None:
            self.capture()
        w, h = self.size
        px = lambda v, n: str(min(max(int(v * n), 0), n - 1))  # 옮겨서 화면 밖으로 나간 끝점은 가장자리로
        adb("shell", "input", "swipe", px(x1, w), px(y1, h), px(x2, w), px(y2, h), str(ms), serial=self.serial)

    def back(self):
        adb("shell", "input", "keyevent", "4", serial=self.serial)  # 4 = KEYCODE_BACK


if __name__ == "__main__":
    try:
        found = devices()
        if not found:
            sys.exit("연결된 기기가 없습니다. 에뮬레이터를 켜거나 USB 디버깅을 확인하세요.")
        print("기기:", ", ".join(found), "→", found[0], "사용")
        d = Device(found[0])
        if sys.argv[1:2] == ["tap"]:
            d.tap(float(sys.argv[2]), float(sys.argv[3]))
            print("탭:", sys.argv[2], sys.argv[3], "해상도", d.size)
        elif sys.argv[1:2] == ["swipe"]:
            d.swipe(*map(float, sys.argv[2:6]))
            print("스와이프:", *sys.argv[2:6], "해상도", d.size)
        elif sys.argv[1:2] == ["back"]:
            d.back()
            print("뒤로 키")
        else:
            im = d.capture()
            im.save("capture.png")
            print("capture.png 저장:", im.size, "(검은 화면 — 캡처가 막힌 앱일 수 있음)" if is_black(im) else "")
    except DeviceError as e:
        sys.exit(f"오류: {e}")
