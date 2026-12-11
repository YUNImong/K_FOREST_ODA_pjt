"""T-12 ② 표본 20건 추출 및 판정 근거 출력.

실행: uv run python tests/sample20_evidence.py
- 표본: 시스템 상태별 층화 무작위 추출(seed=20261211) — 완전 일치 8, 후보 일치 1, 미매칭 6(목적코드 2·공표 시차 2·미등재 2), 중복 의심 5
  (추출 당시 매처 기준. 이후 Type B 보정과 #13 공표 시차→미등재 의심 보정이 반영됨)
- 근거: 앱 모듈을 거치지 않고 원천 엑셀(pandas.read_excel)을 직접 조회한 CRS 레코드
수작업 판정은 이 근거를 사람이(검토자) 읽고 report/sample20-K-Forest-ODA.md 대조표에 기록한다.
"""

from __future__ import annotations

import sys
import warnings
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
warnings.filterwarnings("ignore")

from app.data_loader import CRS_PATH, KFS_PATH, load_datasets  # noqa: E402
from app.matcher import run_pipeline  # noqa: E402

SEED = 20261211
km, cm, _ = run_pipeline(*load_datasets())

# 2026-12-11 최초 추출(Type B 보정 전 매처로 층화 무작위, seed=20261211)한 20건을 고정한다.
# 보정 후 다시 뽑으면 표본이 바뀌어 전후 비교가 불가능하므로, (사업번호, 보고년도)로 고정한다.
SAMPLE_KEYS = [
    ("201911511232", 2023), ("20111150011_003", 2011), ("GRP_0000151557", 2025), ("201711500228", 2017),
    ("20121150007_001", 2012), ("201911511260", 2025), ("201911511260", 2022), ("1400000_2023_009", 2024),
    ("201911511255", 2023), ("1400000_2019_017", 2025), ("201911511265", 2019), ("1400000_2025_001", 2025),
    ("201911511258", 2025), ("201911511258", 2023), ("1400000_2019_010", 2024), ("20121150009", 2012),
    ("201911511240", 2019), ("20161150036", 2017), ("1400000_2021_004", 2021), ("GRP_0000151557", 2020),
]
# 수작업 판정(검토자가 아래 근거를 읽고 판정): (매칭 상태, 미매칭 사유, 중복 의심 여부)
MANUAL = [
    ("완전 일치", "", False), ("완전 일치", "", False), ("완전 일치", "", False), ("완전 일치", "", False),
    ("완전 일치", "", False), ("완전 일치", "", False), ("완전 일치", "", False), ("완전 일치", "", False),
    ("후보 일치", "", False), ("미매칭", "목적코드 상이: 비-312xx", False), ("미매칭", "목적코드 상이: 비-312xx", False),
    ("미매칭", "공표 시차", False), ("미매칭", "CRS 미등재 의심", False), ("미매칭", "CRS 미등재 의심", False),
    ("미매칭", "CRS 미등재 의심", False), ("완전 일치", "", False), ("완전 일치", "", False), ("완전 일치", "", True),
    ("완전 일치", "", False), ("완전 일치", "", False),
]
sample = pd.concat([km[(km.project_id == p) & (km.year == y)] for p, y in SAMPLE_KEYS])
assert len(sample) == 20 and sample.row_no.is_unique

raw_k = pd.read_excel(KFS_PATH, sheet_name="사업목록")
raw_c = pd.read_excel(CRS_PATH, sheet_name="KOR_2006-2024")

pd.set_option("display.width", 250)
pd.set_option("display.max_colwidth", 70)
for n, (_, s) in enumerate(sample.iterrows(), 1):
    rk = raw_k.iloc[s.row_no - 1]
    print(f"\n#{n:02d} [{s.project_id} / {s.year} / {rk['수원국']} / 분야 {rk['사업분야코드']} / {rk['사업구분']}] 약정 {rk['약정액 [백만달러]']:.3f} 지출 {rk['지출액 [백만달러]']:.3f}")
    print(f"    KR: {str(rk['사업명(한글)']).strip()} | EN: {rk['사업명(영문)']}")
    print(f"    CRS번호 {rk['CRS번호']}")
    same = raw_c[raw_c.OECD_ID == rk["CRS번호"]]
    if len(same):
        for _, c in same.iterrows():
            print(f"    · OECD_ID 일치: {c.TIME_PERIOD} {c.Recipient} {c.SECTOR} {c.OBS_VALUE:.3f} [{c.DONOR_AGENCY[:14]}] MD {c.MD_ID} | {str(c.PROJECT_TITLE)[:70]}")
    else:
        print(f"    · OECD_ID 일치 레코드 없음 (CRS 최종연도 {raw_c.TIME_PERIOD.max()})")
        near = raw_c[(raw_c.TIME_PERIOD - rk["보고년도"]).abs() <= 1].copy()
        near["sim"] = near.PROJECT_TITLE.astype(str).map(lambda t: SequenceMatcher(None, str(rk["사업명(영문)"]).lower(), t.lower()).ratio())
        for _, c in near.sort_values("sim", ascending=False).head(3).iterrows():
            print(f"    · 근접 후보(±1년): {c.TIME_PERIOD} {c.Recipient} {c.OBS_VALUE:.3f} sim {c.sim:.2f} | {str(c.PROJECT_TITLE)[:60]}")
    if s.dup_flag:
        peers = raw_k[(raw_k["CRS번호"] == rk["CRS번호"]) | ((raw_k["보고년도"] == rk["보고년도"]) & (raw_k["수원국"] == rk["수원국"]))]
        print(f"    · 동일 CRS번호/동년·동일국 산림청 행: " + "; ".join(
            f"{p['보고년도']} {str(p['사업명(한글)']).strip()[:18]} {p['사업구분'][:4]} {p['약정액 [백만달러]']:.3f}" for _, p in peers.head(6).iterrows()))
    print(f"    ▶ 시스템: {s.match_status} / {s.match_detail}" + (f" / 중복 {s.dup_types}: {s.dup_reason}" if s.dup_flag else ""))
    m = MANUAL[n - 1]
    print(f"    ▷ 수작업: {m[0]}" + (f" / {m[1]}" if m[1] else "") + (" / 중복 의심" if m[2] else ""))

# ---------------- 일치율 ----------------
status_ok = reason_ok = dup_ok = all_ok = 0
rows = []
for n, ((_, s), m) in enumerate(zip(sample.iterrows(), MANUAL), 1):
    a = s.match_status == m[0]
    b = (s.unmatched_reason or "") == m[1]
    c = bool(s.dup_flag) == m[2]
    status_ok += a
    reason_ok += b
    dup_ok += c
    all_ok += a and b and c
    rows.append((n, s.project_id, s.year, s.match_status, s.unmatched_reason or "-", "Y" if s.dup_flag else "-",
                 m[0], m[1] or "-", "Y" if m[2] else "-", "일치" if (a and b and c) else "불일치"))
print("\n| # | 사업번호 | 연도 | 시스템 상태 | 시스템 사유 | 시스템 중복 | 수작업 상태 | 수작업 사유 | 수작업 중복 | 판정 |")
print("|---|---|---|---|---|---|---|---|---|---|")
for r in rows:
    print("| " + " | ".join(str(x) for x in r) + " |")
print(f"\n매칭 상태 일치 {status_ok}/20 ({status_ok * 5}%) · 미매칭 사유 일치 {reason_ok}/20 · 중복 의심 일치 {dup_ok}/20 · "
      f"전 항목 일치 {all_ok}/20 ({all_ok * 5}%)")
sys.exit(0 if all_ok >= 16 else 1)
