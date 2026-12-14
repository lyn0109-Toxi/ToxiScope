"""A reading order for existing results, without deriving or changing results."""
from __future__ import annotations

from html import escape

import streamlit as st

from .i18n import t
from .motion import motion_enabled


_STEPS = {
    "structure": (
        (("입력·구조", "Input and structure"), ("원본 구조와 표시 범위", "Original structure and drawing scope")),
        (("규칙별 신호", "Rule signals"), ("실행 여부와 일치 기록", "Execution status and recorded matches")),
        (("연결 근거", "Linked evidence"), ("시험자료와 적용 범위", "Study records and their scope")),
    ),
    "impurity": (
        (("연결된 물질", "Linked substances"), ("모물질·불순물의 연결", "Parent and impurity links")),
        (("자료의 구분", "Record types"), ("참고 구조와 시험 기록", "Reference structures and study records")),
        (("출처와 조건", "Sources and conditions"), ("원문·범위·미확인 항목", "Original sources, scope and gaps")),
    ),
    "excipient": (
        (("구조·분자량", "Structure and mass"), ("선택한 형태와 값의 기준", "Selected form and basis of the value")),
        (("물성·환경", "Properties and environment"), ("영향 범주와 측정 조건", "Evidence categories and measurement conditions")),
        (("원문 근거", "Original sources"), ("출처와 등급별 적용 범위", "Sources and grade-specific scope")),
    ),
    "dissolution": (
        (("곡선", "Profiles"), ("입력 평균과 측정 시점", "Entered means and sampling times")),
        (("차이", "Differences"), ("시점별 차이와 f2", "Differences by time and f2")),
        (("모형 범위", "Model scope"), ("모형 가정과 불확실성", "Model assumptions and uncertainty")),
    ),
    "project": (
        (("프로젝트 범위", "Project scope"), ("현재 입력과 연결된 결과", "Current inputs and linked results")),
        (("검토 공백", "Review gaps"), ("연결 자료와 미확인 항목", "Linked records and unconfirmed items")),
        (("다음 확인", "Next checks"), ("원문 대조와 검토 기록", "Source comparison and review notes")),
    ),
    "evidence": (
        (("출처", "Sources"), ("문서 분류와 원문", "Document categories and original text")),
        (("주장", "Assertions"), ("관찰·예측·검토 상태", "Observations, predictions and review state")),
        (("차이·공백", "Differences and gaps"), ("범위 차이와 미확인 필드", "Scope differences and unconfirmed fields")),
    ),
}

_STYLE = """<style>
.tg-result-guide{margin:4px 0 20px;color:#284B5A;opacity:1;animation:none;transform:none;}
.tg-result-guide-title{font-size:14px;font-weight:650;line-height:1.6;margin:0 0 8px;color:#3D5968;}
.tg-result-guide-list{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;padding:0;margin:0;list-style:none;}
.tg-result-guide-step{position:relative;isolation:isolate;display:flex;align-items:flex-start;gap:10px;min-width:0;padding:13px 14px;border:1px solid #D5E4EA;border-radius:11px;background:#F7FAFB;opacity:1;animation:none;transform:none;overflow-wrap:anywhere;}
.tg-result-guide-number{display:inline-flex;align-items:center;justify-content:center;width:26px;height:26px;flex:0 0 26px;border-radius:50%;background:#E4EFF2;color:#245A69;font-size:14px;font-weight:650;line-height:1;}
.tg-result-guide-copy{min-width:0;}
.tg-result-guide-copy strong{display:block;font-size:15px;line-height:1.5;font-weight:650;color:#234957;}
.tg-result-guide-copy span{display:block;font-size:14px;line-height:1.65;color:#45626F;margin-top:3px;}
@media(max-width:640px){.tg-result-guide-list{grid-template-columns:minmax(0,1fr);gap:7px;}.tg-result-guide-step{padding:11px 13px;}.tg-result-guide{margin-bottom:16px;}}
</style>"""


def render_result_guide(scene: str) -> None:
    """Show a fixed reading sequence, never an execution or approval state."""
    if not isinstance(scene, str) or scene not in _STEPS:
        return
    title = escape(t("결과를 읽는 순서", "How to read this view"), quote=True)
    steps = []
    for index, (label, description) in enumerate(_STEPS[scene], 1):
        steps.append(f'<li class="tg-result-guide-step" data-stage="{index}">'
                     f'<span class="tg-result-guide-number" aria-hidden="true">{index}</span>'
                     '<span class="tg-result-guide-copy"><strong>' + escape(t(*label)) + '</strong>'
                     '<span>' + escape(t(*description)) + '</span></span></li>')
    enabled = str(motion_enabled() is True).lower()
    st.html(_STYLE + f'<section class="tg-result-guide" data-guide-scene="{scene}" '
            f'data-motion-enabled="{enabled}" aria-label="{title}">'
            f'<p class="tg-result-guide-title">{title}</p><ol class="tg-result-guide-list">' +
            "".join(steps) + '</ol></section>')
