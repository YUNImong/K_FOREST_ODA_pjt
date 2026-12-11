"""하이브리드 사업 매칭 및 미매칭 사유 분류 엔진 (FR-02).

판정 순서
1. 1순위-a(완전 일치): 산림청.CRS번호 == CRS.OECD_ID 이면서 수원국 코드가 같은 CRS 레코드가 있으면 `완전 일치`.
   - 같은 연도 레코드 → `정확 일치`, 다른 연도 레코드만 있음 → `연차 연결 일치`
   - 같은 연도이고 약정액 차이 > AMOUNT_TOLERANCE → 보조 태그 `금액 편차 확인`
   - ID는 같지만 수원국이 다르면 → `후보 일치`(ID 일치·수원국 상이)
2. 3순위 사전 분류(구조적으로 CRS에 존재할 수 없는 건):
   - 사업분야코드가 312xx가 아님 → `미매칭`/`목적코드 상이: 비-312xx` (CRS 원천은 312xx만 추출됨)
   - 보고년도 > CRS 최종 공표연도 → `미매칭`/`공표 시차: {연도}년`
     단, 같은 CRS번호가 CRS 공표 범위 안의 연도에도 보고됐는데 CRS에 레코드가 없으면 → `CRS 미등재 의심`
3. 1순위-b(완전 일치): 산림청.사업번호 == CRS.DONOR_PROJECT_ID 이면서 수원국 일치
   (사업번호는 프로그램 단위로 여러 사업에 재사용되므로 수원국 불일치는 무시하고 다음 단계로 넘긴다)
4. 2순위(후보 일치): 수원국 일치 + 연도 ±YEAR_WINDOW + (명칭 유사도 ≥ NAME_SIM_CANDIDATE 또는 금액 오차 ≤ AMOUNT_TOLERANCE)
5. 그 외 → `미매칭`/`CRS 미등재 의심`

CRS 단독 레코드는 `타 기관(KOICA/외교부)` → `2006–2009 과거 사업` → `산림청 목록 미연결` 순으로 구분한다.
임계치는 OQ-03 튜닝을 위해 아래 상수로 분리했다.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

import pandas as pd

# ---------------------------------------------------------------------------
# 튜닝 상수 (OQ-03)
# ---------------------------------------------------------------------------
NAME_SIM_CANDIDATE = 0.65   # 2순위 후보 일치 명칭 유사도
AMOUNT_TOLERANCE = 0.15     # 금액 허용 오차(±15%)
YEAR_WINDOW = 1             # 후보 일치 연도 허용 범위(±1년)

STATUS_FULL = "완전 일치"
STATUS_CANDIDATE = "후보 일치"
STATUS_UNMATCHED = "미매칭"
STATUS_ORDER = [STATUS_FULL, STATUS_CANDIDATE, STATUS_UNMATCHED]

REASON_SECTOR = "목적코드 상이: 비-312xx"
REASON_LAG = "공표 시차"
REASON_NOT_LISTED = "CRS 미등재 의심"

CRS_LINKED = "산림청 연결"
CRS_ONLY_OTHER_AGENCY = "타 기관(KOICA/외교부)"
CRS_ONLY_PAST = "2006–2009 과거 사업"
CRS_ONLY_UNLINKED = "산림청 목록 미연결"
OTHER_AGENCIES = {"KOICA", "외교부"}

_NON_ALNUM = re.compile(r"[^0-9a-z가-힣]+")
_STOPWORDS = {"the", "of", "and", "for", "in", "to", "a", "an", "project", "programme", "program"}


# ---------------------------------------------------------------------------
# 유사도
# ---------------------------------------------------------------------------
def _norm(text: str) -> str:
    if not isinstance(text, str) or text == "미기재":
        return ""
    return _NON_ALNUM.sub(" ", text.lower()).strip()


def name_similarity(a: str, b: str) -> float:
    """사업명 유사도(0~1): 원문 순서 비교와 불용어 제거·정렬 토큰 비교 중 큰 값."""
    na, nb = _norm(a), _norm(b)
    if not na or not nb:
        return 0.0
    plain = SequenceMatcher(None, na, nb).ratio()
    ta = " ".join(sorted(t for t in na.split() if t not in _STOPWORDS))
    tb = " ".join(sorted(t for t in nb.split() if t not in _STOPWORDS))
    tokens = SequenceMatcher(None, ta, tb).ratio() if ta and tb else 0.0
    return round(max(plain, tokens), 4)


def amount_diff_ratio(kfs_amount: float, crs_amount: float) -> float | None:
    """(KFS-CRS)/CRS. 어느 한쪽이 0 이하면 비교 불가(None)."""
    if kfs_amount <= 0 or crs_amount <= 0:
        return None
    return (kfs_amount - crs_amount) / crs_amount


# ---------------------------------------------------------------------------
# 매칭
# ---------------------------------------------------------------------------
def _pick_id_record(cands: pd.DataFrame, year: int, title_en: str) -> pd.Series:
    """ID로 연결된 CRS 후보 중 대표 레코드: 같은 연도 > 가장 가까운 과거 연도 > 가장 가까운 연도."""
    c = cands.assign(
        _gap=(cands["year"] - year).abs(),
        _future=(cands["year"] > year).astype(int),
        _sim=cands["title"].map(lambda t: name_similarity(title_en, t)),
    )
    return c.sort_values(["_gap", "_future", "_sim"], ascending=[True, True, False]).iloc[0]


def match_projects(kfs: pd.DataFrame, crs: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """산림청·CRS 데이터프레임에 매칭 결과 컬럼을 붙여 사본으로 반환한다."""
    kfs = kfs.copy()
    crs = crs.copy()
    crs_max_year = int(crs["year"].max()) if len(crs) else 0
    by_oecd = {k: g for k, g in crs.groupby("oecd_id")}
    by_dpid = {k: g for k, g in crs.groupby("donor_project_id")}
    by_recipient = {k: g for k, g in crs.groupby("recipient_code")}
    # CRS번호별 CRS 공표 범위 안(≤ 최종연도)의 산림청 보고년도: 공표 시차와 미등재 의심을 가른다
    published_years = (kfs[kfs["crs_id"].notna() & (kfs["year"] <= crs_max_year)]
                       .groupby("crs_id")["year"].apply(set).to_dict())

    rows = []
    for _, r in kfs.iterrows():
        res = dict(match_status=STATUS_UNMATCHED, match_detail="", match_method="", match_tag="",
                   unmatched_reason="", matched_crs_row=pd.NA, matched_oecd_id=pd.NA, matched_crs_year=pd.NA,
                   matched_crs_value=float("nan"), name_similarity=float("nan"), amount_diff_pct=float("nan"),
                   linked_crs_count=0, linked_crs_rows="")

        # 1순위-a: CRS번호 = OECD_ID
        method, cands = "", None
        if pd.notna(r["crs_id"]) and r["crs_id"] in by_oecd:
            method, cands = "CRS번호 = OECD_ID", by_oecd[r["crs_id"]]
        if cands is not None:
            same_rcpt = cands[cands["recipient_code"] == r["recipient_code"]]
            res["linked_crs_count"] = len(cands)
            res["linked_crs_rows"] = ",".join(str(x) for x in cands["row_no"])
            if len(same_rcpt):
                best = _pick_id_record(same_rcpt, r["year"], r["title_en"])
                res.update(match_status=STATUS_FULL, match_method=method,
                           match_detail="정확 일치" if best["year"] == r["year"] else "연차 연결 일치")
                diff = amount_diff_ratio(r["commitment_usd_m"], best["obs_value"]) if best["year"] == r["year"] else None
                if diff is not None and abs(diff) > AMOUNT_TOLERANCE:
                    res["match_tag"] = "금액 편차 확인"
            else:  # ID는 같지만 수원국이 다름 → 사람이 확인해야 하는 후보
                best = _pick_id_record(cands, r["year"], r["title_en"])
                res.update(match_status=STATUS_CANDIDATE, match_method=method, match_detail="ID 일치·수원국 상이")
            _fill_best(res, r, best)
            rows.append(res)
            continue

        # 3순위 사전 분류: 구조적으로 CRS에 없는 건
        if not r["is_forestry_sector"]:
            res.update(unmatched_reason=REASON_SECTOR, match_detail=f"{REASON_SECTOR} ({r['sector_code']})")
            rows.append(res)
            continue
        if r["year"] > crs_max_year:
            prior = published_years.get(r["crs_id"]) if pd.notna(r["crs_id"]) else None
            if prior:  # 같은 CRS번호가 이미 공표된 연도에도 CRS에 없음 → 시차가 아니라 미등재
                yrs = ", ".join(str(y) for y in sorted(prior))
                res.update(unmatched_reason=REASON_NOT_LISTED,
                           match_detail=f"{REASON_NOT_LISTED}: CRS번호 {r['crs_id']}가 공표 연도({yrs}년)에도 CRS에 없음")
            else:
                res.update(unmatched_reason=REASON_LAG, match_detail=f"{REASON_LAG}: {r['year']}년 (CRS 최종 {crs_max_year}년)")
            rows.append(res)
            continue

        # 1순위-b: 사업번호 = DONOR_PROJECT_ID (프로그램 단위로 재사용되는 번호가 있어 수원국 일치 시에만 인정)
        dp = by_dpid.get(r["project_id"])
        if dp is not None:
            dp = dp[dp["recipient_code"] == r["recipient_code"]]
            if len(dp):
                best = _pick_id_record(dp, r["year"], r["title_en"])
                res.update(match_status=STATUS_FULL, match_method="사업번호 = DONOR_PROJECT_ID",
                           match_detail="정확 일치" if best["year"] == r["year"] else "연차 연결 일치",
                           linked_crs_count=len(dp), linked_crs_rows=",".join(str(x) for x in dp["row_no"]))
                _fill_best(res, r, best)
                rows.append(res)
                continue

        # 2순위: 복합 규칙
        pool = by_recipient.get(r["recipient_code"])
        best, best_score = None, -1.0
        if pool is not None:
            pool = pool[(pool["year"] - r["year"]).abs() <= YEAR_WINDOW]
            for _, cr in pool.iterrows():
                sim = name_similarity(r["title_en"], cr["title"])
                diff = amount_diff_ratio(r["commitment_usd_m"], cr["obs_value"])
                ok_name = sim >= NAME_SIM_CANDIDATE
                ok_amt = diff is not None and abs(diff) <= AMOUNT_TOLERANCE
                if ok_name or ok_amt:
                    score = sim + (1 - abs(diff) if ok_amt else 0) - 0.05 * abs(cr["year"] - r["year"])
                    if score > best_score:
                        best, best_score = cr, score
        if best is not None:
            res.update(match_status=STATUS_CANDIDATE, match_method="복합 규칙(수원국+연도±1+명칭/금액)",
                       match_detail="후보 일치(복합 규칙)")
            _fill_best(res, r, best)
        else:
            res.update(unmatched_reason=REASON_NOT_LISTED, match_detail=REASON_NOT_LISTED)
        rows.append(res)

    out = pd.DataFrame(rows, index=kfs.index)
    kfs = pd.concat([kfs, out], axis=1)
    crs = classify_crs(kfs, crs)
    return kfs, crs


def _fill_best(res: dict, r: pd.Series, best: pd.Series) -> None:
    res["matched_crs_row"] = int(best["row_no"])
    res["matched_oecd_id"] = best["oecd_id"]
    res["matched_crs_year"] = int(best["year"])
    res["matched_crs_value"] = float(best["obs_value"])
    res["name_similarity"] = name_similarity(r["title_en"], best["title"])
    diff = amount_diff_ratio(r["commitment_usd_m"], best["obs_value"])
    res["amount_diff_pct"] = round(diff * 100, 1) if diff is not None else float("nan")


def classify_crs(kfs_matched: pd.DataFrame, crs: pd.DataFrame) -> pd.DataFrame:
    """CRS 레코드를 산림청 연결 / CRS 단독(사유)으로 구분한다."""
    crs = crs.copy()
    linked_rows = set(kfs_matched["matched_crs_row"].dropna().astype(int))
    linked_ids = set(kfs_matched["crs_id"].dropna().astype(int))
    status, reason = [], []
    for _, c in crs.iterrows():
        if c["row_no"] in linked_rows or (pd.notna(c["oecd_id"]) and int(c["oecd_id"]) in linked_ids):
            status.append(CRS_LINKED)
            reason.append("")
        else:
            status.append("CRS 단독")
            if c["agency_group"] in OTHER_AGENCIES:
                reason.append(CRS_ONLY_OTHER_AGENCY)
            elif c["year"] <= 2009:
                reason.append(CRS_ONLY_PAST)
            else:
                reason.append(CRS_ONLY_UNLINKED)
    crs["crs_match_status"] = status
    crs["crs_only_reason"] = reason
    return crs


# ---------------------------------------------------------------------------
# 중복 의심 탐지 및 정상 연차 분할 필터 (FR-03)
# ---------------------------------------------------------------------------
DUP_NAME_SIM = 0.80          # Type A: 동년·동일국 국문 사업명 유사도
TYPE_C_NAME_SIM = 0.75       # Type C: 타 기관 CRS 사업과 영문명 유사도
TYPE_C_AMOUNT_TOL = 0.10     # Type C: 금액 차이 허용(≤10%)

SPLIT_NORMAL = "정상 연차 분할"
SPLIT_SINGLE = "단건"
SPLIT_MULTI_NEW = "신규약정 다건"

DUP_TYPE_LABELS = {
    "A": "Type A 동일 출처 중복",
    "B": "Type B CRS 1:N 연결",
    "C": "Type C 타 기관 유사 사업",
}


def detect_duplicates(kfs_matched: pd.DataFrame, crs: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """정상 연차 분할을 걸러내고 Type A/B/C 중복 의심만 플래그한다.

    정상 연차 분할: 같은 CRS번호가 서로 다른 보고년도에 걸쳐 있고, 신규약정이 1회 이하이며
    나머지는 `기존약정(당해 증액, 감액, 지출 발생) 사업`인 묶음(예: 2007000593 몽골 그린벨트 2010–2012).

    Type A: (a) 같은 연도·수원국의 서로 다른 신규약정 2건의 국문 사업명 유사도 ≥ DUP_NAME_SIM
            (영문명은 'Contributions to the ○○' 같은 정형 문구라 오탐이 많아 국문명만 사용)
            (b) 같은 CRS번호로 신규약정이 2건 이상(연차 분할 패턴 위반)
    Type B: 산림청 신규약정 1건이 연결된 CRS 묶음(같은 OECD_ID)에 MD_ID가 다른 약정 레코드가
            산림청 신규약정 수보다 많음 → CRS 측 연차별 재약정으로 이중 집계 위험
    Type C: 같은 연도·수원국의 CRS 타 기관(KOICA/외교부) 사업과 영문명 유사도 ≥ TYPE_C_NAME_SIM
            그리고 금액 차이 ≤ TYPE_C_AMOUNT_TOL

    반환: (플래그가 붙은 산림청 데이터, 중복 의심 쌍 목록)
    """
    kfs = kfs_matched.copy()
    flags: dict[int, list[tuple[str, str]]] = {i: [] for i in kfs.index}
    pairs: list[dict] = []

    # 정상 연차 분할 판정
    split = pd.Series(SPLIT_SINGLE, index=kfs.index)
    for cid, g in kfs.groupby("crs_id"):
        if len(g) < 2:
            continue
        n_new = int(g["is_new_commitment"].sum())
        if n_new >= 2:
            split[g.index] = SPLIT_MULTI_NEW
        elif g["year"].nunique() == len(g):
            split[g.index] = SPLIT_NORMAL
    kfs["split_status"] = split

    # Type A(b): 같은 CRS번호 신규약정 다건
    for cid, g in kfs[kfs["is_new_commitment"]].groupby("crs_id"):
        if len(g) >= 2:
            yrs = ", ".join(str(y) for y in sorted(g["year"]))
            for i in g.index:
                flags[i].append(("A", f"동일 CRS번호({cid}) 신규약정 {len(g)}건({yrs})"))
            pairs.append(dict(type="A", key=str(cid), kfs_rows=",".join(str(x) for x in g["row_no"]),
                              crs_rows="", similarity=float("nan"), note=f"동일 CRS번호 신규약정 {len(g)}건"))

    # Type A(a): 동년·동일국 유사 국문 사업명(신규약정끼리, CRS번호 상이)
    new_rows = kfs[kfs["is_new_commitment"]]
    for (_y, _rc), g in new_rows.groupby(["year", "recipient_code"]):
        items = list(g.iterrows())
        for x in range(len(items)):
            for y in range(x + 1, len(items)):
                (i, a), (j, b) = items[x], items[y]
                if a["crs_id"] == b["crs_id"]:
                    continue
                sim = name_similarity(a["title_ko"], b["title_ko"])
                if sim >= DUP_NAME_SIM:
                    flags[i].append(("A", f"동년·동일국 유사 사업명 {sim:.2f} ↔ {b['project_id']}"))
                    flags[j].append(("A", f"동년·동일국 유사 사업명 {sim:.2f} ↔ {a['project_id']}"))
                    pairs.append(dict(type="A", key=f"{a['year']}·{a['recipient_ko']}", kfs_rows=f"{a['row_no']},{b['row_no']}",
                                      crs_rows="", similarity=sim, note=f"{a['title_ko']} ↔ {b['title_ko']}"))

    # Type B: 산림청 1개 사업(CRS번호) ↔ CRS 약정 레코드 N건 중, 산림청에 같은 해 약정액이 없는 CRS 레코드가 있는 경우
    # (T-12 표본 검토로 보정: 산림청은 연차 증액분을 '기존약정' 행의 약정액으로 기록하므로, 신규약정 행 수가 아니라
    #  'CRS 약정 연도마다 산림청 약정액(신규·증액)이 있는지'로 판정해야 정상 연차 약정이 오탐되지 않는다.)
    crs_by_oecd = {k: g for k, g in crs.groupby("oecd_id")}
    commit_years = kfs[kfs["commitment_usd_m"] > 0].groupby("crs_id")["year"].apply(set)
    for i, r in kfs[kfs["is_new_commitment"] & (kfs["match_method"] == "CRS번호 = OECD_ID")].iterrows():
        recs = crs_by_oecd.get(r["crs_id"])
        if recs is None or recs["md_id"].nunique() < 2:
            continue
        k_years = commit_years.get(r["crs_id"], set())
        extra = recs[~recs["year"].isin(k_years)]
        if len(extra):
            yrs = ", ".join(f"{y}년 ${v:.3f}M" for y, v in zip(extra["year"], extra["obs_value"]))
            flags[i].append(("B", f"CRS 약정 레코드 {len(recs)}건(MD_ID 상이) 중 산림청 같은 해 약정 없음: {yrs}"))
            pairs.append(dict(type="B", key=str(r["crs_id"]), kfs_rows=str(r["row_no"]),
                              crs_rows=",".join(str(x) for x in extra["row_no"]), similarity=float("nan"),
                              note=f"CRS 단독 약정 연도 {yrs}"))

    # Type C: 타 기관 CRS 유사 사업
    others = crs[crs["agency_group"].isin(OTHER_AGENCIES)]
    others_by_key = {k: g for k, g in others.groupby(["year", "recipient_code"])}
    for i, r in kfs[kfs["commitment_usd_m"] > 0].iterrows():
        pool = others_by_key.get((r["year"], r["recipient_code"]))
        if pool is None:
            continue
        for _, c in pool.iterrows():
            sim = name_similarity(r["title_en"], c["title"])
            diff = amount_diff_ratio(r["commitment_usd_m"], c["obs_value"])
            if sim >= TYPE_C_NAME_SIM and diff is not None and abs(diff) <= TYPE_C_AMOUNT_TOL:
                flags[i].append(("C", f"{c['agency_group']} CRS {c['oecd_id']} 유사(명칭 {sim:.2f}, 금액차 {diff:+.0%})"))
                pairs.append(dict(type="C", key=f"{r['year']}·{r['recipient_ko']}", kfs_rows=str(r["row_no"]),
                                  crs_rows=str(c["row_no"]), similarity=sim, note=c["title"]))

    kfs["dup_types"] = [",".join(sorted({t for t, _ in flags[i]})) for i in kfs.index]
    kfs["dup_flag"] = kfs["dup_types"] != ""
    kfs["dup_reason"] = [" / ".join(dict.fromkeys(msg for _, msg in flags[i])) for i in kfs.index]
    kfs["dup_badges"] = kfs["dup_types"].map(lambda s: " ".join(DUP_TYPE_LABELS[t] for t in s.split(",")) if s else "")
    pair_df = pd.DataFrame(pairs, columns=["type", "key", "kfs_rows", "crs_rows", "similarity", "note"])
    return kfs, pair_df


def run_pipeline(kfs: pd.DataFrame, crs: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """매칭 + 중복 탐지를 한 번에 실행: (kfs_result, crs_result, dup_pairs)."""
    km, cm = match_projects(kfs, crs)
    km, pairs = detect_duplicates(km, cm)
    return km, cm, pairs


# ---------------------------------------------------------------------------
# 집계
# ---------------------------------------------------------------------------
def summarize_matches(kfs_matched: pd.DataFrame, crs_matched: pd.DataFrame | None = None) -> dict:
    s = {
        "status": kfs_matched["match_status"].value_counts().reindex(STATUS_ORDER, fill_value=0).to_dict(),
        "detail": kfs_matched.groupby(["match_status", "match_detail"]).size().to_dict(),
        "unmatched_reason": kfs_matched.loc[kfs_matched["match_status"] == STATUS_UNMATCHED, "unmatched_reason"].value_counts().to_dict(),
        "forestry_full_by_oecd": int(((kfs_matched["is_forestry_sector"]) & (kfs_matched["match_status"] == STATUS_FULL)
                                      & (kfs_matched["match_method"] == "CRS번호 = OECD_ID")).sum()),
        "amount_check": int((kfs_matched["match_tag"] == "금액 편차 확인").sum()),
    }
    if crs_matched is not None:
        s["crs"] = crs_matched.groupby(["crs_match_status", "crs_only_reason"]).size().to_dict()
    return s
