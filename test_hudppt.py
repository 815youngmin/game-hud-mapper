"""기기 없이 도는 검사: python test_hudppt.py"""
import tempfile
from pathlib import Path

from PIL import Image

from project import ROOT_ID, Project


def labels(p):
    return [p.label(n) for n in p.nodes()]


def doc(prs):
    """설명용 장이 시작하는 번호 = 마지막 클릭용 장(빈 곳 클릭 넘김이 꺼진 장) 다음."""
    from pptx.oxml.ns import qn
    return 1 + max(i for i, s in enumerate(prs.slides) if s._element.find(qn("p:transition")) is not None)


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
    D = doc(prs)
    assert len(prs.slides) == 2 + 4 + 3  # 표지, 목록, 클릭용 4장(메인+3), 설명용 3장
    assert "화면 3개" in texts[0][1] and "1-1 장비 탭" in [t.strip() for t in texts[1]]
    assert texts[D + 1][0] == "메인 › 1 가방 › 1-1 장비 탭" and "닫기: 뒤로 키" in texts[D + 1][3]
    assert "캡처 없음" in texts[D + 1] and "X" in texts[D]  # b 캡처 없음, a 닫기 X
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
    D = doc(prs)
    pic = [sh for sh in prs.slides[D].shapes if sh.shape_type == 13][-1]
    note = [sh for sh in prs.slides[D].shapes if sh.has_text_frame and sh.text_frame.text.startswith("회색")][0]
    assert note.height > 0 and note.top >= pic.top + pic.height and note.top + note.height <= prs.slide_height
    assert len(prs.slides) == 2 + 2 + 1 and "화면 1개" in texts[0][1]  # 표지, 목록, 클릭용(메인·가방), 가방 한 장
    assert {"1-1 정렬  (변화 없음)", "2 자동 전투  (변화 없음)"} <= {t.strip() for t in texts[1]}
    assert "회색 = 변화 없는 버튼: 1-1 정렬" in texts[D]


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
    assert len(prs.slides) == 2 + 3 + 2  # 표지, 목록, 클릭용 3장, 구매 팝업, 정보 (확인·수량은 장 없음)
    assert {"1-1 확인  (누르지 않음)", "1-3 수량  (변화 없음)"} <= {t.strip() for t in texts[1]}
    assert "회색 = 변화 없는 버튼: 1-3 수량\n주황 = 누르지 않는 버튼: 1-1 확인" in texts[doc(prs)]
    many = [p.add(ROOT_ID, 0.1 * i, 0.9) for i in range(1, 9)]  # 메인의 누르지 않는 버튼 8개
    for i, n in enumerate(many):
        p.rename(n, f"아주긴버튼이름{i}"), p.set_close(n, "skip")
    p.save_shot(p.find(pop), Image.new("RGB", (1080, 2400), "gray"))  # 아주 좁은 세로 화면
    prs = Presentation(str(write_pptx(p)))
    texts = [[sh.text_frame.text for sh in s.shapes if sh.has_text_frame] for s in prs.slides]
    D = doc(prs)
    assert any(t.startswith("주황 = 누르지 않는 버튼: 2 아주긴버튼이름0") and t.endswith("외 2개") for t in texts[D])
    for sh in prs.slides[D].shapes:
        assert sh.top + sh.height <= prs.slide_height and sh.left + sh.width <= prs.slide_width



def test_two_closes(d):
    import json
    from pptx import Presentation
    from ppt import write_pptx
    p = Project(d)
    a = p.add(ROOT_ID, 0.5, 0.5)
    p.set_close(a, [[0.9, 0.1], [0.5, 0.8]])  # X 와 [취소] 처럼 닫기 버튼이 둘
    prs = Presentation(str(write_pptx(p)))
    texts = [sh.text_frame.text for sh in prs.slides[doc(prs)].shapes if sh.has_text_frame]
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
    texts = [sh.text_frame.text for sh in prs.slides[doc(prs) + 1].shapes if sh.has_text_frame]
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


