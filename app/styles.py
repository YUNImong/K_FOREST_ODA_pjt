"""odakorea.go.kr 포털 톤앤매너 스타일 (ui설계/1~4.html 디자인 토큰 이식)."""

from __future__ import annotations

import html

import streamlit as st

# ---------------------------------------------------------------------------
# 브랜드 팔레트 4색 (사용자 지정)
#   파랑 #0A69A5  : 산림청 데이터 · 헤더 · 주요 버튼 (주인공)
#   회청 #A0BAC7  : OECD CRS 비교값 · 미배분 등 보조 요소 (배경 역할)
#   초록 #97BF0D  : 강조 전용 — 선택 국가 · 최고 연도 (도형/막대에만, 글자는 ACCENT_TEXT)
#   회색 #707173  : 보조 글자 · 축 · 테두리
# 상태 색(미매칭 빨강, 후보 주황, 중복 보라)은 의미 전달용이라 팔레트와 별도로 유지한다.
# ---------------------------------------------------------------------------
BRAND_BLUE = "#0A69A5"
BRAND_GRAYBLUE = "#A0BAC7"
BRAND_GREEN = "#97BF0D"
BRAND_GRAY = "#707173"

PRIMARY = BRAND_BLUE
PRIMARY_CONTAINER = "#08568A"          # 파랑 진한 단계(작은 막대·hover)
PRIMARY_LIGHT = "#5E97C0"
SECONDARY = BRAND_GRAY                 # 보조 라벨·CRS 금액 글자
SECONDARY_CONTAINER = "#EEF5D6"
ON_SECONDARY_CONTAINER = "#3F5200"
ACCENT = BRAND_GREEN                   # 강조 도형
ACCENT_TEXT = "#5C7A00"                # 강조 글자(흰 배경 대비 확보한 초록 진한 단계)
ERROR = "#C62828"                      # 오류·미매칭(상태 색)
WARNING = "#B26A1B"
BACKGROUND = "#F7F9FB"
SURFACE_LOW = "#F0F4F7"
SURFACE = "#E3EBF0"
SURFACE_DIM = "#C9D7DF"
ON_SURFACE = "#1F2A33"
ON_SURFACE_VARIANT = BRAND_GRAY
OUTLINE = BRAND_GRAY
OUTLINE_VARIANT = "#D5DEE4"
INVERSE_PRIMARY = "#D6E6F1"            # 파랑 헤더 위 보조 글자

# 차트 공통(출처 구분: 산림청=파랑, CRS=회청, 강조=초록)
KFS_COLOR = PRIMARY
CRS_COLOR = BRAND_GRAYBLUE
CONTINENT_COLORS = {
    "ASIA": PRIMARY,
    "UNALLOC": BRAND_GRAYBLUE,
    "AMERICAS": PRIMARY_LIGHT,
    "AFRICA": PRIMARY_LIGHT,
    "OCEANIA": PRIMARY_LIGHT,
    "EUROPE": PRIMARY_LIGHT,
}

FONT_BODY = "'KoPubWorld Dotum', 'Malgun Gothic', sans-serif"
FONT_BODY_PLOTLY = "KoPubWorld Dotum, Malgun Gothic, sans-serif"
FONT_MONO = FONT_BODY  # 숫자도 KoPub World 돋움(사용자 요청). tabular-nums로 자릿수 폭을 맞춘다.

BADGE_STYLES = {
    "full": ("#F1F7DC", ACCENT_TEXT, "#C9DE7A"),      # 완전 일치(초록 계열)
    "candidate": ("#FFF3E0", WARNING, "#F2C894"),     # 후보 일치
    "unmatched": ("#FFEBEE", ERROR, "#F2B8B5"),       # 미매칭
    "dup": ("#F3E8FF", "#6B2FA3", "#D4B8F0"),         # 중복 의심
    "info": (SURFACE_LOW, PRIMARY, OUTLINE_VARIANT),  # 일반 정보
    "muted": ("#F1F2F6", ON_SURFACE_VARIANT, OUTLINE_VARIANT),
}

