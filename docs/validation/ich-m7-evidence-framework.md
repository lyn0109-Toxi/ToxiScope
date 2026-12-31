# ICH M7·니트로사민 근거 검토 설계

확인: **2026-12-31 UTC**. 아래는 공식 자료를 직접 확인한 검토·시험 요구사항이다. 구현 완료·과학적 검증·규제 수용을 인증하는 문서가 아니다. `candidate`는 전문가 검토 경로이며 최종 class가 아니다. 이 문서의 AI는 **acceptable intake**를 뜻한다.

## 분류별 근거 지도

| 검토 경로 | 확인할 핵심 자료 | 단독으로 부족한 항목 |
| --- | --- | --- |
| Class 1 후보 | 해당 불순물의 변이원성 및 발암성 근거 | 구조 경고·QSAR 양성·종양 보고 하나 |
| Class 2 후보 | 알려진 변이원성; 발암성 자료 상태 확인 | 모티프 일치·예측 양성 |
| Class 3 검토 | 관련 구조 경고; 변이원성 자료 공백 | 위험도 점수·확정 양성 표시 |
| Class 4 후보 | 약물/관련물질과 경고 위치·화학환경의 적절한 비교, 그 reference의 적절한 세균시험 음성 | 같은 SMARTS 명칭·공통 원자 수 |
| Class 5 후보 | 적절한 불순물 세균시험 음성 또는 타당한 상보적 QSAR 평가 등 충분한 해소 근거 | 육안 no-alert·모델 하나의 음성·오류·미수행 |