def test_click_slides(d):
    import json
    from pptx import Presentation
    from pptx.oxml.ns import qn
    from ppt import write_pptx
    p = Project(d)
    a = p.add(ROOT_ID, 0.5, 0.5)
    b, k = p.add(a, 0.3, 0.3), p.add(a, 0.6, 0.6)
    c = p.add(b, 0.999, 0.001)  # 가장자리 버튼
    p.rename(a, "가방"), p.rename(b, "장비 탭"), p.rename(k, "구매"), p.rename(c, "강화")
    p.set_close(k, "skip")
    p.set_closes(a, [[0.9, 0.1]], [[0.95, 0.05]])
    p.set_closes(b, [[0.001, 0.999]], [[0.95, 0.05]])  # 두 단계 아래: X = 가방, M = 메인
    p.set_close(c, "back")
    p.save_shot(p.root, Image.new("RGB", (1600, 900), "gray"))
    p.save_shot(p.find(b), Image.new("RGB", (900, 1600), "gray"))  # 세로 화면
    prs = Presentation(str(write_pptx(p)))
    s = list(prs.slides)
    tree, main, sa, sb, sc = s[1:6]  # 표지, 목록, 클릭용(메인·가방·장비 탭·강화), 설명용 3장
    assert len(s) == 2 + 4 + 3 and doc(prs) == 6

    def links(slide):
        """[(도형 글, 이동할 장)] — 클릭 이동이 걸린 도형만."""
        return [(sh.text_frame.text.strip() if sh.has_text_frame else "", sh.click_action.target_slide)
                for sh in slide.shapes if sh.click_action.target_slide is not None]
    assert links(tree) == [("메인", main), ("1 가방", sa), ("1-1 장비 탭", sb), ("1-1-1 강화", sc),
                           ("1-2 구매  (누르지 않음)", sa)]
    assert links(main) == [("트리", tree), ("", sa)]
    corners = lambda back: [("트리", tree), ("⌂ 메인", main), ("◀ 뒤로", back)]
    assert links(sa) == corners(main) + [("", sb), ("", main), ("", main)]  # 장비 탭, X, M (구매는 이동 없음)
    assert links(sb) == corners(sa) + [("", sc), ("", sa), ("", main)]  # 강화, X = 가방, M = 메인
    assert links(sc) == corners(sb)  # 뒤로 키 화면: 구석 버튼만
    spots = [sh for sh in sa.shapes if sh.has_text_frame and sh.text_frame.text == "" and sh.shape_type == 1]
    assert len(spots) == 4  # 장비 탭, 구매(주황, 이동 없음), X, M
    for slide in s:
        t = slide._element.find(qn("p:transition"))  # 빈 곳 클릭으로 넘어가지 않는 것은 클릭용 장만
        assert (t is not None and t.get("advClick") == "0") == (slide in (main, sa, sb, sc))
        for sh in slide.shapes:
            assert 0 <= sh.left and sh.left + sh.width <= prs.slide_width
            assert 0 <= sh.top and sh.top + sh.height <= prs.slide_height
            # 누를 수 있는 도형은 완전 투명 채우기 (속까지 눌림). 구석 버튼은 원래 채워져 있음
            if sh.click_action.target_slide is not None and sh.text_frame.text not in ("트리", "⌂ 메인", "◀ 뒤로"):
                alpha = sh._element.spPr.find(qn("a:solidFill")).find(qn("a:srgbClr")).find(qn("a:alpha"))
                assert alpha is not None and alpha.get("val") == "0"
    # 손으로 고친 파일: 화면 아닌 버튼 아래에 화면이 있어도 PPT 는 만들어짐 (뒤로 = 더 위의 화면)
    data = json.loads(p.file.read_text(encoding="utf-8"))
    data["root"]["children"][0]["children"][1]["children"] = [
        {"id": "zz", "name": "숨은 화면", "tap": [0.5, 0.5], "close": [[0.9, 0.1]], "children": []}]
    p.file.write_text(json.dumps(data), encoding="utf-8")
    prs = Presentation(str(write_pptx(Project(d))))
    hidden = [sl for sl in prs.slides if any(sh.has_text_frame and sh.text_frame.text.endswith("숨은 화면")
                                             for sh in sl.shapes)][1]  # [0] 은 목록
    assert links(hidden)[2][1] == list(prs.slides)[3]  # ◀ 뒤로 = 가방


