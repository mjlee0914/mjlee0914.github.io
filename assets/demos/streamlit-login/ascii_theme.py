"""바람에 흔들리는 ASCII 아트 + 어두운 사이버 테마.

사용법:
    from ascii_theme import apply_ascii_theme
    apply_ascii_theme()                       # 기본 이미지(assets/skull.png)
    apply_ascii_theme("assets/다른그림.png")   # 다른 이미지로 바꾸기

어떻게 동작하나?
1) Pillow 로 이미지를 작게 줄인다 → 픽셀 1개 = 글자 1칸.
2) 픽셀이 배경보다 얼마나 밝은지에 따라 글자를 고른다 (어두움 ' ' ... 밝음 '@').
3) 픽셀 색이 핑크/시안/흰색 중 어디에 가까운지 보고 글자 색을 정한다.
4) 줄(row)마다 같은 '흔들림' 애니메이션을 주되, 시작 시간을 조금씩 어긋나게 한다
   → 위에서 아래로 물결이 지나가서 바람에 흔들리는 것처럼 보인다.
JS 없이 HTML + CSS 만 쓴다.
"""

import random
from pathlib import Path

import streamlit as st
from PIL import Image

DEFAULT_IMAGE = Path(__file__).parent / "assets" / "skull.png"

# 어두운 → 밝은 순서. 타자기 느낌이 나도록 1 ) 7 같은 글자도 섞었다.
RAMP = " .,:-=;!1)7?*#%@"

BG = (13, 2, 34)  # 원본 그림의 배경색
PALETTE = {  # class 이름: 대표 색
    "p": (255, 42, 109),  # 핫핑크
    "c": (45, 226, 230),  # 시안
    "w": (209, 248, 255),  # 흰색
}


def _nearest_color(rgb: tuple[int, int, int]) -> str:
    """배경에서 '어느 방향으로' 밝아졌는지(코사인 유사도)로 핑크/시안/흰색을 고른다."""
    v = [rgb[i] - BG[i] for i in range(3)]
    best, best_score = "w", -2.0
    for name, color in PALETTE.items():
        u = [color[i] - BG[i] for i in range(3)]
        dot = sum(a * b for a, b in zip(v, u))
        norm = (sum(a * a for a in v) ** 0.5) * (sum(b * b for b in u) ** 0.5) or 1
        if dot / norm > best_score:
            best, best_score = name, dot / norm
    return best


@st.cache_data(show_spinner=False)  # 같은 이미지는 한 번만 변환 (rerun 때마다 다시 계산 X)
def image_to_ascii_rows(path: str, cols: int = 96) -> list[str]:
    img = Image.open(path).convert("RGB")
    w, h = img.size
    rows = round(cols * h / w * 0.55)  # 글자는 세로로 길쭉해서 줄 수를 줄인다
    small = img.resize((cols, rows), Image.Resampling.BOX)  # BOX = 영역 평균
    rng = random.Random(42)  # 매번 같은 결과가 나오도록 seed 고정

    html_rows = []
    for y in range(rows):
        parts, run_cls, run = [], None, ""
        for x in range(cols):
            rgb = small.getpixel((x, y))
            dist = sum((rgb[i] - BG[i]) ** 2 for i in range(3)) ** 0.5
            t = min(dist / 260, 1.0)  # 0(배경) ~ 1(가장 밝음)
            ch = RAMP[round(t * (len(RAMP) - 1))]
            cls = _nearest_color(rgb) if ch != " " else None

            if ch != " " and rng.random() < 0.015:  # 1.5% 글자는 깜빡이게
                if run:
                    parts.append(f'<span class="{run_cls}">{run}</span>' if run_cls else run)
                    run = ""
                delay = rng.uniform(0, 4)
                parts.append(f'<span class="{cls} f" style="--d:-{delay:.1f}s">{ch}</span>')
                run_cls = None
                continue

            if cls != run_cls and ch != " ":  # 색이 바뀌면 지금까지 모은 글자를 span 으로 마감
                if run:
                    parts.append(f'<span class="{run_cls}">{run}</span>' if run_cls else run)
                run, run_cls = "", cls
            run += ch
        if run:
            parts.append(f'<span class="{run_cls}">{run}</span>' if run_cls else run)
        html_rows.append("".join(parts))
    return html_rows


