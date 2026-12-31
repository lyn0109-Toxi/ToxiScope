# 일반 화합물 그래픽 PDF 내보내기 검증

검토일: 2026-12-31. 기준 commit: `5f479a3581166800e1d53b15957d272f9d4c33b6`.

**상태: 고유 primary 3,105개와 별도 subtest 31개 통과. 공개 앱 PDF 실제 다운로드·10쪽 전체 육안 검수 완료.**

## 범위

현재 일반 화합물의 입력 구조·구조 경고·저장 QSAR 출력·ICH M7 검토 근거를 같은 입력 범위에 묶어 PDF로 저장하는 소프트웨어 기능을 검증한다. 원 독성시험, 실제 모델 실행의 진위, 물질 동일성, 모델의 외부 예측 성능, 제품 적합성 또는 규제 수용성을 인증하는 문서가 아니다.

저장 모델 출력의 기술적 재해석은 새로운 모델 실행이나 독립적 실험 검증이 아니다. 원 모델 분류와 적용영역에 의해 사용할 수 있는 신호를 구분한다. ADI는 변이원성·안전 확률이 아니며, 모델의 내장 참고 관측은 사용자 시료의 시험 결과가 아니다. 독립적인 방법의 상보성과 앱별 외부 예측력 검증은 별도 검토 대상이다.

## 독립 검증 결과

| 범위 | 확인 사항 |
| --- | --- |
| 입력 연결 | 통과: 구조·원 입력 hash·용량·물질명·프로젝트의 현재 연결 검사. caller와 expected binding을 함께 바꿔도 저장 프로젝트·물질명과 다르면 거부 |
| 경고 | 통과: 현재 20개 규칙과 원자 일치 재검증. 변조 원자·legacy 규칙·실행 건수·원 입력 변경 거부 |
| QSAR | 통과: 저장 packet 재해석으로 변조된 prediction·ADI·요약·최종 class 교정, 다른 그래프·엔진 아티팩트·raw 누락은 결과 보류 |
| 적용영역 | 통과: raw NON-Mutagenic은 보존하되 ADI 0.89·0.64·미기록의 사용 가능 신호는 미확정 유지 |
| ICH M7 | 통과: 기본 후보·최종 class·채택 AI 미결정. 사용자 근거로 계산한 조건부 후보와 독립 시험 검토·최종 결정 구분 |
| 불변성 | 통과: 패키지·반환 자료 분리. 자기 일관적인 checksum을 다시 만든 위조도 현재 원자료 재계산과 다르면 거부 |
| 출처·정책 | 통과: 기관 자료 bytes·과학 소스 bytes·모델 정책 변경 시 기존 snapshot/PDF 거부. 필수 코드 누락 거부, 기관 자료 불가용 시 ICH 근거 보류와 별도 안내 |
| PDF | 통과: KO/EN 실제 생성과 한글·원 모델 분류·ADI·근거 URL 추출. 5개 합성 시나리오 50쪽 렌더·전체 배치와 주요 개별 페이지 육안 확인 |
| 실행 범위 | 통과: HTTP·모델 준비·새 모델 실행을 차단한 상태에서 snapshot과 PDF 생성 |

## 실행 결과

[독립 안전 시험](../../tests/test_compound_export_safety.py)은 cache-free 사본에서 **50 passed, 실패·오류·skip 0, 52.19초**다. [JUnit 원본](../../outputs/validation/compound-export/safety-focused.xml)과 [11개 소스·시험·자료집·폰트 hash](../../outputs/validation/compound-export/independent-frozen-source-manifest.json)를 보존했다. 최종 snapshot 구현 SHA-256은 `6a24113a2e2ab11c732c44556cd5e913d5d2e0d7e49d10d481dfbb78ad4bf0e9`, PDF 구현 SHA-256은 `c45af5299d480d75d8009dfb775a398c585f3d2564c58df3e7b598b76ba67e8d`다.

일반 미실행 구조, 방향족 아민의 원 모델 양성·적용영역 밖 음성·영역 내 음성, 니트로소 구조의 음성 모델과 별도 범위 검토를 5개 합성 시나리오로 생성했다. 각 보고서는 10쪽이며 **총 50쪽의 페이지 밖 텍스트 블록은 0**이다. 전체 페이지 contact sheet와 주요 구조·QSAR·ICH M7·마지막 페이지를 개별 확인해 한글·표·범례의 깨짐·겹침·잘림을 발견하지 못했다. 중간판의 마지막 한 문장 고립은 최종판에서 해결됐으며, 최종판으로 시험과 렌더를 다시 실행했다.