_CSS = f"""
<style>
@import url('https://cdn.jsdelivr.net/npm/font-kopubworld@1.0.3/css/dotum.min.css');
html, body, [class*="css"], .stApp, .stMarkdown, button, input, textarea, select {{ font-family: {FONT_BODY}; }}
.stApp {{ background: {BACKGROUND}; color: {ON_SURFACE}; }}
.block-container {{ padding-top: 1.2rem; max-width: 1440px; }}
header[data-testid="stHeader"] {{ background: transparent; height: 0; }}
.tnum, .kf-mono {{ font-family: {FONT_MONO}; font-variant-numeric: tabular-nums; }}

/* 브랜드 헤더 */
.kf-header {{ background: {PRIMARY}; color: #fff; border-radius: 8px; padding: 14px 22px;
  display: flex; align-items: center; justify-content: space-between; gap: 16px; }}
.kf-brand {{ display: flex; align-items: center; gap: 12px; }}
.kf-logo {{ width: 36px; height: 36px; border-radius: 8px; background: #fff; color: {PRIMARY};
  display: flex; align-items: center; justify-content: center; font-size: 20px; }}
.kf-brand-title {{ font-weight: 600; font-size: 15px; line-height: 1.2; }}
.kf-brand-sub {{ font-size: 12px; color: {INVERSE_PRIMARY}; }}
.kf-header-meta {{ font-size: 12px; color: {INVERSE_PRIMARY}; text-align: right; }}

/* 탭 */
.stTabs [data-baseweb="tab-list"] {{ gap: 4px; border-bottom: 1px solid {OUTLINE_VARIANT}; }}
.stTabs [data-baseweb="tab"] {{ padding: 10px 18px; border-radius: 8px 8px 0 0; font-weight: 600; font-size: 14px; color: {ON_SURFACE_VARIANT} !important; }}
.stTabs [data-baseweb="tab"] p {{ color: inherit !important; }}
.stTabs [data-baseweb="tab"]:hover {{ background: {SURFACE_LOW}; color: {PRIMARY} !important; }}
.stTabs [aria-selected="true"] {{ background: {PRIMARY}; color: #fff !important; }}
.stTabs [data-baseweb="tab-highlight"] {{ background: transparent; }}

/* 페이지 타이틀 */
.kf-title {{ font-family: {FONT_BODY}; font-weight: 700; font-size: 24px; color: {ON_SURFACE}; margin: 4px 0 0; }}
.kf-subtitle {{ font-size: 13px; color: {ON_SURFACE_VARIANT}; margin-bottom: 4px; }}

/* KPI 카드 */
.kf-kpi {{ background: #fff; border: 1px solid {OUTLINE_VARIANT}; border-radius: 6px; padding: 16px 18px;
  height: 100%; display: flex; flex-direction: column; gap: 8px; }}
.kf-kpi-title {{ font-size: 12px; font-weight: 500; color: {ON_SURFACE_VARIANT}; }}
.kf-kpi-value {{ font-family: {FONT_MONO}; font-variant-numeric: tabular-nums; font-size: 26px; font-weight: 600; line-height: 32px; color: {ON_SURFACE}; }}
.kf-kpi-count {{ font-family: {FONT_MONO}; font-variant-numeric: tabular-nums; font-size: 12px; font-weight: 500; margin-left: 6px; }}
.kf-kpi-sub {{ font-size: 12px; color: {ON_SURFACE_VARIANT}; }}
.kf-bar {{ width: 100%; height: 6px; border-radius: 999px; background: {SURFACE}; overflow: hidden; }}
.kf-bar > div {{ height: 100%; border-radius: 999px; }}

/* 카드·콜아웃 */
.kf-card {{ background: #fff; border: 1px solid {OUTLINE_VARIANT}; border-radius: 6px; padding: 18px 20px; }}
.kf-card h3 {{ font-size: 16px; font-weight: 700; margin: 0 0 4px; color: {ON_SURFACE}; }}
.kf-label {{ font-size: 12px; color: {ON_SURFACE_VARIANT}; }}
.kf-callout {{ background: {SECONDARY_CONTAINER}; border: 1px solid {OUTLINE_VARIANT}; border-radius: 6px;
  padding: 10px 14px; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; }}
.kf-callout-title {{ font-weight: 600; font-size: 13px; color: {ON_SECONDARY_CONTAINER}; }}
.kf-chip {{ font-family: {FONT_MONO}; font-variant-numeric: tabular-nums; font-size: 12px; background: #fff;
  border-radius: 4px; padding: 3px 9px; color: {ON_SURFACE}; margin-right: 6px; display: inline-block; }}
.kf-total {{ font-family: {FONT_MONO}; font-variant-numeric: tabular-nums; font-size: 14px; font-weight: 600; color: {SECONDARY}; }}

/* 상태 배지 */
.kf-badge {{ display: inline-block; font-size: 12px; font-weight: 600; padding: 2px 9px; border-radius: 999px;
  border: 1px solid; margin: 0 4px 4px 0; white-space: nowrap; }}

/* 오류 배너 */
.kf-error {{ background: #FFDAD6; color: #93000A; border: 1px solid #F2B8B5; border-left: 6px solid {ERROR};
  border-radius: 6px; padding: 14px 18px; }}
.kf-error b {{ display: block; font-size: 15px; margin-bottom: 4px; }}
.kf-error code {{ background: rgba(255,255,255,.6); padding: 1px 5px; border-radius: 3px; }}

/* 미배분·다자 패널(지도 하단, 보조 정보라 작게) */
/* 지구본: 흰 카드 위 파란 지구 + 은은한 대기 링(지구본 반지름 ≈ (높이 460 - 여백 20)/2 = 220px) */
.st-key-v1_map {{ border-radius: 10px;
  background: radial-gradient(circle at 50% 50%, transparent 0, transparent 219px, rgba(10,105,165,0.22) 221px,
              rgba(160,186,199,0.18) 232px, transparent 256px), #FFFFFF; }}
.st-key-v1_map .nsewdrag {{ cursor: grab; }}

.kf-ua {{ background: #fff; border: 1px solid {OUTLINE_VARIANT}; border-left: 3px solid {BRAND_GRAYBLUE}; border-radius: 6px;
  padding: 8px 12px; margin-top: 2px; }}
.kf-ua-head {{ display: flex; justify-content: space-between; align-items: baseline; gap: 12px; margin-bottom: 6px; }}
.kf-ua-title {{ font-size: 12px; font-weight: 700; color: {ON_SURFACE_VARIANT}; }}
.kf-ua-total {{ font-family: {FONT_MONO}; font-variant-numeric: tabular-nums; font-size: 13px; font-weight: 700;
  color: {SECONDARY}; white-space: nowrap; }}
.kf-ua-grid {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px 18px; }}
.kf-ua-item {{ display: flex; flex-direction: column; gap: 3px; min-width: 0; }}
.kf-ua-item .kf-barlist-head {{ font-size: 11.5px; gap: 6px; }}
.kf-ua-item .kf-barlist-name {{ overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 500; }}
.kf-ua-item .kf-barlist-val {{ font-size: 11.5px; font-weight: 600; }}
.kf-ua-item .kf-barlist-pct {{ min-width: 0; margin-left: 4px; font-size: 11px; }}
.kf-ua-item .kf-barlist-track {{ height: 3px; }}

/* 바 리스트(대륙 분포·수원국 순위) */
.kf-barlist {{ display: flex; flex-direction: column; gap: 12px; margin-top: 10px; }}
.kf-barlist-row {{ display: flex; flex-direction: column; gap: 5px; }}
.kf-barlist-head {{ display: flex; justify-content: space-between; align-items: baseline; gap: 12px; font-size: 13px; }}
.kf-barlist-name {{ color: {ON_SURFACE}; font-weight: 600; }}
.kf-barlist-meta {{ color: {ON_SURFACE_VARIANT}; font-size: 12px; font-weight: 400; margin-left: 6px; }}
.kf-barlist-val {{ font-family: {FONT_MONO}; font-variant-numeric: tabular-nums; color: {ON_SURFACE}; font-weight: 600; white-space: nowrap; }}
.kf-barlist-pct {{ color: {ON_SURFACE_VARIANT}; font-weight: 500; margin-left: 8px; display: inline-block; min-width: 46px; text-align: right; }}
.kf-barlist-track {{ height: 8px; border-radius: 4px; background: {SURFACE_LOW}; overflow: hidden; }}
.kf-barlist-track > div {{ height: 100%; border-radius: 4px; }}
.kf-legend {{ display: flex; gap: 14px; font-size: 12px; color: {ON_SURFACE_VARIANT}; margin-top: 12px; }}
.kf-legend i {{ display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 5px; vertical-align: -1px; }}

/* 데이터 표 숫자 정렬 */
[data-testid="stDataFrame"] {{ font-variant-numeric: tabular-nums; }}
div[data-testid="stMetricValue"] {{ font-family: {FONT_MONO}; font-variant-numeric: tabular-nums; }}
</style>
"""


