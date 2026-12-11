"""원천 엑셀 적재·정규화 모듈 (FR-01).

- `data/` 폴더의 원천 엑셀 2종은 읽기 전용으로만 연다(pandas.read_excel).
- 산림청(KFS) 사업목록과 OECD CRS 데이터를 공통 스키마(수원국 코드·국문/영문명·대륙·미배분 여부)로 정규화한다.
- Streamlit에 의존하지 않으므로 CLI(`uv run python -c ...`)에서도 그대로 검증할 수 있다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
KFS_PATH = DATA_DIR / "통계 사업 목록(백만달러) (2) (2).xlsx"
CRS_PATH = DATA_DIR / "KOR_2006_2024 (2).xlsx"
KFS_SHEET = "사업목록"
CRS_SHEET = "KOR_2006-2024"

MISSING_TEXT = "미기재"

KFS_REQUIRED_COLUMNS = [
    "사업번호", "보고년도", "CRS번호", "대륙명", "수원국", "사업실시기관명", "사업구분",
    "양자/다자간 구분", "원조유형", "원조유형코드", "사업명(한글)", "사업명(영문)", "사업분야",
    "사업분야코드", "SDGs", "사업개시(예정)일", "사업완공(예정)일", "사업설명",
    "생물의 다양성", "기후변화 완화", "기후변화 적응", "사막화",
    "약정액 [백만달러]", "지출액 [백만달러]", "회수액 [백만달러]", "순지출액 [백만달러]",
    "비구속성 금액 [백만달러]", "부분 비구속성 금액 [백만달러]", "구속성 금액 [백만달러]", "약정일",
]
CRS_REQUIRED_COLUMNS = [
    "RECIPIENT", "Recipient", "SECTOR", "Sector", "CHANNEL", "Channel", "MODALITY", "Modality",
    "FLOW_TYPE", "PRICE_BASE", "MD_ID", "TIME_PERIOD", "OBS_VALUE", "BASE_PER", "DONOR_AGENCY",
    "OECD_ID", "DONOR_PROJECT_ID", "REGION", "CHANNELDELIVERY_NAME", "SHORT_DESCRIPTION",
    "PROJECT_TITLE", "LONG_DESCRIPTION", "SDG_FOCUS", "BIODIVERSITY", "CLIMATE_MITIGATION",
    "CLIMATE_ADAPTATION", "DESERTIFICATION", "AMOUNT_TIED", "AMOUNT_UNTIED", "AMOUNT_PARTIALLY_UNTIED",
]

# ---------------------------------------------------------------------------
# 대륙·수원국 표준 매핑
# ---------------------------------------------------------------------------
CONTINENT_LABELS = {
    "ASIA": "아시아",
    "AMERICAS": "아메리카",
    "AFRICA": "아프리카",
    "OCEANIA": "오세아니아",
    "EUROPE": "유럽",
    "UNALLOC": "미배분·다자",
}

# 표준 코드 → (국문명, 영문명, 대륙, 미배분 여부)
# 코드는 CRS `RECIPIENT` 값(ISO3 또는 *_X 광역 코드)을 그대로 사용한다.
COUNTRIES: dict[str, tuple[str, str, str, bool]] = {
    # 미배분·광역
    "DPGC_X": ("그외 지역 또는 다수국가 (미배분)", "Developing countries unspecified", "UNALLOC", True),
    "S_X": ("아시아 지역 (미배분)", "Asia unspecified", "ASIA", True),
    "A_X": ("아메리카 지역 (미배분)", "America unspecified", "AMERICAS", True),
    "O_X": ("오세아니아 지역 (미배분)", "Oceania unspecified", "OCEANIA", True),
    "S4_S7_X": ("동남아시아 지역 (미배분)", "Southern and Central Asia unspecified", "ASIA", True),
    # 아시아
    "CHN": ("중국", "China (People’s Republic of)", "ASIA", False),
    "IDN": ("인도네시아", "Indonesia", "ASIA", False),
    "KHM": ("캄보디아", "Cambodia", "ASIA", False),
    "LAO": ("라오스", "Lao People’s Democratic Republic", "ASIA", False),
    "MNG": ("몽골", "Mongolia", "ASIA", False),
    "MYS": ("말레이시아", "Malaysia", "ASIA", False),
    "PHL": ("필리핀", "Philippines", "ASIA", False),
    "THA": ("태국", "Thailand", "ASIA", False),
    "TLS": ("동티모르", "Timor-Leste", "ASIA", False),
    "VNM": ("베트남", "Viet Nam", "ASIA", False),
    "AFG": ("아프가니스탄", "Afghanistan", "ASIA", False),
    "KAZ": ("카자흐스탄", "Kazakhstan", "ASIA", False),
    "KGZ": ("키르기스스탄", "Kyrgyzstan", "ASIA", False),
    "MMR": ("미얀마", "Myanmar", "ASIA", False),
    "PAK": ("파키스탄", "Pakistan", "ASIA", False),
    "TJK": ("타지키스탄", "Tajikistan", "ASIA", False),
    "TKM": ("투르크메니스탄", "Turkmenistan", "ASIA", False),
    "UZB": ("우즈베키스탄", "Uzbekistan", "ASIA", False),
    # 아메리카
    "CRI": ("코스타리카", "Costa Rica", "AMERICAS", False),
    "DOM": ("도미니카공화국", "Dominican Republic", "AMERICAS", False),
    "GTM": ("과테말라", "Guatemala", "AMERICAS", False),
    "HND": ("온두라스", "Honduras", "AMERICAS", False),
    "HTI": ("아이티", "Haiti", "AMERICAS", False),
    "SLV": ("엘살바도르", "El Salvador", "AMERICAS", False),
    "ARG": ("아르헨티나", "Argentina", "AMERICAS", False),
    "BOL": ("볼리비아", "Bolivia", "AMERICAS", False),
    "COL": ("콜롬비아", "Colombia", "AMERICAS", False),
    "ECU": ("에콰도르", "Ecuador", "AMERICAS", False),
    "GUY": ("가이아나", "Guyana", "AMERICAS", False),
    "PER": ("페루", "Peru", "AMERICAS", False),
    "PRY": ("파라과이", "Paraguay", "AMERICAS", False),
    # 아프리카
    "TUN": ("튀니지", "Tunisia", "AFRICA", False),
    "CAF": ("중앙아프리카공화국", "Central African Republic", "AFRICA", False),
    "CIV": ("코트디부아르", "Côte d’Ivoire", "AFRICA", False),
    "COD": ("콩고민주공화국", "Democratic Republic of the Congo", "AFRICA", False),
    "ETH": ("에티오피아", "Ethiopia", "AFRICA", False),
    "MDG": ("마다가스카르", "Madagascar", "AFRICA", False),
    "MOZ": ("모잠비크", "Mozambique", "AFRICA", False),
    "NGA": ("나이지리아", "Nigeria", "AFRICA", False),
    "RWA": ("르완다", "Rwanda", "AFRICA", False),
    "TGO": ("토고", "Togo", "AFRICA", False),
    "TZA": ("탄자니아", "Tanzania", "AFRICA", False),
    "UGA": ("우간다", "Uganda", "AFRICA", False),
    "ZMB": ("잠비아", "Zambia", "AFRICA", False),
    # 오세아니아·유럽
    "SLB": ("솔로몬제도", "Solomon Islands", "OCEANIA", False),
    "SRB": ("세르비아", "Serbia", "EUROPE", False),
}

# 대시보드 KPI '미배분·다자 비중'의 집계 대상(그외 다수국가 + 아시아 광역 미배분).
# 원천 요약 시트 기준값(산림청 $93.62M / CRS $67.45M)과 일치하도록 핵심 2개 분류만 포함한다.
# 그 밖의 소규모 광역 미배분(아메리카·오세아니아·동남아시아)은 is_unallocated=True로 지도에서만 제외한다.
KPI_UNALLOC_CODES = {"DPGC_X", "S_X"}

KO_TO_CODE = {ko: code for code, (ko, _en, _cont, _u) in COUNTRIES.items()}

RIO_COLUMNS = {
    "rio_biodiversity": ("생물의 다양성", "BIODIVERSITY", "생물다양성"),
    "rio_mitigation": ("기후변화 완화", "CLIMATE_MITIGATION", "기후변화 완화"),
    "rio_adaptation": ("기후변화 적응", "CLIMATE_ADAPTATION", "기후변화 적응"),
    "rio_desertification": ("사막화", "DESERTIFICATION", "사막화 방지"),
}
# 산림청 리오마커 문구 → 공통 코드(2=주요, 1=부수, 0=해당없음, -1=미기재)
KFS_RIO_CODE = {
    "관련내용이 주요(1차적) 목적인 경우": 2,
    "관련내용이 부수적(2차적) 목적인 경우": 1,
    "해당사항 없음": 0,
}
RIO_LABELS = {2: "주요(1차)", 1: "부수(2차)", 0: "해당 없음", -1: MISSING_TEXT}

AGENCY_GROUPS = {
    "Korea International Cooperation Agency": "KOICA",
    "Ministry of Foreign Affairs and Trade": "외교부",
    "Miscellaneous": "산림청 등(Miscellaneous)",
}


# ---------------------------------------------------------------------------
# 예외
# ---------------------------------------------------------------------------
@dataclass
class DataLoadError(Exception):
    """사용자에게 그대로 보여줄 수 있는 원천 데이터 적재 오류."""

    message: str
    path: str | None = None
    sheet: str | None = None
    missing_columns: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        super().__init__(self.message)

    def __str__(self) -> str:  # 스택트레이스 대신 이 문장을 출력한다.
        return self.user_message()

    def user_message(self) -> str:
        parts = [self.message]
        if self.path:
            parts.append(f"경로: {self.path}")
        if self.sheet:
            parts.append(f"시트: {self.sheet}")
        if self.missing_columns:
            parts.append("누락 컬럼: " + ", ".join(self.missing_columns))
        return " | ".join(parts)


# ---------------------------------------------------------------------------
# 공통 유틸
# ---------------------------------------------------------------------------
_WS = re.compile(r"\s+")


def clean_text(value) -> str:
    """앞뒤 공백 제거 + 연속 공백 축약. 결측은 '미기재'."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return MISSING_TEXT
    text = _WS.sub(" ", str(value)).strip()
    return text if text and text.lower() != "nan" else MISSING_TEXT


