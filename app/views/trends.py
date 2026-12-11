"""View 2 연도별·마커 추이 분석 (FR-05)."""

from __future__ import annotations

import re

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app import styles
from app.data_loader import RIO_COLUMNS
from app.views import ViewExport

SOURCES = {"KFS": "산림청 사업목록 (2010–2025)", "CRS": "OECD CRS 전체 (2006–2024)"}
QUICK = ["MNG", "IDN", "TJK", "KHM"]
DEFAULT_COUNTRY = "MNG"
SDG_NAMES = {
    "1": "빈곤 종식", "2": "기아 종식", "5": "성평등", "6": "물과 위생", "7": "에너지", "8": "양질의 일자리",
    "9": "산업·혁신", "11": "지속가능 도시", "12": "지속가능 소비·생산", "13": "기후변화 대응",
    "14": "해양생태계", "15": "육상생태계", "16": "평화·제도", "17": "글로벌 파트너십",
}


# ---------------------------------------------------------------------------
# 계산 헬퍼
# ---------------------------------------------------------------------------
def yearly_series(df: pd.DataFrame, value_col: str, years: range) -> pd.Series:
    return df.groupby("year")[value_col].sum().reindex(list(years), fill_value=0.0)


def core_sdg(df: pd.DataFrame, text_col: str, value_col: str) -> tuple[str, str]:
    """SDG 목표(소수점 앞 정수)별 사업 건수 최다(동률 시 약정액 큰 쪽)."""
    rows = []
    for text, amt in zip(df[text_col], df[value_col]):
        if not isinstance(text, str) or text == "미기재":
            continue
        goals = {re.split(r"\.", g.strip())[0] for g in re.split(r"[;,]", text) if g.strip()}
        for g in goals:
            if g.isdigit():
                rows.append((g, amt))
    if not rows:
        return "-", "SDG 미기재"
    s = pd.DataFrame(rows, columns=["goal", "amt"]).groupby("goal").agg(n=("amt", "size"), amt=("amt", "sum"))
    goal = s.sort_values(["n", "amt"], ascending=False).index[0]
    return f"SDG {goal}", f"{SDG_NAMES.get(goal, '')} · {int(s.loc[goal, 'n'])}건"


def gap_components(kfs_c: pd.DataFrame, crs_c: pd.DataFrame) -> list[tuple[str, float]]:
    """출처 간 차이를 설명하는 데이터 성분."""
    parts = [
        ("CRS 2006–2009 초기 사업", float(crs_c.loc[crs_c["year"] <= 2009, "obs_value"].sum())),
        ("CRS KOICA·외교부 등 타 기관", float(crs_c.loc[crs_c["agency_group"].isin(["KOICA", "외교부"]), "obs_value"].sum())),
        ("산림청 2025년(CRS 미공표)", float(kfs_c.loc[kfs_c["year"] >= 2025, "commitment_usd_m"].sum())),
        ("산림청 비-312xx(99810/41010)", float(kfs_c.loc[~kfs_c["is_forestry_sector"], "commitment_usd_m"].sum())),
    ]
    return [(n, v) for n, v in parts if v > 0.0005]


def insight_text(name: str, k_amt: float, c_amt: float, parts: list[tuple[str, float]]) -> str:
    diff = k_amt - c_amt
    if not k_amt and not c_amt:
        return f"{name}: 두 출처 모두 실적이 없습니다."
    head = (f"산림청이 CRS보다 {styles.usd(abs(diff))} 많습니다." if diff > 0 else
            f"CRS가 산림청보다 {styles.usd(abs(diff))} 많습니다." if diff < 0 else "두 출처 금액이 같습니다.")
    if parts:
        head += " 주요 차이 성분: " + ", ".join(f"{n} {styles.usd(v)}" for n, v in parts) + "."
    head += " CRS는 2024년 불변가격(Constant prices), 산림청은 당해 명목 USD 기준입니다."
    return head


def project_table(kfs_c: pd.DataFrame) -> pd.DataFrame:
    """산림청 사업(CRS번호) 단위 누적 약정·지출·집행률."""
    if kfs_c.empty:
        return pd.DataFrame(columns=["약정연도", "사업명", "사업분야", "약정액", "지출액", "집행률(%)", "매칭"])
    g = kfs_c.sort_values("year").groupby("crs_id", dropna=False).agg(
        약정연도=("year", "min"), 최종연도=("year", "max"), 사업명=("title_ko", "first"), 사업분야=("sector_name", "first"),
        약정액=("commitment_usd_m", "sum"), 지출액=("disbursement_usd_m", "sum"), 매칭=("match_status", "first"),
    ).reset_index(drop=True)
    g["집행률(%)"] = [round(d / c * 100, 1) if c else 0.0 for d, c in zip(g["지출액"], g["약정액"])]
    g["기간"] = [f"{a}" if a == b else f"{a}–{b}" for a, b in zip(g["약정연도"], g["최종연도"])]
    return g.sort_values("약정액", ascending=False, ignore_index=True)[["기간", "사업명", "사업분야", "약정액", "지출액", "집행률(%)", "매칭"]]


