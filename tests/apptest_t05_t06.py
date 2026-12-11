"""T-05(앱 셸·4탭·오류 배너) / T-06(View 1) 헤드리스 검증.

실행: uv run python tests/apptest_t05_t06.py
원천 data/ 파일은 건드리지 않고, 파일 누락은 모듈 경로 상수를 임시로 바꿔 재현한다.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest  # noqa: E402

import app.data_loader as dl  # noqa: E402

MAIN = str(ROOT / "app" / "main.py")
TABS = ["수원국·대륙 탐색", "연도별·마커 추이", "CRS vs 산림청 비교", "사업 목록 조회"]
results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, observed: str = "") -> None:
    results.append((name, ok, observed))
    print(("PASS" if ok else "FAIL"), name, "|", observed)


def page_text(at: AppTest) -> str:
    return "\n".join(m.value for m in at.markdown)


def new_app() -> AppTest:
    return AppTest.from_file(MAIN, default_timeout=120)


# ---------------- T-05: 4탭 전환 ----------------
at = new_app().run()
check("초기 실행 예외 없음", not at.exception, str([e.value for e in at.exception])[:200])
check("4개 탭 존재", [t.label for t in at.tabs] == TABS, str([t.label for t in at.tabs]))
check("브랜드 헤더 렌더링", "K-Forest ODA" in page_text(at) and "산림 ODA 통계 워크스페이스" in page_text(at))
for name in TABS[1:] + TABS[:1]:
    at.session_state["active_tab"] = name
    at.run()
    check(f"탭 전환: {name}", not at.exception, str([e.value for e in at.exception])[:200])

# ---------------- T-05: 파일 누락 시 오류 배너 ----------------
orig = dl.KFS_PATH
dl.KFS_PATH = ROOT / "data" / "__임시_이름변경__.xlsx"
try:
    at_err = new_app().run()
    txt = page_text(at_err)
    check("파일 누락 시 크래시 없음", not at_err.exception, str([e.value for e in at_err.exception])[:200])
    check("오류 배너에 누락 경로 표시", "원천 데이터를 불러오지 못했습니다" in txt and "__임시_이름변경__.xlsx" in txt,
          next((line for line in txt.splitlines() if "kf-error" in line), "")[:200])
    check("오류 시 탭 미표시", len(at_err.tabs) == 0)
finally:
    dl.KFS_PATH = orig

# ---------------- T-06: View 1 ----------------
at = new_app().run()
txt = page_text(at)
for expect in ["$180.87M", "285건", "27개", "54.6%", "$98.69M", "51.8%", "$93.62M", "지도에 표시되지 않는 미배분"]:
    check(f"① 산림청 초기 KPI '{expect}'", expect in txt)
rank = at.dataframe[0].value
check("① 랭킹 1위 = 그외 지역 또는 다수국가", rank.iloc[0]["수원국"].startswith("그외"), rank.head(3).to_string())

at.toggle(key="v1_unalloc").set_value(False).run()
txt = page_text(at)
rank = at.dataframe[0].value
check("② 토글 해제 후 예외 없음", not at.exception)
check("② 미배분 콜아웃 숨김", "지도에 표시되지 않는 미배분" not in txt)
check("② 개별국 1위 몽골 $22.88M", rank.iloc[0]["수원국"] == "몽골" and round(rank.iloc[0]["약정액"], 2) == 22.88,
      f"{rank.iloc[0]['수원국']} {rank.iloc[0]['약정액']:.2f}")
check("② 랭킹에서 미배분 분류 제외", not rank["수원국"].str.contains("미배분").any())

at.toggle(key="v1_unalloc").set_value(True).run()
at.segmented_control(key="v1_source").set_value("CRS").run()
txt = page_text(at)
check("③ CRS 전환 예외 없음", not at.exception)
for expect in ["$241.54M", "403건", "51개", "64.3%", "$155.32M", "27.9%", "$67.45M"]:
    check(f"③ CRS KPI '{expect}'", expect in txt)

at.segmented_control(key="v1_source").set_value("KFS").run()
for code, name, k_amt in [("MNG", "몽골", "$22.88M"), ("IDN", "인도네시아", "$18.97M")]:
    at.session_state["v1_country"] = code
    at.run()
    txt = page_text(at)
    check(f"④ 드릴다운 {name}", f">{name} <" in txt and k_amt in txt and not at.exception)
at.session_state["v1_country"] = "MNG"
at.run()
txt = page_text(at)
check("④ 몽골 CRS 대조 $36.66M·83건", "$36.66M" in txt and "83건" in txt)

at.pills(key="v1_continent").set_value("AFRICA").run()
rank = at.dataframe[0].value
check("대륙 필터(아프리카) 랭킹", set(rank["수원국"]) <= {"토고", "중앙아프리카공화국", "에티오피아"} and not at.exception,
      ", ".join(rank["수원국"]))

failed = [r for r in results if not r[1]]
print(f"\n총 {len(results)}개 중 통과 {len(results) - len(failed)}개, 실패 {len(failed)}개")
sys.exit(1 if failed else 0)