def _rel(path: Path) -> str:
    try:
        return str(Path(path).resolve().relative_to(PROJECT_ROOT)).replace("\\", "/")
    except ValueError:
        return str(path)


def _read_sheet(path: Path, sheet: str, required: list[str]) -> pd.DataFrame:
    path = Path(path)
    if not path.exists():
        raise DataLoadError("원천 엑셀 파일을 찾을 수 없습니다. data/ 폴더에 파일이 있는지 확인하세요.", path=_rel(path))
    try:
        book = pd.ExcelFile(path, engine="openpyxl")
    except Exception as exc:  # 손상 파일·권한 문제 등
        raise DataLoadError(f"엑셀 파일을 열 수 없습니다({type(exc).__name__}). 파일이 손상되었거나 다른 프로그램에서 잠겨 있는지 확인하세요.", path=_rel(path)) from None
    with book:
        if sheet not in book.sheet_names:
            raise DataLoadError(f"필수 시트가 없습니다. (보유 시트: {', '.join(book.sheet_names)})", path=_rel(path), sheet=sheet)
        df = pd.read_excel(book, sheet_name=sheet)
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise DataLoadError("필수 컬럼이 누락되었습니다.", path=_rel(path), sheet=sheet, missing_columns=missing)
    if df.empty:
        raise DataLoadError("시트에 데이터 행이 없습니다.", path=_rel(path), sheet=sheet)
    return df