표의 근거는 §6/Table 1, 인쇄 pp7–8/PDF pp12–13이다. 상보적 expert-rule·statistical 두 방법과 OECD 원칙을 요구하며 전문가 판단은 상충·불명확 결과의 적합성 설명에 쓰인다. 통상적인 적절한 세균시험 음성은 구조 우려를 해소할 수 있다. §3/§7.5의 고효능 cohort에는 별도 판단이 필요하다. [FDA ICH M7(R2), July 2023](https://www.fda.gov/media/170461/download).

일반 M7의 추가 해석: Q1은 변이원성과 더 넓은 유전독성을 구분한다. Q7은 적절한 비발암 동물자료 경로, Q10은 모델 endpoint/algorithm/domain/성능/기전 및 QMRF, Q11은 영역 밖 결과의 추가 평가, Q12는 Ames와 염색체 손상의 구별, Q13–14는 노출·기전이 정당화된 적절한 in-vivo 후속 경로를 설명한다. 따라서 범용 `genotoxicity=negative` 또는 미소핵 음성을 세균시험 음성으로 복사하지 않는다. Class 5도 전체 무독성의 동의어가 아니다. [FDA M7(R2) Q&A, Questions 1, 7, 10–14](https://www.fda.gov/media/170460/download).

## 니트로사민에서 분리할 축

**CPCA potency category 1–5와 ICH M7 Class 1–5는 서로 다른 체계다.** 2023 CPCA §4.A–C는 적용 구조와 제외 구조를 정의하고, 기존 FDA 물질별 권고가 있으면 그 권고를 우선한다. N-nitrosamide/urea/guanidine 및 방향족 고리 안 N-nitroso 등 제외 사례를 α-H 개수만으로 분류하면 안 된다. CPCA 표의 category 4/5에 1500 ng/day가 있다는 사실도 ICH Class 4/5를 뜻하지 않는다. [FDA NDSRI guidance, §IV.A–C, pp6–9](https://www.fda.gov/media/170794/download).

현재 FDA safety-testing 절은 enhanced Ames 음성 하나로 대체 AI를 확정하지 않는다. 1500 ng/day 지원에 두 번째 in-vitro 포유류 변이시험과 in-vitro 대사자료를 추가 요청하며 추가 안전성 자료가 필요할 수 있다. 표준 Ames **양성**은 enhanced 재시험으로 덮지 않는다. 최신 AI 표의 물질·근거·일시적 한도 여부를 구분한다. 따라서 앱의 보수적 초기 정책은 nitrosamine의 음성 모델/시험만으로 Class 5 후보·1500·generic TTC를 해제하지 않는 것이다. 이는 최종 규제 분류 규칙의 완전한 자동 구현이 아니다. [FDA CDER current AI page, “Recommended Safety Testing Methods” and Tables 1–3](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/cder-nitrosamine-impurity-acceptable-intake-limits).

2026-09-24 FDA 업데이트는 니트로사민 LTL 조정을 조건부 허용하는 방향으로 바뀌었다. 따라서 “영구적으로 LTL 불가”도 부정확하다. 이 문서 §II.B–C는 interim AI 제외, 표시된 치료기간·장단기 용법·반복 투여일 등을 고려한다. 앱에 해당 경로를 구현하지 않으면 `not_assessed`로 두고 lifetime 값을 자동 확대하지 않는다. [FDA 2026 LTL update, §II.B–C](https://www.fda.gov/media/195007/download?attachment=).

AI의 존재는 제품 내 발생·검출·관리 적합성을 입증하지 않는다. 공정·부형제 nitrite·저장·포장 맥락과 적절한 확인시험은 별도 검토 대상이다. 여러 니트로사민의 총노출도 개별 물질 통과와 다르다. [FDA Control guidance, §IV.D and Appendix C, September 2024](https://www.fda.gov/media/141720/download).

## 앱 데이터 계약 제안

다음은 위 범위를 보존하기 위한 **ToxiScope 구현 제안**이다. 규제 문서가 아래 필드명이나 체크박스를 요구한다는 뜻은 아니다.

| 영역 | 보존할 필드/상태 |
| --- | --- |
| 대상 결합 | 원 입력, canonical graph, fingerprint, parser policy; parent/impurity/reference 역할 별도 |
| 자료 원문 | 고유 ID, 종말점, test article, 결과 원문, 시험법·S9/균주/노출·조건, 문헌·보고서 locator |
| 출처 확인 | `not_reviewed`, `reviewer_declared_verified`, `quarantined`, `conflicting`; 검토자·확인일·근거 범위 |
| 적정성 | `not_assessed`, `reviewer_declared_adequate`, `inadequate`; 판단 이유와 제한 |
| 참조물질 | 별도 graph/시험 ID, 비교 위치·환경·차이, analogue rationale; 부모 자료 승계 금지 |
| QSAR | 모델/버전/endpoint/원 패킷·AD·QMRF; 두 방법의 적합성·상보성은 별도 검토 |
| AI | 물질·관할·공식 출처/locator·일자, 값/단위, lifetime/interim/조건/만료, 근거 유형 |
| 결과 | 검토 후보·충족/미충족 요건·상충·다음 확인, `final_class=None`, 원본 보존 |

체크박스는 **사용자/전문가의 확인 진술**로 표시한다. 앱이 원시험·물질 동일성·관할 승인을 직접 검증했다고 바꾸지 않는다. URL만 존재하거나 `source_verified=True`라는 기존 필드만 있으면 충분하다고 보지 않는다. 현재 그래프·검토 정책·자료 ID·판단 근거·완료 상태를 함께 연결한다.

증거 없는 값은 `unknown/not_assessed`이며 false/negative/없음으로 변환하지 않는다. 출처 미확인·시험 부적합·상충 자료는 별도 카드에 남기고 후보를 보류한다. 양성/음성을 투표하거나 가장 낮은 위험 결과를 선택하지 않는다. Aniline 등 기존 quarantined 로컬 DB를 전문가 체크 하나로 일반 시험 근거로 복구하지 않는다.

그래픽은 **경로별 요건 지도·자료 상태·상충 관계**를 표현한다. Class 숫자를 확률·위험 순위·검증 점수로 그리지 않는다. 모델 예측, 시험 관찰, CPCA, 공식 AI, 제품 노출을 서로 다른 시각 영역으로 유지한다.

## 검증에 사용할 최소 사례

아래는 **소프트웨어 검증 사례 제안**이다. 생물학적 성능 시험이나 실제 규제 분류 검증 자료가 아니다.

| 사례 | 기대 동작 |
| --- | --- |
| 빈 자료/미수행/잘못된 graph/이전 정책 | 후보 없음 또는 보류; 음성 생성 금지 |
| 구조 경고만 있음 | Class 3 검토 경로; 실험 양성·Class 2로 승격 금지 |
| QSAR 양성만 있음 | 예측 카드; 알려진 변이원/발암 물질 주장 금지 |
| 모델 하나 음성 또는 AD 미확인 | Class 5 QSAR 경로 미충족 |
| 현 hand rules+kNN 모두 no-alert/negative | 상보성·검증 미확립 유지; 자동 Class 5 금지 |
| 불순물 세균음성, 출처/적정성 미확인 | 후보 보류; 확인할 공백 표시 |
| 같은 graph의 적절한 세균음성, 전문가 근거 확인 | 일반 물질 Class 5 검토 후보 가능; 최종 class 없음 |
| 공통 motif뿐인 analogue | Class 4 미충족 |
| reference 음성이나 위치/환경 비교 미완료 | Class 4 미충족 |
| 위치/환경·reference 시험·출처·적정성 확인 | Class 4 검토 후보; 원 reference와 이유 유지 |
| 세균양성+발암자료 미확인 | Class 2 검토 요건/공백 표시; Class 1 자동선택 금지 |
| 적절한 변이원·발암 근거 연결 | Class 1 검토 후보; 물질별 AI는 별도 |
| 적절한 비발암 또는 in-vivo 해소 자료 | 일반 M7 특수 경로 검토; 범용 음성으로 평탄화 금지 |
| 니트로사민 enhanced Ames 음성만 있음 | 자동 Class 5/1500/TTC 해제 금지 |
| CPCA category 5 입력 | ICH Class 5 변환 금지 |
| 제외 CPCA 구조/α-H만 입력 | CPCA category·AI 자동생성 금지 |
| 외국 물질·다른 관할·만료 interim AI | 현재 물질의 채택 AI로 해석 금지 |
| `bool`, NaN, infinity, 0/음수 AI 또는 불명 단위 | 값 거부; 원문은 감사용 보존 |
| ng/day AI와 mg/day 최대투여량 | 농도 차원 확인; `ppm = AI_ng_day / MDD_mg_day`; 계산은 적용성 승인 아님 |
| 복수 니트로사민 개별 값만 통과 | 제품 총노출 적합성은 미평가 유지 |
| graph/name/project/dose/form/source/결과 변경 | 연관 검토 승인의 현행성 취소; 원 스냅샷 보존 |
| JSON/TXT/NORA/그래픽 | 같은 재검증 결과·한계·source 상태; 자료/모델 원형은 명시된 originals에 보존 |

실제 구현의 요구사항 충족 여부는 root의 코드·통합 테스트로 별도 확인해야 한다. 본 문서를 앱 검증 합격의 증거로 사용하지 않는다.