def test_click_slides_many(d):
    from pptx import Presentation
    from pptx.util import Pt
    from ppt import write_pptx

    def tree(n):
        """화면 n개짜리 PPT → (목록 장들, 클릭용 장들, 목록 장마다 줄 도형)."""
        p = Project(d / str(n))
        for i in range(n):
            p.add(ROOT_ID, 0.5, 0.5)
        p.rename(p.root["children"][-1]["id"], "아주 긴 이름 " * 10)
        prs = Presentation(str(write_pptx(p)))
        s = list(prs.slides)
        pages = sum(1 for sl in s if sl.shapes[0].text_frame.text.startswith("메뉴 트리"))
        trees = s[1:1 + pages]
        rows = [[sh for sh in t.shapes if sh.click_action.target_slide is not None] for t in trees]
        for r in rows:  # 칸 안: 슬라이드를 벗어나지 않고 줄끼리 겹치지 않음
            for sh in r:
                assert sh.left + sh.width <= prs.slide_width and sh.top + sh.height <= prs.slide_height
            boxes = {(sh.left, sh.top) for sh in r}
            assert len(boxes) == len(r)
        return trees, s[1 + pages:1 + pages + n + 1], rows

    trees, clicks, rows = tree(20)  # 21줄 → 한 장, 16pt 두 칸
    assert len(trees) == 1 and len(rows[0]) == 21
    assert len({sh.left for sh in rows[0]}) == 2 and rows[0][0].text_frame.paragraphs[0].runs[0].font.size == Pt(16)
    last = rows[0][-1]
    assert last.click_action.target_slide == clicks[-1]
    assert last.text_frame.text.endswith("…") and not last.text_frame.word_wrap  # 긴 줄은 칸 폭에 맞춰 줄이고 한 줄로

    trees, clicks, rows = tree(100)  # 101줄 → 그래도 한 장 (글자 줄이고 4칸)
    assert len(trees) == 1 and len({sh.left for sh in rows[0]}) == 4

    trees, clicks, rows = tree(130)  # 10pt·4칸도 넘치면 그때만 두 장
    assert len(trees) == 2 and sum(map(len, rows)) == 131
    assert rows[1][-1].click_action.target_slide == clicks[-1]  # 둘째 장 줄의 링크
    tree_btn = [sh for sh in clicks[-1].shapes if sh.has_text_frame and sh.text_frame.text == "트리"][0]
    assert tree_btn.click_action.target_slide == trees[1]  # [트리] = 이 화면이 있는 목록 장


def test_scroll(d):
    from pptx import Presentation
    from ppt import write_pptx
    p = Project(d)
    shop = p.add(ROOT_ID, 0.5, 0.5)
    sc = p.add(shop, 0.5, 0.8, swipe=(0.5, 0.2))  # 위로 밀기 = 아래 내용 보기
    item = p.add(sc, 0.3, 0.6)
    n = p.find(sc)
    assert n["swipe"] == [0.5, 0.2] and n["close"] == "swipe"
    p.move(sc, 0.6, 0.9)  # 끝점도 같이
    assert [round(v, 6) for v in p.find(sc)["swipe"]] == [0.6, 0.3]
    p.move(sc, 0.5, 0.1)  # 끝점이 화면 밖(-0.5)이 돼도 방향·거리는 그대로 (자르는 것은 밀 때·그릴 때)
    assert [round(v, 6) for v in p.find(sc)["swipe"]] == [0.5, -0.5]
    p.move(sc, 0.5, 0.8)  # 되돌아오면 원래 끝점 (0 길이로 망가지지 않음)
    assert [round(v, 6) for v in p.find(sc)["swipe"]] == [0.5, 0.2]
    p.move(sc, 0.5, 0.1)
    p.undo()
    assert p.find(sc)["tap"] == [0.5, 0.8]
    # 손으로 고친 파일: 스크롤 버튼의 닫기는 늘 반대로 밀기, 끝점 없는 "swipe" 닫기는 없음으로
    import json
    data = json.loads(p.file.read_text(encoding="utf-8"))
    data["root"]["children"][0]["children"][0]["close"] = "skip"
    data["root"]["children"][0]["close"] = "swipe"
    p.file.write_text(json.dumps(data), encoding="utf-8")
    q = Project(d)
    assert q.find(sc)["close"] == "swipe" and q.find(shop)["close"] is None
    q.set_closes(shop, [[0.9, 0.1]], None)
    p = Project(d)
    p.save_shot(p.find(shop), Image.new("RGB", (1600, 900), "gray"))
    prs = Presentation(str(write_pptx(Project(d))))  # 다시 읽어도 그대로
    s = list(prs.slides)
    assert [sh.text_frame.text.strip() for sh in s[1].shapes if sh.click_action.target_slide is not None][2] \
        == "1-1  (스크롤)"
    shop_click, sc_click = s[3], s[4]
    lines = [sh for sh in shop_click.shapes if sh.shape_type == 9]  # 화살표 (연결선)
    ln = lines[0].line._ln
    assert len(lines) == 1 and ln[-1].tag.endswith("tailEnd") and ln[-1].get("type") == "triangle"  # a:ln 안 마지막(스키마 순서)
    spots = [sh for sh in shop_click.shapes if sh.click_action.target_slide is sc_click]
    assert len(spots) == 1  # 보라 원 → 스크롤된 화면 장
    assert [sh.click_action.target_slide for sh in sc_click.shapes][-1] is s[5]  # 스크롤 화면 안 버튼 → 그 화면
    page = s[doc(prs) + 1]  # 설명용: 상점, 스크롤, 상품
    texts = [sh.text_frame.text for sh in page.shapes if sh.has_text_frame]
    assert any(t.startswith("① 스크롤 전") for t in texts) and any(t.startswith("② 스크롤 후") for t in texts)
    assert any(sh.shape_type == 9 for sh in page.shapes)