def _num(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce").fillna(0.0).astype(float)


def _attach_country(df: pd.DataFrame, codes: pd.Series) -> pd.DataFrame:
    info = codes.map(COUNTRIES)
    df["recipient_code"] = codes
    df["recipient_ko"] = info.map(lambda t: t[0] if isinstance(t, tuple) else MISSING_TEXT)
    df["recipient_en"] = info.map(lambda t: t[1] if isinstance(t, tuple) else MISSING_TEXT)
    df["continent"] = info.map(lambda t: t[2] if isinstance(t, tuple) else "UNALLOC")
    df["continent_ko"] = df["continent"].map(CONTINENT_LABELS)
    df["is_unallocated"] = info.map(lambda t: bool(t[3]) if isinstance(t, tuple) else True)
    df["kpi_unalloc"] = codes.isin(KPI_UNALLOC_CODES)
    return df


# ---------------------------------------------------------------------------
# 데이터셋별 정규화
# ---------------------------------------------------------------------------
def normalize_kfs(raw: pd.DataFrame) -> pd.DataFrame:
    df = pd.DataFrame(index=raw.index)
    df["source"] = "KFS"
    df["project_id"] = raw["사업번호"].map(clean_text)
    df["year"] = pd.to_numeric(raw["보고년도"], errors="coerce").fillna(0).astype(int)
    df["crs_id"] = pd.to_numeric(raw["CRS번호"], errors="coerce").astype("Int64")

    recipient_ko = raw["수원국"].map(clean_text)
    unknown = sorted(set(recipient_ko) - set(KO_TO_CODE))
    if unknown:
        raise DataLoadError("수원국 표준 매핑에 없는 값이 있습니다. data_loader.COUNTRIES를 갱신하세요: " + ", ".join(unknown),
                            path=_rel(KFS_PATH), sheet=KFS_SHEET)
    df = _attach_country(df, recipient_ko.map(KO_TO_CODE))
    df["region_raw"] = raw["대륙명"].map(clean_text)

    df["project_type"] = raw["사업구분"].map(clean_text)
    df["is_new_commitment"] = df["project_type"].str.startswith("신규약정")
    df["bi_multi"] = raw["양자/다자간 구분"].map(clean_text)
    df["aid_type"] = raw["원조유형"].map(clean_text)
    df["aid_type_code"] = raw["원조유형코드"].map(clean_text)
    df["title_ko"] = raw["사업명(한글)"].map(clean_text)
    df["title_en"] = raw["사업명(영문)"].map(clean_text)
    df["sector_name"] = raw["사업분야"].map(clean_text)
    df["sector_code"] = pd.to_numeric(raw["사업분야코드"], errors="coerce").fillna(0).astype(int)
    df["is_forestry_sector"] = df["sector_code"].astype(str).str.startswith("312")
    df["agency_name"] = raw["사업실시기관명"].map(clean_text)
    df["agency_name_en"] = raw["사업실시기관"].map(clean_text) if "사업실시기관" in raw else MISSING_TEXT
    df["agency_code"] = raw["사업실시기관코드"].map(clean_text) if "사업실시기관코드" in raw else MISSING_TEXT
    df["submitting_agency"] = raw["자료제출기관"].map(clean_text) if "자료제출기관" in raw else MISSING_TEXT
    df["fund_type"] = raw["자금형태"].map(clean_text) if "자금형태" in raw else MISSING_TEXT
    df["sdgs"] = raw["SDGs"].map(clean_text)
    df["start_date"] = raw["사업개시(예정)일"].map(clean_text)
    df["end_date"] = raw["사업완공(예정)일"].map(clean_text)
    df["commit_date"] = raw["약정일"].map(clean_text)
    df["description"] = raw["사업설명"].map(clean_text)

    for col, (kfs_col, _crs_col, _label) in RIO_COLUMNS.items():
        df[col] = raw[kfs_col].map(lambda v: KFS_RIO_CODE.get(clean_text(v), -1)).astype(int)

    df["commitment_usd_m"] = _num(raw["약정액 [백만달러]"])
    df["disbursement_usd_m"] = _num(raw["지출액 [백만달러]"])
    df["recovery_usd_m"] = _num(raw["회수액 [백만달러]"])
    df["net_disbursement_usd_m"] = _num(raw["순지출액 [백만달러]"])
    df["untied_usd_m"] = _num(raw["비구속성 금액 [백만달러]"])
    df["partially_untied_usd_m"] = _num(raw["부분 비구속성 금액 [백만달러]"])
    df["tied_usd_m"] = _num(raw["구속성 금액 [백만달러]"])
    df["row_no"] = range(1, len(df) + 1)  # 원본 엑셀 데이터 행 순번(헤더 제외)
    return df.reset_index(drop=True)


def normalize_crs(raw: pd.DataFrame) -> pd.DataFrame:
    df = pd.DataFrame(index=raw.index)
    df["source"] = "CRS"
    codes = raw["RECIPIENT"].map(clean_text)
    unknown = sorted(set(codes) - set(COUNTRIES))
    if unknown:
        raise DataLoadError("CRS 수원국 코드가 표준 매핑에 없습니다. data_loader.COUNTRIES를 갱신하세요: " + ", ".join(unknown),
                            path=_rel(CRS_PATH), sheet=CRS_SHEET)
    df = _attach_country(df, codes)
    df["recipient_en_raw"] = raw["Recipient"].map(clean_text)
    df["region_raw"] = raw["REGION"].map(clean_text)
    df["year"] = pd.to_numeric(raw["TIME_PERIOD"], errors="coerce").fillna(0).astype(int)
    df["obs_value"] = _num(raw["OBS_VALUE"])
    df["md_id"] = pd.to_numeric(raw["MD_ID"], errors="coerce").astype("Int64")
    df["oecd_id"] = pd.to_numeric(raw["OECD_ID"], errors="coerce").astype("Int64")
    df["donor_project_id"] = raw["DONOR_PROJECT_ID"].map(clean_text)
    df["donor_agency"] = raw["DONOR_AGENCY"].map(clean_text)
    df["agency_group"] = df["donor_agency"].map(lambda a: AGENCY_GROUPS.get(a, a))
    df["sector_code"] = pd.to_numeric(raw["SECTOR"], errors="coerce").fillna(0).astype(int)
    df["sector_name"] = raw["Sector"].map(clean_text)
    df["modality"] = raw["MODALITY"].map(clean_text)
    df["modality_name"] = raw["Modality"].map(clean_text)
    df["channel"] = pd.to_numeric(raw["CHANNEL"], errors="coerce").fillna(0).astype(int)
    df["channel_name"] = raw["Channel"].map(clean_text)
    df["channel_delivery_name"] = raw["CHANNELDELIVERY_NAME"].map(clean_text)
    df["flow_type"] = raw["FLOW_TYPE"].map(clean_text)
    df["price_base"] = raw["PRICE_BASE"].map(clean_text)
    df["base_per"] = pd.to_numeric(raw["BASE_PER"], errors="coerce").fillna(0).astype(int)
    df["title"] = raw["PROJECT_TITLE"].map(clean_text)
    df["short_description"] = raw["SHORT_DESCRIPTION"].map(clean_text)
    df["long_description"] = raw["LONG_DESCRIPTION"].map(clean_text)
    df["sdg_focus"] = raw["SDG_FOCUS"].map(clean_text)
    for col, (_kfs_col, crs_col, _label) in RIO_COLUMNS.items():
        df[col] = pd.to_numeric(raw[crs_col], errors="coerce").fillna(-1).astype(int)
    df["amount_tied"] = _num(raw["AMOUNT_TIED"])
    df["amount_untied"] = _num(raw["AMOUNT_UNTIED"])
    df["amount_partially_untied"] = _num(raw["AMOUNT_PARTIALLY_UNTIED"])
    df["row_no"] = range(1, len(df) + 1)
    return df.reset_index(drop=True)


def load_datasets(kfs_path: str | Path = KFS_PATH, crs_path: str | Path = CRS_PATH) -> tuple[pd.DataFrame, pd.DataFrame]:
    """원천 엑셀 2종을 읽기 전용으로 적재·정규화한다. 실패 시 DataLoadError."""
    kfs_raw = _read_sheet(Path(kfs_path), KFS_SHEET, KFS_REQUIRED_COLUMNS)
    crs_raw = _read_sheet(Path(crs_path), CRS_SHEET, CRS_REQUIRED_COLUMNS)
    return normalize_kfs(kfs_raw), normalize_crs(crs_raw)


def try_load_datasets(kfs_path: str | Path = KFS_PATH, crs_path: str | Path = CRS_PATH):
    """(kfs, crs, error) 형태로 반환한다. 앱에서 크래시 없이 오류 배너를 띄우는 용도."""
    try:
        kfs, crs = load_datasets(kfs_path, crs_path)
        return kfs, crs, None
    except DataLoadError as err:
        return None, None, err
