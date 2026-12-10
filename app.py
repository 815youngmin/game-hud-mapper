"""HUD_PPT 기록 창.

3단계: 창 틀, 프로젝트 새로 만들기/열기, 기기 선택, 메뉴 트리, 캡처 화면 표시, [기록 시작](메인 화면 캡처).
실행: python app.py
"""
import shutil
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from PIL import Image, ImageTk

import device
from project import ROOT_ID, Project

# ponytail: exe 로 묶으면 __file__ 이 임시 폴더를 가리킨다. 8단계(exe 빌드)에서 sys.executable 기준으로 바꾼다
PROJECTS = Path(__file__).resolve().parent / "projects"
BG = "#2b2f36"


class App:
    def __init__(self, root):
        self.root = root
        self.project = None
        self.device = None
        self.current = ROOT_ID  # 지금 위치: 게임이 있다고 믿는 화면의 id
        self.photo = None  # tk 가 그림을 지우지 않게 붙잡아 둔다
        self.image = None  # ((파일, 수정 시각), 읽어 둔 캡처)
        root.title("HUD_PPT")
        root.geometry("1280x800")
        root.minsize(900, 560)

        # 상단 바
        top = ttk.Frame(root, padding=(10, 8))
        top.pack(fill="x")
        ttk.Button(top, text="새 프로젝트", command=self.new_project).pack(side="left")
        ttk.Button(top, text="열기", command=self.open_project).pack(side="left", padx=(4, 16))
        ttk.Label(top, text="기기").pack(side="left")
        self.serial = tk.StringVar()
        self.devices = ttk.Combobox(top, textvariable=self.serial, state="readonly", width=18)
        self.devices.pack(side="left", padx=4)
        self.devices.bind("<<ComboboxSelected>>", lambda e: self.pick_device())
        ttk.Button(top, text="다시 찾기", command=self.find_devices).pack(side="left")
        self.where = ttk.Label(top, font=("Malgun Gothic", 11, "bold"))
        self.where.pack(side="left", padx=20)
        ttk.Button(top, text="기록 시작", command=self.start).pack(side="right")

        # 왼쪽 트리 + 오른쪽 캡처 화면
        body = ttk.PanedWindow(root, orient="horizontal")
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body, padding=(10, 0, 0, 10))
        ttk.Label(left, text="메뉴 트리", font=("Malgun Gothic", 11, "bold")).pack(anchor="w", pady=(0, 4))
        self.tree = ttk.Treeview(left, show="tree", selectmode="browse")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.on_tree())
        body.add(left, weight=1)
        self.canvas = tk.Canvas(body, bg=BG, highlightthickness=0)
        self.canvas.bind("<Configure>", lambda e: self.draw())
        body.add(self.canvas, weight=4)

        self.status = ttk.Label(root, padding=(10, 4), anchor="w")
        self.status.pack(fill="x")

        self.find_devices()
        self.refresh()

    # ---- 프로젝트 ----

    def new_project(self):
        name = simpledialog.askstring("새 프로젝트", "게임(프로젝트) 이름", parent=self.root)
        name = (name or "").strip()
        if not name:
            return
        if any(ch in name for ch in '<>:"/\\|?*') or name.endswith("."):
            messagebox.showerror("새 프로젝트", '이름에 < > : " / \\ | ? * 를 쓰거나 마침표로 끝낼 수 없습니다.')
            return
        folder = PROJECTS / name
        if (folder / "project.json").exists():
            messagebox.showerror("새 프로젝트", f"이미 있는 프로젝트입니다: {folder}\n[열기]로 여세요.")
            return
        self.load(folder)

    def open_project(self):
        PROJECTS.mkdir(exist_ok=True)
        folder = filedialog.askdirectory(title="프로젝트 폴더 열기", initialdir=PROJECTS)
        if folder:
            if not (Path(folder) / "project.json").exists():
                messagebox.showerror("열기", "project.json 이 없는 폴더입니다.")
                return
            self.load(Path(folder))

    def load(self, folder):
        try:
            self.project = Project(folder)
        except (ValueError, OSError) as e:
            messagebox.showerror("프로젝트", str(e))
            return
        self.current = ROOT_ID
        self.root.title(f'HUD_PPT — {self.project.data["name"]}')
        self.refresh()

    # ---- 기기 ----

    def find_devices(self):
        try:
            found = device.devices()
        except device.DeviceError as e:
            found = []
            messagebox.showerror("기기", str(e))
        self.devices["values"] = found
        if self.serial.get() not in found:
            self.serial.set(found[0] if found else "")
        self.pick_device()

    def pick_device(self):
        s = self.serial.get()
        self.device = device.Device(s) if s else None
        self.say(f"기기: {s}" if s else "연결된 기기가 없습니다. 에뮬레이터를 켜고 [다시 찾기]를 누르세요.")

    def capture(self):
        """기기 화면을 찍어 돌려준다. 실패하면 알리고 None."""
        if not self.device:
            messagebox.showwarning("캡처", "기기를 먼저 연결하세요.")
            return None
        self.root.config(cursor="watch")
        self.root.update()
        try:
            image = self.device.capture()
        except device.DeviceError as e:
            messagebox.showerror("캡처", str(e))
            return None
        finally:
            self.root.config(cursor="")
        if device.is_black(image):
            messagebox.showwarning("캡처", "검은 화면이 찍혔습니다. 캡처가 막힌 앱일 수 있습니다.")
        return image

    # ---- 기록 ----

    def start(self):
        """게임을 메인 화면에 두고 누른다: 메인 화면을 캡처하고 지금 위치를 메인으로."""
        if not self.project:
            messagebox.showwarning("기록 시작", "[새 프로젝트] 또는 [열기]로 프로젝트를 먼저 정하세요.")
            return
        main = self.project.root
        if self.project.shot(main).exists() and not messagebox.askyesno(
                "기록 시작", "메인 화면 캡처가 이미 있습니다. 지금 화면으로 다시 찍을까요?"):
            return
        image = self.capture()
        if image is None:
            return
        try:
            self.project.save_shot(main, image)
        except OSError as e:
            messagebox.showerror("기록 시작", f"캡처를 저장하지 못했습니다: {e}")
            return
        self.current = ROOT_ID
        self.refresh()
        self.say("메인 화면을 캡처했습니다.")

    # ---- 화면 ----

    def on_tree(self):
        """트리 항목 클릭: 지금 위치를 그 화면으로 옮긴다 (게임은 누르지 않음, Q10)."""
        sel = self.tree.selection()
        if sel and sel[0] != self.current:
            self.current = sel[0]
            self.refresh()

    def refresh(self):
        """트리, 현재 위치, 캡처 화면을 데이터에 맞춰 다시 그린다."""
        self.tree.delete(*self.tree.get_children())
        if not self.project:
            self.where.config(text="")
            self.draw()
            return
        p = self.project
        if p.find(self.current) is None:
            self.current = ROOT_ID
        for n in p.nodes():
            text = ("▶ " if n["id"] == self.current else "") + (p.label(n) or "(이름 없음)")
            if not p.shot(n).exists():
                text += "  (캡처 없음)"
            parent = "" if n is p.root else p.parent(n)["id"]
            self.tree.insert(parent, "end", iid=n["id"], text=text, open=True)
        self.tree.selection_set(self.current)
        self.tree.focus(self.current)  # 다시 그린 뒤에도 방향키로 움직일 수 있게
        self.where.config(text="현재 위치  " + " › ".join(p.label(n) for n in [p.root] + p.path(p.find(self.current))))
        self.draw()

    def draw(self):
        """지금 위치의 캡처를 캔버스 크기에 맞춰 비율을 지켜 그린다."""
        c = self.canvas
        c.delete("all")
        cw, ch = c.winfo_width(), c.winfo_height()
        f = self.project.shot(self.project.find(self.current)) if self.project else None
        if not f or not f.exists():
            if not self.project:
                msg = "[새 프로젝트] 또는 [열기]"
            elif self.current == ROOT_ID:
                msg = "캡처 없음 — 게임을 메인 화면에 두고 [기록 시작]"
            else:
                msg = "캡처 없음"
            c.create_text(cw / 2, ch / 2, text=msg, fill="#9aa0a6", font=("Malgun Gothic", 14))
            return
        key = (f, f.stat().st_mtime)
        if self.image is None or self.image[0] != key:  # 창 크기를 바꿀 때마다 파일을 다시 읽지 않게
            try:
                with Image.open(f) as im:
                    self.image = key, im.convert("RGB")
            except OSError:  # 깨진 파일 (저장 중 꺼짐 등)
                self.image = None
                c.create_text(cw / 2, ch / 2, text="캡처를 읽을 수 없습니다 — 다시 캡처하세요",
                              fill="#ff8a80", font=("Malgun Gothic", 14))
                return
        im = self.image[1]
        k = min(cw / im.width, ch / im.height)
        w, h = max(1, int(im.width * k)), max(1, int(im.height * k))
        self.photo = ImageTk.PhotoImage(im.resize((w, h), Image.BILINEAR))
        c.create_image((cw - w) // 2, (ch - h) // 2, image=self.photo, anchor="nw")

    def say(self, text):
        self.status.config(text=text)


if __name__ == "__main__":
    root = tk.Tk()
    if not shutil.which("adb"):  # 설계 §8: 설치 안내 후 종료
        root.withdraw()
        messagebox.showerror("HUD_PPT", "adb 를 찾을 수 없습니다.\nAndroid SDK Platform-Tools 를 설치하고 PATH 에 추가한 뒤 다시 실행하세요.")
    else:
        App(root)
        root.mainloop()
