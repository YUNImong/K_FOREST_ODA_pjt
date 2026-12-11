"""T-12 ① 원천 엑셀 요약 시트 ↔ 앱 집계 전수 대조.

실행: uv run python tests/verify_t12_summary.py
원천 엑셀의 요약 시트(산림청 7종, CRS 4종)의 모든 수치 셀을 앱 모듈(data_loader, views.*)의 집계 결과와 비교한다.
"""

from __future__ import annotations

import re
import sys
import warnings
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
warnings.filterwarnings("ignore")

from app.data_loader import CRS_PATH, KFS_PATH, KFS_RIO_CODE, load_datasets  # noqa: E402
from app.views.explorer import ranking_table  # noqa: E402

TOL = 1e-6
kfs, crs = load_datasets()
KT, CT = kfs["commitment_usd_m"].sum(), crs["obs_value"].sum()
summary: list[tuple[str, int, int, list[str]]] = []


def sheet(path: Path, name: str) -> pd.DataFrame:
    return pd.read_excel(path, sheet_name=name, header=None)


def block(df: pd.DataFrame, header_text: str, col: int = 1, stop: str = "합계") -> pd.DataFrame:
    """header_text가 있는 행 다음부터 stop(또는 빈 행)까지의 표를 반환."""
    idx = df.index[df[col].astype(str).str.strip() == header_text]
    if not len(idx):
        raise KeyError(header_text)
    start = idx[0] + 1
    rows = []
    for i in range(start, len(df)):
        v = df.iloc[i, col]
        key = str(v).replace(" ", "")
        if key == "구분":
            continue
        if pd.isna(v) or key == stop.replace(" ", ""):
            break
        rows.append(df.iloc[i])
    return pd.DataFrame(rows)


def compare(group: str, pairs: list[tuple[str, float, float]]) -> None:
    bad = [f"{k}: 시트 {a:.6f} vs 앱 {b:.6f}" for k, a, b in pairs if abs(float(a) - float(b)) > TOL]
    summary.append((group, len(pairs), len(pairs) - len(bad), bad))
    print(f"{'PASS' if not bad else 'FAIL'} {group}: {len(pairs) - len(bad)}/{len(pairs)}")
    for b in bad[:10]:
        print("   ", b)


# ======================= 산림청 요약 시트 =======================
s = sheet(KFS_PATH, "1. 산림청 ODA 연도별 약정액 추이")
t = block(s, "연도")
yr = kfs.groupby("year").agg(n=("commitment_usd_m", "size"), amt=("commitment_usd_m", "sum"))
pairs = []
for _, r in t.iterrows():
    y = int(r[1])
    pairs += [(f"{y} 건수", r[2], yr.loc[y, "n"]), (f"{y} 약정액", r[3], yr.loc[y, "amt"])]
    if pd.notna(r[4]) and y - 1 in yr.index:
        prev = yr.loc[y - 1, "amt"]
        pairs.append((f"{y} 증감률(%)", r[4], round((yr.loc[y, "amt"] - prev) / prev * 100, 1)))
pairs.append(("합계 약정액", s[s[1] == "합계"].iloc[0][3], KT))
compare("KFS 1. 연도별 약정액 추이(건수·금액·증감률)", pairs)

s = sheet(KFS_PATH, "2-1. 수원국별 약정액 순위")
t = block(s, "순위")
rk = ranking_table(kfs.rename(columns={"commitment_usd_m": "amount"}), KT).set_index("수원국")
pairs = []
for _, r in t.iterrows():
    name = str(r[2]).strip()
    pairs += [(f"{name} 순위", r[1], rk.loc[name, "순위"]), (f"{name} 약정액", r[3], rk.loc[name, "약정액"]),
              (f"{name} 비중", r[4], rk.loc[name, "약정액"] / KT)]
pairs.append(("분류 수", len(t), len(rk)))
compare("KFS 2-1. 수원국별 약정액 순위(27개 분류: 순위·금액·비중) ↔ View 1 랭킹", pairs)

