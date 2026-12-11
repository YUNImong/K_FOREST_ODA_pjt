"""T-07(View 2) / T-08(View 3) / T-09(View 4 Master) 헤드리스 검증.

실행: uv run python tests/apptest_t07_t09.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest  # noqa: E402

MAIN = str(ROOT / "app" / "main.py")
results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, observed: str = "") -> None:
    results.append((name, bool(ok), observed))
    print(("PASS" if ok else "FAIL"), name, "|", observed)


def text(at: AppTest) -> str:
    return "\n".join(m.value for m in at.markdown) + "\n" + "\n".join(c.value for c in at.caption)


def chart_peak(at: AppTest, key: str):
    """plotly 차트 JSON에서 ACCENT(#97BF0D, 브랜드 초록) 막대의 연도·값을 찾는다."""
    import base64
    import json

    import numpy as np

    def arr(v):  # plotly 7은 숫자 배열을 {"dtype","bdata"}(base64)로 직렬화한다
        if isinstance(v, dict) and "bdata" in v:
            return np.frombuffer(base64.b64decode(v["bdata"]), dtype=np.dtype(v["dtype"])).tolist()
        return list(v)

    for el in at.get("plotly_chart"):
        spec = json.loads(el.proto.spec)
        for tr in spec["data"]:
            colors = tr.get("marker", {}).get("color")
            if isinstance(colors, list) and "#97BF0D" in colors:
                i = colors.index("#97BF0D")
                return int(arr(tr["x"])[i]), round(float(arr(tr["y"])[i]), 2)
    return None


def goto(at: AppTest, tab: str) -> AppTest:
    at.session_state["active_tab"] = tab
    return at.run()


# ======================= T-07 View 2 =======================
at = goto(AppTest.from_file(MAIN, default_timeout=180).run(), "연도별·마커 추이")
check("T-07 초기 예외 없음", not at.exception, str([e.value for e in at.exception])[:300])
txt = text(at)
check("T-07 몽골 피크 2022 $8.91M (빨간 막대)", chart_peak(at, "v2_chart") == (2022, 8.91), str(chart_peak(at, "v2_chart")))
check("T-07 몽골 KPI 최고 약정 연도 2022년/$8.91M", "2022년" in txt and "$8.91M" in txt)
check("T-07 몽골 산림청 $22.88M vs CRS $36.66M (83건)", "$22.88M" in txt and "$36.66M" in txt and "83건" in txt)
check("T-07 몽골 사업 표 표시", len(at.dataframe) >= 1 and len(at.dataframe[0].value) > 0, f"{len(at.dataframe[0].value)}개 사업")

at.pills(key="v2_quick").set_value("TJK").run()
txt = text(at)
check("T-07 타지키스탄 전환 예외 없음", not at.exception, str([e.value for e in at.exception])[:300])
check("T-07 타지키스탄 피크 2023 $3.68M", chart_peak(at, "v2_chart") == (2023, 3.68), str(chart_peak(at, "v2_chart")))
check("T-07 타지키스탄 산림청 $5.38M", "$5.38M" in txt)
check("T-07 타지키스탄 CRS $5.28M(4건) (2026-12-11 정정 기준값)", "$5.28M" in txt and "4건" in txt)
check("T-07 교차 대조 인사이트 갱신", "타지키스탄 · 산림청 vs OECD CRS" in txt and "산림청이 CRS보다 $0.10M 많습니다" in txt)
at.selectbox(key="v2_select").set_value("KHM").run()
check("T-07 전체 선택기(캄보디아) 동작", "캄보디아 연도별 약정액 추이" in text(at) and not at.exception)
at.segmented_control(key="v2_source").set_value("CRS").run()
check("T-07 CRS 출처 전환 예외 없음", not at.exception and chart_peak(at, "v2_chart") is not None, str(chart_peak(at, "v2_chart")))

# ======================= T-08 View 3 =======================
at = goto(AppTest.from_file(MAIN, default_timeout=180).run(), "CRS vs 산림청 비교")
txt = text(at)
check("T-08 초기 예외 없음", not at.exception, str([e.value for e in at.exception])[:300])
for v in ["$180.87M", "$241.54M", "74.9%", "-$60.67M", "+23.9%p", "51.8% vs 27.9%"]:
    check(f"T-08 전체 구간 KPI '{v}'", v in txt)
check("T-08 2022 최고치 $40.77M vs $41.10M", "2022년 산림청 $40.77M vs CRS $41.10M" in txt)
for v in ["사막화 방지", "40.1% vs 54.0%", "15.1% vs 23.7%", "9.4% vs 21.5%", "8.6% vs 9.5%"]:
    check(f"T-08 리오마커 '{v}'", v in txt)
n_all = len(at.dataframe[0].value)
at.pills(key="v3_item").set_value("UNALLOC").run()
tbl = at.dataframe[0].value
check("T-08 '미배분·다자 항목만' → 대조표 미배분만", (tbl["구분"] == "미배분·다자").all() and len(tbl) < n_all,
      f"{len(tbl)}/{n_all}행: " + ", ".join(tbl["수원국·분류"]))
check("T-08 필터 후에도 KPI 격차 유지(-$60.67M, 74.9%)", "-$60.67M" in text(at) and "74.9%" in text(at))
at.pills(key="v3_item").set_value("COUNTRY").run()
check("T-08 '개별 수원국만'", (at.dataframe[0].value["구분"] == "개별 수원국").all())
at.segmented_control(key="v3_period").set_value("COMMON").run()
txt = text(at)
check("T-08 공통 2010–2024 전환 ($168.14M vs $215.37M)", "$168.14M" in txt and "$215.37M" in txt and not at.exception)

# ======================= T-09 View 4 Master =======================
at = goto(AppTest.from_file(MAIN, default_timeout=180).run(), "사업 목록 조회")
check("T-09 초기 예외 없음 / 285건", not at.exception and len(at.dataframe[0].value) == 285, f"{len(at.dataframe[0].value)}행")

at.segmented_control(key="v4_status").set_value("UNMATCHED").run()
tbl = at.dataframe[0].value
txt = text(at)
check("T-09 ① 미매칭 필터 59건만", len(tbl) == 59 and tbl["상태"].str.contains("미매칭").all(), f"{len(tbl)}행")
check("T-09 ① 사유 배지 99810/2025", "목적코드 상이: 비-312xx 49" in txt and "공표 시차 7" in txt and "CRS 미등재 의심 3" in txt
      and tbl["판정 상세"].str.contains("99810").any() and tbl["판정 상세"].str.contains("2025년").any())

at.segmented_control(key="v4_status").set_value("DUP").run()
tbl = at.dataframe[0].value
check("T-09 ② 중복 의심 필터 23건(T-12 Type B 보정 후), 배지 포함", len(tbl) == 23 and (tbl["중복 의심"] != "").all(), f"{len(tbl)}행")

at.segmented_control(key="v4_status").set_value("ALL").run()
at.multiselect(key="v4_years").set_value([2022]).run()
at.multiselect(key="v4_countries").set_value(["몽골"]).run()
tbl = at.dataframe[0].value
check("T-09 ③ 2022+몽골 → 1400000_2022_001 검색", "1400000_2022_001" in set(tbl["사업번호"]), ", ".join(tbl["사업번호"]))

at.text_input(key="v4_keyword").set_value("ZZZZ_NONE").run()
txt = text(at)
check("T-09 ④ ZZZZ_NONE → 빈 상태, 예외 없음", not at.exception and "조건에 맞는 사업이 없습니다" in txt and len(at.dataframe) == 0,
      str([e.value for e in at.exception])[:200])
check("T-09 ④ 0건에서 비율 '-' 처리", "CRS 연결률(완전+후보) -" in txt)
at.button(key="v4_reset_empty").click().run()
check("T-09 필터 초기화 → 285건 복귀", not at.exception and len(at.dataframe[0].value) == 285)

failed = [r for r in results if not r[1]]
print(f"\n총 {len(results)}개 중 통과 {len(results) - len(failed)}개, 실패 {len(failed)}개")
for r in failed:
    print("  FAIL:", r[0], "|", r[2])