def inject_css() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)


# Streamlit 기본 문서는 <html lang="en">이라 Chrome 자동 번역이 한국어 화면을 다시 '번역'해 문구가 깨진다
# (예: '선택된 수원국' → '복잡한 수원국', '사업 목록' → '비즈니스 목록'). 문서 언어를 한국어로 지정하고 번역을 끈다.
_NO_TRANSLATE_JS = """<script>
(function () {
  const d = window.document, h = d.documentElement;
  h.lang = 'ko';
  h.setAttribute('translate', 'no');
  h.classList.add('notranslate');
  if (d.body) { d.body.setAttribute('translate', 'no'); d.body.classList.add('notranslate'); }
  if (!d.querySelector('meta[name="google"]')) {
    const m = d.createElement('meta'); m.name = 'google'; m.content = 'notranslate'; d.head.appendChild(m);
  }
})();
</script>"""


def disable_auto_translate() -> None:
    st.html(_NO_TRANSLATE_JS, unsafe_allow_javascript=True)


def esc(text) -> str:
    return html.escape(str(text))


def brand_header(meta: str = "") -> None:
    st.markdown(
        f"""<div class="kf-header">
  <div class="kf-brand"><div class="kf-logo">🌲</div>
    <div><div class="kf-brand-title">K-Forest ODA</div><div class="kf-brand-sub">산림 ODA 통계 워크스페이스</div></div>
  </div>
  <div class="kf-header-meta">{esc(meta)}</div>
</div>""",
        unsafe_allow_html=True,
    )


