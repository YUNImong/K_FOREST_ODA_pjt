"""T-10(View 4 상세 패널·CRS 대조 배너) / T-11(CSV 내보내기·보고서 요약) 헤드리스 검증.

실행: uv run python tests/apptest_t10_t11.py [CSV 저장 폴더(선택)]
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest  # noqa: E402

from app.data_loader import load_datasets  # noqa: E402

MAIN = str(ROOT / "app" / "main.py")
SAVE_DIR = Path(sys.argv[1]) if len(sys.argv) > 1 else None
results: list[tuple[str, bool, str]] = []
kfs, _ = load_datasets()


def check(name: str, ok: bool, observed: str = "") -> None:
    results.append((name, bool(ok), observed))
    print(("PASS" if ok else "FAIL"), name, "|", observed)


def text(at: AppTest) -> str:
    return "\n".join(m.value for m in at.markdown) + "\n" + "\n".join(c.value for c in at.caption)


def row_no(project_id: str, year: int) -> int:
    return int(kfs.loc[(kfs["project_id"] == project_id) & (kfs["year"] == year), "row_no"].iloc[0])


def view4(**filters) -> AppTest:
    at = AppTest.from_file(MAIN, default_timeout=180).run()
    at.session_state["active_tab"] = "사업 목록 조회"
    for k, v in filters.items():
        at.session_state[k] = v
    return at.run()


def export_of(at: AppTest) -> dict:
    return at.session_state["last_export"] if "last_export" in at.session_state else {}


# ======================= T-10 상세 패널 =======================
at = view4(v4_years=[2022], v4_countries=["몽골"], v4_selected=row_no("1400000_2022_001", 2022))
txt = text(at)
check("T-10 매칭 건 상세 렌더링(예외 없음)", not at.exception and "몽골 산불 피해지복원" in txt, str([e.value for e in at.exception])[:300])
for v in ["$7.74M", "$1.71M", "22.1%", "91.2%", "$7.07M", "5개년", "2022–2026"]:
    check(f"T-10 KPI '{v}'", v in txt)
check("T-10 대조 토글 전 배너 미표시", "OECD CRS 원천 코드 대조 결과" not in txt)
at.toggle(key="v4_crs_toggle").set_value(True).run()
txt = text(at)
check("T-10 CRS 대조 배너: CRS 2022000102 · Sector 31210 · $7.788M 불변가격",
      "OECD CRS 원천 코드 대조 결과" in txt and "CRS 2022000102" in txt and "Sector 31210" in txt
      and "$7.788M (2024 불변가격)" in txt, next((ln for ln in txt.splitlines() if "CRS 2022000102" in ln), "")[:260])
check("T-10 배너에 Modality/Channel 표시", "Modality C01" in txt and "Channel 10000" in txt)
check("T-10 재원·구속성 내역표", any(len(d.value) == 5 and "구속성 금액" in set(d.value["항목"]) for d in at.dataframe))

at = view4(v4_years=[2025], v4_status="UNMATCHED", v4_selected=row_no("1400000_2025_003", 2025))
at.toggle(key="v4_crs_toggle").set_value(True).run()
txt = text(at)
check("T-10 2025 미매칭 건 → 미매칭 사유 배너(공표 시차)", not at.exception and "연결된 CRS 레코드 없음" in txt and "공표 시차" in txt
      and "2024년까지만" in txt, next((ln for ln in txt.splitlines() if "연결된 CRS" in ln), "")[:200])
at = view4(v4_years=[2025], v4_status="UNMATCHED", v4_selected=row_no("201911511258", 2025))
at.toggle(key="v4_crs_toggle").set_value(True).run()
txt = text(at)
check("T-10 2025년이지만 공표 연도에도 없는 CRS번호 → 미등재 의심 배너", not at.exception
      and "CRS 미등재 의심: CRS번호 2023000394" in txt and "공표 시차가 아니라 CRS 보고 누락" in txt,
      next((ln for ln in txt.splitlines() if "연결된 CRS" in ln), "")[:200])
pid_99810 = kfs.loc[kfs["sector_code"] == 99810].iloc[0]
at = view4(v4_status="UNMATCHED", v4_selected=int(pid_99810["row_no"]))
at.toggle(key="v4_crs_toggle").set_value(True).run()
check("T-10 99810 미매칭 건 → 목적코드 상이 안내", "312xx만 추출된 CRS 원천에는 포함되지 않습니다" in text(at) and not at.exception)
at = view4(v4_keyword="ZZZZ_NONE", v4_selected=row_no("1400000_2022_001", 2022))
check("T-10 필터 밖 선택 → 상세 숨김, 예외 없음", not at.exception and "몽골 산불 피해지복원" not in text(at))


# ======================= T-11 CSV · 보고서 요약 =======================
def verify_export(at: AppTest, label: str, shown_rows: int, must_have: list[str]) -> None:
    ex = export_of(at)
    raw: bytes = ex.get("csv", b"")
    check(f"T-11 {label}: CSV 버튼 존재", len(at.get("download_button")) >= 1)
    check(f"T-11 {label}: UTF-8 BOM", raw[:3] == b"\xef\xbb\xbf", repr(raw[:3]))
    df = pd.read_csv(io.BytesIO(raw), encoding="utf-8-sig")
    check(f"T-11 {label}: CSV 행 수 = 화면 행 수", len(df) == shown_rows == ex.get("rows"), f"CSV {len(df)} / 화면 {shown_rows}")
    check(f"T-11 {label}: 한글 보존", "수원국" in "".join(df.columns) or "사업명" in "".join(df.columns), ", ".join(df.columns[:5]))
    summary = ex.get("summary", "")
    missing = [m for m in must_have if m not in summary]
    check(f"T-11 {label}: 요약에 핵심 수치·격차 사유", not missing, "누락: " + ", ".join(missing) if missing else summary.splitlines()[0])
    if SAVE_DIR:
        SAVE_DIR.mkdir(parents=True, exist_ok=True)
        (SAVE_DIR / ex["filename"]).write_bytes(raw)
        (SAVE_DIR / (ex["filename"] + ".summary.txt")).write_text(summary, encoding="utf-8")


at = AppTest.from_file(MAIN, default_timeout=180).run()
at.session_state["active_tab"] = "CRS vs 산림청 비교"
at.session_state["v3_item"] = "UNALLOC"
at.run()
verify_export(at, "View 3 미배분·다자만", len(at.dataframe[0].value),
              ["미배분·다자 항목만", "$180.87M", "$241.54M", "74.9%", "산림청 51.8% vs CRS 27.9% (+23.9%p)", "격차 사유", "소관 기관 범위", "KOICA"])

at = view4(v4_status="UNMATCHED")
shown = len(at.dataframe[0].value)
verify_export(at, "View 4 미매칭", shown, ["상태=미매칭", "미매칭 59", "목적코드 상이: 비-312xx 49건", "공표 시차 7건", "CRS 미등재 의심 3건"])
df4 = pd.read_csv(io.BytesIO(export_of(at)["csv"]), encoding="utf-8-sig")
check("T-11 View 4 CSV에 미매칭 사유 열", "미매칭 사유" in df4.columns and df4["미매칭 사유"].notna().all())

at = AppTest.from_file(MAIN, default_timeout=180).run()
# View 1 랭킹은 기본 Top-8만 펼쳐 보이지만 필터 결과는 '전체 27개' 분류 → CSV는 필터 결과 전체(27행)
check("T-11 View 1 화면 필터 결과 27개 분류", "(전체 27개)" in text(at))
verify_export(at, "View 1 국가별 순위표", 27, ["$180.87M", "51.8%", "몽골"])
at.session_state["active_tab"] = "연도별·마커 추이"
at.run()
verify_export(at, "View 2 연도별 추이표", 20, ["몽골", "$22.88M", "$36.66M", "2022년"])
at = view4(v4_keyword="ZZZZ_NONE")
ex = export_of(at)
check("T-11 0건 필터 → 헤더만 있는 CSV(0행), 예외 없음", not at.exception and ex.get("rows") == 0)

failed = [r for r in results if not r[1]]
print(f"\n총 {len(results)}개 중 통과 {len(results) - len(failed)}개, 실패 {len(failed)}개")
for r in failed:
    print("  FAIL:", r[0], "|", r[2])
sys.exit(1 if failed else 0)
