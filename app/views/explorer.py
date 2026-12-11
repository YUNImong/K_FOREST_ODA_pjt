"""View 1 수원국·대륙 탐색 대시보드 (FR-04)."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app import styles
from app.data_loader import CONTINENT_LABELS
from app.views import ViewExport

SOURCES = {
    "KFS": "산림청 사업목록 (2010–2025)",
    "CRS": "OECD CRS 전체 (2006–2024)",
}
CONTINENT_CHIPS = {"ALL": "전체 대륙", "ASIA": "아시아", "AMERICAS": "아메리카", "AFRICA": "아프리카", "OCEANIA": "오세아니아"}
TOP_N = 8
DEFAULT_COUNTRY = "MNG"


# ---------------------------------------------------------------------------
# 데이터 헬퍼
# ---------------------------------------------------------------------------
def source_frame(data: dict, source: str) -> pd.DataFrame:
    """출처별 공통 컬럼(amount, year, recipient_*, continent, is_unallocated, kpi_unalloc)."""
    if source == "KFS":
        df = data["kfs"].rename(columns={"commitment_usd_m": "amount"})
    else:
        df = data["crs"].rename(columns={"obs_value": "amount"})
    return df


def ranking_table(df: pd.DataFrame, total: float) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=["순위", "recipient_code", "수원국", "대륙", "약정액", "비중(%)", "건수", "미배분"])
    g = (df.groupby(["recipient_code", "recipient_ko", "continent_ko", "is_unallocated"], as_index=False)
           .agg(약정액=("amount", "sum"), 건수=("amount", "size")))
    # 동액(예: 미얀마·필리핀 $0.13M)은 수원국명 가나다순으로 고정해 원천 요약 시트 순위와 일치시킨다.
    g = (g.assign(_k=g["약정액"].round(9))
           .sort_values(["_k", "recipient_ko"], ascending=[False, True], ignore_index=True)
           .drop(columns="_k"))
    g.insert(0, "순위", range(1, len(g) + 1))
    g["비중(%)"] = (g["약정액"] / total * 100).round(1) if total else 0.0
    g = g.rename(columns={"recipient_ko": "수원국", "continent_ko": "대륙", "is_unallocated": "미배분"})
    return g[["순위", "recipient_code", "수원국", "대륙", "약정액", "비중(%)", "건수", "미배분"]]


def _select_from_event(widget_key: str, codes: list[str]) -> str | None:
    """위젯 선택 이벤트가 '새로' 발생했을 때만 선택 국가 코드를 반환."""
    state = st.session_state.get(widget_key)
    sig_key = f"{widget_key}__last"
    if not state:
        return None
    sel = state.get("selection", {}) if isinstance(state, dict) else getattr(state, "selection", {})
    code = None
    if "rows" in sel and sel["rows"]:
        idx = sel["rows"][0]
        code = codes[idx] if idx < len(codes) else None
    elif "points" in sel and sel["points"]:
        cd = sel["points"][0].get("customdata")
        code = cd[0] if isinstance(cd, (list, tuple)) else cd
    sig = repr(sel)
    if sig == st.session_state.get(sig_key):
        return None
    st.session_state[sig_key] = sig
    return code


# ---------------------------------------------------------------------------
# 렌더링
# ---------------------------------------------------------------------------
def render(data: dict):
    kfs, crs = data["kfs"], data["crs"]
    kfs_total = float(kfs["commitment_usd_m"].sum())
    crs_total = float(crs["obs_value"].sum())

    head_l, head_r = st.columns([3, 2], vertical_alignment="bottom")
    with head_l:
        styles.page_title("수원국·대륙별 산림 ODA 분포 및 순위", "산림청(2010–2025) · OECD CRS(2006–2024) 약정액 기준")
    with head_r:
        source = st.segmented_control("데이터 출처", list(SOURCES), format_func=SOURCES.get, default="KFS",
                                      required=True, key="v1_source", label_visibility="collapsed")
    source = source or "KFS"

    f_l, f_r = st.columns([3, 2], vertical_alignment="center")
    with f_l:
        continent = st.pills("대륙 필터", list(CONTINENT_CHIPS), format_func=CONTINENT_CHIPS.get, default="ALL",
                             required=True, key="v1_continent", label_visibility="collapsed") or "ALL"
    with f_r:
        t1, t2 = st.columns([1.4, 1], vertical_alignment="center")
        include_unalloc = t1.toggle("미배분·다자 포함", value=True, key="v1_unalloc",
                                    help="해제하면 '개별 수원국만 보기'로 전환되어 미배분·광역 분류가 랭킹·KPI에서 제외됩니다.")
        df_all = source_frame(data, source)
        y0, y1 = int(df_all["year"].min()), int(df_all["year"].max())
        t2.markdown(styles.badge(f"기준: {y0}–{y1}", "muted"), unsafe_allow_html=True)

    src_total = float(df_all["amount"].sum())
    df_view = df_all if include_unalloc else df_all[~df_all["is_unallocated"]]
    view_total = float(df_view["amount"].sum())

    # ---------------- KPI 4종 ----------------
    n_class = int(df_all["recipient_code"].nunique())
    n_country = int(df_all.loc[~df_all["is_unallocated"], "recipient_code"].nunique())
    cont = df_view.groupby("continent")["amount"].sum().sort_values(ascending=False)
    top_cont = cont.index[0] if len(cont) else None
    unalloc_amt = float(df_all.loc[df_all["kpi_unalloc"], "amount"].sum())
    if source == "KFS":
        kpi1_sub = f"OECD CRS 전체({styles.usd(crs_total)})의 {styles.pct(kfs_total, crs_total)}"
        kpi1_bar = styles.ratio(kfs_total, crs_total) * 100
    else:
        kpi1_sub = "산림청 외 타 부처·KOICA 포함 전체"
        kpi1_bar = 100.0
    if not include_unalloc:
        kpi1_sub = f"개별 수원국만 · 전체 {styles.usd(src_total)} 중 {styles.pct(view_total, src_total)}"
        kpi1_bar = styles.ratio(view_total, src_total) * 100
    styles.kpi_strip([
        styles.kpi_card(f"총 약정액 ({'산림청' if source == 'KFS' else 'OECD CRS'})", styles.usd(view_total),
                        f"{len(df_view):,}건", kpi1_sub, kpi1_bar),
        styles.kpi_card("수원국·지역 분류", f"{n_class}개", f"개별국 {n_country}",
                        "데이터 기준 고유 분류 수(미배분·광역 포함)", None,
                        help_text="OQ-01: 하드코딩 없이 원천 데이터의 고유 수원국 값 개수를 표시합니다. "
                                  "(ui설계 표기 CRS 50개 ↔ 실제 고유 Recipient 51개)"),
        styles.kpi_card("최대 집중 대륙", styles.pct(cont.iloc[0], view_total) if top_cont else "-",
                        styles.usd(cont.iloc[0]) if top_cont else "", CONTINENT_LABELS.get(top_cont, "-"),
                        styles.ratio(cont.iloc[0], view_total) * 100 if top_cont else 0),
        styles.kpi_card("미배분·다자 비중", styles.pct(unalloc_amt, src_total), styles.usd(unalloc_amt),
                        "그외 다수 + 아시아 미배분" + ("" if include_unalloc else " · 현재 랭킹에서 제외"),
                        styles.ratio(unalloc_amt, src_total) * 100, color=UNALLOC_COLOR),
    ])
    st.write("")

    # ---------------- 랭킹 데이터(대륙 필터 적용) ----------------
    df_rank_src = df_view if continent == "ALL" else df_view[df_view["continent"] == continent]
    rank = ranking_table(df_rank_src, src_total)

    left, right = st.columns([8, 4], gap="medium")

    # ---------------- 좌: 지도 + 콜아웃 + 대륙 분포 ----------------
    with left:
        with st.container(border=True):
            st.markdown("<h3 style='font-size:17px;margin:0'>수원국별 약정액 분포 지도</h3>"
                        "<div class='kf-label'>드래그하면 지구본이 회전합니다 · 원을 클릭하면 우측 카드가 바뀝니다 · 원 크기 = 약정액</div>",
                        unsafe_allow_html=True)
            map_df = rank[~rank["미배분"]] if len(rank) else rank
            selected = st.session_state.get("v1_country", DEFAULT_COUNTRY)
            if map_df.empty:
                st.info("현재 필터 조건에서 지도에 표시할 개별 수원국이 없습니다.")
            else:
                st.plotly_chart(_world_map(map_df, selected), key="v1_map", on_select="rerun",
                                selection_mode="points", config={"displayModeBar": False})
                code = _select_from_event("v1_map", list(map_df["recipient_code"]))
                if code and code != selected:
                    st.session_state["v1_country"] = code
                    st.rerun()

            if include_unalloc:
                st.markdown(_unalloc_panel(df_all, src_total, unalloc_amt), unsafe_allow_html=True)

        with st.container(border=True):
            st.markdown("<h3 style='font-size:17px;margin:0'>대륙별 약정액 분포</h3>"
                        "<div class='kf-label'>단위: USD 백만 · 비중(%) — 현재 미배분 토글 기준</div>", unsafe_allow_html=True)
            _continent_breakdown(cont, view_total, df_view)

    # ---------------- 우: 드릴다운 + 랭킹 ----------------
    with right:
        _drilldown_card(data, st.session_state.get("v1_country", DEFAULT_COUNTRY), source, kfs_total, crs_total)

        with st.container(border=True):
            n_all = len(rank)
            expanded = st.session_state.get("v1_expand", False)
            st.markdown(f"<h3 style='font-size:17px;margin:0'>수원국별 약정액 순위</h3>"
                        f"<div class='kf-label'>{'전체' if expanded or n_all <= TOP_N else f'상위 {TOP_N}개'} 분류 표시 중 (전체 {n_all}개) · 막대를 클릭하면 선택 · 비중은 출처 전체 대비</div>",
                        unsafe_allow_html=True)
            if rank.empty:
                st.info("조건에 맞는 수원국이 없습니다. 대륙 필터를 '전체 대륙'으로 바꿔 보세요.")
            else:
                shown = rank if expanded else rank.head(TOP_N)
                selected = st.session_state.get("v1_country", DEFAULT_COUNTRY)
                st.plotly_chart(_ranking_chart(shown, selected), key="v1_rank_chart", on_select="rerun",
                                selection_mode="points", config={"displayModeBar": False})
                st.markdown(f'<div class="kf-legend" style="margin-top:0"><span><i style="background:{COUNTRY_COLOR}"></i>개별 수원국</span>'
                            f'<span><i style="background:{UNALLOC_COLOR}"></i>미배분·광역</span>'
                            f'<span><i style="background:{SELECTED_COLOR}"></i>선택됨</span></div>', unsafe_allow_html=True)
                codes = list(shown["recipient_code"])
                with st.expander("표로 보기"):
                    st.dataframe(
                        shown[["순위", "수원국", "약정액", "비중(%)", "건수"]],
                        hide_index=True, width="stretch", key="v1_rank", on_select="rerun",
                        selection_mode="single-row",
                        column_config={
                            "순위": st.column_config.NumberColumn(width="small"),
                            "약정액": st.column_config.NumberColumn("약정액(USD M)", format="$%.2fM"),
                            "비중(%)": st.column_config.NumberColumn("비중", format="%.1f%%"),
                            "건수": st.column_config.NumberColumn(width="small"),
                        },
                    )
                code = _select_from_event("v1_rank_chart", codes) or _select_from_event("v1_rank", codes)
                if code:
                    st.session_state["v1_country"] = code
                    st.rerun()
                if n_all > TOP_N:
                    st.button("상위 8개만 접기" if expanded else f"전체 {n_all}개 분류 보기", key="v1_expand_btn",
                              on_click=lambda: st.session_state.update(v1_expand=not expanded), width="stretch")

    # ---------------- 반출 데이터 ----------------
    out = rank.drop(columns=["recipient_code"]).copy()
    out.insert(0, "출처", SOURCES[source])
    out["약정액"] = out["약정액"].round(6)
    summary = _summary_text(source, rank, view_total, src_total, unalloc_amt, cont, continent, include_unalloc)
    return ViewExport(df=out, filename=f"view1_수원국순위_{source}.csv", summary=summary, label="수원국별 순위표")


GLOBE_HEIGHT = 460
GLOBE_OCEAN = styles.BRAND_BLUE      # 바다: 브랜드 파랑
GLOBE_LAND = "#E4ECF0"               # 육지: 회청의 아주 밝은 단계
GLOBE_BORDER = styles.BRAND_GRAYBLUE  # 국경: 회청
GLOBE_MARKER = "#074A78"             # 사업 위치: 파랑 진한 단계(밝은 육지 위에서 또렷)
GLOBE_SELECTED = styles.BRAND_GREEN  # 선택 국가: 초록 강조


def _world_map(map_df: pd.DataFrame, selected: str) -> go.Figure:
    """브랜드 팔레트 지구본(정사영). 드래그로 회전, 원 클릭으로 국가 선택."""
    amt = map_df["약정액"].clip(lower=0)
    size = (amt ** 0.5 * 6 + 7).clip(upper=42)
    is_sel = map_df["recipient_code"] == selected
    text = [f"<b>{n}</b><br>${a:,.2f}M · {s:.1f}% · {c}건"
            for n, a, s, c in zip(map_df["수원국"], amt, map_df["비중(%)"], map_df["건수"])]
    common = dict(locations=map_df["recipient_code"], locationmode="ISO-3",
                  customdata=map_df[["recipient_code"]].values,
                  selected=dict(marker=dict(opacity=0.92)), unselected=dict(marker=dict(opacity=0.92)))
    fig = go.Figure()
    # 선택 국가 후광(클릭·호버 없음)
    if is_sel.any():
        s = map_df[is_sel]
        fig.add_scattergeo(locations=s["recipient_code"], locationmode="ISO-3", hoverinfo="skip",
                           marker=dict(size=size[is_sel] * 2.2, color=GLOBE_SELECTED, opacity=0.28, line=dict(width=0)))
    # 사업 위치
    fig.add_scattergeo(**common, text=text, hovertemplate="%{text}<extra></extra>",
                       marker=dict(size=size, color=[GLOBE_SELECTED if s else GLOBE_MARKER for s in is_sel],
                                   opacity=0.92, line=dict(color="#FFFFFF", width=[2.2 if s else 1 for s in is_sel])))
    fig.update_geos(
        projection=dict(type="orthographic", rotation=dict(lon=100, lat=18, roll=0)),
        showocean=True, oceancolor=GLOBE_OCEAN, showland=True, landcolor=GLOBE_LAND,
        showlakes=True, lakecolor=GLOBE_OCEAN, showrivers=False,
        showcountries=True, countrycolor=GLOBE_BORDER, countrywidth=0.6,
        showcoastlines=True, coastlinecolor="#FFFFFF", coastlinewidth=0.6,
        showframe=False, bgcolor="rgba(0,0,0,0)",
        lataxis=dict(showgrid=True, gridcolor="rgba(255,255,255,0.14)", gridwidth=0.5, dtick=30),
        lonaxis=dict(showgrid=True, gridcolor="rgba(255,255,255,0.14)", gridwidth=0.5, dtick=30),
    )
    styles.plotly_layout(fig, height=GLOBE_HEIGHT)
    fig.update_layout(
        margin=dict(l=0, r=0, t=10, b=10), showlegend=False,
        clickmode="event+select", dragmode="pan",   # orthographic에서 pan = 지구본 회전
        uirevision="v1-globe",                      # 재실행(국가 선택 등) 후에도 회전 상태 유지
        hoverlabel=dict(bgcolor="#FFFFFF", bordercolor=styles.OUTLINE_VARIANT,
                        font=dict(color=styles.ON_SURFACE, size=12, family=styles.FONT_BODY_PLOTLY)),
    )
    return fig


UNALLOC_COLOR = "#7F9DAC"          # 미배분·광역(회청 진한 단계: 막대가 트랙과 구분되게)
COUNTRY_COLOR = styles.PRIMARY     # 개별 수원국/대륙(파랑)
SELECTED_COLOR = styles.ACCENT     # 현재 선택 국가(초록, 지도와 같은 색)
SELECTED_TEXT = styles.ACCENT_TEXT # 선택 국가 글자(초록 진한 단계)


UNALLOC_SOFT = styles.BRAND_GRAYBLUE  # KPI 집계 밖 미배분 항목(회청)


def _unalloc_panel(df_all: pd.DataFrame, src_total: float, unalloc_amt: float) -> str:
    """지도에 표시하지 않는 미배분·다자 분류 요약 패널(HTML).

    KPI '미배분·다자'는 그외 다수국가 + 아시아 지역 미배분만 합산하므로, 해당 항목은 진한 초록으로 구분한다.
    """
    ua_rows = df_all[df_all["is_unallocated"]]
    ua = ranking_table(ua_rows, src_total)
    kpi_codes = set(ua_rows.loc[ua_rows["kpi_unalloc"], "recipient_code"])
    mx = float(ua["약정액"].max()) if len(ua) else 1.0
    items = []
    for _, r in ua.iterrows():
        in_kpi = r["recipient_code"] in kpi_codes
        name = str(r["수원국"]).replace(" (미배분)", "")
        items.append(
            f'<div class="kf-ua-item" title="{styles.esc(r["수원국"])} {styles.usd(r["약정액"])} · {r["비중(%)"]:.1f}% · {r["건수"]}건'
            f'{" (KPI 합계 포함)" if in_kpi else ""}">'
            f'<div class="kf-barlist-head"><span class="kf-barlist-name">{styles.esc(name)}</span>'
            f'<span class="kf-barlist-val">{styles.usd(r["약정액"])}<span class="kf-barlist-pct">{r["비중(%)"]:.1f}%</span></span></div>'
            f'<div class="kf-barlist-track"><div style="width:{max(r["약정액"] / mx * 100, 2):.1f}%;'
            f'background:{UNALLOC_COLOR if in_kpi else UNALLOC_SOFT}"></div></div></div>'
        )
    return (
        f'<div class="kf-ua">'
        f'<div class="kf-ua-head"><span class="kf-ua-title">지도에 표시되지 않는 미배분·다자</span>'
        f'<span class="kf-ua-total" title="KPI 미배분·다자 합계: 진한 초록 항목(그외 다수국가 + 아시아 지역)">'
        f'{styles.usd(unalloc_amt)} · {styles.pct(unalloc_amt, src_total)}</span></div>'
        f'<div class="kf-ua-grid">{"".join(items)}</div>'
        f'</div>'
    )


def _continent_breakdown(cont: pd.Series, total: float, df_view: pd.DataFrame) -> None:
    """대륙별 분포: 이름·분류 수 / 금액·비중 / 얇은 막대(최대값 기준)의 바 리스트."""
    if cont.empty or not total:
        st.info("표시할 대륙 분포가 없습니다.")
        return
    n_cls = df_view.groupby("continent")["recipient_code"].nunique()
    mx = float(cont.max()) or 1.0
    rows = []
    for code, amt in cont.items():
        color = UNALLOC_COLOR if code == "UNALLOC" else COUNTRY_COLOR
        label = CONTINENT_LABELS.get(code, code)
        unit = "개 분류" if code == "UNALLOC" else "개국"
        rows.append(
            f'<div class="kf-barlist-row" title="{styles.esc(label)} {styles.usd(amt)} ({amt / total * 100:.1f}%)">'
            f'<div class="kf-barlist-head"><span class="kf-barlist-name">{styles.esc(label)}'
            f'<span class="kf-barlist-meta">{int(n_cls.get(code, 0))}{unit}</span></span>'
            f'<span class="kf-barlist-val">{styles.usd(amt)}<span class="kf-barlist-pct">{amt / total * 100:.1f}%</span></span></div>'
            f'<div class="kf-barlist-track"><div style="width:{amt / mx * 100:.1f}%;background:{color}"></div></div></div>'
        )
    legend = (f'<div class="kf-legend"><span><i style="background:{COUNTRY_COLOR}"></i>대륙(개별 수원국)</span>'
              f'<span><i style="background:{UNALLOC_COLOR}"></i>미배분·광역</span>'
              f'<span style="margin-left:auto">막대 길이: 최대 항목 대비</span></div>')
    st.markdown(f'<div class="kf-barlist">{"".join(rows)}</div>{legend}', unsafe_allow_html=True)


def _ranking_chart(shown: pd.DataFrame, selected: str) -> go.Figure:
    """수원국 순위 바 리스트: 각 행 위에 '순위 수원국'(좌)과 '금액 · 비중 · 건수'(우), 아래 얇은 막대.

    배경 트랙과 값 막대 모두 customdata(국가 코드)를 가져 어느 쪽을 클릭해도 선택된다.
    """
    n = len(shown)
    amt = shown["약정액"].clip(lower=0)
    xmax = float(amt.max()) or 1.0
    ys = list(range(n))
    colors = [SELECTED_COLOR if c == selected else (UNALLOC_COLOR if u else COUNTRY_COLOR)
              for c, u in zip(shown["recipient_code"], shown["미배분"])]
    hover = [f"{r} {s} · ${a:,.2f}M · {p:.1f}% · {k}건"
             for r, s, a, p, k in zip(shown["순위"], shown["수원국"], amt, shown["비중(%)"], shown["건수"])]
    common = dict(orientation="h", y=ys, width=0.26, customdata=shown[["recipient_code"]].values,
                  hovertext=hover, hovertemplate="%{hovertext}<extra></extra>",
                  selected=dict(marker=dict(opacity=1)), unselected=dict(marker=dict(opacity=1)))
    fig = go.Figure()
    fig.add_bar(x=[xmax] * n, marker=dict(color=styles.SURFACE_LOW, cornerradius=4), **common)
    fig.add_bar(x=amt, marker=dict(color=colors, cornerradius=4), **common)
    for y, (_, r) in zip(ys, shown.iterrows()):
        is_sel = r["recipient_code"] == selected
        fig.add_annotation(x=0, y=y - 0.2, xanchor="left", yanchor="bottom", showarrow=False, align="left",
                           text=(f"<span style='color:{styles.OUTLINE}'>{int(r['순위'])}</span>  "
                                 f"<b>{styles.esc(r['수원국'])}</b>"),
                           font=dict(size=13, color=SELECTED_TEXT if is_sel else styles.ON_SURFACE))
        fig.add_annotation(x=xmax, y=y - 0.2, xanchor="right", yanchor="bottom", showarrow=False, align="right",
                           text=(f"<b>${r['약정액']:,.2f}M</b>  "
                                 f"<span style='color:{styles.ON_SURFACE_VARIANT}'>{r['비중(%)']:.1f}% · {int(r['건수'])}건</span>"),
                           font=dict(size=12, color=styles.ON_SURFACE, family=styles.FONT_BODY_PLOTLY))
    styles.plotly_layout(fig, height=46 * n + 16)
    fig.update_layout(barmode="overlay", showlegend=False, bargap=0, margin=dict(l=2, r=2, t=14, b=2),
                      xaxis=dict(visible=False, range=[0, xmax], fixedrange=True),
                      yaxis=dict(visible=False, range=[n - 0.6, -0.65], fixedrange=True),
                      clickmode="event+select", dragmode=False,
                      hoverlabel=dict(bgcolor="#FFFFFF", bordercolor=styles.OUTLINE_VARIANT,
                                      font=dict(color=styles.ON_SURFACE, size=12)))
    return fig


def _drilldown_card(data: dict, code: str, source: str, kfs_total: float, crs_total: float) -> None:
    kfs, crs = data["kfs"], data["crs"]
    k = kfs[kfs["recipient_code"] == code]
    c = crs[crs["recipient_code"] == code]
    ref = k if len(k) else c
    if ref.empty:
        st.info("선택된 수원국 데이터가 없습니다.")
        return
    name_ko, name_en = ref["recipient_ko"].iloc[0], ref["recipient_en"].iloc[0]
    region = k["region_raw"].iloc[0] if len(k) else f"{ref['continent_ko'].iloc[0]} > {c['region_raw'].iloc[0]}"
    k_amt, c_amt = float(k["commitment_usd_m"].sum()), float(c["obs_value"].sum())
    unalloc = bool(ref["is_unallocated"].iloc[0])
    # 개별국 순위(현재 출처 기준)
    src = kfs.rename(columns={"commitment_usd_m": "amount"}) if source == "KFS" else crs.rename(columns={"obs_value": "amount"})
    indiv = src[~src["is_unallocated"]].groupby("recipient_code")["amount"].sum().sort_values(ascending=False)
    rank_txt = "미배분·광역 분류" if unalloc else (f"개별국 {list(indiv.index).index(code) + 1}위" if code in indiv.index else "해당 출처 실적 없음")
    share = styles.pct(k_amt, kfs_total) if source == "KFS" else styles.pct(c_amt, crs_total)
    mx = max(k_amt, c_amt) or 1
    top_k = k.sort_values("commitment_usd_m", ascending=False)["title_ko"].head(1).tolist()
    note = top_k[0] if top_k else (c.sort_values("obs_value", ascending=False)["title"].head(1).tolist() or ["-"])[0]

    with st.container(border=True):
        st.markdown(
            f"""<div style="display:flex;justify-content:space-between;gap:8px">
  <div><div class="kf-label" style="color:{styles.SECONDARY};font-weight:600">선택된 수원국</div>
  <div style="font-size:18px;font-weight:700">{styles.esc(name_ko)} <span style="font-size:13px;font-weight:500;color:{styles.ON_SURFACE_VARIANT}">({styles.esc(name_en)})</span></div>
  <div class="kf-label">{styles.esc(region)} · {rank_txt}</div></div>
  <div>{styles.badge(share, 'info')}</div>
