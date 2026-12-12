"""HUD_PPT 기록 창.

3단계: 창 틀, 프로젝트 새로 만들기/열기, 기기 선택, 메뉴 트리, 캡처 화면 표시, [기록 시작](메인 화면 캡처).
4단계: 기록 버튼 추가·선택·드래그·삭제·이름, 우클릭 닫기 위치, 닫기 = 뒤로 키, 되돌리기. (게임은 누르지 않는다)
6단계: [PPT 만들기] → 프로젝트 폴더의 hud.pptx 를 만들고 연다.
5단계: 들어가기(더블클릭)·닫기 — 게임을 실제로 누르고 뎁스 이동, 처음 온 화면은 캡처 확인 창, [다시 캡처].
스크롤 버튼 (F10): 우클릭 [스크롤 만들기] → 끌어서 방향. 들어가기 = 밀고 캡처, 닫기 = 반대로 밀기.
게임을 누르는 것은 '들어가기'와 '닫기' 두 가지뿐이다 (기획서 §5.4).
실행: python app.py
"""
import os
import shutil
import sys
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from PIL import Image, ImageChops, ImageStat, ImageTk

import device
import ppt
from project import ROOT_ID, Project

# ponytail: exe 로 묶으면 __file__ 이 임시 폴더를 가리킨다. 8단계(exe 빌드)에서 sys.executable 기준으로 바꾼다
# exe 로 묶으면 __file__ 은 _internal 폴더 안: 기록은 exe 옆 projects 에 남긴다
PROJECTS = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent / "projects"
BG = "#2b2f36"
R = 14  # 기록 버튼 동그라미 반지름 (픽셀)
PIN = 4  # 누르는 자리 점 반지름 (번호 원을 옆으로 옮겼을 때 보인다)
MARKS = {"close": ("X", "#2060e0"), "home": ("M", "#20a040")}  # 위로 닫기, 메인으로 닫기 (Q15)
KINDS = {"none": ("변화 없음", "#888888"), "skip": ("누르지 않음", "#f08000")}  # 화면이 아닌 버튼 (Q12, Q13)
BUTTONS = tuple(KINDS)  # `in` 검사용: 닫기 값이 좌표(list)면 dict 의 `in` 은 TypeError
SCROLL = "#8040e0"  # 스크롤 버튼 (F10): 시작 원 + 미는 방향 화살표
WAIT = 0.5  # 들어간 뒤 캡처까지 기다리는 초 (UI 가 뜨는 연출)
STILL = 3  # 스크롤 뒤: 연달아 찍은 두 장의 평균 밝기 차이(0~255)가 이보다 작으면 멈춘 것 (반짝이는 효과 정도는 넘김)
STILL_TRIES = 6  # 그래도 안 멈추면 이만큼 더 찍고 마지막 화면 (캡처 한 번 약 1초)
HELP = ("버튼 클릭: 선택 · 더블클릭: 들어가기 · 끌기: 원 가운데 = 누르는 자리, 가장자리 = 번호 원만 · "
        "우클릭: 버튼·스크롤 만들기·닫기·버튼 메뉴 · X·M 클릭: 그 자리로 닫기 (끌면 옮김) · Delete: 삭제 · Ctrl+Z: 되돌리기")


