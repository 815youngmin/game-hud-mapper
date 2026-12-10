"""기록한 메뉴 트리와 캡처로 PPT 를 만든다 (설계서 §7).

  표지          프로젝트명, 빌드, 날짜, 화면 수, 작성자
  목록          메뉴 트리 (18줄마다 한 장)
  항목마다 한 장  제목 = 경로. 왼쪽 = 부모 화면 캡처 + 누른 자리(빨간 원),
                오른쪽 = 열린 화면 캡처 + 닫기 위치(파란 X, 여럿이면 X1·X2, 뒤로 키면 글자, 메인으로 닫기는 초록 M)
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
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

from project import Project

W, H = 13.333, 7.5  # 슬라이드 (인치, 16:9)
EDGE, GAP, TOP = 0.3, 0.2, 1.6  # 가장자리, 그림 사이, 그림 시작 높이
DOT = 0.34  # 표시 도형 크기
PX = 1600  # 캡처를 긴 변 1600픽셀 JPEG 로 줄여 넣는다 (원본 PNG 는 장당 수 MB)
NOTE = 0.6  # 그림 아래 글 두 줄 높이
COLW = (W - 2 * EDGE - GAP) / 2  # 한 칸(슬라이드 절반) 폭
COL2 = EDGE + COLW + GAP  # 오른쪽 칸 시작
LINES = 18  # 목록 한 장의 줄 수
FONT = "맑은 고딕"
RED, YELLOW, BLUE, GREEN, WHITE, GRAY, DARK = "E02020", "FFE600", "2060E0", "20A040", "FFFFFF", "999999", "222222"
KINDS = {"none": ("변화 없음", "회색 = 변화 없는 버튼", GRAY), "skip": ("누르지 않음", "주황 = 누르지 않는 버튼", "F08000")}
BUTTONS = tuple(KINDS)  # `in` 검사용: 닫기 값이 좌표(list)면 dict 의 `in` 은 TypeError


def write_pptx(p, out=None):
    """→ 저장한 파일 경로. PPT 가 열려 있어 저장할 수 없으면 OSError."""
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)
    blank = prs.slide_layouts[6]
    jpegs = {}  # 노드 id → (JPEG 바이트, 크기). 같은 화면은 여러 장에 나와도 한 번만 변환한다

    def text(slide, x, y, w, h, s, size, bold=False, color=DARK, align=None):
        frame = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)).text_frame
        frame.word_wrap = True
        for i, line in enumerate(s.split("\n")):
            para = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
            if align:
                para.alignment = align
            run = para.add_run()
            run.text = line
            run.font.name, run.font.size, run.font.bold = FONT, Pt(size), bold
            run.font.color.rgb = RGBColor.from_string(color)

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

    def picture(slide, node, x, caption):
        """x 에서 시작하는 칸(슬라이드 절반)에 설명과 node 의 캡처를 넣는다 → 그림 자리 (x, y, 폭, 높이)."""
        w, h = (W - 2 * EDGE - GAP) / 2, H - TOP - EDGE - NOTE  # 아래에 변화 없는 버튼 목록 자리
        text(slide, x, TOP - 0.45, w, 0.4, caption, 14, True)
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
        if jpegs[node["id"]] is None:
            mark(slide, MSO_SHAPE.RECTANGLE, x, TOP, w, w * 9 / 16, GRAY, GRAY, "캡처 없음", 14)
            return x, TOP, w, w * 9 / 16
        data, (iw, ih) = jpegs[node["id"]]
        k = min(w / iw, h / ih)  # 세로 화면도 칸 안에 들어가게
        x += (w - iw * k) / 2
        slide.shapes.add_picture(io.BytesIO(data), Inches(x), Inches(TOP), Inches(iw * k), Inches(ih * k))
        return x, TOP, iw * k, ih * k

    def buttons(slide, owner, x, y, w, h, col):
        """owner 화면의 '화면 아닌 버튼'(Q12·Q13)을 그림 위 원과, 그 칸 아래 범례로."""
        notes = []
        for kind, (_, legend, color) in KINDS.items():
            group = [c for c in owner["children"] if c["close"] == kind]
            for c in group:
                mark(slide, MSO_SHAPE.OVAL, x + c["tap"][0] * w - DOT / 2, y + c["tap"][1] * h - DOT / 2,
                     DOT, DOT, color, YELLOW, p.number(c).split("-")[-1])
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

    # 목록
    rows = ["    " * len(p.path(n)) + p.label(n) + (f'  ({KINDS[n["close"]][0]})' if n.get("close") in BUTTONS else "")
            for n in nodes]
    pages = -(-len(rows) // LINES)
    for i in range(0, len(rows), LINES):
        slide = new("메뉴 트리" + (f" ({i // LINES + 1}/{pages})" if pages > 1 else ""))
        text(slide, EDGE, 1.2, W - 2 * EDGE, H - 1.2 - EDGE, "\n".join(rows[i:i + LINES]), 16)

    # 항목마다 한 장
    for node in screens:
        parent = p.parent(node)
        slide = new(" › ".join(p.label(n) for n in [p.root] + p.path(node)))
        x, y, w, h = left = picture(slide, parent, EDGE, "① 진입 위치 (부모 화면)")
        mark(slide, MSO_SHAPE.OVAL, x + node["tap"][0] * w - DOT / 2, y + node["tap"][1] * h - DOT / 2,
             DOT, DOT, RED, YELLOW, p.number(node).split("-")[-1])
        close, home = node["close"], node.get("home")
        caption = "② 열린 화면" + ("  ·  닫기: 뒤로 키" if close == "back" else
                                  "  ·  X = 위로 닫기" if close else "") + ("  ·  M = 메인으로" if home else "")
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
