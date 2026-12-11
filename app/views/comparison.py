"""View 3 CRS vs 산림청 교차 비교 (FR-06)."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app import styles
from app.data_loader import RIO_COLUMNS
from app.views import ViewExport
from app.views.trends import gap_components

PERIODS = {"ALL": "전체 구간 (산림청 2010–2025 · CRS 2006–2024)", "COMMON": "공통 구간 2010–2024"}
ITEM_FILTERS = {"ALL": "전체 항목", "UNALLOC": "미배분·다자 항목만", "COUNTRY": "개별 수원국만"}
CHART_YEARS = range(2010, 2025)


def apply_period(kfs: pd.DataFrame, crs: pd.DataFrame, period: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    if period == "COMMON":
        return kfs[kfs["year"].between(2010, 2024)], crs[crs["year"].between(2010, 2024)]
    return kfs, crs


def comparison_table(kfs: pd.DataFrame, crs: pd.DataFrame) -> pd.DataFrame:
    k = kfs.groupby("recipient_code").agg(산림청=("commitment_usd_m", "sum"), 산림청건수=("commitment_usd_m", "size"))
    c = crs.groupby("recipient_code").agg(CRS=("obs_value", "sum"), CRS건수=("obs_value", "size"))
    t = k.join(c, how="outer").fillna(0.0)
    meta = (pd.concat([kfs[["recipient_code", "recipient_ko", "is_unallocated", "continent_ko"]],
                       crs[["recipient_code", "recipient_ko", "is_unallocated", "continent_ko"]]])
            .drop_duplicates("recipient_code").set_index("recipient_code"))
    t = t.join(meta)
    t["차이(KFS-CRS)"] = t["산림청"] - t["CRS"]
    t["KFS/CRS(%)"] = [round(a / b * 100, 1) if b else None for a, b in zip(t["산림청"], t["CRS"])]
    t["구분"] = t["is_unallocated"].map({True: "미배분·다자", False: "개별 수원국"})
    backgrounds = []
    for code in t.index:
        parts = gap_components(kfs[kfs["recipient_code"] == code], crs[crs["recipient_code"] == code])
        parts.sort(key=lambda x: -x[1])
        if parts:
            backgrounds.append(" · ".join(f"{n} {styles.usd(v)}" for n, v in parts[:2]))
        elif abs(t.loc[code, "차이(KFS-CRS)"]) < 0.05:
            backgrounds.append("근소 차이(불변가격 환산)")
        else:
            backgrounds.append("연차 집계·불변가격 기준 차이")
    t["격차 주요 배경"] = backgrounds
    t["산림청건수"] = t["산림청건수"].astype(int)
    t["CRS건수"] = t["CRS건수"].astype(int)
    t = t.reset_index().rename(columns={"recipient_ko": "수원국·분류"})
    t["_order"] = t[["산림청", "CRS"]].max(axis=1)
    t = t.sort_values("_order", ascending=False, ignore_index=True)
    return t[["수원국·분류", "구분", "산림청", "산림청건수", "CRS", "CRS건수", "차이(KFS-CRS)", "KFS/CRS(%)", "격차 주요 배경", "is_unallocated"]]


def render(data: dict):
    kfs_all, crs_all = data["kfs"], data["crs"]

    head_l, head_r = st.columns([3, 2], vertical_alignment="bottom")
    with head_l:
        styles.page_title("CRS vs 산림청 데이터셋 교차 비교",
                          "OECD CRS(2006–2024)와 산림청 목록(2010–2025) 간 연도·수원국·미배분 비중 격차를 대조합니다.")
    with head_r:
        period = st.segmented_control("비교 구간", list(PERIODS), format_func=PERIODS.get, default="ALL",
                                      required=True, key="v3_period", label_visibility="collapsed") or "ALL"
    item = st.pills("항목 필터", list(ITEM_FILTERS), format_func=ITEM_FILTERS.get, default="ALL",
                    required=True, key="v3_item", label_visibility="collapsed") or "ALL"

    kfs, crs = apply_period(kfs_all, crs_all, period)
    kt, ct = float(kfs["commitment_usd_m"].sum()), float(crs["obs_value"].sum())
    k_un = styles.ratio(float(kfs.loc[kfs["kpi_unalloc"], "commitment_usd_m"].sum()), kt) * 100
    c_un = styles.ratio(float(crs.loc[crs["kpi_unalloc"], "obs_value"].sum()), ct) * 100
    pp = round(k_un, 1) - round(c_un, 1)  # 화면 표시값(소수 1자리) 간 차이와 일치시키기 위함

    # ---------------- KPI ----------------
    styles.kpi_strip([
        styles.kpi_card("산림청 사업목록 합계", styles.usd(kt), f"{len(kfs)}건",
                        f"{int(kfs['year'].min())}–{int(kfs['year'].max())} · 당해 명목 USD", styles.ratio(kt, max(kt, ct)) * 100),
        styles.kpi_card("OECD CRS 전체 합계", styles.usd(ct), f"{len(crs)}건",
                        f"{int(crs['year'].min())}–{int(crs['year'].max())} · 2024 불변가격", styles.ratio(ct, max(kt, ct)) * 100,
                        color=styles.CRS_COLOR),
        styles.kpi_card("산림청 비중 (CRS 대비)", styles.pct(kt, ct), f"{'-' if kt < ct else '+'}${abs(kt - ct):,.2f}M",
                        "산림청 − CRS 금액 차", styles.ratio(kt, ct) * 100, count_color=styles.ACCENT_TEXT),
        styles.kpi_card("미배분·다자 비중 차이", f"{pp:+.1f}%p", "", f"{k_un:.1f}% vs {c_un:.1f}% (산림청 vs CRS)",
                        k_un, help_text=f"정확값 {k_un - c_un:+.2f}%p · 그외 다수 + 아시아 미배분 기준"),
    ])
    st.write("")

    table = comparison_table(kfs, crs)
    if item == "UNALLOC":
        table = table[table["is_unallocated"]]
    elif item == "COUNTRY":
        table = table[~table["is_unallocated"]]
    table = table.drop(columns=["is_unallocated"]).reset_index(drop=True)

    left, right = st.columns([8, 4], gap="medium")
    with left:
        with st.container(border=True):
            st.markdown("<h3 style='font-size:17px;margin:0'>연도별 약정액 교차 추이 (2010–2024)</h3>"
                        f"<div class='kf-label'>USD 백만 · 두 출처 공통 수집 기간 · <span style='color:{styles.ACCENT}'>■</span> 최고치 연도</div>",
                        unsafe_allow_html=True)
            ky = kfs_all.groupby("year")["commitment_usd_m"].sum().reindex(list(CHART_YEARS), fill_value=0.0)
            cy = crs_all.groupby("year")["obs_value"].sum().reindex(list(CHART_YEARS), fill_value=0.0)
            st.plotly_chart(_grouped_chart(ky, cy), config={"displayModeBar": False}, key="v3_chart")
            peak = int((ky + cy).idxmax())
            note = f"최고치: {peak}년 산림청 {styles.usd(ky[peak])} vs CRS {styles.usd(cy[peak])}"
            if period == "ALL":
                pre = float(crs_all.loc[crs_all["year"] < 2010, "obs_value"].sum())
                post = float(kfs_all.loc[kfs_all["year"] > 2024, "commitment_usd_m"].sum())
                note += f" · 차트 밖 금액(전체 구간 KPI에는 포함): CRS 2006–2009 {styles.usd(pre)}, 산림청 2025 {styles.usd(post)}"
            st.caption(note)

        with st.container(border=True):
            st.markdown("<h3 style='font-size:17px;margin:0'>수원국·미배분 기준 데이터셋 대조표</h3>"
                        f"<div class='kf-label'>{PERIODS[period]} · {ITEM_FILTERS[item]} · {len(table)}개 분류 · "
                        "차이 = 산림청 − CRS (음수: CRS가 큼)</div>", unsafe_allow_html=True)
            if table.empty:
                st.info("조건에 맞는 항목이 없습니다. 항목 필터를 '전체 항목'으로 바꿔 보세요.")
            else:
                st.dataframe(
                    table.style.map(_gap_style, subset=["차이(KFS-CRS)"]).format(
                        {"산림청": "${:,.2f}M", "CRS": "${:,.2f}M", "차이(KFS-CRS)": "{:+,.2f}", "KFS/CRS(%)": "{:.1f}%"}, na_rep="-"),
                    hide_index=True, width="stretch", key="v3_table", height=min(38 * (len(table) + 1) + 4, 520),
                )
                st.caption(f"합계: 산림청 {styles.usd(table['산림청'].sum())} · CRS {styles.usd(table['CRS'].sum())} · "
                           f"차이 {table['차이(KFS-CRS)'].sum():+,.2f}M")

    with right:
        pre = float(crs.loc[crs["year"] < 2010, "obs_value"].sum())
        post = float(kfs.loc[kfs["year"] > 2024, "commitment_usd_m"].sum())
        other = crs[crs["agency_group"].isin(["KOICA", "외교부"])]
        nonf = kfs[~kfs["is_forestry_sector"]]
        guide = [
            ("📅", "수집 기간 차이", f"CRS {crs['year'].min()}–{crs['year'].max()} vs 산림청 {kfs['year'].min()}–{kfs['year'].max()}"
                                 + (f" · CRS 2006–09 {styles.usd(pre)}, 산림청 2025 {styles.usd(post)}" if pre or post else "")),
            ("🏛", "소관 기관 범위", f"CRS는 KOICA·외교부 {len(other)}건 {styles.usd(float(other['obs_value'].sum()))} 포함"),
            ("🌐", "미배분·다자 분류", f"산림청 {k_un:.1f}% vs CRS {c_un:.1f}%"),
            ("🏷", "목적코드 범위", f"CRS 원천은 312xx만 추출 · 산림청 비-312xx {len(nonf)}건 {styles.usd(float(nonf['commitment_usd_m'].sum()))}"),
            ("💱", "가격 기준", "CRS 2024 불변가격 vs 산림청 당해 명목 USD"),
        ]
        with st.container(border=True):
            st.markdown(
                f"<div class='kf-label' style='color:{styles.SECONDARY};font-weight:600'>보고서 작성 시 유의사항</div>"
                "<div style='font-size:17px;font-weight:700;margin-bottom:8px'>두 자료 간 수치 차이 원인</div>"
                + "".join(f"<div style='background:{styles.SURFACE_LOW};border-radius:6px;padding:8px 10px;margin:6px 0'>"
                          f"<div style='font-size:13px;font-weight:600'>{i} {styles.esc(t)}</div>"
                          f"<div class='kf-label tnum'>{styles.esc(d)}</div></div>" for i, t, d in guide),
                unsafe_allow_html=True,
            )

        with st.container(border=True):
            st.markdown("<h3 style='font-size:15px;margin:0'>리오마커 주목표(1차) 비중 비교</h3>"
                        f"<div class='kf-label'>약정액 기준 주요(1차) 목적 비중 · <span style='color:{styles.PRIMARY}'>■</span> 산림청 "
                        f"<span style='color:{styles.CRS_COLOR}'>■</span> CRS</div>", unsafe_allow_html=True)
            rio = rio_primary_shares(kfs, crs)
            html = ""
            for label, kp, cp in rio:
                html += (f"<div style='margin:10px 0 4px'><div style='display:flex;justify-content:space-between'>"
                         f"<span style='font-size:13px'>{label}</span><span class='tnum kf-label'>{kp:.1f}% vs {cp:.1f}%</span></div>"
                         f"<div class='kf-bar' style='height:8px;margin-top:4px'><div style='width:{kp:.1f}%;background:{styles.PRIMARY}'></div></div>"
                         f"<div class='kf-bar' style='height:8px;margin-top:3px'><div style='width:{cp:.1f}%;background:{styles.CRS_COLOR}'></div></div></div>")
            st.markdown(html, unsafe_allow_html=True)
            st.caption("산식: 산림청 '주요(1차적) 목적' 약정액 ÷ 산림청 전체, CRS 마커값 2 OBS_VALUE ÷ CRS 전체 (현재 비교 구간 기준)")

    out = table.copy()
    out.insert(0, "비교 구간", PERIODS[period])
    out.insert(1, "항목 필터", ITEM_FILTERS[item])
    summary = "\n".join([
        f"[K-Forest ODA · CRS vs 산림청 비교] 구간: {PERIODS[period]} / 항목: {ITEM_FILTERS[item]}",
        f"- 총액: 산림청 {styles.usd(kt)}({len(kfs)}건) vs CRS {styles.usd(ct)}({len(crs)}건) → 산림청 비중 {styles.pct(kt, ct)}, 차이 {kt - ct:+,.2f}M",
        f"- 미배분·다자 비중: 산림청 {k_un:.1f}% vs CRS {c_un:.1f}% ({pp:+.1f}%p)",
        f"- 대조표({len(table)}개 분류) 합계: 산림청 {styles.usd(table['산림청'].sum())} vs CRS {styles.usd(table['CRS'].sum())}",
        "- 격차 사유: " + "; ".join(f"{t}({d})" for _, t, d in guide),
        "- 리오마커 1차 비중: " + ", ".join(f"{label} {kp:.1f}% vs {cp:.1f}%" for label, kp, cp in rio),
    ])
    return ViewExport(df=out, filename=f"view3_CRS산림청대조표_{period}_{item}.csv", summary=summary,
                      label="CRS-산림청 대조표")


def rio_primary_shares(kfs: pd.DataFrame, crs: pd.DataFrame) -> list[tuple[str, float, float]]:
    kt, ct = float(kfs["commitment_usd_m"].sum()), float(crs["obs_value"].sum())
    rows = []
    for col, (_k, _c, label) in RIO_COLUMNS.items():
        kp = styles.ratio(float(kfs.loc[kfs[col] == 2, "commitment_usd_m"].sum()), kt) * 100
        cp = styles.ratio(float(crs.loc[crs[col] == 2, "obs_value"].sum()), ct) * 100
        rows.append((label, kp, cp))
    order = {"사막화 방지": 0, "기후변화 완화": 1, "기후변화 적응": 2, "생물다양성": 3}
    return sorted(rows, key=lambda r: order.get(r[0], 9))


def _gap_style(v) -> str:
    if v is None or pd.isna(v):
        return ""
    if v < -1:
        return "background-color:#FDECEC;color:#B3261E"
    if v > 1:
        return f"background-color:#F1F7DC;color:{styles.ACCENT_TEXT}"
    return f"color:{styles.ON_SURFACE_VARIANT}"


def _grouped_chart(ky: pd.Series, cy: pd.Series) -> go.Figure:
    peak = int((ky + cy).idxmax())
    fig = go.Figure()
    fig.add_bar(x=ky.index, y=ky.values, name="산림청", marker_color=[styles.ACCENT if y == peak else styles.KFS_COLOR for y in ky.index],
                hovertemplate="%{x}년 산림청 $%{y:,.2f}M<extra></extra>")
    fig.add_bar(x=cy.index, y=cy.values, name="OECD CRS", marker_color=["#C9DE7A" if y == peak else styles.CRS_COLOR for y in cy.index],
                hovertemplate="%{x}년 CRS $%{y:,.2f}M<extra></extra>")
    fig.add_annotation(x=peak, y=float(max(ky[peak], cy[peak])), text=f"{peak}년 ${ky[peak]:,.2f}M vs ${cy[peak]:,.2f}M",
                       showarrow=True, arrowhead=2, ay=-28, arrowcolor=styles.BRAND_GRAY,
                       font=dict(color=styles.ACCENT_TEXT, size=12))
    styles.plotly_layout(fig, height=340)
    fig.update_layout(barmode="group", xaxis=dict(dtick=1, tickformat="d"),
                      yaxis=dict(title="USD 백만", gridcolor=styles.SURFACE, rangemode="tozero"))
    return fig
