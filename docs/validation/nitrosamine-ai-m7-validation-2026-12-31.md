# 니트로사민 AI·ICH M7 근거 검토 검증 기록

**상태: 소프트웨어 기능 검증 및 선택한 공개 배포 시나리오 확인 완료.** 독립 생물학적·규제 검증과 구분한다. 이 문서의 AI는 acceptable intake다.

| 추적 항목 | 초안 기준 |
| --- | --- |
| 기준 commit | `a927d8c4342aa9e63ef667be1437aba2caa56766` |
| 작업 branch | `codex/nitrosamine-ai-m7-review` |
| 최종 구현 commit | `963a2166c8353deb9b9527b8b3cddd66437fc9f4` |
| 소스 동결 manifest | [최종 변경 소스 manifest](../../outputs/validation/intake-review/final-changed-source-manifest.json) |
| 전체 회귀 고유 결과 | **최종 고유 2,701 primary + 별도 31 subtests 통과** (전체 동결 실행 후 영향 파일·선택 사례 재검증, 단일 전체 all-pass 실행 아님) |
| 배포 commit·실서비스 확인 | [공개 배포 12개 확인](../../outputs/validation/intake-review/production-validation-summary.json), merge `11998c12d0f58310dad59c7b17ae34bae6c510d6` |

기계 판독 요약은 [동반 JSON](nitrosamine-ai-m7-validation-2026-12-31-summary.json)에 있다. 이 두 파일은 아직 최종 릴리스 증명서가 아니다.

## 구현 범위

[검토 엔진](../../core/intake_review.py)은 현재 분자 그래프와 입력 복용량에 공식 AI 참고값·사용자 근거 기록을 연결한다. 단일 불순물 농도 시나리오는 `농도 ppm × 약물 mg/day = 불순물 ng/day`, 참고 농도는 `AI ng/day ÷ 약물 mg/day = ppm`으로 계산한다. 출처 적용 조건과 단일 불순물 범위의 확인 전에는 노출 비율을 해석하지 않는다. 숫자 비교는 안전·적합·출하 판정이 아니다.

[폼](../../presentation/intake_review_form.py)은 관할, 선택 농도, 시험별 결과·URL·적정성, 비교 물질과 검토자 진술을 받는다. [그래픽](../../presentation/intake_classification_review.py)은 공식표 참고값과 입력 노출량을 같은 ng/day 축에 놓고, 다섯 분류의 충족·미충족 근거를 매트릭스와 차트로 표시한다. 기존 로컬 PNG 방법 가이드와 짧은 안내 모션을 사용하며 motion off/reduced-motion을 지원한다. 막대 길이는 위험·확률·검증 점수가 아니다.

적용한 검토는 JSON·TXT·worker report에 같은 재검증 상태로 반영된다. 원본과 이전 기록은 명시된 저장 필드로 보존한다. 입력·용량·정책·자료집 결합이 달라진 저장 검토는 보류하며, 보류 기록을 다시 읽었다고 자동으로 current로 되돌리지 않는다. 모델 업데이트도 부모 구조·기존 출처·다른 워크스페이스를 대체하지 않는다.

## 공식 값과 출처 확인 범위

[공식 출처 검토 기록](nitrosamine-ai-source-review.md)과 [로컬 자료집](../../core/data/nitrosamine_intake_sources.json)은 **6개 물질 × FDA/EMA = 12개 record**를 보존한다. 물질명·CAS·정규 구조, 단위, 기관, 게시 근거·원표 위치·날짜가 각각 남는다. 두 기관의 값을 하나의 보편적 규격으로 합치지 않는다.

| 물질 | CAS | FDA / EMA lifetime 참고 AI, ng/day |
| --- | --- | ---: |
| NDMA | 62-75-9 | 96 / 96 |
| NDEA | 55-18-5 | 26.5 / 26.5 |
| NMBA | 61445-55-4 | 1500 / 1500 |
| NMPA | 614-00-6 | 100 / 100 |
| NIPEA / NEIPA | 16339-04-1 | 400 / 400 |
| NDIPA | 601-77-4 | 1500 / 1500 |

값·구조·원표 전사의 확인 근거와 남은 한계는 위 출처 검토 문서에 있다. FDA 표 기준일은 2026-09-24다. EMA landing page의 2026-10-13 및 표제의 2026-10-01·참조번호 차이는 별도로 보존했다. 원 독성시험을 재현하거나 AI를 독립 도출한 작업이 아니다. 자료집에 없는 물질은 허용·안전·부재로 해석하지 않는다.

초안 시점 자료집 SHA-256: `89003b5a796d07fdeeb68e22931b71bf10287c9efe45329c7fab9b35e581260b`. 최종 동결 소스와 일치하는지는 root의 최종 manifest로 확인해야 한다.

## 조건부 ICH M7 경로

다음은 **현재 구현된 검토 후보 경로**다. 원문 해석의 전체 범위는 [공식 근거 설계](ich-m7-evidence-framework.md)에 기록했다.

| 경로 | 현재 후보에 필요한 기록 |
| --- | --- |
| Class 1 | 적정성·출처를 검토했다고 진술한 세균 변이원성 양성 및 발암성 양성 |
| Class 2 | 같은 방식으로 기록한 세균 양성과 발암성 자료 없음의 검토 |
| Class 3 | 현재 구조 경고, 세균·발암성 자료 없음의 명시적 검토 |
| Class 4 | 자료 없음 검토, 별도 비교 구조의 관련 query 일치, 음성 세균시험 적정성 및 같은 경고 환경의 전문가 진술 |
| Class 5 | 일반 물질의 적절한 세균시험 음성에 관한 출처·적정성·검토자 진술 |