# ---------------------------------------------------------------------------
# 상태 동기화 (퀵 칩 ↔ 전체 선택기)
# ---------------------------------------------------------------------------
def _on_quick():
    v = st.session_state.get("v2_quick")
    if v:
        st.session_state["v2_country"] = v


def _on_select():
    v = st.session_state.get("v2_select")
    if v:
        st.session_state["v2_country"] = v


# ---------------------------------------------------------------------------
# 렌더링
# ---------------------------------------------------------------------------
def render(data: dict):
    kfs, crs = data["kfs"], data["crs"]
    kfs_total, crs_total = float(kfs["commitment_usd_m"].sum()), float(crs["obs_value"].sum())

    names = (pd.concat([kfs[["recipient_code", "recipient_ko"]], crs[["recipient_code", "recipient_ko"]]])
             .drop_duplicates("recipient_code").set_index("recipient_code")["recipient_ko"])
    kfs_amt_by = kfs.groupby("recipient_code")["commitment_usd_m"].sum()
    order = sorted(names.index, key=lambda c: (-kfs_amt_by.get(c, 0.0), names[c]))

    code = st.session_state.get("v2_country", DEFAULT_COUNTRY)
    if code not in names.index:
        code = DEFAULT_COUNTRY
    # 위젯 생성 전에 현재 선택을 동기화
    st.session_state["v2_select"] = code
    st.session_state["v2_quick"] = code if code in QUICK else None

    head_l, head_r = st.columns([3, 2], vertical_alignment="bottom")
    with head_l:
        styles.page_title("국가별 연도 추이 및 정책 마커 분석", "산림청(2010–2025) · OECD CRS(2006–2024) 약정액 기준")
    with head_r:
        source = st.segmented_control("데이터 출처", list(SOURCES), format_func=SOURCES.get, default="KFS",
                                      required=True, key="v2_source", label_visibility="collapsed") or "KFS"

    c_l, c_r = st.columns([3, 2], vertical_alignment="center")
    with c_l:
        st.pills("주요 수원국", QUICK, key="v2_quick", on_change=_on_quick, label_visibility="collapsed",
                 format_func=lambda c: f"{names.get(c, c)} ({styles.usd(kfs_amt_by.get(c, 0.0))})")
    with c_r:
        st.selectbox("전체 수원국 선택", order, key="v2_select", on_change=_on_select,
                     format_func=lambda c: f"{names.get(c, c)}  ·  산림청 {styles.usd(kfs_amt_by.get(c, 0.0))}",
                     label_visibility="collapsed")

    name = names.get(code, code)
    kfs_c = kfs[kfs["recipient_code"] == code]
    crs_c = crs[crs["recipient_code"] == code]
    k_amt, c_amt = float(kfs_c["commitment_usd_m"].sum()), float(crs_c["obs_value"].sum())

    if source == "KFS":
        src_c, value_col, years, src_total, color = kfs_c, "commitment_usd_m", range(2010, 2026), kfs_total, styles.KFS_COLOR
        sdg, sdg_sub = core_sdg(kfs_c, "sdgs", "commitment_usd_m")
    else:
        src_c, value_col, years, src_total, color = crs_c, "obs_value", range(2006, 2025), crs_total, styles.CRS_COLOR
        sdg, sdg_sub = core_sdg(crs_c, "sdg_focus", "obs_value")
    series = yearly_series(src_c, value_col, years)
    src_amt = float(series.sum())
    has_peak = src_amt > 0
    peak_year = int(series.idxmax()) if has_peak else None
    peak_val = float(series.max()) if has_peak else 0.0
    peak_title = "-"
    if has_peak:
        title_col = "title_ko" if source == "KFS" else "title"
        top = src_c[src_c["year"] == peak_year].sort_values(value_col, ascending=False)
        peak_title = top[title_col].iloc[0] if len(top) else "-"

    # ---------------- KPI ----------------
    styles.kpi_strip([
        styles.kpi_card(f"누적 약정액 ({'산림청' if source == 'KFS' else 'CRS'})", styles.usd(src_amt),
                        f"{len(src_c)}건", f"{name} · 출처 전체의 {styles.pct(src_amt, src_total)}",
                        styles.ratio(src_amt, src_total) * 100, color=color),
        styles.kpi_card("최고 약정 연도", f"{peak_year}년" if has_peak else "-", styles.usd(peak_val) if has_peak else "",
                        peak_title[:38] + ("…" if len(peak_title) > 38 else ""), None, count_color=styles.ACCENT_TEXT),
        styles.kpi_card("CRS 등재 규모", styles.usd(c_amt), f"{len(crs_c)}건",
                        f"산림청 연결 {int((crs_c['crs_match_status'] == '산림청 연결').sum())}건 · CRS 전체의 {styles.pct(c_amt, crs_total)}",
                        styles.ratio(c_amt, max(c_amt, k_amt, 1e-9)) * 100, color=styles.CRS_COLOR),
        styles.kpi_card("핵심 SDG 마커", sdg, "", sdg_sub, None),
    ])
    st.write("")

    left, right = st.columns([8, 4], gap="medium")
    with left:
        with st.container(border=True):
            st.markdown(f"<h3 style='font-size:17px;margin:0'>{styles.esc(name)} 연도별 약정액 추이</h3>"
                        f"<div class='kf-label'>{SOURCES[source]} · USD 백만 · <span style='color:{styles.ACCENT};font-weight:600'>■</span> 최고 약정 연도</div>",
                        unsafe_allow_html=True)
            overlay = st.checkbox("다른 출처 겹쳐 보기(선)", value=False, key="v2_overlay")
            if not has_peak:
                st.info(f"{name}의 {'산림청' if source == 'KFS' else 'CRS'} 약정 실적이 없습니다. 출처를 바꿔 보세요.")
            st.plotly_chart(_trend_chart(series, peak_year, color, source, kfs_c, crs_c, overlay),
                            config={"displayModeBar": False}, key="v2_chart")

        with st.container(border=True):
            st.markdown(f"<h3 style='font-size:17px;margin:0'>{styles.esc(name)} 주요 산림 ODA 사업 내역</h3>"
                        "<div class='kf-label'>산림청 사업목록 기준 · CRS번호 단위 누적 약정·지출 · 약정액 순</div>",
                        unsafe_allow_html=True)
            pt = project_table(kfs_c)
            if pt.empty:
                st.info("산림청 사업목록에 이 수원국 사업이 없습니다.")
            else:
                st.dataframe(pt, hide_index=True, width="stretch", key="v2_projects",
                             column_config={
                                 "약정액": st.column_config.NumberColumn("약정액", format="$%.2fM"),
                                 "지출액": st.column_config.NumberColumn("지출액", format="$%.2fM"),
                                 "집행률(%)": st.column_config.ProgressColumn("집행률", format="%.1f%%", min_value=0, max_value=100),
                             })

    with right:
        parts = gap_components(kfs_c, crs_c)
        insight = insight_text(name, k_amt, c_amt, parts)
        mx = max(k_amt, c_amt) or 1
        with st.container(border=True):
            st.markdown(
                f"""<div class="kf-label" style="color:{styles.SECONDARY};font-weight:600">출처 간 교차 대조</div>
<div style="font-size:17px;font-weight:700">{styles.esc(name)} · 산림청 vs OECD CRS</div>
<div style="border-top:1px solid {styles.OUTLINE_VARIANT};border-bottom:1px solid {styles.OUTLINE_VARIANT};margin:10px 0;padding:10px 0;display:flex;flex-direction:column;gap:10px">
 <div><div style="display:flex;justify-content:space-between"><span class="kf-label">산림청 (2010–2025)</span>
  <span><span class="tnum" style="font-weight:600">{styles.usd(k_amt)}</span> <span class="kf-label">{styles.pct(k_amt, kfs_total)} · {len(kfs_c)}건</span></span></div>
  <div class="kf-bar"><div style="width:{k_amt / mx * 100:.1f}%;background:{styles.PRIMARY}"></div></div></div>
 <div><div style="display:flex;justify-content:space-between"><span class="kf-label">OECD CRS (2006–2024)</span>
  <span><span class="tnum" style="font-weight:600;color:{styles.SECONDARY}">{styles.usd(c_amt)}</span> <span class="kf-label">{styles.pct(c_amt, crs_total)} · {len(crs_c)}건</span></span></div>
  <div class="kf-bar"><div style="width:{c_amt / mx * 100:.1f}%;background:{styles.CRS_COLOR}"></div></div></div>
</div>
<div style="font-size:13px;color:{styles.ON_SURFACE_VARIANT};line-height:1.6">{styles.esc(insight)}</div>""",
                unsafe_allow_html=True,
            )

        with st.container(border=True):
            st.markdown("<h3 style='font-size:15px;margin:0'>사업분야 및 리오마커 구성</h3>"
                        f"<div class='kf-label'>{SOURCES[source]} · 약정액 비중</div>", unsafe_allow_html=True)
            _sector_and_markers(src_c, value_col, src_amt)

    trend_df = pd.DataFrame({
        "연도": list(range(2006, 2026)),
        "산림청 약정액(USD M)": yearly_series(kfs_c, "commitment_usd_m", range(2006, 2026)).round(6).values,
        "CRS 약정액(USD M)": yearly_series(crs_c, "obs_value", range(2006, 2026)).round(6).values,
    })
    trend_df.insert(0, "수원국", name)
    summary = "\n".join([
        f"[K-Forest ODA · 연도별·마커 추이] 수원국: {name} / 기준 출처: {SOURCES[source]}",
        f"- 누적 약정액: 산림청 {styles.usd(k_amt)} ({len(kfs_c)}건) vs CRS {styles.usd(c_amt)} ({len(crs_c)}건)",
        f"- 최고 약정 연도({'산림청' if source == 'KFS' else 'CRS'}): " + (f"{peak_year}년 {styles.usd(peak_val)} — {peak_title}" if has_peak else "실적 없음"),
        f"- 핵심 SDG: {sdg} ({sdg_sub})",
        f"- 차이 인사이트: {insight}",
    ])
    return ViewExport(df=trend_df, filename=f"view2_연도별추이_{code}.csv", summary=summary, label=f"{name} 연도별 추이표")