def _glitch_bits(n: int = 42) -> str:
    """상어 레퍼런스처럼 흩어진 작은 데이터 조각들. 폼(오른쪽) 영역은 피해서 놓는다."""
    rng = random.Random(7)
    colors = ["#ff2a6d", "#2de2e6", "#ff7a3d", "#d1f8ff"]
    words = ["0x2A6D", "1101", "A2:0C", "//", "7F", "0011", "::", "SYS", "404", "1)1)"]
    out = []
    for i in range(n):
        x = rng.uniform(1, 55) if rng.random() < 0.8 else rng.uniform(95, 99)
        y = rng.uniform(3, 97)
        common = (
            f"left:{x:.1f}%;top:{y:.1f}%;--c:{rng.choice(colors)};--o:{rng.uniform(.25, .75):.2f};"
            f"--t:{rng.uniform(7, 14):.1f}s;--d:-{rng.uniform(0, 10):.1f}s;--d2:-{rng.uniform(0, 4):.1f}s"
        )
        if i % 4 == 0:
            out.append(f'<span class="bit txt" style="{common}">{rng.choice(words)}</span>')
        else:
            size = f"width:{rng.choice([2, 3, 4, 6, 10, 14, 22])}px;height:{rng.choice([2, 3, 4, 6])}px"
            out.append(f'<span class="bit" style="{common};{size}"></span>')
    return "".join(out)