[일반 미실행 보고서 배치](../../outputs/validation/compound-export/benign-ko-contact.png), [영역 밖 모델 출력 배치](../../outputs/validation/compound-export/aromatic-outside-ko-contact.png), [양성 모델 출력과 사용자 근거 배치](../../outputs/validation/compound-export/aromatic-positive-en-contact.png), [실제 PDF·페이지 manifest](../../outputs/validation/compound-export/independent-render-manifest.json)를 보존한다. 첫 4쪽은 구조·규칙 지도·모델과 적용영역·ICH M7 기준의 시각 요약이며, 이후 상세 근거·출처·입력 확인 이력이 이어진다.

합성 packet과 사용자 적절성 확인 fixture는 소프트웨어 경계 검증용이며 실제 시험이나 예측 성능 자료가 아니다. 중간 21개·44개 부분 시험과 49개 반복 실행, 페이지 수, 이전 작업의 통과 수는 중복 가산하지 않는다. 최종 결과는 [요약 JSON](compound-export-validation-2026-12-31-summary.json)에 기록한다.

## 전체 회귀와 최종 소스

기존 2,961개 primary 사례를 이번 작업에서 다시 실행했다. 두 병렬 묶음은 각각 1,434 passed(654.33초), 1,524 passed(703.67초)이고 NTR 화면 3건은 기존 코드와 기본 3초 제한을 유지해 별도 실행하여 모두 통과했다(8.91초). 이 일정은 이전 작업에서 나타난 병렬 실행 중 시간 초과를 고려한 것이며 시험을 생략하거나 제한을 늘린 것이 아니다. 이번 실행의 최초 실패는 0이다.

최종 동결한 내보내기 5개 모듈의 **144개 사례가 모두 통과**했다(139.89초): snapshot 49개, PDF 22개, 독립 경계 50개, 다운로드 UI 15개, 실제 워크벤치 흐름 8개다. 구조·이름·프로젝트·용량·제형 변경 후 기존 PDF 제거, 빈 이름 입력, 저장 모델 packet의 실제 PDF 전달과 입력 불변성을 포함한다.

4개 XML의 `(classname, name)` 합집합은 최종 collect-only 3,105개와 정확히 일치하며 누락·추가·중복·실패·오류·skip은 0이다. 별도 subtest 31개는 primary에 합산하지 않는다. [회귀 집계와 원본 XML](../../outputs/validation/compound-export/regression-summary.json)을 보존했다. 최종 manifest 13개 파일은 검사 사본과 일치하며 기존 과학 core·폰트·NDSRI helper 등 12개 파일은 기준 소스와 같다.

구현은 [`afc73823`](https://github.com/lyn0109-Toxi/ToxiScope/commit/afc73823f87bd44cf86e53441ed068d05eb754f3), 공개 배포 merge는 [`9d9843da`](https://github.com/lyn0109-Toxi/ToxiScope/commit/9d9843da3a42c8c337195d2aae7ae3bf00d3ea30), 변경 검토는 [PR #7](https://github.com/lyn0109-Toxi/ToxiScope/pull/7)이다. 추가 런타임 의존성은 없다.

## 배포 확인

[공개 앱](https://toxiguard-ai-toxiscope.streamlit.app/)에서 Aniline / `Nc1ccccc1`을 직접 입력해 구조 신호를 분석한 뒤 `검토·내보내기 → 그래픽 PDF 만들기 → 화합물 검토 PDF 저장`으로 실제 파일을 받았다. 통계 모델은 새로 실행하지 않았다.

다운로드 PDF는 10쪽, 95,590 bytes다. 물질명·원 입력 구조·구조 경고·20개 규칙·QSAR 미실행·ICH M7 충족/누락 기준·공식 근거 URL이 포함된다. 10쪽을 다시 렌더해 페이지 밖 텍스트 블록 0을 확인하고 각 페이지의 한글·분자 그림·범례·표·출처·마지막 안내문을 육안 검수했다. 깨짐·겹침·잘림·고립 문장은 발견하지 못했다. [공개 다운로드 manifest](../../outputs/validation/compound-export/production-download-manifest.json)와 [실제 화면](../../outputs/validation/compound-export/production-download-controls.jpg)을 보존한다.

로컬 앱에서도 한글·영문 각 10쪽 PDF를 실제로 받았고, 언어 변경 후 이전 다운로드가 제거됨을 확인했다. 일반 화합물 보고서는 현재 분석 결과와 검토 입력에 묶여 있으며 기존 NDSRI 비교 PNG·PDF 기능도 회귀검사에 포함했다.
