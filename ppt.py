"""기록한 메뉴 트리와 캡처로 PPT 를 만든다 (설계서 §7).

  표지          프로젝트명, 빌드, 날짜, 화면 수, 작성자
  목록          메뉴 트리. 넘치면 옆 칸으로 이어 쓰고 글자를 줄여 한 장에 (10pt·4칸도 넘칠 때만 여러 장). 항목을 누르면 그 화면의 클릭용 장으로
  클릭용 장      메인 + 화면마다 한 장. 캡처를 크게 넣고 버튼 자리(흐린 원)를 누르면 그 화면으로,
                파란 원(닫기 X 자리) = 부모 화면, 초록 원(M 자리) = 메인. 구석에 [◀ 뒤로]·[⌂ 메인]·[트리]. 슬라이드 쇼(F5)에서 동작
  설명용 장(항목마다 한 장)  제목 = 경로. 왼쪽 = 부모 화면 캡처 + 누른 자리(빨간 원),
                오른쪽 = 열린 화면 캡처 + 닫기 위치(파란 X, 여럿이면 X1·X2, 뒤로 키면 글자, 메인으로 닫기는 초록 M)
  스크롤 버튼 (F10)  보라 원 + 미는 방향 화살표. 스크롤된 화면은 하위 화면처럼 장이 생긴다
  화면 아닌 버튼 (Q12 변화 없음, Q13 누르지 않음)  슬라이드 없이 부모 화면 슬라이드에 회색·주황 원 + 목록

표시는 그림에 박지 않고 도형으로 올린다: PPT 에서 옮기거나 지울 수 있다.
사용: python ppt.py <프로젝트 폴더>   → <프로젝트 폴더>/hud.pptx
"""
import io
import sys
from datetime import datetime
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

from project import Project

W, H = 13.333, 7.5  # 슬라이드 (인치, 16:9)
EDGE, GAP, TOP = 0.3, 0.2, 1.6  # 가장자리, 그림 사이, 그림 시작 높이
DOT = 0.34  # 표시 도형 크기
PIN = 0.08  # 번호 원을 옆에 둔 버튼의 누르는 자리 점
SPOT = 0.47  # 클릭용 장의 클릭 영역 지름 (1.2cm). 버튼 크기는 기록하지 않으므로 모두 같다
PX = 1600  # 캡처를 긴 변 1600픽셀 JPEG 로 줄여 넣는다 (원본 PNG 는 장당 수 MB)
NOTE = 0.6  # 그림 아래 글 두 줄 높이
COLW = (W - 2 * EDGE - GAP) / 2  # 한 칸(슬라이드 절반) 폭
COL2 = EDGE + COLW + GAP  # 오른쪽 칸 시작
TREE = [(16, 2), (14, 3), (12, 4), (11, 4), (10, 4)]  # 목록 (글자 pt, 최대 칸 수): 다 들어가는 가장 큰 글자
FONT = "맑은 고딕"
RED, YELLOW, BLUE, GREEN, WHITE, GRAY, DARK = "E02020", "FFE600", "2060E0", "20A040", "FFFFFF", "999999", "222222"
PURPLE = "8040E0"  # 스크롤 버튼
KINDS = {"none": ("변화 없음", "회색 = 변화 없는 버튼", GRAY), "skip": ("누르지 않음", "주황 = 누르지 않는 버튼", "F08000")}
BUTTONS = tuple(KINDS)  # `in` 검사용: 닫기 값이 좌표(list)면 dict 의 `in` 은 TypeError


