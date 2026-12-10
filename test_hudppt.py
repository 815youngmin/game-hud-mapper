"""기기 없이 도는 검사: python test_hudppt.py"""
import tempfile
from pathlib import Path

from PIL import Image

from project import ROOT_ID, Project


def labels(p):
    return [p.label(n) for n in p.nodes()]


def raises(f, kind=ValueError):
    try:
        f()
    except kind:
        return True
    raise AssertionError(f"{kind.__name__} 가 나지 않음")


def test_numbering_and_delete(d):
    p = Project(d)
    bag = p.add(ROOT_ID, 0.9, 0.1)
    shop = p.add(ROOT_ID, 0.8, 0.1)
    tab = p.add(bag, 0.3, 0.2)
    p.rename(bag, "가방")
    p.rename(shop, "상점")
    p.rename(tab, "장비 탭")
    assert labels(p) == ["메인", "1 가방", "1-1 장비 탭", "2 상점"], labels(p)
    assert [n["id"] for n in p.path(p.find(tab))] == [bag, tab]

    p.save_shot(p.find(bag), Image.new("RGB", (16, 9)))
    p.save_shot(p.find(tab), Image.new("RGB", (16, 9)))
    bag_shot, tab_shot = p.shot(p.find(bag)), p.shot(p.find(tab))
    p.delete(bag)
    assert labels(p) == ["메인", "1 상점"], labels(p)  # 뒤 번호가 당겨짐
    assert bag_shot.exists()  # 되돌리기를 위해 아직 남아 있음

    assert p.undo()
    assert labels(p) == ["메인", "1 가방", "1-1 장비 탭", "2 상점"], labels(p)
    assert p.find(bag)["children"][0]["id"] == tab  # id 그대로 → 캡처도 그대로 연결

    p.delete(bag)
    Project(d)  # 다시 열면 트리에 없는 캡처를 정리
    assert not bag_shot.exists() and not tab_shot.exists()


def test_edit_undo(d):
    p = Project(d)
    n = p.add(ROOT_ID, 0.5, 0.5)
    p.move(n, 0.6, 0.4)
    p.set_close(n, [[0.95, 0.05]])
    p.set_close(n, "back")
    assert p.find(n)["tap"] == [0.6, 0.4] and p.find(n)["close"] == "back"
    assert p.undo() and p.find(n)["close"] == [[0.95, 0.05]]
    assert p.undo() and p.find(n)["close"] is None
    assert p.undo() and p.find(n)["tap"] == [0.5, 0.5]
    assert p.undo() and p.root["children"] == []
    assert not p.undo()  # 더 되돌릴 것 없음
    raises(lambda: p.set_close(ROOT_ID, "back"))
    raises(lambda: p.delete(ROOT_ID))


def test_stale_node(d):
    """리뷰 2·3: 지워지거나 되돌려진 화면은 멈추거나 조용히 무시되지 않고 오류가 난다."""
    p = Project(d)
    a = p.add(ROOT_ID, 0.1, 0.1)
    old = p.find(a)
    p.delete(a)
    raises(lambda: p.label(old))  # 예전엔 무한 루프
    p.undo()
    p.undo()  # 추가까지 되돌림
    raises(lambda: p.rename(a, "B"))  # 예전엔 옛 dict 를 고치고 저장한 척
    assert len(p.history) == 0


def test_save_failure_rolls_back(d):
    """리뷰 4: 저장에 실패하면 메모리도 바꾸기 전으로."""
    p = Project(d)
    a = p.add(ROOT_ID, 0.1, 0.1)

    def fail():
        raise PermissionError("잠김")
    p.save = fail
    raises(lambda: p.rename(a, "X"), OSError)
    assert p.find(a)["name"] == "" and len(p.history) == 1
    raises(p.undo, OSError)
    assert p.find(a) is not None and len(p.history) == 1


def test_open_folder_safely(d):
    """리뷰 1·6: project.json 이 없는 폴더의 캡처는 지우지 않고, 깨진 파일은 덮어쓰지 않는다."""
    shot = d / "shots" / "abcd1234.png"
    shot.parent.mkdir(parents=True)
    Image.new("RGB", (16, 9)).save(shot)
    Project(d)
    assert shot.exists()

    (d / "project.json").write_text("{깨짐", encoding="utf-8")
    raises(lambda: Project(d))
    assert (d / "project.json").read_text(encoding="utf-8") == "{깨짐"
    (d / "project.json").write_text("{}", encoding="utf-8")  # 3단계 리뷰 5: 다른 프로그램의 json
    raises(lambda: Project(d))


