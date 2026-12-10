"""메뉴 트리 데이터: 번호 계산, 편집, 되돌리기, 자동 저장.

게임 하나 = 프로젝트 폴더 하나
  project.json      메뉴 트리 (좌표는 화면 비율 0~1)
  shots/<id>.png    화면별 캡처. id 는 바뀌지 않으므로 지우거나 순서가 바뀌어도 파일을 옮기지 않는다

노드: {"id", "name", "tap": [x, y], "close": [x, y] | "back" | None, "children": [...]}
  루트(메인 화면)는 tap 이 없고 close 는 항상 None.
  번호(1, 1-2…)는 저장하지 않고 트리 순서로 계산한다 → 지우면 뒤 번호가 저절로 당겨진다.

UI 는 노드 dict 대신 id 를 들고 있어야 한다: 되돌리기는 트리 전체를 바꿔 끼운다.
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
            self.data = json.loads(self.file.read_text(encoding="utf-8"))
        else:
            self.data = {"name": self.dir.name, "build": "", "author": "",
                         "root": {"id": ROOT_ID, "name": "메인", "close": None, "children": []}}
            self.save()
        self._clean_shots()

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

    def shot(self, node):
        return self.dir / "shots" / f'{node["id"]}.png'

    # ---- 편집 (모두 되돌리기 가능, 바로 저장) ----

    def add(self, parent, x, y):
        """parent 화면의 (x, y) 에 기록 버튼을 추가한다 → 새 노드."""
        self._remember()
        node = {"id": uuid.uuid4().hex[:8], "name": "", "tap": [x, y], "close": None, "children": []}
        parent["children"].append(node)
        self.save()
        return node

    def move(self, node, x, y):
        self._remember()
        node["tap"] = [x, y]
        self.save()

    def rename(self, node, name):
        self._remember()
        node["name"] = name.strip()
        self.save()

    def set_close(self, node, close):
        """close: [x, y] 좌표 / 'back' (뒤로 키) / None (지움). 메인 화면에는 없다."""
        if node is self.root:
            raise ValueError("메인 화면에는 닫기 위치가 없습니다.")
        self._remember()
        node["close"] = close
        self.save()

    def delete(self, node):
        """node 와 그 아래를 트리에서 뺀다. 캡처 파일은 되돌리기를 위해 남기고, 프로젝트를 다시 열 때 정리한다."""
        if node is self.root:
            raise ValueError("메인 화면은 지울 수 없습니다.")
        self._remember()
        self.parent(node)["children"].remove(node)
        self.save()

    def undo(self):
        """마지막 편집을 되돌린다. 되돌릴 것이 없으면 False."""
        if not self.history:
            return False
        self.data["root"] = self.history.pop()
        self.save()
        return True

    # ---- 캡처, 저장 ----

    def save_shot(self, node, image):
        """캡처 이미지(PIL)를 저장한다. 캡처 교체는 되돌리지 않는다."""
        f = self.shot(node)
        f.parent.mkdir(parents=True, exist_ok=True)
        image.save(f)

    def save(self):
        """임시 파일에 쓰고 바꿔 끼운다: 쓰는 도중 꺼져도 project.json 이 깨지지 않게."""
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.file)

    def _remember(self):
        self.history.append(copy.deepcopy(self.root))

    def _clean_shots(self):
        """트리에 없는 캡처 파일(지운 화면)을 정리한다."""
        live = {n["id"] for n in self.nodes()}
        for f in (self.dir / "shots").glob("*.png"):
            if f.stem not in live:
                f.unlink()
