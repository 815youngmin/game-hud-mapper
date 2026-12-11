"""메뉴 트리 데이터: 번호 계산, 편집, 되돌리기, 자동 저장.

게임 하나 = 프로젝트 폴더 하나
  project.json      메뉴 트리 (좌표는 화면 비율 0~1)
  shots/<id>.png    화면별 캡처. id 는 바뀌지 않으므로 지우거나 순서가 바뀌어도 파일을 옮기지 않는다

노드: {"id", "name", "tap": [x, y], "close": [[x, y], ...] | "back" | "none" | "skip" | "swipe" | None, "children": [...]}
  닫기 좌표는 여러 개일 수 있다 (닫기 버튼이 둘인 화면). [닫기]는 첫 번째를 누른다.
  "home": [[x, y], ...]  메인으로 바로 가는 닫기 (Q15, 없으면 null 또는 키 없음). [메인으로]는 첫 번째를 누른다.
  "swipe": [x, y]  스크롤 버튼 (F10): tap 에서 여기까지 스와이프하면 스크롤된 화면(= 하위 화면).
                   close 는 늘 "swipe" (반대로 스와이프). 메인으로 닫기(home)는 쓸 수 있다.
  "badge": [x, y]  번호 원을 그리는 자리 (작은 버튼을 가리지 않게, 없으면 tap 위). 누르는 자리는 늘 tap.
  루트(메인 화면)는 tap 이 없고 close 는 항상 None.
  번호(1, 1-2…)는 저장하지 않고 트리 순서로 계산한다 → 지우면 뒤 번호가 저절로 당겨진다.

UI 는 노드 dict 대신 id 를 들고 있어야 한다: 되돌리기는 트리 전체를 바꿔 끼운다.
편집 메서드는 id 를 받고, 읽기 메서드(label, path…)는 find() 로 얻은 dict 를 받는다.
저장 실패(OSError)와 잘못된 대상(ValueError)은 UI 가 받아서 알린다.
"""
import copy
import json
import os
import uuid
from pathlib import Path

ROOT_ID = "main"


