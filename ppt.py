"""기록한 메뉴 트리와 캡처로 PPT 를 만든다 (설계서 §7).

  표지          프로젝트명, 빌드, 날짜, 화면 수, 작성자
  목록          메뉴 트리 (18줄마다 한 장)
  항목마다 한 장  제목 = 경로. 왼쪽 = 부모 화면 캡처 + 누른 자리(빨간 원),
                오른쪽 = 열린 화면 캡처 + 닫기 위치(파란 X, 뒤로 키면 글자)
  화면 변화 없는 버튼 (Q12)  슬라이드 없이 부모 화면 슬라이드에 회색 원 + 목록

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
NOTE = 0.45  # 그림 아래 글 한 줄 높이
LINES = 18  # 목록 한 장의 줄 수
FONT = "맑은 고딕"
RED, YELLOW, BLUE, WHITE, GRAY, DARK = "E02020", "FFE600", "2060E0", "FFFFFF", "999999", "222222"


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

    def new(title):
        slide = prs.slides.add_slide(blank)
        text(slide, EDGE, 0.3, W - 2 * EDGE, 0.7, title, 24 if len(title) <= 45 else 16, True)  # 긴 경로도 두 줄 안
        return slide

    nodes = p.nodes()
    screens = [n for n in nodes[1:] if n["close"] != "none"]
    d = p.data

    # 표지
    slide = prs.slides.add_slide(blank)
    text(slide, 0, 2.3, W, 1.2, f'{d["name"]} HUD 메뉴 구조', 40, True, align=PP_ALIGN.CENTER)
    info = [f'빌드 {d["build"]}' if d.get("build") else "", f"{datetime.now():%Y-%m-%d}",
            f"화면 {len(screens)}개", f'작성 {d["author"]}' if d.get("author") else ""]
    text(slide, 0, 3.8, W, 0.6, "  ·  ".join(s for s in info if s), 18, color="555555", align=PP_ALIGN.CENTER)

    # 목록
    rows = ["    " * len(p.path(n)) + p.label(n) + ("  (변화 없음)" if n.get("close") == "none" else "")
            for n in nodes]
    pages = -(-len(rows) // LINES)
    for i in range(0, len(rows), LINES):
        slide = new("메뉴 트리" + (f" ({i // LINES + 1}/{pages})" if pages > 1 else ""))
        text(slide, EDGE, 1.2, W - 2 * EDGE, H - 1.2 - EDGE, "\n".join(rows[i:i + LINES]), 16)

    # 항목마다 한 장
    for node in screens:
        parent = p.parent(node)
        slide = new(" › ".join(p.label(n) for n in [p.root] + p.path(node)))
        x, y, w, h = picture(slide, parent, EDGE, "① 진입 위치 (부모 화면)")
        mark(slide, MSO_SHAPE.OVAL, x + node["tap"][0] * w - DOT / 2, y + node["tap"][1] * h - DOT / 2,
             DOT, DOT, RED, YELLOW, p.number(node).split("-")[-1])
        close = node["close"]
        caption = "② 열린 화면" + ("  ·  닫기: 뒤로 키" if close == "back" else
                                  "  ·  파란 X = 닫기 위치" if close else "")
        x, y, w, h = picture(slide, node, EDGE + (W - 2 * EDGE - GAP) / 2 + GAP, caption)
        if isinstance(close, list):
            mark(slide, MSO_SHAPE.RECTANGLE, x + close[0] * w - DOT / 2, y + close[1] * h - DOT / 2,
                 DOT, DOT, BLUE, WHITE, "X")
        static = [c for c in node["children"] if c["close"] == "none"]
        for c in static:
            mark(slide, MSO_SHAPE.OVAL, x + c["tap"][0] * w - DOT / 2, y + c["tap"][1] * h - DOT / 2,
                 DOT, DOT, GRAY, YELLOW, p.number(c).split("-")[-1])
        if static:
            text(slide, x, H - EDGE - NOTE, w, NOTE,
                 "회색 = 변화 없는 버튼: " + ", ".join(p.label(c) for c in static), 12, color="555555")

    out = Path(out or p.dir / "hud.pptx")
    prs.save(str(out))
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2 or not (Path(sys.argv[1]) / "project.json").exists():
        sys.exit(__doc__)
    print("PPT:", write_pptx(Project(sys.argv[1])).resolve())