</div>
<div style="border-top:1px solid {styles.OUTLINE_VARIANT};border-bottom:1px solid {styles.OUTLINE_VARIANT};margin:12px 0;padding:10px 0;display:flex;flex-direction:column;gap:10px">
  <div><div style="display:flex;justify-content:space-between"><span class="kf-label">산림청 사업목록</span>
    <span><span class="tnum" style="font-weight:600">{styles.usd(k_amt)}</span> <span class="tnum kf-label" style="color:{styles.PRIMARY}">{len(k)}건 · {styles.pct(k_amt, kfs_total)}</span></span></div>
    <div class="kf-bar"><div style="width:{k_amt / mx * 100:.1f}%;background:{styles.PRIMARY}"></div></div></div>
  <div><div style="display:flex;justify-content:space-between"><span class="kf-label">OECD CRS 전체</span>
    <span><span class="tnum" style="font-weight:600;color:{styles.SECONDARY}">{styles.usd(c_amt)}</span> <span class="tnum kf-label">{len(c)}건 · {styles.pct(c_amt, crs_total)}</span></span></div>
    <div class="kf-bar"><div style="width:{c_amt / mx * 100:.1f}%;background:{styles.CRS_COLOR}"></div></div></div>
</div>
<div class="kf-label">최대 사업: {styles.esc(note)}</div>""",
            unsafe_allow_html=True,
        )
        st.button("연도별 추이 보기 →", key="v1_goto_trends", width="stretch",
                  help="View 2(연도별·마커 추이)로 이동해 이 수원국을 선택합니다.",
                  on_click=_goto_trends, args=(code,))


def _goto_trends(code: str) -> None:
    # 콜백은 위젯 생성 전에 실행되므로 탭 상태를 안전하게 바꿀 수 있다.
    st.session_state["v2_country"] = code
    st.session_state["active_tab"] = "연도별·마커 추이"


def _summary_text(source, rank, view_total, src_total, unalloc_amt, cont, continent, include_unalloc) -> str:
    lines = [
        f"[K-Forest ODA · 수원국·대륙 탐색] 출처: {SOURCES[source]}",
        f"- 필터: 대륙={CONTINENT_CHIPS[continent]}, 미배분·다자 {'포함' if include_unalloc else '제외(개별 수원국만)'}",
        f"- 총 약정액 {styles.usd(view_total)} (출처 전체 {styles.usd(src_total)})",
        f"- 미배분·다자(그외 다수+아시아 미배분) {styles.usd(unalloc_amt)} · {styles.pct(unalloc_amt, src_total)}",
    ]
    if len(cont):
        lines.append(f"- 최대 집중 대륙: {CONTINENT_LABELS.get(cont.index[0])} {styles.pct(cont.iloc[0], view_total)} ({styles.usd(cont.iloc[0])})")
    top = rank.head(5)
    if len(top):
        lines.append("- 상위 수원국: " + ", ".join(f"{r['수원국']} {styles.usd(r['약정액'])}" for _, r in top.iterrows()))
    else:
        lines.append("- 조건에 맞는 수원국 없음")
    return "\n".join(lines)