class Project:
    def __init__(self, folder):
        self.dir = Path(folder)
        self.file = self.dir / "project.json"
        self.history = []  # 편집 직전의 루트 사본들 (되돌리기용)
        if self.file.exists():
            try:
                self.data = json.loads(self.file.read_text(encoding="utf-8"))
            except ValueError as e:  # 덮어쓰지 않는다: 사람이 고칠 수 있게 그대로 둔다
                raise ValueError(f"project.json 을 읽을 수 없습니다 (파일이 깨졌을 수 있음): {e}")
            if not isinstance(self.data, dict) or not isinstance(self.data.get("root"), dict):
                raise ValueError("HUD_PPT 프로젝트 파일이 아닙니다 (project.json 에 메뉴 트리가 없음).")
            for n in self.nodes():  # 예전 파일: 닫기 좌표 하나 [x, y] → [[x, y]]
                if isinstance(n.get("close"), list) and n["close"] and not isinstance(n["close"][0], list):
                    n["close"] = [n["close"]]
                if "swipe" in n:  # 손으로 고친 파일: 스크롤 버튼의 닫기는 늘 반대로 밀기
                    n["close"] = "swipe"
                elif n.get("close") == "swipe":  # 끝점 없는 스크롤 닫기 → 닫기 없음
                    n["close"] = None
                b = n.get("badge", [0, 0])  # 손으로 고친 파일: 좌표가 아닌 번호 원 자리는 버린다 (원은 누르는 자리 위로)
                if not (isinstance(b, list) and len(b) == 2 and all(isinstance(v, (int, float)) for v in b)):
                    n.pop("badge")
            self._clean_shots()  # 트리를 읽었을 때만: project.json 이 없는 폴더의 캡처를 지우지 않게
        else:
            self.data = {"name": self.dir.name, "build": "", "author": "",
                         "root": {"id": ROOT_ID, "name": "메인", "close": None, "children": []}}
            self.save()

    @property
    def root(self):
        return self.data["root"]

    # ---- 읽기 ----

    def nodes(self):
        """루트부터 트리 순서(앞쪽 먼저)로 모든 노드."""
        out, stack = [], [self.root]
        while stack:
            n = stack.pop()
            out.append(n)
            stack.extend(reversed(n["children"]))
        return out

    def find(self, node_id):
        return next((n for n in self.nodes() if n["id"] == node_id), None)

    def parent(self, node):
        return next((n for n in self.nodes() if node in n["children"]), None)

    def path(self, node):
        """루트 바로 아래부터 node 까지의 노드 목록 (루트는 [])."""
        out = []
        while node is not self.root:
            out.append(node)
            node = self.parent(node)
            if node is None:
                raise ValueError("트리에 없는 화면입니다 (지워졌거나 되돌려짐).")
        return out[::-1]

    def number(self, node):
        """'1-2' 형식. 루트는 ''."""
        if node is self.root:
            return ""
        nums, child = [], node
        for n in reversed([self.root] + self.path(node)[:-1]):
            nums.append(str(n["children"].index(child) + 1))
            child = n
        return "-".join(reversed(nums))

    def label(self, node):
        if node is self.root:
            return node["name"]
        return f'{self.number(node)} {node["name"]}'.strip()

    def badge(self, node):
        """번호 원 자리 (따로 두지 않았으면 누르는 자리)."""
        return node.get("badge") or node["tap"]

    def shot(self, node):
        return self.dir / "shots" / f'{node["id"]}.png'

    # ---- 편집 (모두 되돌리기 가능, 바로 저장) ----

    # 편집은 노드 id 로 받는다: 되돌리기로 바뀐 트리의 옛 dict 를 고치는 실수를 막는다.

    def add(self, parent_id, x, y, swipe=None):
        """parent 화면의 (x, y) 에 기록 버튼을 추가한다 → 새 노드의 id. swipe=(x, y) 면 그리로 미는 스크롤 버튼."""
        new_id = uuid.uuid4().hex[:8]
        node = {"id": new_id, "name": "", "tap": [x, y], "close": None, "children": []}
        if swipe:
            node.update(swipe=list(swipe), close="swipe")
        self._edit(parent_id, lambda n: n["children"].append(node))
        return new_id

    def move(self, node_id, x, y):
        """버튼을 (x, y) 로. 스크롤 버튼은 끝점도 같이 옮긴다: 방향·거리를 지키려고 여기서는 자르지 않고,
        화면 밖 부분은 밀 때(device.swipe)와 그릴 때 가장자리로 자른다."""
        def change(n):
            if "swipe" in n:
                n["swipe"] = [e + v - t for e, v, t in zip(n["swipe"], (x, y), n["tap"])]
            n["tap"] = [x, y]
        self._edit(node_id, change)

    def set_badge(self, node_id, xy):
        """번호 원을 xy 에 그린다. None 이면 누르는 자리(tap) 위로 되돌린다."""
        self._edit(node_id, lambda n: n.pop("badge", None) if xy is None else n.update(badge=list(xy)))

    def rename(self, node_id, name):
        self._edit(node_id, lambda n: n.update(name=name.strip()))

    def set_close(self, node_id, close):
        """close: [[x, y], ...] 좌표들 / 'back' (뒤로 키) / 'none'·'skip' (화면 아닌 버튼) / None (지움).
        메인 화면에는 없다."""
        if node_id == ROOT_ID:
            raise ValueError("메인 화면에는 닫기 위치가 없습니다.")
        self._edit(node_id, lambda n: n.update(close=close))

    def set_closes(self, node_id, close, home):
        """위로 닫기(close)와 메인으로 닫기(home)를 한 번에: 둘 사이로 옮겨도 되돌리기 한 번."""
        if node_id == ROOT_ID:
            raise ValueError("메인 화면에는 닫기 위치가 없습니다.")
        self._edit(node_id, lambda n: n.update(close=close, home=home))

    def reorder(self, node_id, index):
        """같은 단계 안에서 node 를 index(0부터) 자리로 옮긴다 → 번호가 다시 매겨진다 (뒤늦게 찾은 버튼)."""
        if node_id == ROOT_ID:
            raise ValueError("메인 화면은 옮길 수 없습니다.")

        def change(n):
            siblings = self.parent(n)["children"]
            siblings.remove(n)
            siblings.insert(index, n)
        self._edit(node_id, change)

    def delete(self, node_id):
        """node 와 그 아래를 트리에서 뺀다. 캡처 파일은 되돌리기를 위해 남기고, 프로젝트를 다시 열 때 정리한다."""
        if node_id == ROOT_ID:
            raise ValueError("메인 화면은 지울 수 없습니다.")
        self._edit(node_id, lambda n: self.parent(n)["children"].remove(n))

    def undo(self):
        """마지막 편집을 되돌린다. 되돌릴 것이 없으면 False."""
        if not self.history:
            return False
        current = self.root
        self.data["root"] = self.history.pop()
        try:
            self.save()
        except OSError:
            self.history.append(self.root)
            self.data["root"] = current
            raise
        return True

    def _edit(self, node_id, change):
        """편집 하나: 사본을 떠 두고 바꾼 뒤 저장. 저장에 실패하면 바꾸기 전으로 돌리고 오류를 넘긴다
        (메모리와 파일이 어긋나지 않게)."""
        node = self.find(node_id)
        if node is None:
            raise ValueError("트리에 없는 화면입니다 (지워졌거나 되돌려짐).")
        before = copy.deepcopy(self.root)
        change(node)
        try:
            self.save()
        except OSError:
            self.data["root"] = before
            raise
        self.history.append(before)

    # ---- 캡처, 저장 ----

    def save_shot(self, node, image):
        """캡처 이미지(PIL)를 저장한다. 캡처 교체는 되돌리지 않는다."""
        f = self.shot(node)
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp")  # 저장 중 꺼져도 깨진 PNG 가 남지 않게
        image.save(tmp, "PNG")
        os.replace(tmp, f)

    def save(self):
        """임시 파일에 쓰고 바꿔 끼운다: 쓰는 도중 꺼져도 project.json 이 깨지지 않게."""
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.file)

    def _clean_shots(self):
        """트리에 없는 캡처 파일(지운 화면)을 정리한다."""
        live = {n["id"] for n in self.nodes()}
        for f in (self.dir / "shots").glob("*.png"):
            if f.stem not in live:
                f.unlink()
