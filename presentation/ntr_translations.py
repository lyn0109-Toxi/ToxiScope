"""Display-only NTR vocabulary; assertion values and source text stay intact."""
from .i18n import t


_LABELS = {
    "제안됨": "Proposed", "승인": "Approved", "수정": "Edited", "거절": "Rejected",
    "관찰": "Observation", "예측": "Prediction", "맥락": "Context", "유형 미지정": "Unspecified kind",
    "고객 제공 자료": "Customer evidence", "외부 참고자료": "External reference", "출처 미분류": "Unclassified source",
    "요청 범위 밖": "Not requested", "미확인": "Unconfirmed", "모두 거절": "All rejected",
    "검토 대기": "Review pending", "출처 점검": "Source review", "값 점검": "Value review",
    "유형 점검": "Kind review", "예측 점검": "Prediction review", "범위 점검": "Scope review",
    "값 차이": "Value differences", "출처 연결": "Source linked", "상태 미기록": "State not recorded",
    "미추출 · 근거 유무 미확인": "Not extracted · evidence presence unconfirmed",
    "후보 모두 거절 · 근거 공백 미확정": "All candidates rejected · gap not established",
    "사람 검토 대기": "Human review pending", "출처·연결 검토 필요": "Source/link review needed",
    "관찰 유형 검토 필요": "Observation-kind review needed", "예측 유형 검토 필요": "Prediction-kind review needed",
    "값·형식 검토 필요": "Value/format review needed", "범위 연결 검토 필요": "Scope-link review needed",
    "검토된 값 차이 · 해소 필요": "Reviewed value differences · resolution needed",
    "수동 입력 · 출처 미연결": "Manual entry · no source link",
    "검토·출처 연결 (과학적 타당성 미확인)": "Reviewed/source linked (scientific validity unconfirmed)",
    "문제 정의": "Review question", "제품·후보": "Product/candidate", "AI 모델": "AI model",
    "NAM 자료": "NAM evidence", "보조 근거": "Supporting evidence", "기타 영역": "Other area", "영역 미기재": "Area not recorded",
    "가능한 불일치": "Possible conflicts", "범위 차이": "Scope differences", "근거 연결·검토 공백": "Source/review gaps",
    "출처·연결 확인": "Source/link checks", "비교 범위 미정": "Comparison scope unresolved",
    "값 차이 검토": "Value-difference review", "예측·관찰 차이": "Prediction/observation differences",
    "프로젝트 범위 차이": "Project-scope differences", "상세 평가 범위 밖": "Outside detailed review scope",
    "추출 한계": "Extraction limits", "비교 한계": "Comparison limits", "입력 형식 확인": "Input-format checks",
    "기타 검토 항목": "Other review items", "유형 미기재": "Kind not recorded", "상태 미기재": "State not recorded",
    "근거 유형": "Evidence kind", "출처 구분": "Source classification", "문서 수": "Documents", "건수": "Count",
    "제품": "Product", "노출": "Exposure", "AI 데이터": "AI data", "AI 예측": "AI prediction", "NAM 시험": "NAM assay",
    "후보물질명": "Candidate name", "유효성분/서열": "Active substance/sequence", "표적·작용기전": "Target/mechanism",
    "전달체·제형": "Carrier/formulation", "제품 Modality": "Product modality", "투여경로": "Route",
    "노출 형태": "Exposure pattern", "조직분포": "Biodistribution", "AI 모델명": "AI model name",
    "AI 모델 버전": "AI model version", "학습표본 수": "Training sample size", "독성 양성 비율": "Toxicity-positive fraction",
    "데이터셋 버전": "Dataset version", "데이터 출처": "Data source", "분할전략": "Split strategy",
    "Data leakage 평가": "Data leakage assessment", "출력값 의미": "Output meaning", "성능 신뢰구간": "Performance confidence intervals",
    "개별 예측 입력품질": "Individual prediction input quality", "외부 독립검증": "External independent validation",
    "AI 예측 Endpoint": "AI prediction endpoint", "AI 학습 Modality": "AI training modality", "AI 예측 결과": "AI prediction result",
    "NAM 결과": "NAM result", "NAM 유형": "NAM type", "시험계 기원": "Test-system origin", "포함 세포": "Cell types",
    "양성대조군": "Positive control", "음성대조군": "Negative control", "Carrier-only 대조군": "Carrier-only control",
    "실제 노출": "Measured exposure", "NAM 노출설계": "NAM exposure design", "대사능": "Metabolic competence",
    "재현성": "Reproducibility", "기존 in vivo 근거": "Existing in vivo evidence", "기전 기반 근거": "Mechanistic evidence",
    "동일계열/임상 Class 근거": "Same-class/clinical evidence", "정량적 Biodistribution": "Quantitative biodistribution",
    "사람/임상 근거": "Human/clinical evidence", "PK/TK 근거": "PK/TK evidence",
}


def display_label(value):
    """Translate a known authored label, never arbitrary customer content."""
    if not isinstance(value, str):
        return value
    if value in _LABELS:
        return t(value, _LABELS[value])
    for prefix, english in (("기타 · ", "Other · "), ("기타 검토 상태 · ", "Other review state · ")):
        if value.startswith(prefix):
            return t(prefix, english) + value[len(prefix):]
    return value


def source_kind_label(value):
    labels = {"unclassified": ("미분류", "Unclassified"), "customer_evidence": ("고객 제공 자료", "Customer evidence"),
              "external_reference": ("외부 참고자료", "External reference")}
    return t(*labels[value]) if value in labels else str(value)


def evidence_kind_label(value):
    labels = {"unspecified": ("유형 미지정", "Unspecified"), "observation": ("관찰", "Observation"),
              "prediction": ("예측", "Prediction"), "context": ("맥락", "Context")}
    return t(*labels[value]) if value in labels else str(value)


def option_formatter(options, labeler=display_label):
    """Freeze one render's labels so previous widget callbacks retain its locale."""
    labels = {value: labeler(value) for value in options}
    return lambda value: labels.get(value, str(value))