def test_autosave(d):
    p = Project(d)
    n = p.add(ROOT_ID, 0.1, 0.2)
    p.rename(n, "  설정 ")
    p.set_close(n, [[0.9, 0.1]])
    q = Project(d)  # 저장 버튼 없이 다시 열기
    assert q.data == p.data and q.root["children"][0]["name"] == "설정"
    assert q.number(q.root) == "" and q.label(q.root) == "메인"


def test_ppt(d):
    from pptx import Presentation
    from ppt import write_pptx
    p = Project(d)
    a = p.add(ROOT_ID, 0.5, 0.5)
    b = p.add(a, 0.2, 0.2)
    c = p.add(ROOT_ID, 0.7, 0.7)
    p.rename(a, "가방"), p.rename(b, "장비 탭")
    p.set_close(a, [[0.9, 0.1]]), p.set_close(b, "back")
    for n, size in [(p.root, (2560, 1440)), (p.find(a), (1080, 1920))]:  # 가로·세로 화면, b·c 는 캡처 없음
        p.save_shot(n, Image.new("RGB", size, "gray"))
    prs = Presentation(str(write_pptx(p)))
    texts = [[sh.text_frame.text for sh in s.shapes if sh.has_text_frame] for s in prs.slides]
    assert len(prs.slides) == 2 + 3  # 표지, 목록, 항목 3장
    assert "화면 3개" in texts[0][1] and "1-1 장비 탭" in texts[1][1]
    assert texts[3][0] == "메인 › 1 가방 › 1-1 장비 탭" and "닫기: 뒤로 키" in texts[3][3]
    assert "캡처 없음" in texts[3] and "X" in texts[2]  # b 캡처 없음, a 닫기 X
    for s in prs.slides:  # 그림·표시가 슬라이드 밖으로 나가지 않음
        for sh in s.shapes:
            assert 0 <= sh.left and sh.left + sh.width <= prs.slide_width and sh.top + sh.height <= prs.slide_height


def test_static_button(d):
    from pptx import Presentation
    from ppt import write_pptx
    p = Project(d)
    a = p.add(ROOT_ID, 0.5, 0.5)
    s1 = p.add(a, 0.3, 0.3)
    s2 = p.add(ROOT_ID, 0.1, 0.1)
    p.rename(a, "가방"), p.rename(s1, "정렬"), p.rename(s2, "자동 전투")
    p.set_close(s1, "none"), p.set_close(s2, "none")
    p.save_shot(p.find(a), Image.new("RGB", (900, 1600), "gray"))  # 세로 화면: 목록이 그림과 겹치지 않아야
    prs = Presentation(str(write_pptx(p)))
    texts = [[sh.text_frame.text for sh in s.shapes if sh.has_text_frame] for s in prs.slides]
    pic = [sh for sh in prs.slides[2].shapes if sh.shape_type == 13][-1]
    note = [sh for sh in prs.slides[2].shapes if sh.has_text_frame and sh.text_frame.text.startswith("회색")][0]
    assert note.height > 0 and note.top >= pic.top + pic.height and note.top + note.height <= prs.slide_height
    assert len(prs.slides) == 3 and "화면 1개" in texts[0][1]  # 표지, 목록, 가방 한 장
    assert "1-1 정렬  (변화 없음)" in texts[1][1] and "2 자동 전투  (변화 없음)" in texts[1][1]
    assert "회색 = 변화 없는 버튼: 1-1 정렬" in texts[2]


