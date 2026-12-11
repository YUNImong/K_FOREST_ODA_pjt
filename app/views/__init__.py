"""4개 화면 모듈. 각 모듈의 render(data)는 전역 액션(CSV·보고서 요약)에 넘길 ViewExport를 반환한다."""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd


@dataclass
class ViewExport:
    """현재 활성 탭·필터 기준 반출 데이터."""

    df: pd.DataFrame
    filename: str
    summary: str = ""
    label: str = ""
    extra: dict = field(default_factory=dict)

    def csv_bytes(self) -> bytes:
        """엑셀에서 한글이 깨지지 않도록 UTF-8 BOM(utf-8-sig)으로 인코딩한 CSV."""
        return self.df.to_csv(index=False).encode("utf-8-sig")