def _trend_chart(series: pd.Series, peak_year, color: str, source: str, kfs_c, crs_c, overlay: bool) -> go.Figure:
    colors = [styles.ACCENT if y == peak_year else color for y in series.index]
    fig = go.Figure(go.Bar(
        x=series.index, y=series.values, marker_color=colors, name="산림청" if source == "KFS" else "OECD CRS",
        text=[f"${v:,.2f}M" if y == peak_year else "" for y, v in zip(series.index, series.values)],
        textposition="outside", hovertemplate="%{x}년 $%{y:,.2f}M<extra></extra>",
    ))
    if overlay:
        other = (yearly_series(crs_c, "obs_value", series.index) if source == "KFS"
                 else yearly_series(kfs_c, "commitment_usd_m", series.index))
        fig.add_scatter(x=other.index, y=other.values, mode="lines+markers", name="OECD CRS" if source == "KFS" else "산림청",
                        line=dict(color=styles.SECONDARY if source == "KFS" else styles.PRIMARY, width=2, dash="dot"),
                        hovertemplate="%{x}년 $%{y:,.2f}M<extra></extra>")
    styles.plotly_layout(fig, height=330)
    fig.update_layout(showlegend=overlay, xaxis=dict(dtick=1, tickformat="d"),
                      yaxis=dict(title="USD 백만", gridcolor=styles.SURFACE, rangemode="tozero"))
    if series.max() > 0:
        fig.update_yaxes(range=[0, float(max(series.max(), 0.01)) * 1.18])
    return fig