def write_pptx(p, out=None):
    """→ 저장한 파일 경로. PPT 가 열려 있어 저장할 수 없으면 OSError."""
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)
    blank = prs.slide_layouts[6]
    jpegs = {}  # 노드 id → (JPEG 바이트, 크기). 같은 화면은 여러 장에 나와도 한 번만 변환한다

    def text(slide, x, y, w, h, s, size, bold=False, color=DARK, align=None, wrap=True):
        box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        frame = box.text_frame
        frame.word_wrap = wrap
        for i, line in enumerate(s.split("\n")):
            para = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
            if align:
                para.alignment = align
            run = para.add_run()
            run.text = line
            run.font.name, run.font.size, run.font.bold = FONT, Pt(size), bold
            run.font.color.rgb = RGBColor.from_string(color)
        return box  # 클릭 이동을 붙일 때

    def mark(slide, kind, x, y, w, h, fill, line, s, size=10):
        m = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
        m.shadow.inherit = False
        m.fill.solid()
        m.fill.fore_color.rgb = RGBColor.from_string(fill)
        m.line.color.rgb, m.line.width = RGBColor.from_string(line), Pt(2.25)
        frame = m.text_frame
        frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
        para = frame.paragraphs[0]
        para.alignment = PP_ALIGN.CENTER
        run = para.add_run()
        run.text = s
        run.font.name, run.font.size, run.font.bold = FONT, Pt(size), True
        run.font.color.rgb = RGBColor.from_string(WHITE)
        return m

    def link(shape, target):
        """누르면 target 장으로 (슬라이드 쇼). 완전 투명 채우기를 깐다: 채우기가 없으면 PowerPoint 는 글자·테두리만 눌린다."""
        shape.fill.solid()
        shape.fill.fore_color.rgb = RGBColor.from_string(WHITE)
        clr = next(shape._element.spPr.iter(qn("a:srgbClr")))
        clr.append(clr.makeelement(qn("a:alpha"), {"val": "0"}))
        shape.click_action.target_slide = target

    def spot(slide, x, y, color, target):
        """클릭용 장의 흐린 원. target 장이 있으면 누르면 그리로 간다."""
        m = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x - SPOT / 2), Inches(y - SPOT / 2), Inches(SPOT), Inches(SPOT))
        m.shadow.inherit = False
        m.line.color.rgb, m.line.width = RGBColor.from_string(color), Pt(2)
        line = next(m.line._ln.iter(qn("a:srgbClr")))
        line.append(line.makeelement(qn("a:alpha"), {"val": "55000"}))  # 흐리게 (불투명 55%)
        if target:
            link(m, target)
        else:  # 이동 없는 버튼(변화 없음·누르지 않음)도 같은 모양
            m.fill.background()

    def arrow(slide, x1, y1, x2, y2):
        """스크롤 버튼의 미는 방향 (보라 화살표). 원보다 먼저 그려 원 아래에 깔리게."""
        a = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
        a.shadow.inherit = False
        a.line.color.rgb, a.line.width = RGBColor.from_string(PURPLE), Pt(3)
        a.line._ln.append(a.line._ln.makeelement(qn("a:tailEnd"), {"type": "triangle"}))

    def pin(slide, node, x, y, w, h, color):
        """번호 원을 옆에 둔 버튼: 누르는 자리의 작은 점과 원까지 잇는 선 (원보다 먼저 그려 아래에) → 원 가운데."""
        bx, by = x + p.badge(node)[0] * w, y + p.badge(node)[1] * h
        if "badge" in node:
            tx, ty = x + node["tap"][0] * w, y + node["tap"][1] * h
            a = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(tx), Inches(ty), Inches(bx), Inches(by))
            a.shadow.inherit = False
            a.line.color.rgb, a.line.width = RGBColor.from_string(color), Pt(1.5)
            dot = mark(slide, MSO_SHAPE.OVAL, tx - PIN / 2, ty - PIN / 2, PIN, PIN, color, WHITE, "")
            dot.line.width = Pt(0.75)  # 작은 버튼을 덮지 않게 얇게
        return bx, by

    def edge(r):
        """옮겨서 화면 밖으로 나간 스크롤 끝점 → 캡처 가장자리 (기기에서 미는 자리와 같게)."""
        return [min(max(v, 0.0), 1.0) for v in r]

    def no_click_advance(slide):
        """슬라이드 쇼에서 빈 곳을 눌러도 다음 장으로 넘어가지 않게 (클릭용 장). python-pptx 에 없는 설정이라 XML 로."""
        sld = slide._element
        sld.insert(list(sld).index(sld.find(qn("p:clrMapOvr"))) + 1, sld.makeelement(qn("p:transition"), {"advClick": "0"}))

    def picture(slide, node, x, caption):
        """x 에서 시작하는 칸(슬라이드 절반)에 설명과 node 의 캡처를 넣는다 → 그림 자리 (x, y, 폭, 높이)."""
        w, h = (W - 2 * EDGE - GAP) / 2, H - TOP - EDGE - NOTE  # 아래에 변화 없는 버튼 목록 자리
        text(slide, x, TOP - 0.45, w, 0.4, caption, 14, True)
        return image(slide, node, x, TOP, w, h, middle=False)

    def image(slide, node, x, y, w, h, middle=True):
        """(x, y, w, h) 칸에 node 의 캡처를 비율을 지켜 넣는다 (가로 가운데, middle 이면 세로도) → 그림 자리."""
        if node["id"] not in jpegs:
            try:
                with Image.open(p.shot(node)) as im:
                    im = im.convert("RGB")
                    im.thumbnail((PX, PX))
                    data = io.BytesIO()
                    im.save(data, "JPEG", quality=90)
                    jpegs[node["id"]] = data.getvalue(), im.size
            except OSError:  # 캡처 없음 또는 깨진 파일
                jpegs[node["id"]] = None
        iw, ih = (16, 9) if jpegs[node["id"]] is None else jpegs[node["id"]][1]
        k = min(w / iw, h / ih)  # 세로 화면도 칸 안에 들어가게
        x, y = x + (w - iw * k) / 2, y + ((h - ih * k) / 2 if middle else 0)
        if jpegs[node["id"]] is None:
            mark(slide, MSO_SHAPE.RECTANGLE, x, y, iw * k, ih * k, GRAY, GRAY, "캡처 없음", 14)
        else:
            slide.shapes.add_picture(io.BytesIO(jpegs[node["id"]][0]), Inches(x), Inches(y), Inches(iw * k), Inches(ih * k))
        return x, y, iw * k, ih * k

    def buttons(slide, owner, x, y, w, h, col):
        """owner 화면의 '화면 아닌 버튼'(Q12·Q13)을 그림 위 원과, 그 칸 아래 범례로."""
        notes = []
        for kind, (_, legend, color) in KINDS.items():
            group = [c for c in owner["children"] if c["close"] == kind]
            for c in group:
                bx, by = pin(slide, c, x, y, w, h, color)
                mark(slide, MSO_SHAPE.OVAL, bx - DOT / 2, by - DOT / 2, DOT, DOT, color, YELLOW, p.number(c).split("-")[-1])
            if group:  # 칸 폭 한 줄(약 45자)에 들어가게 6개까지
                names = ", ".join(p.label(c) for c in group[:6]) + (f" 외 {len(group) - 6}개" if len(group) > 6 else "")
                notes.append(f"{legend}: {names}")
        if notes:
            text(slide, col, H - EDGE - NOTE, COLW, NOTE, "\n".join(notes), 11 if len("".join(notes)) < 80 else 9,
                 color="555555")

    def new(title):
        slide = prs.slides.add_slide(blank)
        text(slide, EDGE, 0.3, W - 2 * EDGE, 0.7, title, 24 if len(title) <= 45 else 16, True)  # 긴 경로도 두 줄 안
        return slide

    nodes = p.nodes()
    screens = [n for n in nodes[1:] if n["close"] not in BUTTONS]
    d = p.data

    # 표지
    slide = prs.slides.add_slide(blank)
    text(slide, 0, 2.3, W, 1.2, f'{d["name"]} HUD 메뉴 구조', 40, True, align=PP_ALIGN.CENTER)
    info = [f'빌드 {d["build"]}' if d.get("build") else "", f"{datetime.now():%Y-%m-%d}",
            f"화면 {len(screens)}개", f'작성 {d["author"]}' if d.get("author") else ""]
    text(slide, 0, 3.8, W, 0.6, "  ·  ".join(s for s in info if s), 18, color="555555", align=PP_ALIGN.CENTER)

    # 목록 (클릭용 장을 먼저 만들어 둬야 링크를 걸 수 있으므로 줄은 아래에서 채운다)
    rows = ["    " * len(p.path(n)) + p.label(n) + (f'  ({KINDS[n["close"]][0]})' if n.get("close") in BUTTONS else
                                                  "  (스크롤)" if "swipe" in n else "") for n in nodes]
    top, area_h = 1.2, H - 1.2 - EDGE
    for size, most in TREE:
        lines = int(area_h / (size / 72 * 1.5))  # 칸 하나의 줄 수 (줄 간격 1.5)
        cols = min(most, -(-len(rows) // lines))
        if len(rows) <= lines * cols:
            break
    per_page = lines * cols
    col_w = (W - 2 * EDGE - GAP * (cols - 1)) / cols
    pages = -(-len(rows) // per_page)
    trees = [new("메뉴 트리" + (f" ({i + 1}/{pages})" if pages > 1 else "")) for i in range(pages)]

    # 클릭용 장: 메인 + 화면마다 한 장
    clicks = {n["id"]: prs.slides.add_slide(blank) for n in [p.root] + screens}

    def up(n):
        """n 의 부모 쪽에서 가장 가까운 클릭용 장 (부모가 화면 아닌 버튼인 손댄 파일도 견디게)."""
        n = p.parent(n)
        while n["id"] not in clicks:
            n = p.parent(n)
        return clicks[n["id"]]

    row_h = area_h / lines
    fits = (col_w - 0.2) * 72 / size - 1  # 칸 폭(안쪽 여백 빼고)에 들어가는 글자 폭, 글자 크기 단위
    for i, (n, row) in enumerate(zip(nodes, rows)):
        page, j = divmod(i, per_page)
        col, line = divmod(j, lines)  # 신문처럼 위에서 아래, 다음 칸
        cut, used = len(row), 0.0
        for k, ch in enumerate(row):
            used += 1 if ord(ch) > 0x2E80 else 0.3 if ch == " " else 0.6  # 맑은 고딕 대략 폭
            if used > fits:
                cut = k - 1
                break
        row = row if cut == len(row) else row[:max(cut, 1)] + "…"  # 한 줄 칸: 줄바꿈되면 아래 줄을 덮는다
        box = text(trees[page], EDGE + (col_w + GAP) * col, top + row_h * line, col_w, row_h, row, size, wrap=False)
        link(box, clicks.get(n["id"]) or up(n))  # 화면 아닌 버튼은 그 버튼이 있는 화면으로
    for node in [p.root] + screens:
        slide = clicks[node["id"]]
        no_click_advance(slide)
        path = [p.root] + p.path(node)
        title = " › ".join(p.label(n) for n in path)
        text(slide, EDGE, 0.1, W - 2 * EDGE - 3.6, 0.6, title, 14 if len(title) <= 45 else 10, True)  # 긴 경로도 두 줄 안
        corner = [("트리", trees[nodes.index(node) // per_page])]  # 이 화면이 있는 목록 장
        if node is not p.root:
            corner = [("◀ 뒤로", up(node)), ("⌂ 메인", clicks[p.root["id"]])] + corner
        for j, (label, target) in enumerate(reversed(corner)):  # 오른쪽 위부터
            b = mark(slide, MSO_SHAPE.ROUNDED_RECTANGLE, W - EDGE - 1.1 * (j + 1) - 0.1 * j, 0.15, 1.1, 0.4,
                     DARK, DARK, label, 11)
            b.click_action.target_slide = target
        # 위아래 여백 ≥ 원 반지름: 가장자리 버튼의 원도 슬라이드 안, 구석 버튼과 겹치지 않음
        x, y, w, h = image(slide, node, EDGE, 0.8, W - 2 * EDGE, H - 0.8 - 0.25)
        at = lambda r: (x + r[0] * w, y + r[1] * h)
        for c in node["children"]:
            kind = c["close"] if c["close"] in BUTTONS else None
            color = KINDS[kind][2] if kind else PURPLE if "swipe" in c else RED
            if "swipe" in c:
                arrow(slide, *at(c["tap"]), *at(edge(c["swipe"])))
            spot(slide, *pin(slide, c, x, y, w, h, color), color, None if kind else clicks[c["id"]])
        if node is not p.root:
            close, home = node["close"], node.get("home")
            for pt in close if isinstance(close, list) else []:
                spot(slide, *at(pt), BLUE, up(node))
            for pt in home or []:
                spot(slide, *at(pt), GREEN, clicks[p.root["id"]])

    # 항목마다 한 장
    for node in screens:
        parent = p.parent(node)
        slide = new(" › ".join(p.label(n) for n in [p.root] + p.path(node)))
        scroll = "swipe" in node
        x, y, w, h = left = picture(slide, parent, EDGE, "① 스크롤 전 (보라 화살표 방향으로 밀기)" if scroll else
                                    "① 진입 위치 (부모 화면)")
        if scroll:
            ex, ey = edge(node["swipe"])
            arrow(slide, x + node["tap"][0] * w, y + node["tap"][1] * h, x + ex * w, y + ey * h)
        bx, by = pin(slide, node, x, y, w, h, PURPLE if scroll else RED)
        mark(slide, MSO_SHAPE.OVAL, bx - DOT / 2, by - DOT / 2, DOT, DOT, PURPLE if scroll else RED, YELLOW,
             p.number(node).split("-")[-1])
        close, home = node["close"], node.get("home")
        caption = ("② 스크롤 후  ·  닫기: 반대로 밀기" if scroll else "② 열린 화면" + ("  ·  닫기: 뒤로 키" if close == "back" else
                                  "  ·  X = 위로 닫기" if close else "")) + ("  ·  M = 메인으로" if home else "")
        x, y, w, h = picture(slide, node, COL2, caption)
        for points, letter, color in [(close, "X", BLUE), (home, "M", GREEN)]:
            for i, (cx, cy) in enumerate(points if isinstance(points, list) else []):
                mark(slide, MSO_SHAPE.RECTANGLE, x + cx * w - DOT / 2, y + cy * h - DOT / 2, DOT, DOT, color, WHITE,
                     letter if len(points) == 1 else f"{letter}{i + 1}", 10 if len(points) == 1 else 8)
        buttons(slide, node, x, y, w, h, COL2)
        if parent is p.root:  # 메인 화면은 슬라이드가 없으니 첫 단계 슬라이드 왼쪽에 그린다
            buttons(slide, parent, *left, EDGE)

    out = Path(out or p.dir / "hud.pptx")
    prs.save(str(out))
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2 or not (Path(sys.argv[1]) / "project.json").exists():
        sys.exit(__doc__)
    print("PPT:", write_pptx(Project(sys.argv[1])).resolve())