def test_badge(d):
    from pptx import Presentation
    from pptx.util import Emu
    from ppt import write_pptx
    p = Project(d)
    bag = p.add(ROOT_ID, 0.9, 0.9)  # 작은 버튼: 번호 원은 옆에 그린다
    gear = p.add(ROOT_ID, 0.1, 0.1)  # 원이 누르는 자리 위 (예전과 같음)
    assert p.badge(p.find(bag)) == [0.9, 0.9] and "badge" not in p.find(bag)
    p.set_badge(bag, (0.7, 0.6))
    assert p.badge(p.find(bag)) == [0.7, 0.6] and p.find(bag)["tap"] == [0.9, 0.9]
    p.move(bag, 0.95, 0.95)  # 누르는 자리만 옮긴다
    assert p.find(bag)["badge"] == [0.7, 0.6]
    p.undo()
    p.set_badge(bag, None)
    assert "badge" not in p.find(bag)
    p.undo()
    assert Project(d).find(bag)["badge"] == [0.7, 0.6]  # 저장·다시 읽기
    p.save_shot(p.root, Image.new("RGB", (1600, 900), "gray"))
    p.save_shot(p.find(bag), Image.new("RGB", (1600, 900), "gray"))
    prs = Presentation(str(write_pptx(Project(d))))
    s = list(prs.slides)
    main_click = s[2]  # 표지, 트리, 메인 화면 클릭용 장
    pic = next(sh for sh in main_click.shapes if sh.shape_type == 13)
    lines = [sh for sh in main_click.shapes if sh.shape_type == 9]
    assert len(lines) == 1  # 번호 원을 옆에 둔 버튼만 선이 있다
    ends = sorted([(lines[0].begin_x, lines[0].begin_y), (lines[0].end_x, lines[0].end_y)])
    at = lambda r: (round(pic.left + r[0] * pic.width), round(pic.top + r[1] * pic.height))
    near = lambda a, b: abs(a[0] - b[0]) < 2000 and abs(a[1] - b[1]) < 2000
    assert near(ends[0], at((0.7, 0.6))) and near(ends[1], at((0.9, 0.9)))
    spots = [sh for sh in main_click.shapes if sh.click_action.target_slide is not None and not sh.text_frame.text
             and sh.top > pic.top]
    centers = [(sh.left + sh.width // 2, sh.top + sh.height // 2) for sh in spots]
    assert any(near(c, at((0.7, 0.6))) for c in centers) and any(near(c, at((0.1, 0.1))) for c in centers)
    page = s[doc(prs)]  # 설명용 첫 장 (가방): 왼쪽 메인 캡처에 선 + 점
    assert any(sh.shape_type == 9 for sh in page.shapes)


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            with tempfile.TemporaryDirectory() as d:
                f(Path(d) / "game")
            print("ok", name)
