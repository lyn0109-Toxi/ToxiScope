# NDSRI 출처 자료 확대·검색·선택 검증

**상태: 전체 소프트웨어 회귀·확대 자료 UI·공개 배포 검증 통과.** 이 문서는 소프트웨어와 공식표 전사/연결의 검토 기록이며 독립 독성학적 예측 성능이나 ICH 규제 수용성의 인증서가 아니다.

| 추적 항목 | 기록 |
| --- | --- |
| 기준 commit | `ba3e5e7cdbad1718719c4f75746dd5c6630a50fe` |
| 작업 branch | `codex/ndsri-reference-expansion` |
| 최종 구현 commit·동결 manifest | 구현 `f141f09697bfc79c9a95a5e850df4950b8cc03f3` · [12개 파일 동결 manifest](../../outputs/validation/ndsri-review/frozen-source-manifest.json) |
| 전체 회귀·실서비스 확인 | 2,778개 고유 primary 테스트·31개 subtest 통과. 공개 앱 다운로드와 기관별 근거 연결 확인. |

[기계 판독 요약](ndsri-validation-2026-12-31-summary.json)에 현재 수치와 배포 결과를 보존한다.

## 포함된 자료와 역할

현재 자료집은 **133개 기관별 reference / 116개 정규 그래프**다. FDA 17행과 EMA 116행을 합친 reference 수이며, 같은 그래프의 기관별 행은 합쳐서 하나의 보편적 한도로 만들지 않는다. 기존 6종의 12개 기준행 ID·값을 유지하고 121개 reference를 추가했다.

공식 FDA의 API 관계와 원문 구조/확정된 이름·CAS 연결로 **NDSRI 역할을 확인한 것은 48개 reference / 37개 그래프**다. 역할을 확정하지 않은 새 73행은 `source_not_classified`로 유지한다. 이들을 NDSRI로 추정해 수를 부풀리지 않는다. 나머지 12행은 기존 소분자 기준행이다. 133 reference 전체를 “133종 NDSRI”라고 부르면 안 된다.

[자료집](../../core/data/nitrosamine_intake_sources.json), [재현 builder](../../scripts/build_ndsri_catalogue.py), [원문 검토](ndsri-source-review.md), [source audit](../../outputs/validation/ndsri-review/catalogue-source-audit.json)에 원문 행·결정·제외 이유가 남는다. 이 문서 확인 시 자료집 SHA-256은 `ea5de931ccb96ffb9ee9f8dd6b18e066c400600c6e1e9080e7547118c136a61d`다. 최종 동결과 일치는 root가 확인해야 한다.

FDA Table 1은 nitrosation 위치별 `-1`, `-2` 등을 별개 구조로 연결하며, API의 표 등재는 제품에서 해당 불순물이 검출됐다는 뜻이 아니다. Source 열의 약물 형태와 nitrosamine의 구조를 혼동하지 않는다. [FDA 현행 AI 표와 설명](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/cder-nitrosamine-impurity-acceptable-intake-limits).