s = sheet(KFS_PATH, "2-2. 연도별 수원국 다양성 추이")
t = block(s, "연도", stop="__none__")
nu = kfs.groupby("year")["recipient_ko"].nunique()
compare("KFS 2-2. 연도별 수원국 수", [(f"{int(r[1])} 수원국 수", r[2], nu.loc[int(r[1])]) for _, r in t.iterrows()])

s = sheet(KFS_PATH, "2-3. 대륙별 약정액 분포")
t = block(s, "대륙").set_index(1)
ca = kfs.groupby("continent")["commitment_usd_m"].sum()
compare("KFS 2-3. 대륙별 분포 ↔ 앱 대륙 매핑", [
    ("아시아", t.loc["아시아", 2], ca["ASIA"]), ("아메리카", t.loc["아메리카", 2], ca["AMERICAS"]),
    ("아프리카", t.loc["아프리카", 2], ca["AFRICA"]), ("오세아니아", t.loc["오세아니아", 2], ca["OCEANIA"]),
    ("그외+미상 → 미배분·다자", t.loc["그외", 2] + t.loc["미상", 2], ca["UNALLOC"]),
])
t2 = block(s, "세부 대륙").set_index(1)
ra = kfs.groupby("region_raw")["commitment_usd_m"].sum()
compare("KFS 2-4. 세부 대륙(원본 분류) ↔ region_raw", [
    (k, v, ra.get("미기재" if k == "미상" else k, 0.0)) for k, v in t2[2].items()])

s = sheet(KFS_PATH, "3. 유형별")
pairs = []
for title, col in [("[3-1] 양자/다자간 구분", "bi_multi"), ("[3-2] 원조유형", "aid_type"), ("[3-3] 사업분야", "sector_name")]:
    t = block(s, title)
    g = kfs.groupby(col)["commitment_usd_m"].sum()
    g.index = [re.sub(r"\s+", " ", str(i)) for i in g.index]
    for _, r in t.iterrows():
        key = re.sub(r"\s+", " ", str(r[1]).strip())
        pairs.append((f"{title} {key[:20]}", r[2], g.get(key, float("nan"))))
compare("KFS 3. 양자/다자·원조유형·사업분야", pairs)

s = sheet(KFS_PATH, "4. 리오마커")
pairs = []
t = block(s, "리오마커")
for _, r in t.iterrows():
    col = {"생물의 다양성": "rio_biodiversity", "기후변화 완화": "rio_mitigation", "기후변화 적응": "rio_adaptation", "사막화": "rio_desertification"}[r[1]]
    pairs += [(f"{r[1]} 주요(1차)", r[2], kfs.loc[kfs[col] == 2, "commitment_usd_m"].sum()),
              (f"{r[1]} 부수(2차)", r[3], kfs.loc[kfs[col] == 1, "commitment_usd_m"].sum())]
code_of = {**KFS_RIO_CODE, "미상": -1}
for marker, col in [("생물의 다양성", "rio_biodiversity"), ("기후변화 완화", "rio_mitigation"), ("기후변화 적응", "rio_adaptation"), ("사막화", "rio_desertification")]:
    start = s.index[(s[1] == marker)][-1]
    sub = block(s.iloc[start:].reset_index(drop=True), marker)
    for _, r in sub.iterrows():
        if str(r[1]).strip() in code_of:
            c = code_of[str(r[1]).strip()]
            amt = kfs.loc[kfs[col] == c, "commitment_usd_m"].sum()
            pairs += [(f"{marker} {r[1][:12]} 금액", r[2], amt), (f"{marker} {r[1][:12]} 비중(%)", r[3], amt / KT * 100)]
compare("KFS 4. 리오마커(1차·2차 + 4단계 분포) ↔ View 3 산식", pairs)