def test_skip_button(d):
    from pptx import Presentation
    from ppt import write_pptx
    p = Project(d)
    pop = p.add(ROOT_ID, 0.5, 0.5)
    ok, no = p.add(pop, 0.4, 0.6), p.add(pop, 0.6, 0.6)
    s = p.add(pop, 0.5, 0.2)
    p.rename(pop, "구매 팝업"), p.rename(ok, "확인"), p.rename(no, "정보"), p.rename(s, "수량")
    p.set_close(pop, [[0.6, 0.6]]), p.set_close(ok, "skip"), p.set_close(s, "none")
    prs = Presentation(str(write_pptx(p)))
    texts = [[sh.text_frame.text for sh in s.shapes if sh.has_text_frame] for s in prs.slides]
    assert len(prs.slides) == 2 + 2  # 표지, 목록, 구매 팝업, 정보 (확인·수량은 슬라이드 없음)
    assert "1-1 확인  (누르지 않음)" in texts[1][1] and "1-3 수량  (변화 없음)" in texts[1][1]
    assert "회색 = 변화 없는 버튼: 1-3 수량\n주황 = 누르지 않는 버튼: 1-1 확인" in texts[2]
    many = [p.add(ROOT_ID, 0.1 * i, 0.9) for i in range(1, 9)]  # 메인의 누르지 않는 버튼 8개
    for i, n in enumerate(many):
        p.rename(n, f"아주긴버튼이름{i}"), p.set_close(n, "skip")
    p.save_shot(p.find(pop), Image.new("RGB", (1080, 2400), "gray"))  # 아주 좁은 세로 화면
    prs = Presentation(str(write_pptx(p)))
    texts = [[sh.text_frame.text for sh in s.shapes if sh.has_text_frame] for s in prs.slides]
    assert any(t.startswith("주황 = 누르지 않는 버튼: 2 아주긴버튼이름0") and t.endswith("외 2개") for t in texts[2])
    for sh in prs.slides[2].shapes:
        assert sh.top + sh.height <= prs.slide_height and sh.left + sh.width <= prs.slide_width



def test_two_closes(d):
    import json
    from pptx import Presentation
    from ppt import write_pptx
    p = Project(d)
    a = p.add(ROOT_ID, 0.5, 0.5)
    p.set_close(a, [[0.9, 0.1], [0.5, 0.8]])  # X 와 [취소] 처럼 닫기 버튼이 둘
    prs = Presentation(str(write_pptx(p)))
    texts = [sh.text_frame.text for sh in prs.slides[2].shapes if sh.has_text_frame]
    assert "X1" in texts and "X2" in texts
    data = json.loads(p.file.read_text(encoding="utf-8"))  # 예전 파일: 닫기 좌표 하나 [x, y]
    data["root"]["children"][0]["close"] = [0.9, 0.1]
    p.file.write_text(json.dumps(data), encoding="utf-8")
    assert Project(d).find(a)["close"] == [[0.9, 0.1]]


def test_home_close(d):
    from pptx import Presentation
    from ppt import write_pptx
    p = Project(d)
    a = p.add(ROOT_ID, 0.5, 0.5)
    b = p.add(a, 0.3, 0.3)
    p.set_closes(b, "back", [[0.95, 0.05]])  # 뒤로 키로 위로, M 으로 메인으로
    p.set_close(b, "back")  # 종류·뒤로 키 편집은 메인으로 닫기를 건드리지 않음
    assert p.find(b)["home"] == [[0.95, 0.05]]
    assert p.undo() and p.undo() and "home" not in p.find(b)
    raises(lambda: p.set_closes(ROOT_ID, None, [[0.5, 0.5]]))
    p.set_closes(b, [[0.9, 0.1]], [[0.95, 0.05]])
    prs = Presentation(str(write_pptx(p)))
    texts = [sh.text_frame.text for sh in prs.slides[3].shapes if sh.has_text_frame]
    assert "X" in texts and "M" in texts and any("M = 메인으로" in t for t in texts)


def test_reorder(d):
    p = Project(d)
    ids = [p.add(ROOT_ID, 0.1, 0.1) for _ in range(11)]
    for i, n in enumerate(ids):
        p.rename(n, f"b{i + 1}")
    sub = p.add(ids[10], 0.5, 0.5)
    p.reorder(ids[10], 2)  # 11 → 3 (2 아래)
    assert [p.label(n) for n in p.root["children"][:4]] == ["1 b1", "2 b2", "3 b11", "4 b3"]
    assert p.number(p.find(sub)) == "3-1"  # 아래 단계 번호도 따라감
    assert p.undo() and p.label(p.find(ids[10])) == "11 b11"
    raises(lambda: p.reorder(ROOT_ID, 0))

if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            with tempfile.TemporaryDirectory() as d:
                f(Path(d) / "game")
            print("ok", name)