EMA는 Appendix 1의 개별 참고값과 Appendix 2 CPCA 방법·Appendix 3 EAT를 구분한다. 현재 확인한 안내는 Q&A Rev.24 및 Appendix 1 Rev.14를 연결한다. CPCA 범주는 게시값이며 이 앱이 새로 계산한 category나 ICH class가 아니다. 숫자 AI가 아닌 NMI 등의 원문을 1500으로 치환하지 않는다. [EMA 공식 안내와 원문 링크](https://www.ema.europa.eu/en/human-regulatory-overview/post-authorisation/referral-procedures-human-medicines/nitrosamine-impurities/nitrosamine-impurities-guidance-marketing-authorisation-holders).

관할 간 시험·한도 경로도 같다고 가정하지 않는다. 예를 들어 현재 EMA Q10의 적절한 EAT/in-vivo 경로는 FDA의 현행 추가 자료 요구와 구분해야 한다. 이 앱은 게시된 기관별 lifetime 참고값을 보여주며 시험 음성에서 AI를 도출하거나 기관별 승인을 대신하지 않는다. [EMA Q&A, Q10](https://www.ema.europa.eu/en/documents/opinion-any-scientific-matter/nitrosamines-emea-h-a53-1490-questions-answers-marketing-authorisation-holders-applicants-chmp-opinion-article-53-regulation-ec-no-726-2004-referral-nitrosamine-impurities-human-medicinal-products_en.pdf).

## 검색·선택과 안전한 보류

[검색 API](../../core/ndsri_catalogue.py)는 이름·CAS·명시된 alias/parent 정보, 기관과 NDSRI 역할로 로컬 자료를 필터링한다. 기본 표시 25행, 허용 한도 50행이며 match/display/truncated 수를 구분한다. 이름에서 API parent나 NDSRI 역할을 생성하지 않는다.

선택은 현재 자료 hash와 같은 필터로 다시 조회하고 현재 보이는 ID만 허용한다. 복사된 AI·이름·SMILES·선택 가능 flag는 신뢰하지 않는다. 같은 기관·그래프에 후보가 여러 개면 선택/AI 비교를 보류한다. 더 낮은 AI나 첫 행을 암묵적으로 선택하지 않는다. 기관이 다르면 별도의 원문 행으로 유지한다.

후보 변환도 원문 ID/hash를 다시 확인하고 strict 원문 그래프와 기존 identity-provenance 계약을 사용한다. `identity_verified=False`를 유지한다. 단편 제거, 중성화, isotope 제거, stereochemistry 제거 또는 유사체의 AI 차용을 하지 않는다. 출처가 바뀌면 cache·예전 선택을 무효화하고 cache 반환값은 호출자와 분리한다. 검색만으로 구조 분석·QSAR·외부 identity 조회를 자동 실행하지 않는다.

전사 단계에서 단순 RDKit parse가 되더라도 앱 strict stereo-preservation을 통과하지 못하는 원문 행을 발견했다. 원문 stereo를 지워 맞추는 대신 제외 이유를 audit에 보존했고 최종 채택 corpus는 strict parser를 통과한다. 제외·미등재는 안전·AI 부재·generic TTC 적용 허가를 뜻하지 않는다.

## 현재 집중 시험

최종 corpus에서 [카탈로그 시험](../../tests/test_ndsri_catalogue.py) **49 passed**와 [기존 12행 golden 시험](../../tests/test_nitrosamine_intake_sources.py) **42 passed**를 한 번의 실행으로 확인했다. 합계는 이 실행의 **91 passed / 실패 0 / 오류 0 / skip 0**, 3.567초다. JUnit은 `outputs/validation/ndsri-review/catalogue-guards.xml`에 있다. 이전 pre-data 실패/재실행은 여기에 더하지 않는다.

| 확인 범위 | 결과와 해석 |
| --- | --- |
| 신규 자료·기존 12 ID/값 | 원문 metadata·정규 그래프·기관별 분리, 기존 값 유지 |
| 검색/범위 | 명시적 NDSRI 역할, API parent 미추론, 유효한 기관/입력/한도, 표시 밖 ID 보류 |
| 선택·cache·변조 | fresh source 재조회, 복사된 값 무시, hash 변경 무효화, 반환값 불변성 |
| 한 기관의 중복 그래프 | 같은 값/다른 값 모두 selector의 모호한 후보를 보류; 최소 AI 자동 채택 없음 |
| 실제 기관 차이 | 동일 nitroso-diclofenac 그래프를 선택→검토할 때 EMA 78000/FDA 1500 ng/day를 각각 유지; 자동 큰 값/작은 값 선택 없음 |
| 그래프 범위 | isotope·salt·반대 stereo·미지정 stereo에 기존 source AI 차용 없음 |
| 자동 동작 | 네트워크/identity 조회/모델 실행 없이 검색·선택·검토 |
| N-nitroso/CoC guard | 아래 전수 기술 확인 통과 |

전수 guard 시험은 **채택 133개 reference / 116개 고유 그래프 모두**를 확인했다. NDSRI로 확인한 48 reference/37 그래프도 이 범위에 포함된다. 각 source 그래프에서 `review_nitrosamine_context`와 실제 구조 평가의 N-nitroso 인식, generic TTC intake/concentration 보류를 확인했다. 적절한 음성 시험을 입력했다고 가정하는 합성 attestation을 추가해도 자동 Class 5 후보·채택 AI·최종 class가 생기지 않았다. 같은 그래프는 실행을 cache하고 각 reference에 결과 연결을 확인했다.

133행 또는 116그래프를 133/116개의 별도 pytest 통과 사례로 추가 합산하지 않는다. 이 sweep는 원문 구조·패턴·보류 로직의 **기술 일관성** 확인이다. 실제 음성 시험, CPCA 효력, 모든 nitrosamine의 생물학적 예측 coverage 검증이 아니다.

확대 자료의 UI 시험은 **24개**, 명시 선택·분석·기관 승계·한영 전환·실패 시 보류 workflow는 **4개** 통과했다. [통합 UI JUnit](../../outputs/validation/ndsri-review/catalogue-workflow-ui.xml), [48개 NDSRI 행의 구조 SVG·출처·AI 연결 확인](../../outputs/validation/ndsri-catalogue/actual-graphics-smoke.json). 검색만으로 HTTP·Java·모델을 실행하지 않는다.

## 전체 회귀와 결과 집계

[집계와 artifact hash](../../outputs/validation/ndsri-review/regression-summary.json)를 확인했다. 첫 shard는 1,353 passed, 두 번째 초기 shard는 1,421 passed·1 failure 및 31 subtests passed였다. 실패는 기존 테스트가 페이지의 첫 SVG를 분석 그림으로 가정한 데서 발생했다. 새 자료집 미리보기와 구분해 committed canonical graph를 선택하도록 테스트를 수정했고, 원자 수·정확한 강조 원자·입력 변경 후 스냅샷 보존 검사를 강화했다. 제품 분석 코드는 바꾸지 않았다. 수정한 workbench 파일 전체 **12 passed**를 확인했다.

최종 집중 guard **91 passed**, 확대 자료 UI·workflow **28 passed**, workbench **12 passed**를 원래 shard 결과에 `(classname, name)` 기준으로 덮어 반영했다. 같은 사례의 재실행을 더하지 않은 결과는 **2,778개 고유 primary 테스트 통과, 실패·오류·skip 0**이다. **31개 subtest 통과**는 별도로 표시한다. 133개 source 행·116개 graph sweep나 SVG 48행을 테스트 수에 추가하지 않았다. 코드·자료·최종 테스트 12개 파일이 cache-free 실행 디렉터리와 바이트 단위로 일치한다.

## 남는 범위와 배포

원 독성시험·AI의 독립 도출·제품 내 발생·분석법·환자 위험·규제 class·채택 규격은 독립 검증하지 않았다. CPCA/LTL/복수 불순물 총노출을 새로 계산하지 않는다. source role 미확정, 미지원 stereo, 복합/모호 target, 숫자가 아닌 한도, interim 및 이번 subset 밖 구조는 자동 적용 대상이 아니다.

[PR #4](https://github.com/lyn0109-Toxi/ToxiScope/pull/4)를 `cb7089421c6d32de3b5d122f9f6bba6a837b30dc`로 병합하고 [공개 앱](https://toxiguard-ai-toxiscope.streamlit.app/)의 새 브라우저 세션에서 확인했다. 133개 공식 행·NDSRI 37개 구조·48개 기관별 행이 표시됐다. 이름 검색, 구조 SVG, 분자식, 출처 날짜·링크와 명시적 분석 버튼을 확인했다.

실서버의 N-nitroso-diclofenac에서 EMA 78000 ng/day와 FDA 1500 ng/day를 각각 선택했다. FDA 값을 미리 보기만 했을 때 기존 EMA 평가가 유지되고, 명시적 분석 후에만 FDA 값과 기관이 승계됐다. 한글→영문→한글 전환 후에도 평가가 유지됐다. CPCA 범주 5는 ICH Class 5와 구분되며 최종 분류·채택 AI는 미결정, 일반 TTC는 보류, 통계 모델은 미실행 상태였다. 실제 시험 자료나 제품 적용 확인을 합성하지 않았다.

실제로 내려받은 두 기관의 JSON에서 source hash·선택 ID·동일 graph가 현재 자료집과 일치했다. 각 JSON의 review와 worker review가 같고, TXT 전체가 JSON narrative와 같았다. [공개 배포 확인 요약](../../outputs/validation/ndsri-review/production-validation-summary.json), [EMA JSON](../../outputs/validation/ndsri-review/production-ema-evidence.json), [EMA TXT](../../outputs/validation/ndsri-review/production-ema-review.txt), [FDA JSON](../../outputs/validation/ndsri-review/production-fda-evidence.json), [FDA TXT](../../outputs/validation/ndsri-review/production-fda-review.txt).

실서버 runtime은 Python 3.14.11, RDKit 2026.9.3, Streamlit 1.69.0, NumPy 2.6.0, pandas 3.1.2였다. 이 확인은 출처·구조·UI·계산·내보내기의 기술적 일치 검증이며 독성학적 결론이나 규제 수용성의 독립 검증을 의미하지 않는다.