def _sector_and_markers(src_c: pd.DataFrame, value_col: str, total: float) -> None:
    if src_c.empty or not total:
        st.info("표시할 사업분야·마커가 없습니다.")
        return
    sec = src_c.groupby("sector_name")[value_col].sum().sort_values(ascending=False)
    html = ""
    for sname, v in sec.items():
        html += (f"<div style='margin:6px 0'><div style='display:flex;justify-content:space-between'>"
                 f"<span class='kf-label' style='color:{styles.ON_SURFACE}'>{styles.esc(sname)}</span>"
                 f"<span class='tnum kf-label'>{styles.usd(v)} · {v / total * 100:.1f}%</span></div>"
                 f"<div class='kf-bar'><div style='width:{v / total * 100:.1f}%;background:{styles.PRIMARY_CONTAINER}'></div></div></div>")
    tags = ""
    for col, (_k, _c, label) in RIO_COLUMNS.items():
        p = float(src_c.loc[src_c[col] == 2, value_col].sum()) / total * 100
        s = float(src_c.loc[src_c[col] == 1, value_col].sum()) / total * 100
        kind = "full" if p >= 30 else "info" if p + s > 0 else "muted"
        tags += styles.badge(f"{label} 주 {p:.0f}% · 부 {s:.0f}%", kind)
    st.markdown(html + f"<div style='border-top:1px solid {styles.OUTLINE_VARIANT};margin-top:10px;padding-top:8px'>"
                       f"<div class='kf-label' style='margin-bottom:6px'>주요 환경 마커 (Rio Marker, 약정액 비중)</div>{tags}</div>",
                unsafe_allow_html=True)