class App:
    def __init__(self, root):
        self.root = root
        self.project = None
        self.device = None
        self.current = ROOT_ID  # 지금 위치: 게임이 있다고 믿는 화면의 id
        self.photo = None  # tk 가 그림을 지우지 않게 붙잡아 둔다
        self.image = None  # ((파일, 수정 시각), 읽어 둔 캡처)
        self.selected = None  # 선택한 기록 버튼의 id (지금 위치의 하위 화면)
        self.view = None  # 캔버스 안 캡처의 자리 (x, y, 폭, 높이). 비율 ↔ 픽셀 변환에 쓴다
        self.drag = None  # [버튼 id 또는 닫기 표시 (field, 순번), 누른 x, 누른 y, 지금 x, 지금 y]
        self.naming = None  # (id, 입력 칸): 방금 만든 버튼의 이름 입력 중
        self.closed = False  # 이 클릭이 X·M 으로 닫았음 (더블클릭의 두 번째가 위 화면 버튼을 누르지 않게)
        self.scrolling = None  # [스크롤 만들기] 뒤 끌기를 기다리는 화면 id
        self.scroll_from = None  # 스크롤을 끌기 시작한 캔버스 좌표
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
        ttk.Button(top, text="PPT 만들기", command=self.make_ppt).pack(side="right")
        ttk.Button(top, text="기록 시작", command=self.start).pack(side="right", padx=(0, 4))

        # 아래: 상태 바, 동작 버튼 (몸통보다 먼저 붙여야 창이 작아져도 보인다)
        self.status = ttk.Label(root, padding=(10, 4), anchor="w")
        self.status.pack(side="bottom", fill="x")
        bar = ttk.Frame(root, padding=(10, 6, 10, 0))
        bar.pack(side="bottom", fill="x")
        # 빨강·파랑·초록 = 게임을 실제로 누름, 나머지 = 도구 안에서만
        for text, cmd, color in [("▶ 들어가기", self.enter, "#e02020"), ("✕ 닫기 (위로)", self.close, "#2060e0"),
                                 ("⌂ 메인으로", self.go_main, "#20a040")]:
            tk.Button(bar, text=text, command=cmd, bg=color, fg="white", activebackground=color,
                      activeforeground="white", relief="flat", padx=10,
                      font=("Malgun Gothic", 9, "bold")).pack(side="left", padx=(0, 4))
        # 이름 변경·삭제·종류·뒤로 키·닫기 지우기는 우클릭 메뉴(캡처, 트리)로
        for text, cmd in [("다시 캡처", self.recapture),
                          ("되돌리기", self.undo)]:
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=(0, 4))

        # 왼쪽 트리 + 오른쪽 캡처 화면
        body = ttk.PanedWindow(root, orient="horizontal")
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body, padding=(10, 0, 0, 10))
        ttk.Label(left, text="메뉴 트리", font=("Malgun Gothic", 11, "bold")).pack(anchor="w", pady=(0, 4))
        # 선택한 버튼 창 (트리보다 먼저 붙여야 창이 작아져도 보인다)
        box = ttk.LabelFrame(left, text="선택한 버튼", padding=8)
        box.pack(side="bottom", fill="x", pady=(8, 0))
        self.info = ttk.Label(box, justify="left")
        self.info.pack(anchor="w")
        self.kind = tk.StringVar()
        self.radios = [ttk.Radiobutton(box, text=t, value=v, variable=self.kind, command=self.set_kind)
                       for v, t in [("screen", "화면 열림"), ("none", "변화 없음"), ("skip", "누르지 않음")]]
        for r in self.radios:
            r.pack(side="left", padx=(0, 6), pady=(6, 0))
        self.tree = ttk.Treeview(left, show="tree", selectmode="browse")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.on_tree())
        self.tree.bind("<Button-3>", self.on_tree_right)
        body.add(left, weight=1)
        self.canvas = tk.Canvas(body, bg=BG, highlightthickness=0)
        self.canvas.bind("<Configure>", lambda e: self.draw())
        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_motion)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Button-3>", self.on_right)
        self.canvas.bind("<Double-Button-1>", self.on_double)
        body.add(self.canvas, weight=4)
        self.menu = tk.Menu(root, tearoff=0)  # 우클릭 닫기 위치 메뉴
        self.tree_menu = tk.Menu(root, tearoff=0)  # 트리 우클릭: 이름 변경·번호 바꾸기·삭제
        self.menu_kind = tk.StringVar()  # 버튼 메뉴의 종류 표시
        typing = lambda e: isinstance(e.widget, tk.Entry)  # 이름 입력 칸의 Delete·Ctrl+Z 는 글자 편집
        root.bind("<Delete>", lambda e: None if typing(e) else self.delete())
        root.bind("<Escape>", lambda e: self.stop_scroll("스크롤 만들기를 취소했습니다.") if self.scrolling else None)
        root.bind("<Control-z>", lambda e: None if typing(e) else self.undo())
        # Caps Lock 일 때만 (Ctrl+Shift+Z 는 아님)
        root.bind("<Control-Z>", lambda e: self.undo() if e.state & 2 and not typing(e) else None)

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
        self.stop_scroll()
        self.root.title(f'HUD_PPT — {self.project.data["name"]}')
        self.refresh()
        self.say(HELP)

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
        self.root.update_idletasks()  # 커서만 바꾼다. update() 는 쌓인 클릭까지 처리해 도중에 상태가 바뀐다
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

    def capture_still(self):
        """스크롤이 멈출 때까지 연달아 찍어, 바로 전 장과 거의 같아진 화면을 돌려준다. 실패하면 None."""
        prev = self.capture()
        for _ in range(STILL_TRIES):
            if prev is None:
                return None
            self.say("스크롤이 멈추기를 기다리는 중…")
            now = self.capture()
            if now is None:
                return None
            small = [im.convert("L").resize((160, 90)) for im in (prev, now)]
            if ImageStat.Stat(ImageChops.difference(*small)).mean[0] < STILL:
                return now
            prev = now
        return prev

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
        self.say("메인 화면을 캡처했습니다. " + HELP)

    # ---- 기록 버튼 편집 (게임은 누르지 않는다) ----

    def edit(self, change, *args):
        """project 편집 하나를 실행하고 다시 그린다. 실패하면 알리고 None."""
        try:
            result = change(*args)
        except (ValueError, OSError) as e:
            messagebox.showerror("편집", str(e))
            self.draw()  # 드래그로 옮겨 그린 버튼을 데이터 자리로 되돌린다
            return None
        self.refresh()
        return result

    def hit(self, x, y):
        """(x, y) 에 있는 기록 버튼(누르는 점 또는 번호 원)의 id. 겹치면 나중에 그린(위에 있는) 것."""
        return (self.hit_part(x, y) or [None])[0]

    def hit_part(self, x, y):
        """(x, y) 에 있는 기록 버튼 → (id, "pin" 누르는 점 | "badge" 번호 원). 위에 그린 버튼부터 보고,
        한 버튼 안에서는 점이 먼저: 원 가운데를 끌면 누르는 자리를 옮긴다."""
        for child in reversed(self.project.find(self.current)["children"]):
            for part, where, r in (("pin", child["tap"], PIN + 4), ("badge", self.project.badge(child), R + 4)):
                bx, by = self.to_px(*where)
                if (x - bx) ** 2 + (y - by) ** 2 <= r ** 2:
                    return child["id"], part
        return None

    def on_press(self, e):
        self.finish_name()
        self.closed = False
        self.drag = None  # 놓친 버튼 떼기(대화 상자, 창 밖)로 남은 드래그를 버린다
        self.scroll_from = None
        if not self.view:
            return
        if self.scrolling:  # [스크롤 만들기]: 여기서 끌기 시작
            if self.scrolling != self.current:  # 기다리는 동안 화면이 바뀜
                self.stop_scroll()
            elif self.to_ratio(e.x, e.y):
                self.scroll_from = e.x, e.y
                return
        hit = self.hit_part(e.x, e.y)
        if hit:  # 선택 + 드래그 준비: 누르는 점(원 가운데)이면 누르는 자리, 원이면 번호 원만 옮긴다
            self.selected = hit[0]
            self.drag = [hit[::-1], e.x, e.y, e.x, e.y]
            self.draw()
            return
        mark = self.hit_close(e.x, e.y)
        if mark:  # 닫기 X·M: 끌면 옮기고, 클릭만 하면 뗄 때 게임에서 그 자리를 누르고 닫는다
            field, i = mark
            # 처음 자리도 기억: 끄는 중에 되돌리기로 목록이 바뀌면 다른 표시를 옮기지 않게
            self.drag = [(field, i, list(self.project.find(self.current)[field][i])), e.x, e.y, e.x, e.y]
            return
        if self.selected:  # 빈 곳 클릭: 선택 해제 (버튼은 우클릭 [버튼 만들기]로)
            self.selected = None
            self.draw()

    def add_button(self, node_id, r):
        """우클릭 [버튼 만들기]: node_id 화면의 r 자리에 기록 버튼을 만들고 선택한다."""
        if node_id != self.current:  # 메뉴가 떠 있는 동안 화면이 바뀜
            return
        new = self.edit(self.project.add, node_id, *r)
        if new:
            self.selected = new
            self.draw()
            self.start_name(new)

    def start_scroll(self, node_id):
        """우클릭 [스크롤 만들기]: 다음 끌기(손가락으로 미는 방향)를 node_id 화면의 스크롤 버튼으로 만든다."""
        if node_id != self.current:  # 메뉴가 떠 있는 동안 화면이 바뀜
            return
        self.scrolling = node_id
        self.canvas.config(cursor="crosshair")
        self.say("스크롤: 캡처 위를 손가락으로 미는 것처럼 끄세요 (아래 내용을 보려면 위로). Esc: 취소")

    def stop_scroll(self, msg=None):
        self.scrolling = self.scroll_from = None
        self.canvas.config(cursor="")
        self.canvas.delete("scrolldraw")
        if msg:
            self.say(msg)

    def start_name(self, node_id):
        """방금 만든 버튼 옆에 이름 입력 칸. 글자를 치고 Enter 나 다른 곳 클릭 = 그 이름,
        아무것도 치지 않았거나 Esc = 기본 이름(번호만)."""
        entry = tk.Entry(self.canvas, width=16, font=("Malgun Gothic", 10))
        entry.bind("<Return>", lambda e: self.finish_name())
        entry.bind("<Escape>", lambda e: (entry.delete(0, "end"), self.finish_name()))
        # 다른 곳 클릭 = 확정. 바로 끝내지 않고 미룬다: 트리 클릭이 먼저 위치를 옮기게 (그 뒤 refresh 가 선택을 덮지 않게).
        # FocusOut 으로는 끝내지 않는다: 이름을 보러 에뮬레이터 창으로 가도 칸이 남게
        self.root.bind_all("<ButtonPress>", lambda e: None if e.widget is entry else self.root.after_idle(self.finish_name))
        self.naming = node_id, entry
        self.draw_marks_naming()
        entry.focus_set()
        # 우클릭 메뉴가 닫히며 포커스가 되돌아가도 바로 칠 수 있게 한 번 더 (다른 프로그램의 포커스는 뺏지 않음)
        entry.after(50, lambda: entry.winfo_exists() and entry.focus_set())

    def draw_marks_naming(self):
        """입력 칸을 그 버튼 옆에 놓는다. 캔버스를 다시 그리면(창 크기 등) 지워지므로 draw_marks 가 매번 부른다."""
        node_id, entry = self.naming
        x, y = self.to_px(*self.project.badge(self.project.find(node_id)))
        self.canvas.delete("naming")
        left = x > self.canvas.winfo_width() - 180  # 오른쪽 끝 버튼은 칸을 왼쪽에
        self.canvas.create_window(x - R - 8 if left else x + R + 8, y, window=entry, anchor="e" if left else "w",
                                  tags="naming")

    def finish_name(self):
        """이름 입력을 끝낸다 (입력 중이 아니면 아무것도 하지 않음)."""
        if not self.naming:
            return
        (node_id, entry), self.naming = self.naming, None  # 먼저 비운다: destroy 의 FocusOut 이 다시 부르지 않게
        name = entry.get().strip()
        self.root.unbind_all("<ButtonPress>")
        self.canvas.delete("naming")
        entry.destroy()
        self.root.focus_set()  # 키보드(Delete·Ctrl+Z)가 다시 창으로
        if name and self.project.find(node_id):
            self.edit(self.project.rename, node_id, name)

    def on_motion(self, e):
        if self.scroll_from:
            self.canvas.delete("scrolldraw")
            self.canvas.create_line(*self.scroll_from, e.x, e.y, fill=SCROLL, width=4, arrow="last",
                                    arrowshape=(16, 20, 7), tags="scrolldraw")
        if self.drag:
            key, _, _, x, y = self.drag
            c = self.canvas
            c.move("%s:%s" % key if len(key) == 2 else "mark:%s:%d" % key[:2], e.x - x, e.y - y)
            self.drag[3:] = [e.x, e.y]
            dot, ring = (c.bbox("dot:" + key[1]), c.bbox("ring:" + key[1])) if len(key) == 2 else (None, None)
            if dot and ring:  # 누르는 점과 번호 원을 잇는 선을 따라 늘인다 (끄는 중에 되돌려져 없으면 그냥 둔다)
                (a, b, a2, b2), (d, f, d2, f2) = dot, ring
                c.coords("line:" + key[1], (a + a2) / 2, (b + b2) / 2, (d + d2) / 2, (f + f2) / 2)

    def on_release(self, e):
        if self.scroll_from:
            (sx, sy), self.scroll_from = self.scroll_from, None
            self.canvas.delete("scrolldraw")
            if abs(e.x - sx) + abs(e.y - sy) < 20:  # 클릭만 했거나 너무 짧음: 계속 기다린다
                self.say("스크롤: 미는 방향으로 더 길게 끄세요. Esc: 취소")
                return
            node_id = self.scrolling
            self.stop_scroll()
            if node_id != self.current:  # 끄는 중에 화면이 바뀜 (되돌리기 등)
                return
            new = self.edit(self.project.add, node_id, *self.to_ratio(sx, sy), self.clamp(e.x, e.y))
            if new:
                self.selected = new
                self.draw()
                self.start_name(new)
                self.say("스크롤 버튼을 만들었습니다. 더블클릭: 게임에서 밀고 스크롤된 화면 캡처")
            return
        if not self.drag:
            return
        key, sx, sy, x, y = self.drag
        self.drag = None
        clicked = abs(x - sx) + abs(y - sy) <= 3
        if len(key) == 3:  # 닫기 X·M
            field, i, start = key
            if clicked:
                self.closed = True  # 더블클릭의 두 번째가 위 화면 버튼에 들어가지 않게
                if field == "close":
                    self.close(i)
                else:
                    self.go_main(i)
                return
            node = self.project.find(self.current)
            points = node.get(field)
            if not isinstance(points, list) or i >= len(points) or list(points[i]) != start:  # 끄는 중에 되돌려짐
                self.draw()
                return
            points = [list(pt) for pt in points]
            points[i] = list(self.moved(points[i], x - sx, y - sy))
            close, home = (points, node.get("home")) if field == "close" else (node["close"], points)
            self.edit(self.project.set_closes, node["id"], close, home)
            return
        if clicked:  # 클릭만 함 (선택)
            return
        part, node_id = key
        node = self.project.find(node_id)
        if not node:  # 드래그 중에 지워지거나 되돌려짐
            return
        if part == "pin":
            self.edit(self.project.move, node_id, *self.moved(node["tap"], x - sx, y - sy))
            return
        xy = self.moved(self.project.badge(node), x - sx, y - sy)
        tx, ty = self.to_px(*node["tap"])
        bx, by = self.to_px(*xy)
        if (bx - tx) ** 2 + (by - ty) ** 2 <= R ** 2:  # 누르는 점 위에 놓으면 다시 하나로
            xy = None
        if xy is None and "badge" not in node:  # 바뀐 것 없음 (되돌리기 기록을 남기지 않는다)
            self.draw()
        else:
            self.edit(self.project.set_badge, node_id, xy)

    def clamp(self, x, y):
        """캔버스 좌표 → 캡처 안 비율 (밖이면 가장자리)."""
        x0, y0, w, h = self.view
        return min(max((x - x0) / w, 0.0), 1.0), min(max((y - y0) / h, 0.0), 1.0)

    def moved(self, point, dx, dy):
        """비율 좌표 point 를 캔버스에서 (dx, dy) 픽셀 옮긴 비율 좌표 (캡처 밖으로는 못 나감)."""
        bx, by = self.to_px(*point)
        return self.clamp(bx + dx, by + dy)

    def hit_close(self, x, y):
        """(x, y) 에 있는 이 화면 닫기 표시 → ("close" 위로 | "home" 메인으로, 순번). 없으면 None."""
        node = self.project.find(self.current)
        for field in ("home", "close"):  # 그리는 순서의 반대: 겹치면 위에 그린 것
            points = node.get(field)
            for i, (rx, ry) in reversed(list(enumerate(points)) if isinstance(points, list) else []):
                cx, cy = self.to_px(rx, ry)
                if abs(x - cx) <= R + 4 and abs(y - cy) <= R + 4:
                    return field, i
        return None

    def on_right(self, e):
        """우클릭 메뉴. 기록 버튼 위 = 이름 변경·삭제, 닫기 표시 위 = 종류 바꾸기·지우기 (Q15),
        빈 곳 = 버튼 만들기·위로 닫기·메인으로 닫기 (메인 화면은 닫기를 끔)."""
        if not self.view:
            return
        r = self.to_ratio(e.x, e.y)
        btn = self.hit(e.x, e.y)
        hit = None if btn else self.hit_close(e.x, e.y)  # 가장자리 표시는 캡처 밖을 눌러도 잡는다
        if not (r or btn or hit):
            return
        self.finish_name()
        self.stop_scroll()
        m, node_id = self.menu, self.current
        scroll = "swipe" in self.project.find(node_id)  # 스크롤된 화면: 위로 닫기는 늘 반대로 스와이프
        m.delete(0, "end")
        if btn:
            self.selected = btn  # 메뉴가 어느 버튼 것인지 보이게
            self.draw()
            self.button_menu(m, btn)
        else:
            if not hit:
                m.add_command(label="버튼 만들기", command=lambda: self.add_button(node_id, r))
                m.add_command(label="스크롤 만들기 (끌어서 방향)", command=lambda: self.start_scroll(node_id))
                m.add_separator()
            state = "disabled" if node_id == ROOT_ID else "normal"
            m.add_command(label="위로 닫기 (파란 X)", command=lambda: self.put_close(node_id, hit, r, "close"),
                          state="disabled" if scroll else state)
            m.add_command(label="메인으로 닫기 (초록 M)", command=lambda: self.put_close(node_id, hit, r, "home"),
                          state=state)
            if hit:
                m.add_separator()
                m.add_command(label="지우기", command=lambda: self.put_close(node_id, hit, r, None))
            else:
                m.add_separator()
                m.add_command(label="위로 닫기 = 뒤로 키", command=lambda: self.set_close("back", node_id),
                              state="disabled" if scroll else state)
                m.add_command(label="닫기 모두 지우기", command=lambda: self.set_close(None, node_id, clear_home=True),
                              state=state)
        m.tk_popup(e.x_root, e.y_root)

    def button_menu(self, m, node_id):
        """기록 버튼 메뉴 (캡처의 버튼 우클릭, 트리 우클릭 공통): 들어가기·이름·번호·종류·삭제.
        메인 화면은 이름 변경만, 들어가기는 지금 화면의 버튼일 때만."""
        p = self.project
        node = p.find(node_id)
        root = "disabled" if node_id == ROOT_ID else "normal"
        here = node_id in [c["id"] for c in p.find(self.current)["children"]]
        m.add_command(label="들어가기", command=lambda: self.enter(node_id), state="normal" if here else "disabled")
        m.add_separator()
        m.add_command(label="이름 변경", command=lambda: self.rename(node_id))
        m.add_command(label="번호 바꾸기", command=lambda: self.reorder(node_id), state=root)
        m.add_separator()
        self.menu_kind.set(node["close"] if node["close"] in BUTTONS else "screen")
        for v, t in [("screen", "화면 열림"), ("none", "변화 없음"), ("skip", "누르지 않음")]:
            m.add_radiobutton(label=t, value=v, variable=self.menu_kind, command=lambda v=v: self.set_kind(node_id, v),
                              state="disabled" if node_id == ROOT_ID or "swipe" in node
                              or (v != "screen" and node["children"]) else "normal")
        m.add_separator()
        m.add_command(label="삭제", command=lambda: self.delete(node_id), state=root)

    def put_close(self, node_id, hit, r, field):
        """메뉴 선택: hit 이 없으면 r 자리에 field 닫기를 더하고, 있으면 그 표시를 field 로 옮기거나(None 이면) 지운다."""
        if node_id != self.current or (hit and hit[0] == field):  # 메뉴가 떠 있는 동안 화면이 바뀜 / 이미 그 종류
            return
        node = self.project.find(node_id)
        # 뒤로 키였는데 위로 닫기 좌표를 더하면 좌표로 바뀐다
        points = {f: [list(c) for c in node.get(f)] if isinstance(node.get(f), list) else [] for f in MARKS}
        if hit:
            point = points[hit[0]].pop(hit[1])
        else:
            point = list(r)
        if field:
            points[field].append(point)
        close = points["close"] or (node["close"] if node["close"] in ("back", "swipe") and field != "close" else None)
        self.edit(self.project.set_closes, node["id"], close, points["home"] or None)

    def set_kind(self, node_id=None, kind=None):
        """종류 선택: 화면 열림 / 변화 없음 / 누르지 않음 (선택한 버튼 창, 또는 버튼 메뉴의 node_id·kind)."""
        node = self.project.find(node_id or self.selected)
        kind = kind or self.kind.get()
        if not node or "swipe" in node:  # 메뉴가 떠 있는 동안 지워지거나 되돌려짐 / 스크롤 버튼은 종류가 없음
            return
        if kind != "screen" and node["children"]:
            self.say("아래 단계가 있는 버튼은 화면 열림만 됩니다.")
            self.show_info()
            return
        if kind != (node["close"] if node["close"] in BUTTONS else "screen"):
            self.edit(self.project.set_close, node["id"], None if kind == "screen" else kind)

    def show_info(self):
        """선택한 버튼 창을 채운다."""
        p = self.project
        node = p.find(self.selected) if p and self.selected else None
        for r in self.radios:
            r.state(["!disabled"] if node and "swipe" not in node else ["disabled"])
        if not node:
            self.kind.set("")
            self.info.config(text="없음\n빈 곳 우클릭 → [버튼 만들기]로 만든 버튼이 선택됩니다.")
            return
        close = node["close"]
        self.kind.set(close if close in BUTTONS else "screen")
        lines = [p.label(node) if node["name"] else f"{p.label(node)} (이름 없음)"]
        if close == "none":
            lines.append("들어가기: 게임만 누르고 위치 그대로")
        elif close == "skip":
            lines.append("들어가기: 게임을 누르지 않음")
        elif close == "swipe":
            home = len(node.get("home") or [])
            lines += ["스크롤: 들어가기 = 밀기, 닫기 = 반대로 밀기" + (f" · 메인으로 M {home}개" if home else "")
                      + " · 캡처 " + ("있음" if p.shot(node).exists() else "없음"),
                      f'아래 단계 {len(node["children"])}개']
        else:
            home = len(node.get("home") or [])
            lines += ["닫기: " + ("뒤로 키" if close == "back" else f"X {len(close)}개" if close else "아직 없음")
                      + (f" · 메인으로 M {home}개" if home else "")
                      + " · 캡처 " + ("있음" if p.shot(node).exists() else "없음"),
                      f'아래 단계 {len(node["children"])}개']
        self.info.config(text="\n".join(lines))

    def set_close(self, close, node_id, clear_home=False):
        """빈 곳 메뉴 [위로 닫기 = 뒤로 키]·[닫기 모두 지우기]. 메인으로 닫기는 [닫기 모두 지우기]만 지운다."""
        if node_id != self.current or node_id == ROOT_ID:  # 메뉴가 떠 있는 동안 화면이 바뀜
            return
        node = self.project.find(node_id)
        home = None if clear_home else node.get("home")
        self.edit(self.project.set_closes, node_id, "swipe" if "swipe" in node else close, home)

    def on_tree_right(self, e):
        """트리 우클릭: 캡처의 버튼 우클릭과 같은 버튼 메뉴. 지금 위치는 옮기지 않는다."""
        node_id = self.tree.identify_row(e.y)
        if not node_id:
            return
        self.finish_name()
        m = self.tree_menu
        m.delete(0, "end")
        self.button_menu(m, node_id)
        m.tk_popup(e.x_root, e.y_root)

    def rename(self, node_id=None):
        """node_id(트리 메뉴) 또는 선택한 기록 버튼의 이름을 바꾼다."""
        node_id = node_id or self.selected
        if not node_id:
            self.say("이름을 바꿀 기록 버튼을 먼저 선택하세요.")
            return
        node = self.project.find(node_id)
        if not node:  # 메뉴가 떠 있는 동안 지워지거나 되돌려짐
            return
        name = simpledialog.askstring("이름 변경", f"{self.project.label(node)} 의 이름",
                                      initialvalue=node["name"], parent=self.root)
        if name is not None:
            self.edit(self.project.rename, node_id, name)

    def reorder(self, node_id):
        """같은 단계 안에서 몇 번째로 옮길지 물어 옮긴다 (예: 11 → 3, 원래 3부터는 하나씩 밀림)."""
        p = self.project
        node = p.find(node_id)
        if not node:  # 메뉴가 떠 있는 동안 지워지거나 되돌려짐
            return
        siblings = p.parent(node)["children"]
        pos = simpledialog.askinteger("번호 바꾸기", f"{p.label(node)} 을(를) 몇 번째로 옮길까요? (1~{len(siblings)})",
                                      initialvalue=siblings.index(node) + 1, minvalue=1, maxvalue=len(siblings),
                                      parent=self.root)
        if pos and pos != siblings.index(node) + 1:
            self.edit(p.reorder, node_id, pos - 1)
            self.say(f"'{p.label(p.find(node_id))}' 로 옮겼습니다. 아래 단계 번호도 함께 바뀝니다.")

    def delete(self, node_id=None):
        """node_id(트리 메뉴) 또는 선택한 기록 버튼을 아래 단계와 함께 지운다."""
        node_id = node_id or self.selected
        if not node_id:
            self.say("지울 기록 버튼을 먼저 선택하세요.")
            return
        p = self.project
        node = p.find(node_id)
        if not node:
            return
        below = len([n for n in p.nodes() if node in p.path(n)]) - 1
        inside = node in p.path(p.find(self.current))  # 트리 메뉴로 지금 화면이나 그 위를 지움
        parent_id = p.parent(node)["id"]
        msg = f"{p.label(node) or '이 버튼'} 을(를) 지울까요?"
        if below:
            msg += f"\n아래 단계 {below}개도 함께 지워집니다. (되돌리기로 복구 가능)"
        if inside:
            msg += "\n지금 위치가 이 안에 있어서 위 화면으로 옮깁니다."
        if messagebox.askyesno("삭제", msg):
            self.edit(p.delete, node_id)
            if inside and p.find(node_id) is None:
                self.current = parent_id
                self.refresh()
                self.say(f"'{p.label(p.find(parent_id))}' 화면으로 옮겼습니다. 게임도 그 화면으로 돌려 두세요.")

    def undo(self):
        if not self.project:
            return
        try:
            done = self.project.undo()
        except OSError as e:
            messagebox.showerror("되돌리기", str(e))
            return
        if not done:
            self.say("되돌릴 것이 없습니다.")
        self.refresh()

    # ---- 들어가기·닫기 (게임을 실제로 누른다) ----

    def on_double(self, e):
        if self.scrolling:  # 스크롤 끌기를 기다리는 중: 첫 클릭이 선택하지 않았으니 예전 선택에 들어가지 않는다
            return
        hit = self.hit(e.x, e.y) if self.view else None
        # 첫 클릭이 이미 그 버튼을 선택했다. X·M 으로 닫은 클릭 뒤의 더블클릭은 위 화면 버튼을 누르지 않는다
        if hit and not self.closed:
            self.enter()

    def enter(self, node_id=None):
        """선택한 기록 버튼(또는 메뉴의 node_id) 자리를 게임에서 누르고, 그 버튼의 화면으로 내려간다."""
        if node_id:
            if node_id not in [c["id"] for c in self.project.find(self.current)["children"]]:
                return  # 메뉴가 떠 있는 동안 화면이 바뀌거나 지워짐: 다른 화면의 좌표를 누르지 않는다
            self.selected = node_id
            self.draw()  # 메뉴로 고른 버튼이 선택돼 보이게
        if not self.selected:
            self.say("들어갈 기록 버튼을 먼저 선택하세요.")
            return
        node = self.project.find(self.selected)
        if node["close"] == "skip":  # 누르면 실행되는 버튼 (Q13)
            self.say(f"'{self.project.label(node)}' 는 누르지 않는 버튼입니다.")
            return
        if not self.tap(lambda: self.device.swipe(*node["tap"], *node["swipe"]) if "swipe" in node
                        else self.device.tap(*node["tap"])):
            return
        if node["close"] == "none":  # 화면이 바뀌지 않는 버튼 (Q12): 위치 그대로
            self.say(f"'{self.project.label(node)}' 를 눌렀습니다 (화면 변화 없음).")
            return
        self.current = node["id"]
        self.refresh()
        if not self.project.shot(node).exists():
            self.root.update_idletasks()
            time.sleep(WAIT)
            self.confirm_capture(node, still="swipe" in node)  # 스크롤은 멈춘 뒤 찍는다

    def close(self, i=0):
        """이 화면의 닫기(좌표 또는 뒤로 키)를 게임에서 누르고, 한 단계 위로 올라간다.
        i: 누를 X 의 순번 (캡처에서 클릭한 X. [닫기] 버튼은 X1)."""
        if not self.project:
            return
        if self.current == ROOT_ID:
            self.say("메인 화면에서는 닫을 수 없습니다.")
            return
        node = self.project.find(self.current)
        close = node["close"]
        if not close:  # None, 또는 손으로 고친 파일의 []
            self.say("위로 닫기 위치가 없습니다. 우클릭 → [위로 닫기] 또는 [위로 닫기 = 뒤로 키]로 지정하세요.")
            return
        if close == "swipe":  # 스크롤된 화면: 들어올 때의 반대로 민다
            action = lambda: self.device.swipe(*node["swipe"], *node["tap"])
        elif close == "back":
            action = lambda: self.device.back()
        else:
            action = lambda: self.device.tap(*close[i])
        if not self.tap(action):
            return
        self.current = self.project.parent(node)["id"]
        self.refresh()

    def go_main(self, i=0):
        """이 화면의 메인으로 닫기(초록 M)를 게임에서 누르고, 메인 화면으로 바로 올라간다 (Q15).
        i: 누를 M 의 순번 (캡처에서 클릭한 M. [메인으로] 버튼은 M1)."""
        if not self.project:
            return
        if self.current == ROOT_ID:
            self.say("이미 메인 화면입니다.")
            return
        home = self.project.find(self.current).get("home")
        if not home:
            self.say("메인으로 닫기 위치가 없습니다. 우클릭 → [메인으로 닫기]로 지정하세요.")
            return
        if not self.tap(lambda: self.device.tap(*home[i])):
            return
        self.current = ROOT_ID
        self.refresh()

    def tap(self, action):
        """게임에 입력 하나를 보낸다. 실패하면 알리고 False (지금 위치는 그대로)."""
        if not self.device:
            messagebox.showwarning("기기", "기기를 먼저 연결하세요.")
            return False
        try:
            action()
        except device.DeviceError as e:
            messagebox.showerror("기기", str(e))
            return False
        return True

    def recapture(self):
        if not self.project:
            return
        self.confirm_capture(self.project.find(self.current))

    def confirm_capture(self, node, still=False):
        """기기 화면을 미리 보여 주고 [캡처]하면 저장한다. 연출이 끝나지 않았으면 [다시 보기].
        still: 화면이 멈출 때까지 기다렸다 찍는다 (스크롤 뒤)."""
        image = self.capture_still() if still else self.capture()
        if image is None:
            return
        win = tk.Toplevel(self.root)
        win.title("캡처 확인")
        win.transient(self.root)
        shown = {"image": image}
        ttk.Label(win, padding=10, text=f"'{self.project.label(node)}' 화면을 이렇게 캡처할까요?\n"
                  "화면이 아직 바뀌는 중이면 [다시 보기]를 누르세요.").pack()
        preview = ttk.Label(win)
        preview.pack(padx=10)

        def show(im):
            thumb = im.copy()
            thumb.thumbnail((960, 540))
            preview.photo = ImageTk.PhotoImage(thumb)
            preview.config(image=preview.photo)

        def again():
            im = self.capture()
            if im is not None:
                shown["image"] = im
                show(im)

        def save():
            try:
                self.project.save_shot(node, shown["image"])
            except OSError as e:
                messagebox.showerror("캡처", f"캡처를 저장하지 못했습니다: {e}", parent=win)
                return
            win.destroy()
            self.refresh()
            self.say(f"'{self.project.label(node)}' 화면을 캡처했습니다.")

        show(image)
        buttons = ttk.Frame(win, padding=10)
        buttons.pack()
        ttk.Button(buttons, text="캡처", command=save).pack(side="left", padx=4)
        ttk.Button(buttons, text="다시 보기", command=again).pack(side="left", padx=4)
        ttk.Button(buttons, text="취소", command=win.destroy).pack(side="left", padx=4)
        win.grab_set()  # 확인하는 동안 기록 창을 건드리지 못하게
        win.wait_window()

    def make_ppt(self):
        if not self.project:
            return
        try:
            out = ppt.write_pptx(self.project)
        except OSError as e:  # PowerPoint 에서 열어 둔 파일은 덮어쓸 수 없다
            messagebox.showerror("PPT", f"PPT 를 저장하지 못했습니다. 열려 있으면 닫고 다시 누르세요.\n{e}")
            return
        self.say(f"PPT 를 만들었습니다: {out}")
        try:
            os.startfile(out)
        except OSError:  # .pptx 를 열 프로그램이 없는 PC
            messagebox.showinfo("PPT", f"PPT 를 만들었습니다:\n{out}")

    # ---- 화면 ----

    def on_tree(self):
        """트리 항목 클릭: 지금 위치를 그 화면으로 옮긴다 (게임은 누르지 않음, Q10)."""
        sel = self.tree.selection()
        if sel and sel[0] != self.current:
            node = self.project.find(sel[0])
            if node["close"] in BUTTONS:  # 화면이 아니라 버튼: 부모 화면에서 선택
                self.current, self.selected = self.project.parent(node)["id"], node["id"]
            else:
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
        if p.find(self.current)["close"] in BUTTONS:  # 되돌리기로 지금 화면이 화면 아닌 버튼이 됨
            self.current = p.parent(p.find(self.current))["id"]
            self.say("지금 화면이 화면 아닌 버튼이 되어 위 화면으로 옮겼습니다. 게임이 그 화면에 있으면 게임에서 닫으세요.")
        if self.scrolling and self.scrolling != self.current:  # 트리 클릭·되돌리기·들어가기로 화면이 바뀜
            self.stop_scroll()
        if self.selected not in [c["id"] for c in p.find(self.current)["children"]]:
            self.selected = None  # 지워졌거나 되돌려졌거나, 다른 화면으로 옮겨 감
        for n in p.nodes():
            text = ("▶ " if n["id"] == self.current else "") + (p.label(n) or "(이름 없음)")
            if n.get("close") in BUTTONS:
                text += f'  ({KINDS[n["close"]][0]})'
            elif "swipe" in n and p.shot(n).exists():
                text += "  (스크롤)"
            elif "swipe" in n:
                text += "  (스크롤, 캡처 없음)"
            elif not p.shot(n).exists():
                text += "  (캡처 없음)"
            parent = "" if n is p.root else p.parent(n)["id"]
            self.tree.insert(parent, "end", iid=n["id"], text=text, open=True)
        self.tree.selection_set(self.current)
        self.tree.focus(self.current)  # 다시 그린 뒤에도 방향키로 움직일 수 있게
        self.where.config(text="현재 위치  " + " › ".join(p.label(n) for n in [p.root] + p.path(p.find(self.current))))
        self.draw()

    def draw(self):
        """지금 위치의 캡처를 캔버스 크기에 맞춰 비율을 지켜 그린다."""
        self.show_info()
        c = self.canvas
        c.delete("all")
        self.view = None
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
        x0, y0 = (cw - w) // 2, (ch - h) // 2
        c.create_image(x0, y0, image=self.photo, anchor="nw")
        self.view = (x0, y0, w, h)
        self.draw_marks()

    def draw_marks(self):
        """캡처 위에 기록 버튼(빨간 원, 하위 화면들)과 이 화면의 닫기 위치(파란 X 위로, 초록 M 메인으로)를 그린다."""
        c, p = self.canvas, self.project
        node = p.find(self.current)
        if self.naming:  # 캔버스 안 위젯은 늘 그림 위에 보인다
            if self.naming[0] in [ch["id"] for ch in node["children"]]:
                self.draw_marks_naming()
            else:  # 입력 중에 화면이 바뀜 (되돌리기 등): 친 글자로 끝낸다
                self.root.after_idle(self.finish_name)
        for child in node["children"]:
            i = child["id"]
            tx, ty = self.to_px(*child["tap"])
            x, y = self.to_px(*p.badge(child))
            pin = "pin:" + i  # 누르는 자리와 함께 움직이는 것 (번호 원을 따로 두지 않았으면 원도)
            tags = ("badge:" + i,) + (() if "badge" in child else (pin,))
            fill = KINDS[child["close"]][1] if child["close"] in BUTTONS else SCROLL if "swipe" in child else "#e02020"
            c.create_line(tx, ty, x, y, fill=fill, width=2, tags="line:" + i)
            if "swipe" in child:  # 미는 방향 화살표 (원 아래에 깔림)
                end = [min(max(v, 0.0), 1.0) for v in child["swipe"]]  # 옮겨서 밖으로 나간 끝점은 가장자리 (기기와 같게)
                c.create_line(tx, ty, *self.to_px(*end), fill=SCROLL, width=4, arrow="last",
                              arrowshape=(16, 20, 7), tags=pin)
            c.create_oval(tx - PIN, ty - PIN, tx + PIN, ty + PIN, fill=fill, outline="white", width=2,
                          tags=(pin, "dot:" + i))
            if i == self.selected:
                c.create_oval(x - R - 7, y - R - 7, x + R + 7, y + R + 7, outline="white", width=2, dash=(5, 4), tags=tags)
            c.create_oval(x - R, y - R, x + R, y + R, fill=fill, outline="#ffe600", width=3, tags=tags + ("ring:" + i,))
            c.create_text(x, y, text=p.number(child).split("-")[-1], fill="white",
                          font=("Malgun Gothic", 10, "bold"), tags=tags)
        for field, (letter, color) in MARKS.items():
            points = node.get(field)
            for i, (rx, ry) in enumerate(points if isinstance(points, list) else []):
                x, y = self.to_px(rx, ry)
                tag = "mark:%s:%d" % (field, i)  # 끌 때 함께 움직인다
                c.create_rectangle(x - R, y - R, x + R, y + R, fill=color, outline="white", width=3, tags=tag)
                c.create_text(x, y, text=letter if len(points) == 1 else f"{letter}{i + 1}", fill="white",
                              font=("Malgun Gothic", 11 if len(points) == 1 else 9, "bold"), tags=tag)
        close = node.get("close")
        if close in ("back", "swipe"):
            x0, y0, w, _ = self.view
            t = c.create_text(x0 + w - 14, y0 + 14, text="닫기: 뒤로 키" if close == "back" else "닫기: 반대로 스크롤",
                              anchor="ne", fill="white",
                              font=("Malgun Gothic", 11, "bold"))
            bx0, by0, bx1, by1 = c.bbox(t)
            c.tag_lower(c.create_rectangle(bx0 - 6, by0 - 4, bx1 + 6, by1 + 4, fill="#2060e0", outline="white"), t)

    def to_px(self, rx, ry):
        x0, y0, w, h = self.view
        return x0 + rx * w, y0 + ry * h

    def to_ratio(self, x, y):
        """캔버스 좌표 → 캡처 안의 비율. 캡처 밖이면 None."""
        if not self.view:
            return None
        x0, y0, w, h = self.view
        rx, ry = (x - x0) / w, (y - y0) / h
        return (rx, ry) if 0 <= rx <= 1 and 0 <= ry <= 1 else None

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
