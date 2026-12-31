# NDSRI 비교 그래픽·근거 연결 검증

검토일: 2026-12-31. 기준 commit: `45ce16388251307957ffdbfebbf3d0d6f6cdacf6`.

**현재 상태: 전체 소프트웨어 회귀·최종 비교 화면·공개 배포 검증 통과.** 이 문서는 소프트웨어·출처 연결·표시 의미를 검증한다. 독성 예측 성능, 원 독성시험, 제품별 위험이나 규제 수용성을 독립 인증하지 않는다.

## 비교 데이터와 해석

기존 자료집의 NDSRI 범위는 **37개 정규 그래프·48개 기관별 참고 행(EMA 37·FDA 11)**이다. 동일 그래프의 FDA와 EMA 값은 별도 행으로 유지한다. 예를 들어 N-nitroso-diclofenac의 자료집 값은 EMA 78000 ng/day, FDA 1500 ng/day다. 수치가 더 큰 값을 자동 채택하거나 기관을 합쳐 하나의 한도로 만들지 않는다. 전체 자료집의 관계 미확정 항목을 NDSRI 수에 더하지 않는다.

구조 경고는 현재 20개 규칙의 로컬 실행·원자 연결 결과다. 규칙 일치 수·패턴 발생 수·강조 원자 수는 서로 다른 지표이며 위험도, 독성 강도, 확률 또는 독립적인 반응 부위 수로 해석하지 않는다. N-nitroso/cohort 문맥에서 일반 TTC의 자동 적용을 보류한다. 비교 화면에서 외부 조회와 통계 QSAR를 실행하지 않는다.

ICH M7 패널은 기본적으로 연구 자료를 검토하지 않은 상태다. 구조 경고가 있다는 사실만으로 Class 3를 확정하지 않고, CPCA 효력 범주 5를 ICH Class 5로 표시하지 않는다. 현재 패키지의 검토 기록은 같은 그래프·기관·자료집·입력·정책으로 새로 검증되는 한 행에만 연결한다. 다른 물질이나 기관 행으로 자동 전파하지 않는다. 사용자가 적절성을 확인한 기록도 원 시험의 독립 검토와 구분하며, 조건부 후보·최종 분류·채택 AI를 별도로 표시한다.

## 공식 근거 확인

