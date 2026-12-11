"""K-Forest ODA Streamlit 엔트리포인트.

실행: uv run streamlit run app/main.py  → http://localhost:8501
"""

from __future__ import annotations

import sys
from pathlib import Path

# `streamlit run app/main.py`는 app/ 폴더만 sys.path에 넣으므로 프로젝트 루트를 추가한다.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from app import styles  # noqa: E402
from app.data_loader import CRS_PATH, KFS_PATH, try_load_datasets  # noqa: E402
from app.matcher import run_pipeline  # noqa: E402

st.set_page_config(page_title="K-Forest ODA · 산림 ODA 통계 워크스페이스", page_icon="🌲", layout="wide")

TABS = ["수원국·대륙 탐색", "연도별·마커 추이", "CRS vs 산림청 비교", "사업 목록 조회"]


def _file_signature(path: Path) -> tuple[str, float | None]:
    """파일 경로+수정시각. 파일이 바뀌거나 사라지면 캐시가 자동으로 무효화된다."""
    return str(path), (path.stat().st_mtime if path.exists() else None)


@st.cache_data(show_spinner="원천 엑셀 적재 및 매칭 엔진 실행 중…")
def load_all(kfs_sig: tuple, crs_sig: tuple) -> dict:
    kfs, crs, err = try_load_datasets(kfs_sig[0], crs_sig[0])
    if err is not None:
        return {"error": {"message": err.message, "path": err.path, "sheet": err.sheet,
                          "missing": err.missing_columns, "text": err.user_message()}}
    kfs_m, crs_m, pairs = run_pipeline(kfs, crs)
    return {"kfs": kfs_m, "crs": crs_m, "pairs": pairs}


def render_actions(slot, export) -> None:
    """글로벌 액션 슬롯: CSV 내보내기 · 보고서 요약."""
    with slot:
        c1, c2 = st.columns(2)
        if export is None or export.df is None:
            c1.button("⬇ CSV 내보내기", disabled=True, width="stretch", help="현재 화면에 내보낼 데이터가 없습니다.")
            c2.button("보고서 요약", disabled=True, width="stretch")
            return
        csv_bytes = export.csv_bytes()  # 엑셀 한글 호환(UTF-8 BOM)
        # 검증·재현용: 현재 활성 탭의 반출 내용(행 수·요약)을 세션에 남긴다.
        st.session_state["last_export"] = {"filename": export.filename, "rows": len(export.df),
                                           "label": export.label, "summary": export.summary, "csv": csv_bytes}
        c1.download_button("⬇ CSV 내보내기", data=csv_bytes, file_name=export.filename, mime="text/csv",
                           type="primary", width="stretch", key="global_csv",
                           help=f"{export.label or '현재 필터'} 기준 {len(export.df):,}행 (UTF-8 BOM)")
        with c2.popover("보고서 요약 복사", width="stretch"):
            st.caption(f"{export.label} · {len(export.df):,}행 기준 · 우측 상단 복사 아이콘으로 클립보드에 복사하세요.")
            st.code(export.summary or "요약할 내용이 없습니다.", language=None, wrap_lines=True)


def main() -> None:
    styles.inject_css()
    head_left, head_right = st.columns([3, 1.3], vertical_alignment="center")
    with head_left:
        styles.brand_header("산림청 사업목록 2010–2025 · OECD CRS 2006–2024 · 단위 USD 백만")
    action_slot = head_right.container()

    data = load_all(_file_signature(KFS_PATH), _file_signature(CRS_PATH))
    if "error" in data:
        e = data["error"]
        styles.error_banner(
            "원천 데이터를 불러오지 못했습니다",
            e["text"],
            "data/ 폴더에 원천 엑셀 2종(통계 사업 목록(백만달러) (2) (2).xlsx, KOR_2006_2024 (2).xlsx)이 "
            "원래 이름으로 있는지 확인한 뒤 페이지를 새로고침하세요. 원천 파일은 읽기 전용으로만 사용됩니다.",
        )
        render_actions(action_slot, None)
        styles.disable_auto_translate()
        st.stop()

    from app.views import comparison, explorer, projects, trends

    renderers = dict(zip(TABS, [explorer.render, trends.render, comparison.render, projects.render]))
    tabs = st.tabs(TABS, key="active_tab", on_change="rerun")
    active = st.session_state.get("active_tab") or TABS[0]
    export = None
    for name, tab in zip(TABS, tabs):
        with tab:
            if name == active:  # 활성 탭만 렌더링(라우팅)
                export = renderers[name](data)
    render_actions(action_slot, export)
    styles.disable_auto_translate()  # 화면 맨 아래에 두어 빈 요소가 레이아웃을 밀지 않게 한다


main()