미검토는 자료 없음이 아니다. URL·적정성 체크·검토자 이름은 **사용자의 확인 진술**이며 앱이 원시험을 독립 검증했다는 뜻이 아니다. 상충·불명확 자료는 투표로 해소하지 않는다. 모든 경로에서 `final_class=None`, `adopted_ai_ng_day=None`을 유지한다. 기존 Aniline 등 잘못 연결된 로컬 출처의 quarantine을 시험 근거로 승격하지 않는다.

니트로사민/cohort에서 Class 4·5 **자동 후보를 보류**하는 것은 이 초기 자동화 범위의 제한이다. 해당 class의 법적 금지나 어떤 전문가 평가로도 불가능하다는 주장이 아니다. 일반 물질의 적절한 비발암 자료·정당화된 in-vivo 후속, 외부의 적절한 상보적 QSAR 등 특수 경로도 자동 구현하지 않았다. 기존 hand-authored 규칙+kNN을 검증된 상보적 쌍으로 간주해 Class 5를 만들지 않는다.

CPCA potency category와 ICH class는 다르다. 공식표에 게시된 CPCA category 5/1500 값이 있어도 ICH Class 5나 프로젝트 채택 AI가 되지 않는다. enhanced Ames 음성만으로 1500을 생성하거나 generic TTC를 복구하지 않는다. standalone CPCA 계산, LTL 배수 적용, 복수 니트로사민 총노출 배분도 구현 범위 밖이다. 최신 FDA/EMA의 조건부 LTL 정책이 존재하므로 “니트로사민 LTL은 항상 금지”라고 설명하지 않는다.

## 검증 결과

최초 전체 동결 실행은 2,697개 primary 중 14개가 실패했다. 영문 메뉴의 표시값 직렬화, 원본 패키지·이전 서술 보존, 새 분류 설명과 충돌한 과거 문자열 단언을 보완했으며 AppTest 시간 초과도 후속 실행에서 확인했다. 원본 결과를 숨기거나 제외하지 않았다. [초기 shard 1](../../outputs/validation/intake-review/full-1.xml), [초기 shard 2](../../outputs/validation/intake-review/full-2.xml).

마지막 변경과 재실행을 같은 test identity에 대체해 집계하면 **고유 2,701 primary와 별도 31 subtests가 모두 통과**한다. 전체 동결 실행과 영향 파일·선택 사례 재시험의 조합이며, 단일 전체 all-pass 호출을 뜻하지 않는다. [최종 고유 집계](../../outputs/validation/intake-review/final-regression-summary.json).

| 실행 범위 | 결과 | 원 기록 |
|---|---:|---|
| 엔진·공식표·그래픽·패키지 | 168 passed | [JUnit](../../outputs/validation/intake-review/final-core.xml) |
| 언어 전환·관련 화면 | 25 passed | [JUnit](../../outputs/validation/intake-review/locale-rerun.xml) |
| 영향 파일 중간 재검증 | 67 passed / 6 failed | [JUnit](../../outputs/validation/intake-review/affected-rerun.xml) |
| 마지막 원본 보존·UI·시간 초과 사례 확인 | 61 passed | [JUnit](../../outputs/validation/intake-review/final-integrity.xml) |

실행은 서로 겹치므로 숫자를 합산하지 않는다. 마지막 61개 실행은 중간의 이전 서술 보존 3실패와 UI timeout 3실패를 포함해 확인했다. 추가된 테스트는 합성 reviewer attestation과 산술·소프트웨어 fixture이며 실제 독성시험 자료가 아니다. 혼합 단편·동위원소 입력은 개별 불순물 후보로 자동 분류하지 않는다.

## 공개 배포 확인

[PR #3](https://github.com/lyn0109-Toxi/ToxiScope/pull/3)의 구현 코드 `963a2166c8353deb9b9527b8b3cddd66437fc9f4`를 배포했다. 실제 서버에서 FDA·EMA NDMA 96 ng/day, 근거 위치·CAS·기준일, EMA 문서 표제일/landing 날짜 분리, 한글·영문·선택 탭 유지, PNG/차트·5분류 근거 매트릭스를 확인했다.

합성 비교 시나리오 1.2 ppm × 10 mg/day는 12 ng/day, 참고값 대비 0.125×, 참고 농도 9.6 ppm이다. 실제 고객 시료나 시험 결과를 나타내지 않는다. 최종 class와 프로젝트 채택 AI는 미결정, generic TTC는 보류를 유지한다. 실제 다운로드한 JSON의 review와 worker report가 같으며 TXT와 JSON narrative도 일치한다. [배포 확인 12건](../../outputs/validation/intake-review/production-validation-summary.json), [실서버 합성 시나리오 JSON](../../outputs/validation/intake-review/production-reference-scenario.json), [TXT](../../outputs/validation/intake-review/production-review.txt).

독립 생물학적 예측 성능, 원시험의 과학적 적정성, 환자 위험, 규제 class·AI 채택 및 ICH 규제 수용성의 검증은 확립하지 않는다. 게시된 AI 표와 근거 검토 기능은 전문적인 제품별 평가를 지원한다.
