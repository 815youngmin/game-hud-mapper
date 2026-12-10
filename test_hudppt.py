"""기기 없이 도는 검사: python test_hudppt.py"""
import tempfile
from pathlib import Path

from PIL import Image

from project import Project


def labels(p):
    return [p.label(n) for n in p.nodes()]


def test_numbering_and_delete(d):
    p = Project(d)
    bag = p.add(p.root, 0.9, 0.1)
    shop = p.add(p.root, 0.8, 0.1)
    tab = p.add(bag, 0.3, 0.2)
    p.rename(bag, "가방")
    p.rename(shop, "상점")
    p.rename(tab, "장비 탭")
    assert labels(p) == ["메인", "1 가방", "1-1 장비 탭", "2 상점"], labels(p)
    assert p.path(tab) == [bag, tab] and p.parent(tab) is bag

    p.save_shot(bag, Image.new("RGB", (16, 9)))
    p.save_shot(tab, Image.new("RGB", (16, 9)))
    p.delete(bag)
    assert labels(p) == ["메인", "1 상점"], labels(p)  # 뒤 번호가 당겨짐
    assert p.shot(bag).exists()  # 되돌리기를 위해 아직 남아 있음

    assert p.undo()
    assert labels(p) == ["메인", "1 가방", "1-1 장비 탭", "2 상점"], labels(p)
    assert p.find(bag["id"])["children"][0]["id"] == tab["id"]  # id 그대로 → 캡처도 그대로 연결

    p.delete(p.find(bag["id"]))
    Project(d)  # 다시 열면 트리에 없는 캡처를 정리
    assert not p.shot(bag).exists() and not p.shot(tab).exists()


def test_edit_undo(d):
    p = Project(d)
    n = p.add(p.root, 0.5, 0.5)
    p.move(n, 0.6, 0.4)
    p.set_close(n, [0.95, 0.05])
    p.set_close(n, "back")
    assert n["tap"] == [0.6, 0.4] and n["close"] == "back"
    assert p.undo() and p.find(n["id"])["close"] == [0.95, 0.05]
    assert p.undo() and p.find(n["id"])["close"] is None
    assert p.undo() and p.find(n["id"])["tap"] == [0.5, 0.5]
    assert p.undo() and p.root["children"] == []
    assert not p.undo()  # 더 되돌릴 것 없음
    for bad in (lambda: p.set_close(p.root, "back"), lambda: p.delete(p.root)):
        try:
            bad()
            raise AssertionError("메인 화면 편집이 막히지 않음")
        except ValueError:
            pass


def test_autosave(d):
    p = Project(d)
    n = p.add(p.root, 0.1, 0.2)
    p.rename(n, "  설정 ")
    p.set_close(n, [0.9, 0.1])
    q = Project(d)  # 저장 버튼 없이 다시 열기
    assert q.data == p.data and q.root["children"][0]["name"] == "설정"
    assert q.number(q.root) == "" and q.label(q.root) == "메인"


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            with tempfile.TemporaryDirectory() as d:
                f(Path(d) / "game")
            print("ok", name)