s = sheet(KFS_PATH, "5. SDGs")
t = block(s, "목표 번호")
goal_amt: dict[str, float] = {}
for text, amt in zip(kfs["sdgs"], kfs["commitment_usd_m"]):
    if text == "미기재":
        continue
    for g in {re.split(r"\.", x.strip())[0] for x in re.split(r"[;,]", text) if x.strip()}:
        goal_amt[g] = goal_amt.get(g, 0.0) + amt
compare("KFS 5. SDGs 목표별(복수 목표 중복 집계) ↔ View 2 SDG 파싱",
        [(str(r[1]), r[3], goal_amt.get(str(r[1]).replace("SDG ", ""), 0.0)) for _, r in t.iterrows()])

# ======================= CRS 요약 시트 =======================
s = sheet(CRS_PATH, "연도별추이")
t = block(s, "연도")
cy = crs.groupby("year")["obs_value"].sum()
t = t[pd.to_numeric(t[1], errors="coerce").notna()]  # 연도 행만(숫자가 float로 읽힐 수 있음)
compare("CRS 연도별추이", [(str(int(float(r[1]))), r[2], cy.loc[int(float(r[1]))]) for _, r in t.iterrows()]
        + [("행 수", len(t), crs["year"].nunique())])

s = sheet(CRS_PATH, "수원국별분석")
t = block(s, "순위")
cr = crs.groupby("recipient_en_raw").agg(amt=("obs_value", "sum"), n=("obs_value", "size"))
pairs = []
for _, r in t.iterrows():
    n = str(r[2]).strip()
    pairs += [(f"{n} 금액", r[3], cr.loc[n, "amt"]), (f"{n} 비중", r[4], cr.loc[n, "amt"] / CT), (f"{n} 건수", r[5], cr.loc[n, "n"])]
pairs.append(("분류 수(OQ-01)", len(t), crs["recipient_code"].nunique()))
compare("CRS 수원국별분석(51개: 금액·비중·건수)", pairs)

s = sheet(CRS_PATH, "지역별분석")
t = block(s, "지역")
rg = crs.groupby("region_raw").agg(amt=("obs_value", "sum"), n=("obs_value", "size"))
compare("CRS 지역별분석(REGION 금액·비중·건수)", sum([[(f"{r[1]} 금액", r[2], rg.loc[r[1], "amt"]), (f"{r[1]} 비중", r[3], rg.loc[r[1], "amt"] / CT),
                                                (f"{r[1]} 건수", r[4], rg.loc[r[1], "n"])] for _, r in t.iterrows()], []))

s = sheet(CRS_PATH, "Rio마커분석")
pairs = []
cols = {3: ("rio_biodiversity", 2), 4: ("rio_biodiversity", 1), 5: ("rio_mitigation", 2), 6: ("rio_mitigation", 1),
        7: ("rio_adaptation", 2), 8: ("rio_adaptation", 1), 9: ("rio_desertification", 2), 10: ("rio_desertification", 1)}
for i in range(len(s)):
    y = s.iloc[i, 1]
    if not (isinstance(y, (int, float)) and not pd.isna(y) and 2000 < y < 2100):
        continue
    y = int(y)
    sub = crs[crs["year"] == y]
    tot = sub["obs_value"].sum()
    pairs.append((f"{y} 총 약정액", s.iloc[i, 2], tot))
    pairs.append((f"{y} 총 건수", s.iloc[i, 19], len(sub)))
    for c, (col, code) in cols.items():
        pairs.append((f"{y} {col}={code} 비중", s.iloc[i, c], sub.loc[sub[col] == code, "obs_value"].sum() / tot if tot else 0))
        pairs.append((f"{y} {col}={code} 건수", s.iloc[i, c + 17], int((sub[col] == code).sum())))
compare("CRS Rio마커분석(연도별 마커 비중·건수)", pairs)

total = sum(n for _, n, _, _ in summary)
ok = sum(p for _, _, p, _ in summary)
print(f"\n총 {len(summary)}개 시트·표, 수치 셀 {total}개 중 일치 {ok}개, 불일치 {total - ok}개")
sys.exit(0 if ok == total else 1)