# 주의: st.html 은 보안 검사(DOMPurify) 때문에 style 안에 '꺾쇠+글자'가 있으면 style 을 통째로 지운다.
#       그래서 아래 CSS 주석에는 꺾쇠 괄호를 쓰지 않는다.
_CSS = """
<style>
:root {
  --pink: #ff2a6d; --cyan: #2de2e6; --ice: #d1f8ff; --ink: #0b0220;
}

/* ── 배경: 남색 + 은은한 핑크/시안 빛 ── */
.stApp {
  background:
    radial-gradient(ellipse 55% 55% at 22% 50%, rgba(255,42,109,.13), transparent 70%),
    radial-gradient(ellipse 35% 35% at 85% 15%, rgba(45,226,230,.08), transparent 70%),
    var(--ink);
}
/* 격자선 */
.stApp::before {
  content: ""; position: fixed; inset: 0; pointer-events: none; z-index: 0;
  background-image:
    linear-gradient(rgba(45,226,230,.055) 1px, transparent 1px),
    linear-gradient(90deg, rgba(45,226,230,.055) 1px, transparent 1px);
  background-size: 84px 84px;
  -webkit-mask-image: radial-gradient(ellipse at center, #000 30%, transparent 85%);
          mask-image: radial-gradient(ellipse at center, #000 30%, transparent 85%);
}
/* 브라운관 주사선 */
.stApp::after {
  content: ""; position: fixed; inset: 0; pointer-events: none; z-index: 0;
  background: repeating-linear-gradient(0deg, rgba(255,255,255,.022) 0 1px, transparent 1px 3px);
}
[data-testid="stHeader"] { background: transparent; }

/* ── ASCII 아트 ── */
.ascii-art {
  position: fixed; left: 2.5vw; top: 50%; z-index: 0;
  transform: translateY(-50%);
  pointer-events: none; user-select: none;
  font-family: "Source Code Pro", ui-monospace, Menlo, monospace;
  font-size: calc(88vh / var(--rows)); line-height: 1;
  white-space: pre;
  filter: drop-shadow(0 0 5px rgba(255,42,109,.45));
  -webkit-mask-image: linear-gradient(90deg, #000 60%, transparent 98%);
          mask-image: linear-gradient(90deg, #000 60%, transparent 98%);
}
.ascii-art .gust { animation: gust 13s ease-in-out infinite; }
.ascii-art .r {
  display: block;
  /* 줄마다 시작 시간을 어긋나게(음수 delay) → 위에서 아래로 물결 */
  animation: wind 4.8s ease-in-out infinite alternate;
  animation-delay: calc(var(--i) * -0.11s);
}
.ascii-art .p { color: var(--pink); }
.ascii-art .c { color: var(--cyan); }
.ascii-art .w { color: var(--ice); }
.ascii-art .f { animation: flicker 3.2s steps(1) infinite; animation-delay: var(--d); }

@keyframes wind {          /* 한 줄이 살짝 밀렸다 돌아오기 */
  from { transform: translateX(-.25em) skewX(1.5deg); }
  to   { transform: translateX(.35em)  skewX(-2.5deg); }
}
@keyframes gust {          /* 가끔 전체가 조금 더 밀리는 돌풍 */
  0%, 100% { transform: translateX(0); }
  45%      { transform: translateX(.6em); }
  60%      { transform: translateX(.2em); }
}
@keyframes flicker {
  0%, 100% { opacity: 1; }
  48%      { opacity: .1; color: var(--cyan); }
  52%      { opacity: 1; }
}

/* ── 흩어진 데이터 조각 ── */
.bits { position: fixed; inset: 0; pointer-events: none; z-index: 0; }
.bit {
  position: absolute; background: var(--c); opacity: var(--o);
  animation: drift var(--t) ease-in-out infinite alternate, blink 4s steps(1) infinite;
  animation-delay: var(--d), var(--d2);
}
.bit.txt {
  background: none; color: var(--c);
  font: 500 10px/1 "Source Code Pro", ui-monospace, monospace; letter-spacing: .15em;
}
@keyframes drift { from { transform: translateX(-14px); } to { transform: translateX(26px); } }
@keyframes blink { 0%, 100% { visibility: visible; } 91% { visibility: hidden; } 94% { visibility: visible; } }

/* ── 상태 표시줄(왼쪽 아래) ── */
.status {
  position: fixed; left: 2.5vw; bottom: 1.4rem; z-index: 0; pointer-events: none;
  font: 500 10px/1 "Source Code Pro", ui-monospace, monospace;
  letter-spacing: .28em; color: rgba(209,248,255,.45);
}
.status .dot { color: var(--pink); animation: blink 2.4s steps(1) infinite; }

/* ── 오른쪽 폼 패널 ── */
[data-testid="stMainBlockContainer"] {
  max-width: 430px;
  margin: 15vh 7vw 8vh auto;
  padding: 2.6rem 2.4rem 2.2rem;
  position: relative; z-index: 1;
  background: linear-gradient(160deg, rgba(24,9,52,.86), rgba(11,2,32,.92));
  border: 1px solid rgba(209,248,255,.09);
  box-shadow: 0 40px 90px rgba(0,0,0,.6), inset 0 1px 0 rgba(255,255,255,.04);
}
/* 모서리 꺾쇠 장식: 왼쪽 위 핑크, 오른쪽 아래 시안 */
[data-testid="stMainBlockContainer"]::before,
[data-testid="stMainBlockContainer"]::after {
  content: ""; position: absolute; width: 22px; height: 22px; pointer-events: none;
}
[data-testid="stMainBlockContainer"]::before { top: -1px; left: -1px; border-top: 2px solid var(--pink); border-left: 2px solid var(--pink); }
[data-testid="stMainBlockContainer"]::after { bottom: -1px; right: -1px; border-bottom: 2px solid var(--cyan); border-right: 2px solid var(--cyan); }

.kicker {
  font: 500 10px/1 "Source Code Pro", ui-monospace, monospace;
  letter-spacing: .32em; color: var(--cyan); opacity: .8; text-transform: uppercase;
}
.kicker b { color: var(--pink); font-weight: 500; }

/* 제목: 넓은 자간 + 핑크/시안이 살짝 어긋난 글리치 그림자 */
[data-testid="stMainBlockContainer"] h1,
[data-testid="stMainBlockContainer"] h2 {
  text-transform: uppercase; letter-spacing: .22em; font-weight: 600;
  font-size: 1.7rem; white-space: nowrap;
  text-shadow: -2px 0 rgba(255,42,109,.75), 2px 0 rgba(45,226,230,.75);
  animation: glitch 7s infinite;
}
@keyframes glitch {
  0%, 92%, 100% { transform: none; }
  93% { transform: translate(-3px, 1px); text-shadow: -5px 0 var(--pink), 4px 0 var(--cyan); }
  95% { transform: translate(2px, -1px); }
  96% { transform: none; }
}

/* 구분선: 핑크 → 시안 그라데이션 */
[data-testid="stMainBlockContainer"] hr {
  border: none; height: 1px;
  background: linear-gradient(90deg, var(--pink), rgba(45,226,230,.6) 60%, transparent);
}

/* 폼 테두리 제거 + 라벨은 작은 대문자 */
[data-testid="stForm"] { border: none; padding: 0; }
[data-testid="stWidgetLabel"] p {
  text-transform: uppercase; letter-spacing: .22em; font-size: .72rem; color: rgba(209,248,255,.6);
}
/* 입력칸 포커스: 핑크 빛 */
[data-baseweb="input"]:focus-within {
  box-shadow: 0 0 0 1px var(--pink), 0 0 22px rgba(255,42,109,.3);
}

/* 버튼: 얇은 핑크 테두리 → 마우스를 올리면 핑크로 채워지며 빛남
   꽉 찬 너비는 CSS 가 아니라 st.form_submit_button(..., width="stretch") 공식 옵션으로 */
[data-testid="stFormSubmitButton"] button,
[data-testid="stButton"] button {
  height: 3.1rem; margin-top: .8rem;
  display: flex; justify-content: space-between; align-items: center;
  padding: 0 1.2rem;
  background: linear-gradient(90deg, rgba(255,42,109,.16), rgba(45,226,230,.06));
  border: 1px solid rgba(255,42,109,.75);
  position: relative; overflow: hidden;
  transition: background .35s, box-shadow .35s, border-color .35s;
}
[data-testid="stFormSubmitButton"] button *,
[data-testid="stButton"] button * {
  color: var(--ice); font-size: .78rem; font-weight: 600;
  letter-spacing: .32em; text-transform: uppercase;
  transition: color .35s;
}
/* 오른쪽 끝 화살표 */
[data-testid="stFormSubmitButton"] button p::after,
[data-testid="stButton"] button p::after {
  content: "→"; position: absolute; right: 1.2rem; letter-spacing: 0;
  transition: transform .35s;
}
/* 빛이 훑고 지나가는 효과 */
[data-testid="stFormSubmitButton"] button::after,
[data-testid="stButton"] button::after {
  content: ""; position: absolute; top: 0; bottom: 0; width: 35%; left: -50%;
  background: linear-gradient(100deg, transparent, rgba(255,255,255,.35), transparent);
  transition: left .7s;
}
[data-testid="stFormSubmitButton"] button:hover,
[data-testid="stButton"] button:hover {
  background: var(--pink); border-color: var(--pink);
  box-shadow: 0 0 36px rgba(255,42,109,.45);
}
[data-testid="stFormSubmitButton"] button:hover *,
[data-testid="stButton"] button:hover * { color: var(--ink); }
[data-testid="stFormSubmitButton"] button:hover p::after,
[data-testid="stButton"] button:hover p::after { transform: translateX(4px); }
[data-testid="stFormSubmitButton"] button:hover::after,
[data-testid="stButton"] button:hover::after { left: 120%; }

/* 화면이 좁으면 폼을 가운데로, 그림은 흐리게 */
@media (max-width: 1000px) {
  [data-testid="stMainBlockContainer"] { margin: 10vh auto; }
  .ascii-art, .bits { opacity: .22; }
}
/* 움직임 줄이기 설정을 켠 사용자는 애니메이션 끄기 (접근성) */
@media (prefers-reduced-motion: reduce) {
  .ascii-art *, .bit, .status *, [data-testid="stMainBlockContainer"] h2 { animation: none !important; }
}
</style>
"""


def apply_ascii_theme(image_path: str | Path = DEFAULT_IMAGE, kicker: str = "auth terminal") -> None:
    """페이지 맨 위에서 한 번 호출하면 테마 + 흔들리는 ASCII 아트가 적용된다."""
    rows = image_to_ascii_rows(str(image_path))
    art = "".join(f'<span class="r" style="--i:{i}">{row}</span>' for i, row in enumerate(rows))
    cols = 96
    st.html(
        _CSS
        + f'<div class="ascii-art" style="--rows:{len(rows)}"><div class="gust">{art}</div></div>'
        + f'<div class="bits">{_glitch_bits()}</div>'
        + f'<div class="status"><span class="dot">●</span> live &nbsp;·&nbsp; wind 3.2kn &nbsp;·&nbsp; render {cols}×{len(rows)}</div>'
        + f'<div class="kicker"><b>//</b> {kicker}</div>'
    )
