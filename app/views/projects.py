"""View 4 사업 목록 조회·교차 검증 (FR-07). Master 영역(T-09) + Detail 영역(T-10)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from app import styles
from app.matcher import STATUS_CANDIDATE, STATUS_FULL, STATUS_UNMATCHED
from app.views import ViewExport

STATUS_FILTERS = {"ALL": "전체", "FULL": "완전 일치", "CANDIDATE": "후보 일치", "UNMATCHED": "미매칭", "DUP": "중복 의심"}
STATUS_ICON = {STATUS_FULL: "🟢", STATUS_CANDIDATE: "🟠", STATUS_UNMATCHED: "🔴"}
SECTOR_GROUPS = {"312xx": "312xx 임업", "99810": "99810 비특정분야", "41010": "41010 환경정책"}
FILTER_KEYS = ["v4_years", "v4_countries", "v4_sectors", "v4_status", "v4_keyword"]
SEARCH_COLS = ["project_id", "title_ko", "title_en", "recipient_ko", "recipient_en", "agency_name", "description", "match_detail", "dup_reason"]


def filter_projects(kfs: pd.DataFrame, years=None, countries=None, sectors=None, status: str = "ALL", keyword: str = "") -> pd.DataFrame:
    df = kfs
    if years:
        df = df[df["year"].isin(years)]
    if countries:
        df = df[df["recipient_ko"].isin(countries)]
    if sectors:
        groups = df["sector_code"].map(lambda c: "312xx" if str(c).startswith("312") else str(c))
        df = df[groups.isin(sectors)]
    if status == "FULL":
        df = df[df["match_status"] == STATUS_FULL]
    elif status == "CANDIDATE":
        df = df[df["match_status"] == STATUS_CANDIDATE]
    elif status == "UNMATCHED":
        df = df[df["match_status"] == STATUS_UNMATCHED]
    elif status == "DUP":
        df = df[df["dup_flag"]]
    kw = (keyword or "").strip().lower()
    if kw:
        hay = df[SEARCH_COLS].astype(str).agg(" ".join, axis=1).str.lower() + " " + df["crs_id"].astype(str)
        df = df[hay.str.contains(kw, regex=False)]
    return df


def master_table(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "상태": [f"{STATUS_ICON.get(s, '')} {s}" for s in df["match_status"]],
        "판정 상세": df["match_detail"].values,
        "중복 의심": [b if b else "" for b in df["dup_badges"]],
        "사업번호": df["project_id"].values,
        "보고년도": df["year"].values,
        "수원국": df["recipient_ko"].values,
        "사업명": df["title_ko"].values,
        "분야코드": df["sector_code"].values,
        "사업구분": df["project_type"].str.replace(" 사업", "", regex=False).values,
        "약정액": df["commitment_usd_m"].round(4).values,
        "지출액": df["disbursement_usd_m"].round(4).values,
        "CRS번호": df["crs_id"].astype("string").fillna("-").values,
        "연결 OECD_ID": df["matched_oecd_id"].astype("string").fillna("-").values,
        "row_no": df["row_no"].values,
    })


def _reset_filters() -> None:
    for k in FILTER_KEYS:
        st.session_state.pop(k, None)
    st.session_state["v4_status"] = "ALL"
    st.session_state.pop("v4_selected", None)


def render(data: dict):
    kfs = data["kfs"]
    styles.page_title("사업 목록 조회 · 교차 검증",
                      "산림청 사업목록 285건 기준 OECD CRS 매칭(완전·후보·미매칭)과 중복 의심 여부를 검증합니다.")

    # ---------------- 필터 ----------------
    with st.container(border=True):
        f1, f2, f3, f4 = st.columns([1.2, 1.6, 1.2, 2.2])
        years = f1.multiselect("보고년도", sorted(kfs["year"].unique()), key="v4_years", placeholder="전체 연도")
        country_order = kfs.groupby("recipient_ko")["commitment_usd_m"].sum().sort_values(ascending=False).index.tolist()
        countries = f2.multiselect("수원국", country_order, key="v4_countries", placeholder="전체 수원국")
        sectors = f3.multiselect("사업분야코드", list(SECTOR_GROUPS), format_func=SECTOR_GROUPS.get, key="v4_sectors",
                                 placeholder="전체 분야")
        keyword = f4.text_input("키워드 검색", key="v4_keyword", placeholder="사업번호·CRS번호·사업명·기관·사유 검색")
        s1, s2 = st.columns([5, 1], vertical_alignment="bottom")
        status = s1.segmented_control("매칭 상태", list(STATUS_FILTERS), format_func=STATUS_FILTERS.get, default="ALL",
                                      required=True, key="v4_status") or "ALL"
        s2.button("필터 초기화", on_click=_reset_filters, width="stretch", key="v4_reset")

    base = filter_projects(kfs, years, countries, sectors, "ALL", keyword)   # 상태 필터 전(요약 배지용)
    df = filter_projects(kfs, years, countries, sectors, status, keyword)

    # ---------------- 검증 요약 배지 ----------------
    n_full = int((base["match_status"] == STATUS_FULL).sum())
    n_cand = int((base["match_status"] == STATUS_CANDIDATE).sum())
    n_un = int((base["match_status"] == STATUS_UNMATCHED).sum())
    n_dup = int(base["dup_flag"].sum())
    reasons = base.loc[base["match_status"] == STATUS_UNMATCHED, "unmatched_reason"].value_counts()
    badges = (styles.badge(f"조회 {len(df):,}건 / 조건 내 {len(base):,}건", "info")
              + styles.badge(f"🟢 완전 일치 {n_full}", "full") + styles.badge(f"🟠 후보 일치 {n_cand}", "candidate")
              + styles.badge(f"🔴 미매칭 {n_un}", "unmatched") + styles.badge(f"🟣 중복 의심 {n_dup}", "dup")
              + "".join(styles.badge(f"{r} {n}", "muted") for r, n in reasons.items()))
    rate = styles.pct(n_full + n_cand, len(base))
    st.markdown(f"<div style='margin:6px 0 4px'>{badges}</div>"
                f"<div class='kf-label'>CRS 연결률(완전+후보) {rate} · 약정액 {styles.usd(float(df['commitment_usd_m'].sum()))} · "
                f"지출액 {styles.usd(float(df['disbursement_usd_m'].sum()))}</div>", unsafe_allow_html=True)

    # ---------------- 목록 ----------------
    table = master_table(df)
    # 필터 조합별로 위젯 키를 달리해, 필터가 바뀌면 이전 행 선택(행 인덱스)이 다른 사업을 가리키지 않게 한다.
    table_key = "v4_table_" + str(abs(hash((tuple(years), tuple(countries), tuple(sectors), status, keyword))))
    if df.empty:
        st.markdown(
            f"<div class='kf-card' style='text-align:center;padding:36px'>"
            f"<div style='font-size:28px'>🔍</div><div style='font-size:16px;font-weight:700;margin-top:6px'>조건에 맞는 사업이 없습니다</div>"
            f"<div class='kf-label' style='margin-top:4px'>검색어나 필터 조합을 확인하거나 아래 버튼으로 필터를 초기화하세요.</div></div>",
            unsafe_allow_html=True,
        )
        st.button("필터 초기화하고 전체 보기", on_click=_reset_filters, key="v4_reset_empty", type="primary")
        st.session_state.pop("v4_selected", None)
    else:
        st.dataframe(
            table.drop(columns=["row_no"]), hide_index=True, width="stretch", key=table_key,
            on_select="rerun", selection_mode="single-row", height=min(36 * (len(table) + 1) + 4, 460),
            column_config={
                "상태": st.column_config.TextColumn(width="small"),
                "판정 상세": st.column_config.TextColumn(width="medium"),
                "사업명": st.column_config.TextColumn(width="large"),
                "약정액": st.column_config.NumberColumn("약정액", format="$%.2fM"),
                "지출액": st.column_config.NumberColumn("지출액", format="$%.2fM"),
                "보고년도": st.column_config.NumberColumn(format="%d"),
                "분야코드": st.column_config.NumberColumn(format="%d"),
            },
        )
        sel = st.session_state.get(table_key, {})
        rows = (sel.get("selection", {}) if isinstance(sel, dict) else getattr(sel, "selection", {})).get("rows", [])
        if rows and rows[0] < len(table):
            st.session_state["v4_selected"] = int(table.iloc[rows[0]]["row_no"])
        st.caption("행을 클릭하면 아래 상세 패널에 사업 정보와 CRS 원천 코드 대조가 표시됩니다.")

    render_detail(data, st.session_state.get("v4_selected"), df)

    out = table.drop(columns=["row_no"]).copy()
    out["상태"] = df["match_status"].values if len(df) else out["상태"]
    out["미매칭 사유"] = df["unmatched_reason"].values if len(df) else []
    out["중복 근거"] = df["dup_reason"].values if len(df) else []
    flt = (f"연도={','.join(map(str, years)) or '전체'}, 수원국={','.join(countries) or '전체'}, "
           f"분야={','.join(sectors) or '전체'}, 상태={STATUS_FILTERS[status]}, 키워드='{keyword}'")
    summary = "\n".join([
        f"[K-Forest ODA · 사업 목록 교차 검증] 필터: {flt}",
        f"- 조회 {len(df)}건 (조건 내 {len(base)}건): 완전 일치 {n_full}, 후보 일치 {n_cand}, 미매칭 {n_un}, 중복 의심 {n_dup}",
        "- 미매칭 사유: " + (", ".join(f"{r} {n}건" for r, n in reasons.items()) or "없음"),
        f"- 약정액 {styles.usd(float(df['commitment_usd_m'].sum()))}, 지출액 {styles.usd(float(df['disbursement_usd_m'].sum()))}",
        "- 판단 기준: 1순위 CRS번호=OECD_ID(수원국 일치), 2순위 수원국+연도±1+명칭≥0.65/금액±15%, "
        "미매칭은 목적코드 상이(비-312xx)·공표 시차(2025, 공표 연도 미등재 번호 제외)·CRS 미등재 의심으로 구분",
    ])
    return ViewExport(df=out, filename=f"view4_사업검증목록_{status}.csv", summary=summary, label="매칭/중복 검증 사업 목록")


# ---------------------------------------------------------------------------
# Detail 영역 (T-10, ui설계/4.html)
# ---------------------------------------------------------------------------
UNMATCHED_GUIDE = {
    "공표 시차": "OECD CRS 공표 데이터는 {crs_max}년까지만 수록되어 있어 {year}년 보고분은 아직 대조할 수 없습니다. 차기 CRS 공표 후 CRS번호 {crs_id}로 다시 대조하세요.",
    "목적코드 상이: 비-312xx": "사업분야코드 {sector}({sector_name})는 임업(312xx)이 아니어서, 312xx만 추출된 CRS 원천에는 포함되지 않습니다. 누락이 아니라 집계 범위 차이입니다.",
    "CRS 미등재 의심": "CRS번호 {crs_id}가 CRS 원천(OECD_ID)에 없고, 수원국·연도±1·명칭/금액 복합 규칙으로도 후보를 찾지 못했습니다. CRS 보고 누락 여부를 담당자가 확인해야 합니다.",
}
# CRS 최종연도 이후 보고분이지만 같은 CRS번호가 공표 연도에도 CRS에 없는 경우(공표 시차가 아님)
UNMATCHED_GUIDE_PRIOR_MISSING = ("{year}년 보고분은 CRS 공표 범위({crs_max}년) 밖이지만, 같은 CRS번호 {crs_id}로 보고된 공표 연도 사업도 "
                                 "CRS 원천(OECD_ID)에 없습니다. 공표 시차가 아니라 CRS 보고 누락이 의심되므로 담당자가 확인해야 합니다.")
FILTERED_OUT_MSG ="선택한 사업이 현재 필터 결과에 없습니다. 목록에서 다시 선택하세요."


def _period(start: str, end: str):
    try:
        s, e = int(str(start)[:4]), int(str(end)[:4])
        return s, e, e - s + 1
    except (ValueError, TypeError):
        return None


def _goto_country(code: str) -> None:
    st.session_state["v2_country"] = code
    st.session_state["active_tab"] = "연도별·마커 추이"


def crs_banner(r: pd.Series, crs: pd.DataFrame, crs_max: int) -> tuple[str, str, str]:
    """(종류, 제목, 본문). 종류: match / candidate / unmatched."""
    if pd.notna(r["matched_crs_row"]):
        c = crs.loc[crs["row_no"] == int(r["matched_crs_row"])].iloc[0]
        diff = r["amount_diff_pct"]
        diff_txt = f"차이 {diff:+.1f}%" if pd.notna(diff) else "당해 약정 없음(연차 연결)"
        body = (f"CRS {c['oecd_id']} · Sector {c['sector_code']} ({c['sector_name']}) · Modality {c['modality']} ({c['modality_name']}) · "
                f"Channel {c['channel']} ({c['channel_name']}) · 전달경로 {c['channel_delivery_name']} · 기관 {c['agency_group']} · "
                f"{c['year']}년 ${c['obs_value']:.3f}M ({c['base_per']} 불변가격) vs 산림청 ${r['commitment_usd_m']:.3f}M ({diff_txt}) · "
                f"MD_ID {c['md_id']} · 연결 레코드 {r['linked_crs_count']}건")
        kind = "match" if r["match_status"] == STATUS_FULL else "candidate"
        title = (f"OECD CRS 원천 코드 대조 결과 — {r['match_status']} ({r['match_detail']}, {r['match_method']})")
        if r["match_tag"]:
            title += f" · {r['match_tag']}"
        return kind, title, body
    reason = r["unmatched_reason"] or "CRS 미등재 의심"
    guide = UNMATCHED_GUIDE.get(reason, "연결된 CRS 레코드가 없습니다.")
    if reason == "CRS 미등재 의심" and r["year"] > crs_max:
        guide = UNMATCHED_GUIDE_PRIOR_MISSING
    body = guide.format(
        crs_max=crs_max, year=r["year"], crs_id=r["crs_id"], sector=r["sector_code"], sector_name=r["sector_name"])
    return "unmatched", f"연결된 CRS 레코드 없음 — 미매칭 사유: {r['match_detail'] or reason}", body


def render_detail(data: dict, row_no, filtered: pd.DataFrame) -> None:
    if row_no is None:
        return
    if filtered.empty or row_no not in set(filtered["row_no"]):
        st.caption(FILTERED_OUT_MSG)
        return
    kfs, crs = data["kfs"], data["crs"]
    r = kfs.loc[kfs["row_no"] == row_no].iloc[0]
    crs_max = int(crs["year"].max())
    data_max = int(kfs["year"].max())

    st.divider()
    # ---------------- 타이틀 바 ----------------
    type_short = r["project_type"].replace(" 사업", "").replace("(", " · ").replace(")", "")
    badges = (styles.badge(f"사업번호: {r['project_id']}", "muted") + styles.badge(f"CRS: {r['crs_id']}", "muted")
              + styles.badge(f"{r['year']}년 {type_short}", "full" if r["is_new_commitment"] else "info")
              + styles.badge(f"{STATUS_ICON.get(r['match_status'], '')} {r['match_status']}",
                             {STATUS_FULL: "full", STATUS_CANDIDATE: "candidate"}.get(r["match_status"], "unmatched"))
              + (styles.badge(f"🟣 {r['dup_badges']}", "dup") if r["dup_flag"] else ""))
    t_l, t_r = st.columns([3, 1.2], vertical_alignment="bottom")
    with t_l:
        st.markdown(f"<div>{badges}</div><div class='kf-title' style='font-size:22px'>{styles.esc(r['title_ko'])}</div>"
                    f"<div class='kf-subtitle'>{styles.esc(r['title_en'])}</div>", unsafe_allow_html=True)
    with t_r:
        b1, b2 = st.columns(2)
        show_crs = b1.toggle("CRS 코드 대조", key="v4_crs_toggle", help="연결된 OECD CRS 원천 레코드의 코드를 대조합니다.")
        with b2.popover("사업 개요서 복사", width="stretch"):
            st.code(_brief(r), language=None, wrap_lines=True)

    # ---------------- KPI ----------------
    commit, disb = float(r["commitment_usd_m"]), float(r["disbursement_usd_m"])
    untied, tied = float(r["untied_usd_m"]), float(r["tied_usd_m"])
    per = _period(r["start_date"], r["end_date"])
    if per:
        s, e, n = per
        elapsed = styles.ratio(min(max(data_max - s + 1, 0), n), n) * 100
    hist = kfs[kfs["crs_id"] == r["crs_id"]].sort_values("year")
    cum_commit = float(hist["commitment_usd_m"].sum())
    if commit:
        disb_sub, disb_bar = f"순지출액 {styles.usd(float(r['net_disbursement_usd_m']))} (회수 {styles.usd(float(r['recovery_usd_m']))})", disb / commit * 100
        disb_pct = styles.pct(disb, commit)
    else:
        disb_pct = "-"
        disb_sub = (f"당해 신규 약정 없음(기존약정 지출) · 누적 약정 {styles.usd(cum_commit)} 대비 {styles.pct(disb, cum_commit)}"
                    if cum_commit else "당해 약정 없음")
        disb_bar = styles.ratio(disb, cum_commit) * 100
    styles.kpi_strip([
        styles.kpi_card("총 약정액", styles.usd(commit), "무상원조" if "무상" in r["fund_type"] else r["fund_type"][:8],
                        f"약정일 {r['commit_date']} · {r['aid_type']}({r['aid_type_code']})", 100 if commit else 0),
        styles.kpi_card("당해 지출액 (집행률)", styles.usd(disb), disb_pct, disb_sub, disb_bar, color=styles.ACCENT,
                        count_color=styles.SECONDARY),
        styles.kpi_card("비구속성 비율", styles.pct(untied, commit), styles.usd(untied),
                        f"구속성 {styles.usd(tied)} ({styles.pct(tied, commit)})", styles.ratio(untied, commit) * 100),
        styles.kpi_card("사업 기간", f"{per[2]}개년" if per else "-", f"{per[0]}–{per[1]}" if per else "",
                        f"{r['start_date']} ~ {r['end_date']}" if per else "사업기간 미기재", elapsed if per else 0),
    ])

    # ---------------- CRS 코드 대조 배너 ----------------
    if show_crs:
        kind, title, body = crs_banner(r, crs, crs_max)
        color = {"match": styles.PRIMARY, "candidate": styles.WARNING, "unmatched": styles.ERROR}[kind]
        bg = {"match": "#E6F0F7", "candidate": "#FFF3E0", "unmatched": "#FFEBEE"}[kind]
        icon = {"match": "✅", "candidate": "⚠️", "unmatched": "⛔"}[kind]
        st.markdown(f"<div style='background:{bg};border:1px solid {color};border-left:6px solid {color};border-radius:6px;"
                    f"padding:12px 16px;margin:10px 0'><div style='font-weight:700;font-size:14px'>{icon} {styles.esc(title)}</div>"
                    f"<div class='tnum' style='font-size:13px;color:{styles.ON_SURFACE_VARIANT};margin-top:4px'>{styles.esc(body)}</div></div>",
                    unsafe_allow_html=True)
    st.write("")

    left, right = st.columns([8, 4], gap="medium")
    with left:
        with st.container(border=True):
            sched = (f"사업 추진 일정 ({per[2]}개년{' 분할지출' if '분할' in r['project_type'] else ''})" if per else "사업 추진 일정")
            tl = (f"<div style='background:{styles.SURFACE_LOW};border:1px solid {styles.OUTLINE_VARIANT};border-radius:6px;padding:10px 14px;margin:10px 0'>"
                  f"<div style='display:flex;justify-content:space-between'><span class='kf-label' style='color:{styles.ON_SURFACE}'>{sched}</span>"
                  f"<span class='tnum kf-label' style='color:{styles.PRIMARY}'>{r['start_date']} → {r['end_date']}</span></div>"
                  f"<div class='kf-bar' style='height:10px;margin-top:6px'><div style='width:{elapsed if per else 0:.0f}%;background:{styles.PRIMARY}'></div></div>"
                  f"<div class='kf-label' style='margin-top:4px'>{'진행 ' + format(elapsed, '.0f') + '% (데이터 기준연도 ' + str(data_max) + ')' if per else '사업기간 미기재'}</div></div>")
            cards = "".join(
                f"<div style='flex:1;background:{styles.SURFACE_LOW};border:1px solid {styles.OUTLINE_VARIANT};border-radius:6px;padding:10px 12px'>"
                f"<div class='kf-label'>{lbl}</div><div style='font-size:13px'>{styles.esc(val)}</div></div>"
                for lbl, val in [("양자/다자간 구분", r["bi_multi"]), ("원조유형 (코드)", f"{r['aid_type']} ({r['aid_type_code']})"),
                                 ("사업분야 (CRS 코드)", f"{r['sector_name']} ({r['sector_code']})")])
            st.markdown(f"<h3 style='font-size:17px;margin:0'>사업 개요 및 분류 정보</h3>"
                        f"<div style='font-size:13px;color:{styles.ON_SURFACE_VARIANT}'>{styles.esc(r['description'])}</div>{tl}"
                        f"<div style='display:flex;gap:10px'>{cards}</div>", unsafe_allow_html=True)

        with st.container(border=True):
            st.markdown("<h3 style='font-size:17px;margin:0'>재원 집행 및 구속성 내역</h3>"
                        "<div class='kf-label'>단위: USD 백만 · OECD DAC 보고 기준 · 해당 보고년도 행</div>", unsafe_allow_html=True)
            fin = pd.DataFrame([
                ("약정액", f"{r['commit_date']} 총 약정 금액", commit),
                ("지출액 / 순지출액", f"보고연도 기준 실제 집행액 (회수액 {styles.usd(float(r['recovery_usd_m']))}, 순지출 {styles.usd(float(r['net_disbursement_usd_m']), 3)})", disb),
                ("비구속성 금액", f"수원국·제3국 조달 허용 (전체 약정의 {styles.pct(untied, commit)})", untied),
                ("부분 비구속성 금액", "일부 국가 조달 허용", float(r["partially_untied_usd_m"])),
                ("구속성 금액", f"공여국 조달 조건 (전체 약정의 {styles.pct(tied, commit)})", tied),
            ], columns=["항목", "설명", "금액(USD M)"])
            st.dataframe(fin, hide_index=True, width="stretch", key="v4_fin",
                         column_config={"금액(USD M)": st.column_config.NumberColumn(format="$%.3fM")})
            if len(hist) > 1:
                st.markdown(f"<div class='kf-label' style='margin-top:6px'>동일 CRS번호({r['crs_id']}) 연차 이력 · {hist['split_status'].iloc[0]}</div>",
                            unsafe_allow_html=True)
                st.dataframe(pd.DataFrame({
                    "보고년도": hist["year"].values, "사업번호": hist["project_id"].values,
                    "사업구분": hist["project_type"].str.replace(" 사업", "", regex=False).values,
                    "약정액": hist["commitment_usd_m"].values, "지출액": hist["disbursement_usd_m"].values,
                    "매칭": hist["match_detail"].values,
                }), hide_index=True, width="stretch", key="v4_hist",
                    column_config={"약정액": st.column_config.NumberColumn(format="$%.3fM"),
                                   "지출액": st.column_config.NumberColumn(format="$%.3fM"),
                                   "보고년도": st.column_config.NumberColumn(format="%d")})

    with right:
        with st.container(border=True):
            st.markdown(
                f"<div class='kf-label' style='color:{styles.SECONDARY};font-weight:600'>수원국 및 실시기관</div>"
                f"<div style='font-size:17px;font-weight:700'>{styles.esc(r['agency_name'])}</div>"
                f"<div class='kf-label'>{styles.esc(r['agency_name_en'])} (기관코드 {styles.esc(r['agency_code'])})</div>"
                f"<div style='display:flex;gap:16px;border-top:1px solid {styles.OUTLINE_VARIANT};border-bottom:1px solid {styles.OUTLINE_VARIANT};margin:10px 0;padding:8px 0'>"
                f"<div><div class='kf-label'>자료제출기관</div><div style='font-size:13px'>{styles.esc(r['submitting_agency'])} (대한민국)</div></div>"
                f"<div><div class='kf-label'>수원국</div><div style='font-size:13px'>{styles.esc(r['recipient_ko'])} ({styles.esc(r['region_raw'])})</div></div></div>",
                unsafe_allow_html=True)
            st.button(f"{r['recipient_ko']} 전체 사업 보기 →", key="v4_goto_country", width="stretch",
                      on_click=_goto_country, args=(r["recipient_code"],))

        with st.container(border=True):
            sdg = r["sdgs"]
            st.markdown(f"<div style='display:flex;justify-content:space-between'><div><h3 style='font-size:15px;margin:0'>정책 마커 및 SDGs 연계</h3>"
                        f"<div class='kf-label'>OECD DAC Rio 마커 판정</div></div><div>{styles.badge('SDG ' + sdg if sdg != '미기재' else 'SDG 미기재', 'info')}</div></div>",
                        unsafe_allow_html=True)
            from app.data_loader import RIO_COLUMNS, RIO_LABELS
            rows = ""
            for col, (_k, _c, label) in RIO_COLUMNS.items():
                v = int(r[col])
                kind = "full" if v == 2 else "info" if v == 1 else "muted"
                rows += (f"<div style='display:flex;justify-content:space-between;align-items:center;padding:6px 0;border-bottom:1px solid {styles.OUTLINE_VARIANT}'>"
                         f"<span style='font-size:13px'>● {label}</span>{styles.badge(RIO_LABELS[v], kind)}</div>")
            st.markdown(rows, unsafe_allow_html=True)


def _brief(r: pd.Series) -> str:
    return "\n".join([
        f"[사업 개요서] {r['title_ko']}",
        f"- 영문명: {r['title_en']}",
        f"- 사업번호 {r['project_id']} / CRS번호 {r['crs_id']} / {r['year']}년 {r['project_type']}",
        f"- 수원국: {r['recipient_ko']} · 실시기관: {r['agency_name']} · 분야: {r['sector_name']}({r['sector_code']})",
        f"- 사업기간: {r['start_date']} ~ {r['end_date']}",
        f"- 약정 {styles.usd(float(r['commitment_usd_m']), 3)} / 지출 {styles.usd(float(r['disbursement_usd_m']), 3)} / "
        f"비구속성 {styles.pct(float(r['untied_usd_m']), float(r['commitment_usd_m']))}",
        f"- CRS 대조: {r['match_status']} · {r['match_detail']}" + (f" (OECD_ID {r['matched_oecd_id']})" if pd.notna(r['matched_oecd_id']) else ""),
        f"- 사업설명: {r['description']}",
    ])