- FDA 현행 표는 CPCA 기반 AI와 물질별 자료/read-across 기반 AI를 구분한다. API 등재가 제품 내 불순물 검출을 뜻하지 않으며, 표의 참고값은 실제 노출 측정값이 아니다. [FDA AI 표와 적용 설명](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/cder-nitrosamine-impurity-acceptable-intake-limits).
- ICH M7(R2)는 N-nitroso 구조를 cohort of concern에 포함하고 구조·시험·관련 물질 등 근거에 따라 분류를 검토한다. 본 앱의 CoC Class 4·5 자동 후보 보류는 지원 범위의 제한이며 모든 규제 경로에 대한 금지 선언이 아니다. [ICH M7(R2), FDA 2023](https://www.fda.gov/media/170461/download).
- EMA 현행 안내는 Q&A Rev.24 및 Appendix별 AI·CPCA·EAT 자료를 연결하고, 적격 조건에서의 LTL 접근도 다룬다. 이 비교 기능은 게시된 lifetime AI를 표시하며 LTL 조정·새 CPCA·총 불순물 노출을 계산하지 않는다. [EMA 현행 안내](https://www.ema.europa.eu/en/human-regulatory-overview/post-authorisation/referral-procedures-human-medicines/nitrosamine-impurities/nitrosamine-impurities-guidance-marketing-authorisation-holders).

## 독립 경계 시험

[안전 시험](../../tests/test_ndsri_comparison_safety.py)은 cache-free 실행에서 **21 passed, 실패·오류·skip 0**을 확인했다. JUnit: `outputs/validation/ndsri-comparison/safety-focused.xml`(5.801초). 이 실행의 대상 소스·테스트 hash와 대기 항목은 [기계 판독 요약](ndsri-comparison-validation-2026-12-31-summary.json)에 기록한다.

| 확인 범위 | 결과 |
| --- | --- |
| 실제 NDSRI 48행 | 원문 ID·그래프·기관·AI·basis·CPCA·출처 위치/날짜 일치, 37개 그래프 확인 |
| 기본 상태 | 현재 20개 규칙 실행, 원문 AI 분리, 자료 미검토·미결정 class/AI·TTC 보류 |
| 현재 패키지 | 한 그래프·한 기관의 조건부 기록만 연결, 나머지 47행은 미검토 유지 |
| 복사·변조 | 파생 class·AI·행렬·가짜 모델 결과 대신 현재 원문과 엔진 재실행 결과 사용 |
| stale·정책·용량 | 자료집 hash·검토 버전·입력 결합·용량·정책 불일치 시 해당 검토 보류 |
| 일관돼 보이는 규칙 부분집합 | 저장 SMARTS 자체의 atom audit가 통과해도 현재 전체 규칙과 다르면 overlay 보류 |
| 차트 데이터·누락값 | 48개 AI point와 336개 ICH 상태 cell 연결, 양의 log 축, CPCA 5≠ICH 5, 미검토 수치 None, 보류값 — 표시 |
| 실행 실패 | 구조 실행 보류 시 경고 수를 0으로 치환하지 않고 None 유지 |
| 검토 적절성·기관 격리 | 미확인 positive 기록이 후보를 만들지 않음, EMA 기록의 FDA 자동 전파 없음 |
| 반환값·표시 제한 | 호출자 변조가 원자료/cache에 전파되지 않음, 숨겨진 행 수와 truncation 구분 |

합성 positive·negative·적절성 확인·URL은 경계 조건을 실행하는 테스트 fixture다. 실제 시험을 검토했거나 해당 물질이 그 결과를 가진다고 주장하지 않는다. 48행 전수 확인을 48개의 별도 pytest 통과 사례로 더하지 않는다. 이 21개도 전체 회귀 집계에 중복 가산하지 않는다.

## 최종 구현과 화면 확인

검증한 구현 commit은 `0f5d45426a0e102dea6d788c05681f142476b593`다. [11개 파일의 최종 동결 manifest](../../outputs/validation/ndsri-comparison/frozen-source-manifest.json)에 소스·테스트 hash와 cache-free 실행 위치를 기록했다. 공식 자료집과 기존 과학 계산 정책은 유지했다.

세 차트는 같은 구조 행을 공유한다. 구조 경고 행렬, 기관별 양수 AI 로그 차트, ICH C1–C5 근거 경로·조건부 후보·최종 상태를 나란히 표시한다. 기본 8종, 최대 12종을 선택할 수 있으며 전체 37종이 선택 대상이다. 이름순이며 위험도 순위가 아니다. 현재 연결된 그래프가 기본 선택에 포함된다. 원자 위치 확대는 실제 규칙 일치 원자만 강조한다.

1312×750 브라우저에서 초기 입력 열의 잘림을 발견해 비교 화면을 전체 너비로 표시하도록 수정했다. 입력 영역에는 compact 열기 버튼을 두고, 분석 후에는 독립된 NDSRI 비교 탭을 유지한다. 비교를 열지 않은 일반 구조 화면은 비교 엔진을 실행하지 않는다. 후보·최종 열, 긴 물질명 tooltip, 기관별 shape·색상과 날짜·원문 링크를 확인했다. 연결 검토 건수는 기술적 바인딩이며 사람의 시험자료 검토 완료 건수가 아님을 명시했다.

[전체 너비 미리보기](../../outputs/validation/ndsri-comparison/local-chart-layout-final.jpg), [현재 EMA 검토와 FDA 참고값을 함께 표시한 화면](../../outputs/validation/ndsri-comparison/local-chart-current-review-final.jpg). PNG 네이티브 다운로드는 추가 자동화 시도에서 시간 초과로 확인하지 못해 통과 항목에 포함하지 않았다.

## 전체 회귀와 재검증

초기 전체 회귀는 2,857개 primary 중 2,855 passed·2 failed였고, 31개 subtest는 통과했다. 하나는 다단편 물성 UI의 TPSA 선택 rerun이 45초 제한을 넘은 경우였다. 그 전 cLogP 보류·경고·원본 보존 검사는 통과했다. 새 비교를 숨겨진 화면에서 미리 계산하지 않도록 구조를 바꾼 후 해당 화면을 포함해 다시 검증했다. timeout 기준을 늘려 통과시키지 않았다.

다른 하나는 bootstrap이 모듈을 갱신한 뒤 테스트가 이전 모듈 별칭을 monkeypatch한 문제였다. 현재 모듈을 다시 가져와 같은 snapshot과 patch 대상으로 사용하도록 테스트를 고쳤고 기존 누락값 검증 조건을 유지했다. bootstrap 뒤 혼합 순서 smoke도 통과했다.

최종 변경의 영향을 받는 AppTest 포함 파일과 비교 관련 **50개 파일**을 재실행해 **620+342=962 passed**, 실패·오류·skip 0을 확인했다. 초기 전체 결과에서 같은 `(classname, name)` 사례를 최종 결과로 교체한 집계는 **2,861개 고유 primary 테스트 통과**, 별도 **31개 subtest 통과**다. 전수 48행·37그래프, 반복 실행, 27개 visual·31개 core·21개 안전 집중 검사를 다시 더하지 않았다. [기계 판독 회귀 집계](../../outputs/validation/ndsri-comparison/regression-summary.json).

## 배포와 적용 범위

[PR #5](https://github.com/lyn0109-Toxi/ToxiScope/pull/5)를 `4b91c6c5a09151e941923579479c219351e01e6a`로 병합한 뒤 공개 앱의 새 세션에서 확인했다. 초기 compact 버튼이 전체 너비 미리보기를 열고, CAS 66505-80-4의 EMA 구조를 명시적으로 분석하면 NDSRI 비교 탭이 선택됐다. 37개 구조·48개 기관별 기록, 기본8개 중 현재 Diclofenac 포함, FDA1500/EMA78000 ng/day의 별도 점을 확인했다. ICH 상태는 EMA 현재 행에만 연결되고 FDA와 다른 구조의 근거는 미검토로 유지됐다.

비교 대상을8개에서7개로 바꾼 뒤 한글→영문→한글 전환에서도 선택과 검토가 유지됐다. 실제 저장한 JSON에서 원문·선택 ID·현재 자료집 hash·동일 graph를 확인했고, review와 worker review가 같고 TXT 전체가 JSON narrative와 같았다. 최종 class·채택 AI는 미결정, 일반 TTC는 보류, 통계 모델은 이 검토에서 미실행이었다. 내려받은 파일은 브라우저 정리 전에 검증 폴더에 복사해 보존했다.

[실서비스 확인 요약](../../outputs/validation/ndsri-comparison/production-validation-summary.json), [실제 JSON](../../outputs/validation/ndsri-comparison/production-evidence.json), [실제 TXT](../../outputs/validation/ndsri-comparison/production-review.txt). Runtime: Python3.14.11·RDKit2026.9.3·Streamlit1.69.0·NumPy2.6.0·pandas3.1.2. 원 독성시험·예측 정확도·CPCA/AI의 독립 도출·제품별 발생·최종 ICH M7 class·규제 수용성은 이 기술 검증의 대상이 아니다.