def page_title(title: str, subtitle: str = "") -> None:
    st.markdown(f'<div class="kf-title">{esc(title)}</div><div class="kf-subtitle">{esc(subtitle)}</div>', unsafe_allow_html=True)


def kpi_card(title: str, value: str, count: str = "", sub: str = "", bar_pct: float | None = None,
             color: str = PRIMARY, count_color: str | None = None, help_text: str = "") -> str:
    """KPI 카드 HTML 문자열(여러 개를 columns에 배치)."""
    bar = ""
    if bar_pct is not None:
        pct = max(0.0, min(100.0, float(bar_pct)))
        bar = f'<div class="kf-bar"><div style="width:{pct:.1f}%;background:{color}"></div></div>'
    title_attr = f' title="{esc(help_text)}"' if help_text else ""
    return f"""<div class="kf-kpi"{title_attr}>
  <div class="kf-kpi-title">{esc(title)}</div>
  <div><span class="kf-kpi-value">{esc(value)}</span><span class="kf-kpi-count" style="color:{count_color or color}">{esc(count)}</span></div>
  <div>{bar}<div class="kf-kpi-sub" style="margin-top:4px">{esc(sub)}</div></div>
</div>"""


def kpi_strip(cards: list[str]) -> None:
    cols = st.columns(len(cards))
    for col, card in zip(cols, cards):
        col.markdown(card, unsafe_allow_html=True)


def badge(text: str, kind: str = "info") -> str:
    bg, fg, border = BADGE_STYLES.get(kind, BADGE_STYLES["info"])
    return f'<span class="kf-badge" style="background:{bg};color:{fg};border-color:{border}">{esc(text)}</span>'


def error_banner(title: str, detail: str, hint: str = "") -> None:
    st.markdown(
        f'<div class="kf-error"><b>⚠ {esc(title)}</b>{esc(detail)}'
        + (f'<div style="margin-top:6px;font-size:13px">{esc(hint)}</div>' if hint else "")
        + "</div>",
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# 숫자 포맷 (ZeroDivision 방지 포함)
# ---------------------------------------------------------------------------
def usd(v: float, digits: int = 2) -> str:
    return f"${v:,.{digits}f}M"


def pct(part: float, whole: float, digits: int = 1) -> str:
    return f"{part / whole * 100:.{digits}f}%" if whole else "-"


def ratio(part: float, whole: float) -> float:
    return part / whole if whole else 0.0


def plotly_layout(fig, height: int = 380):
    fig.update_layout(
        height=height,
        margin=dict(l=10, r=10, t=30, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT_BODY_PLOTLY, size=12, color=ON_SURFACE),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    return fig
