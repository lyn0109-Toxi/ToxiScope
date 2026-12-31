# ToxiScope 화학구조 기반 검토 기능 검증 보고서

검토일: 2026-12-31. 완료 확인: 2026-12-31 03:52:54 UTC. 상태: **소프트웨어 기능 검증·선정 배포 사례 확인 완료 — 명시한 범위 내 조건부 사용**.

이번 검토의 결론은 ToxiScope를 입력 화학구조의 기술값 계산, 출처가 연결된 자료의 탐색, 제한적인 구조 경고와 분해 가설을 준비하는 도구로 한정하면 사용할 수 있다는 것입니다. 실제 시료의 성분 확증·함량·유연물질 정량, 검증된 유전독성 예측, 최종 ICH M7 분류를 제공하는 도구로 확인되지는 않았습니다. 아래 수정은 로컬 코드에 반영됐고, 최초 실패를 포함한 전체 범위 점검과 직렬 재시험을 완료했습니다. PR 1 병합 후 공개 앱의 변경된 기능 범위 안내와 Aniline 재평가·내보내기를 확인했습니다. Atorvastatin·염/다단편·오류 입력·영문 화면과 Acetaminophen 복구까지 선정 사례의 실제 배포 확인을 완료했습니다.

## 먼저 확인해야 할 실질적 한계

- 원시험 보고서와 독립적인 실험 데이터 세트를 대조하여 독성 근거를 재판정하는 검증은 수행하지 않았습니다. 일부 공개 요약을 보유한 것과 원시험의 적절성·완전성이 검증된 것은 다릅니다.
- 독립적인 통계 기반 QSAR 모델, 검증된 적용영역(AD), 외부 예측 성능·민감도·특이도·강건성 자료, 보정된 예측 확률은 없습니다. 현재 5개 SMARTS 경고의 실행 점검은 독성 모델의 성능 검증이 아닙니다.
- HPLC/LC-MS/NMR 등의 원자료를 통한 시료 성분 동정, 표준품 대조, 피크 정량 엔진과 실험 검량선·상대반응계수(RRF)·회수율·정밀성·LOD/LOQ 데이터 세트가 없습니다. 화학구조 입력만으로 실제 약물의 성분·함량·유연물질 함량을 확증할 수 없습니다.
- 분해 규칙에서 원자·동위원소·전하의 보존 여부를 확인하는 검사는 기술적인 필요조건입니다. 이를 통과해도 실제 생성물, 반응 경로, 생성 조건·속도·수율 또는 예측 정확도가 입증되지 않습니다.
- 이번 코드 회귀 통과는 소프트웨어 동작에 관한 증거입니다. 분석법 밸리데이션, 독성 모델 밸리데이션, 특정 제품에 대한 규제 적합성·승인과 구분해야 합니다.

ICH M7(R2)는 상보적인 전문가 규칙 기반 및 통계 기반 두 방법과 전문가 검토를 포함한 평가를 다룹니다. 현재 앱의 제한 규칙 세트만으로 해당 평가가 완성됐다고 볼 수 없습니다. [ICH M7(R2), FDA 제공 최종본](https://www.fda.gov/media/170461/download). OECD의 모델·예측 평가 틀은 정의된 종말점·알고리즘·적용영역과 성능 자료 등의 평가를 요구합니다. [OECD (Q)SAR Assessment Framework, 2판](https://www.oecd.org/en/publications/q-sar-assessment-framework-guidance-for-the-regulatory-assessment-of-quantitative-structure-activity-relationship-models-and-predictions-second-edition_bbdac345-en.html).

분석 절차는 사용 목적과 보고 범위에 맞는 실험적 성능 자료가 필요합니다. 현재 앱에는 이를 평가할 원자료나 엔진이 없습니다. 검출·정량한계는 해당 분석 목적에 적절한 경우 평가해야 하며, 모든 종류의 동정 시험에 같은 기준을 적용한다는 뜻은 아닙니다. [ICH Q2(R2), FDA](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/q2r2-validation-analytical-procedures), [ICH Q14, FDA](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/q14-analytical-procedure-development).

## 검증 범위와 판정

| 층위 | 이번 확인 | 판정 |
|---|---|---|
| 소프트웨어 기능 | 입력·그래프·출처 바인딩·격리·단위 환산·보고·버전 경계의 독립 점검과 집중 회귀 | 전체 범위 점검과 직렬 재시험 완료. 공개 앱의 선정 화면·내보내기 사례 확인 완료 |
| 자료 무결성 | 이름/구조 그래프 및 원 출처 오류 3건을 재현하고 정상 경로에서 제외 | 로컬 수정. 제외 사유와 원출처를 감사 자료에 보존 |
| QSAR·분해 과학적 타당성 | 규칙 수와 보유 근거, 실제 실패 입력, 예측 범위를 확인 | 과학적 예측 검증 미확립 |
| 시료 동정·함량·유연물질 정량 | 분석 원자료·표준품·검량선·분석법 성능 엔진의 존재 확인 | 미지원 |
| 제품별 규격·최종 M7·규제 수용성 | 필요한 독립 모델/전문가 평가/제품 노출 자료 확인 | 이번 검토로 확정 불가 |

## 요구사항별 검증 매트릭스

| ID | 요구사항 | 현재 동작/보완 | 검증 증거 | 사용 판정 |
|---|---|---|---|---|
| R01 | 화학구조 입력 | 엄격 SMILES·원자가·입체·동위원소·단편·표준화 왕복 일치. 잘못된 입력/이름/CX 부가정보 거부 | 독립 80개 점검 통과 | 입력 그래프 검토용 조건부 사용 |
| R02 | 성분 후보·출처 | 명시적 이름/CAS/CID 후보 선택·원 제공 구조 그래프/식별자 연결·잘못된 Atorvastatin 로컬 후보 제외·별도 외부동의 | 후보 바인딩·격리 회귀 수행 | 참고 후보 탐색 가능; 시료/표준품 동일성 확증 아님 |
| R03 | 구조·물성 | 분자식/MW/TPSA는 전체 입력 구조의 계산값. 다단편 cLogP null 및 이유·차트 보류; 0으로 대체 안함 | 로컬 다단편 물성 회귀와 공개 한국어/영문 cLogP 보류 화면 확인. 공개 JSON은 그래프 단편2·언어 전후 평가 동일성만 확인 | 계산 기술값 비교 가능; 혼합비·실측 물성 아님 |
| R04 | 실제 시료 성분 확증 | 크로마토그램/스펙트럼 기반 성분 동정·표준품 대조 엔진 없음 | 구현 없음 | 미지원 |
| R05 | 유연물질 자료 목록 | 상위 물질의 구조 그래프/이름·원료/제형·각조·출처 바인딩. 참고자료/후보/미확정 구분 및 염·다른 문자 자동 승계 금지 | 바인딩·무자료·출처 보존 점검 통과 | 적재 참고 목록 검토 가능; 실제 검출/전체 DB 아님 |
| R06 | 분해 가설 | 탈탄산/니트로 환원 격리·고리 가수분해 보류. 활성 비고리 반응의 산물 묶음 전체에 물을 포함한 원자/동위원소·전하 보존 검사와 감사 내역 | 재현 결함 차단·회귀 통과 | 제한된 미검증 가설; 실제 생성/경로/예측 정확도 미확립 |
| R07 | 개별 유전독성 근거 | 4-아미노페놀5행·살리실산5행·테오필린6행. 종말점/조건/평가한계/출처 분리 | 정확한 구조 그래프 연결·조건 보존 점검 통과 | 공개 요약 검토 가능; 원시험 독립 검토 미확립 |
| R08 | 제한 구조 경고 | SMARTS5개. 무매치·미적재·입력오류·부분실행 구분. NDMA/히드라진 0개 일치 예시는 적용 범위의 한계 | 규칙 실행·원자 연결·상태 점검 수행 | 선별/검토 준비만 가능; 음성·안전·전체유전독성 판정 아님 |
| R09 | 검증된 ICH M7 예측/분류 | 독립 통계모델·검증 AD·외부 성능 데이터 없음. 최종 분류/전체 결론/물질별 AI 미확정 | 필요 증거 미확립 | 검증된 최종 분류 도구로 사용 불가 |
| R10 | TTC 참고 환산 | µg/day×1000÷mg/day. 10µg/day/500mg/day=20ppm; 무효/구버전 보류. 상위 물질 용량을 하위 산물 노출로 복사 안함 | 단위·입력·버전 회귀 통과 | 일반 참고 계산; 제품 규격·실측 노출·물질별 AI 아님 |
| R11 | 함량·유연물질 정량/분석법 검증 | 피크 면적·검량선·RRF·회수율·정밀성·LOD/LOQ 분석 입력/엔진 없음 | 구현 없음 | 미지원 |
| R12 | 잘못된 자료 제외 | Aniline 출처/시험 주장·Benzo[a]pyrene 이름/구조·Atorvastatin 상위 물질 구조 그래프 격리. `source_quality_issues` 경고/URL/사유 보존 | 개별 회귀 및 보고 통합 보완 | 제외는 음성 또는 안전 판정 아님 |
| R13 | 오류·구버전 재사용 차단 | 잘못된 SMILES는 검증 체계에서 실패. 조회/근거/분해 및 구조 해석/TTC/출처 버전으로 캐시·후보·결과 재사용 차단 | 로컬 버전 재사용 차단 회귀, 공개 오류 입력의 구 출력 제거 및 입력 편집 중 구 결과/NORA 차단 확인. 실제 서버 갱신 직전 구 세션 초기화 원격 입증은 아님 | 현재 기준 재평가 전제. 이전 저장 결과는 감사용 |
| R14 | UI·TXT·JSON 일관성 | 기능 범위·격리 사유·검토 버전·원자/출처/TTC 저장 결과·전문가 검토 필요 보존. 실제 다운로드 설명문에 통합 출처 결함·분해 감사 내역 포함 | 로컬 다운로드 7개 시험, 공개 Aniline/Atorvastatin TXT=JSON, 염의 한국어/영문 평가 원본 동일성 확인 | 근거 검토용 내보내기; 규제 승인 보고서 아님 |
| R15 | 실제 배포 동일본 | PR1 병합 후 공개 앱의 Aniline·Atorvastatin·염/다단편·오류 입력·영문·Acetaminophen 복구 및 내보내기 확인 | 명시한 실제 화면·내보내기 사례 확인 완료 | 명시한 범위 내 조건부 사용. 전체 예측 성능/병렬 견고성/규제 검증 미확립 |

핵심 구현: [core/structure.py](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/core/structure.py), [core/identity.py](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/core/identity.py), [core/impurities.py](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/core/impurities.py), [core/degradation.py](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/core/degradation.py), [core/qsar.py](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/core/qsar.py), [core/genotoxicity.py](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/core/genotoxicity.py), [core/regulatory.py](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/core/regulatory.py), [core/harness.py](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/core/harness.py), [core/reporting.py](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/core/reporting.py), [presentation/validation_scope.py](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/presentation/validation_scope.py), [presentation/property_charts.py](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/presentation/property_charts.py), [toxiscope_app.py](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/toxiscope_app.py).

## 재현한 주요 결함과 수정

중요도는 현재 결과를 화학적·독성학적 근거로 오인할 경우의 영향을 기준으로 정했습니다. 아래 상태는 모두 **소프트웨어 기능 검증·배포 반영 및 명시한 선정 사례 확인 완료**입니다.

| ID | 중요도 | 재현된 문제 | 로컬 수정 | 남은 한계 |
|---|---|---|---|---|
| F-G01 | 높음 | Aniline TA98/TA100 양성 주장에 다른 물질 C.I.AcidOrange10의 NTP TR-211을 인용 | 잘못된 시험/과거 근거 주장과 분류 단서 격리. 원자료 감사용 보존, 사유·공식URL만 정상출력 | 새 음성 결과/새 분류로 대체하지 않음 |
| F-G02 | 높음 | Benzo[a]pyrene 이름의 로컬 구조 그래프 C22H14와 이름연결 C20H12 불일치 | 잘못된 분류 단서 격리. 자동 구조 교체하지 않음 | 실물 동일성 미확인 |
| F-G03 | 높음 | Atorvastatin 로컬 구조 그래프 C25H26FNO5S와 이름연결 C33H35FN2O5 불일치 | 정상 로컬 후보 제외·물질 정보의 SMILES 미확정·상위 물질 연결 격리·조회 버전 구분 | 출처 후보를 다시 확인/선택해야 함 |
| F-D01 | 높음 | 탈탄산 C2 입력에서 에테인 C2+CO2 C1 생성; H 표현 의존 | 규칙 실행 전 전체 격리·사유/원 SMARTS 보존 | 새반응모델 또는 과학적 생성물 검증 아님 |
| F-D02 | 높음 | 고리 에스터/아마이드 C4에서 두 C3 산물 생성 | 고리 절단 결합 입력 실행보류. 활성 반응 산물 묶음에 물을 포함한 원자·동위원소·전하 보존 검사 | 보존 통과가 실제 경로/제품 검증은 아님 |
| F-D03 | 높음 | 니트로 환원 산물의 양전하 유지 및 비방향족 입력 적용 | 규칙 전체 격리·하위 산물 선별 전달 차단 | 화학적 변환·적용범위 검증 필요 |
| F-P01 | 중간 | 다단편 계산 cLogP가 실제 혼합물/물질 분배계수처럼 보일 가능성 | cLogP null·이유와 차트 보류. 나머지 전체 입력 구조값/단편 보존 | 혼합비·활성 상위 물질·실측logP/logD 추론 안함 |
| F-I01 | 중간 | 이전 자료·규칙·조회 저장 결과 재사용 및 잘못된 SMILES의 검증 체계 해석 경계 | 새 검토 버전으로 재사용 차단·재평가. 잘못된 구조는 실패. 격리 경고/TXT/JSON 보존 | 구 검토 버전 재사용 차단은 로컬 회귀 확인. 실제 서버 갱신 직전의 구 세션 자동 초기화는 새로고침 후 새 세션을 사용하여 원격 입증하지 않음 |
| F-I02 | 중간 (P2) | 내보내기 설명문 재생성에서 통합 `source_quality_issues`와 분해 규칙 감사 내역이 누락되어 Atorvastatin 화면 경고와 TXT가 불일치 | 실제 다운로드 경로에 통합 출처 결함과 분해 감사 내역을 전달. TXT·JSON·미리보기 일치, 격리·보류 규칙 보존을 다운로드 버튼 캡처 시험으로 확인 | 로컬 다운로드 시험 및 공개 Aniline/Atorvastatin TXT=JSON 확인. 과학적·분석법 검증을 뜻하지 않음 |

### 출처와 물질 동일성

Aniline에 연결된 일부 TA98/TA100 양성 주장과 과거 근거/분류 단서는 NTP TR-211을 근거로 사용했지만, 해당 보고서는 C.I. Acid Orange 10에 관한 보고서입니다. 잘못된 주장과 종속 분류 단서를 격리하고, 정상 출력에는 제외 사유와 공식 출처를 남겼습니다. 새로운 음성 결과나 새로운 최종 분류로 대체하지 않았습니다. [NTP TR-211](https://ntp.niehs.nih.gov/publications/reports/tr/tr211).

Benzo[a]pyrene라는 이름의 로컬 구조 그래프는 C22H14였고, 이름에 대응하는 PubChem CID 2336의 C20H12와 불일치했습니다. Atorvastatin 로컬 구조 그래프는 C25H26FNO5S였고, PubChem CID 60823의 C33H35FN2O5와 불일치했습니다. 이 자료들은 격리했으며, 이름만으로 구조를 자동 교체하지 않았습니다. Atorvastatin은 정상 로컬 후보에서 제외하고 물질 정보의 SMILES를 미확정으로 유지합니다. 외부 후보는 별도 동의·선택·출처 확인 절차가 필요합니다. [PubChem Benzo[a]pyrene, CID 2336](https://pubchem.ncbi.nlm.nih.gov/compound/2336), [PubChem Atorvastatin, CID 60823](https://pubchem.ncbi.nlm.nih.gov/compound/60823).

현재 개별 유전독성 공개 요약은 4-아미노페놀 5행, 살리실산 5행, 테오필린 6행, 총 3개 물질·16개 요약 행입니다. 이는 16개의 원시험을 독립 검증했다는 의미가 아닙니다. 세균 복귀돌연변이 시험의 균주·대사활성화·실험 조건과 한 종말점의 결과를 전체 유전독성으로 확대하면 안 됩니다. [OECD TG 471](https://www.oecd.org/en/publications/test-no-471-bacterial-reverse-mutation-test_9789264071247-en.html).

### 분해 가설의 보존 검사와 격리

기존 탈탄산 규칙에서 명시적 H를 가진 C2 산 입력은 에테인(C2)과 CO2(C1)을 동시에 생성했습니다. 고리 에스터/아마이드 C4 입력은 두 C3 산물을 생성했습니다. 니트로 환원은 양전하를 가진 산물을 남기고 비방향족 니트로 입력에도 적용됐습니다. 입력의 H 표현에 따라 결과가 달라지거나 다단편 입력의 일부가 사라지는 사례도 재현했습니다. 따라서 잘못된 생성물을 경고와 함께 정상 결과로 계속 제공하지 않고 실행 전 또는 반응 산물 묶음 단위로 보류했습니다.

탈탄산과 니트로 환원은 규칙 전체를 격리했습니다. 고리의 절단 결합에 적용되는 가수분해는 입력별로 실행을 보류합니다. 남은 비고리 가수분해 가설에는 물 1분자를 포함한 완전한 반응 산물 묶음의 원자·동위원소·형식전하 보존 검사를 적용하며, 불일치 시 반응 산물 묶음 전체를 폐기합니다. 부분 산물만 남기지 않습니다. 규칙/입력/반응 산물 묶음별 격리 상태, 이유, 원 SMARTS, 버전, 보존 감사 내역은 내보내기에 남깁니다.

이 변경은 잘못된 산물을 차단하는 소프트웨어 보완입니다. 활성 규칙에 대한 실험적 생성물·조건별 경로·속도·수율 또는 외부 정확도 검증을 대신하지 않습니다. `chemical_prediction_validated=False`, `formation_established=False` 경계를 유지합니다.

### 다단편 물성과 해석 경계

NaCl, 에탄올+메틸아민, 아세트산나트륨 등의 다단편 구조 그래프에서 산출되던 cLogP를 혼합물 또는 물질의 실측 분배계수로 읽을 위험이 있었습니다. 이제 cLogP는 `null`로 보류하고 이유를 표시하며, 해당 비교 차트를 제공하지 않습니다. 0으로 치환하지 않습니다. 분자식·MW·TPSA 및 단편 정보는 전체 입력 구조 그래프의 기술값으로 유지하되, 활성 상위 물질이나 혼합비·실측 logP/logD를 추정하지 않습니다.

### 결과와 내보내기 경계

잘못된 SMILES는 검증 체계의 구조 입력 항목(Structure Input)에서 `fail`로 처리합니다. lookup/reference/degradation 및 parser/TTC/source 버전으로 구 후보·결과·패키지 재사용을 차단하고 현재 기준 재평가를 요구합니다. 이전 저장 결과은 감사용 자료입니다. 출처 결함 경고와 격리 이유는 화면·TXT·JSON에 보존하며, 실패/제외/무자료를 음성 또는 안전으로 바꾸지 않습니다.

추가 발견 F-I02(P2)는 실제 내보내기 설명문을 다시 만들 때 통합 `source_quality_issues`와 분해 규칙 감사 내역을 빠뜨려, Atorvastatin 화면 경고와 TXT가 달라지는 문제였습니다. 실제 다운로드 경로를 수정한 후 `st.download_button`으로 전달된 파일을 캡처하여 TXT·JSON·미리보기의 일치, 격리 상태와 보류 규칙 보존을 7개 시험에서 확인했습니다(34.91초). 공개 앱 Aniline 다운로드에서도 TXT와 JSON 설명문이 완전히 일치하고 제외·탈탄산 격리 내용이 보존됨을 추가 확인했습니다. Atorvastatin 이름과 시험 그래프 CCO를 사용한 실제 배포 경로에서도 TXT=JSON과 제외·탈탄산 격리 보존을 확인했습니다. CCO는 Atorvastatin 구조 확증용 입력이 아닙니다.

`harness_manifest.runtime_versions`에는 Python·RDKit·Streamlit·numpy·pandas 버전을 기록하도록 추가했습니다. 공개 앱에서 받은 JSON으로 실제 실행 환경 값을 확인했습니다. 이 값은 아래 배포 확인 절에 기록합니다.

## 시험 증거와 환경

아래 숫자는 서로 중복되는 집중 시험 실행입니다. **합산하여 전체 시험 수로 발표하지 않습니다.** 독립 점검, 부분시험, 수정 전후 사례도 일반 pytest 본시험과 다른 단위입니다. 최종 전체 범위 점검은 아래와 같이 최초 실행과 재시험을 분리해 기록합니다.

| 실행 범위 | 관찰 결과 | 해석 |
|---|---|---|
| 구조 독립 점검 | 80/80 | 입력·그래프·후보 출처 연결의 결정적 오프라인 점검 |
| 유전독성 집중 회귀 | 시험 318개·부분시험 31개 통과 | 최종 10개 파일. 이전 221개 실행과 중복 |
| 유연물질/분해 집중 회귀 | 시험 103개·부분시험 2개 통과 | 6개 관련 파일. 동위원소 사례 추가 전 |
| 분해 격리 최종 집중 회귀 | 16개 통과 | 위 실행과 중복. 동위원소 사례 포함 |
| 분해 수정 전후 독립 재현 | 입력 11개, 확인 7개 통과 | 이전 규칙과 수정본 비교. 예측 정확도 성능 검증 아님 |
| 다단편 물성 집중 회귀 | 39개 통과 | cLogP 보류 및 한국어/영문 화면 동작 |
| 실제 다운로드 자료 무결성 | 7개 통과 (34.91초) | TXT·JSON·미리보기 및 격리·보류 규칙 일치 |
| 최종 전체 범위 점검 | 최초 2,100개 중 2,092개 통과·8개 실패, 부분시험 31개 통과. 이후 직렬 9개 통과 | 최종 고유 본시험 2,101개 확인. 한 번에 모두 통과한 실행은 아님 |

독립/초기 집중 검토는 Python 3.14, RDKit 2026.03.1, pytest 9.2 환경에서 수행했습니다. 최종 통합 환경은 공개 앱의 RDKit과 맞춘 RDKit 2026.9.3, Streamlit 1.69.0, Python 3.14.4, numpy 2.4.4, pandas 3.0.2입니다. 실제 공개 앱은 Python 3.14.11, RDKit 2026.9.3, Streamlit 1.69.0, numpy 2.6.0, pandas 3.1.2였습니다. `runtime.txt`의 Python 3.11은 선언된 목표일 뿐 실제 배포 실행 환경이 아니었습니다. 로컬과 배포의 Python 세부 버전 및 numpy/pandas 차이가 남습니다. 전체 회귀는 로컬에서 수행했고, 배포에서는 아래의 선정 화면·내보내기 사례를 확인했습니다.

최초 전체시험은 iCloud 작업공간의 `presentation/__pycache__/ntr_visuals.cpython-314.pyc` 읽기에서 시험 수집이 정체되어 141.97초에 중단했습니다. 이는 시험 판정 실패로 집계하지 않습니다. 캐시·출력·비밀 파일을 제외한 동일 소스 197개를 `/private/tmp/toxiscope-validation-checkout`으로 복사한 뒤 같은 가상환경에서 재실행했습니다. SHA256 목록으로 복사 소스의 동일성을 추적했습니다.

이후 초기 소스 사본의 부분 실행에서 격리 후 바뀐 `graph_status`의 예전 기대값이 남은 기존 시험 1건을 발견했고, 기대값 갱신 후 통과했습니다. 내보내기 추가 수정으로 두 번째 부분 실행은 중단했습니다. 이 중간 실행들은 최종 회귀 합계나 최종 실패 건수로 합산하지 않습니다.

최종 소스 197개를 SHA256 목록과 함께 `/private/tmp/toxiscope-validation-final`에 보존하고 시험 파일 79개를 중복 없는 3개 묶음(25/27/27개)으로 나눠 실행했습니다. 최초 실행은 본시험 2,100개 중 2,092개 통과·8개 실패, 부분시험 31개 통과, 건너뛴 시험 0개였습니다. XML의 2,131개 합계에는 부분시험 31개가 포함됩니다.

실패 8개 중 6개는 AppTest의 30초/45초 제한시간 초과였습니다. 해당 여섯 건에서 별도의 화학 판정 실패나 앱 코드 예외는 확인되지 않았습니다. 나머지 2개는 격리 전 자료를 정상 결과로 요구하는 기존 시험의 기대값 문제였습니다. 로컬 이름 조회 시험은 Atorvastatin 정상 후보 요구를 Caffeine 로컬 예시의 명시적 적용으로 변경하고, Atorvastatin의 로컬 후보 차단 시험 1개를 추가했습니다. Aniline 근거 구성 시험은 미검증 자료 4개를 정상 근거로 기대하던 값을 구조 규칙 1개·제외 결함 2개로 갱신했습니다. 최종 소스 사본 이후 실행 앱 코드는 바꾸지 않았고, 시험 파일 2개의 기대값과 추가 시험만 갱신해 SHA256 목록에 반영했습니다.

최초 실패 8개와 새 차단 시험 1개, 총 9개를 제한시간 변경 없이 직렬 재실행하여 모두 통과했습니다(오류 0개·건너뜀 0개, XML 기준 38.345초). 이에 따라 최종 고유 본시험 2,101개와 부분시험 31개를 확인했으며 미해결 기능 실패는 없습니다. 기능 검증 판정은 최초 UI 제한시간 초과와 재시험 이력을 공개한 조건부 확인입니다. **이는 한 번의 실행에서 2,101개가 모두 통과했다는 뜻이 아닙니다.**

| 직렬 재시험 범위 | 사례 수 | 결과 |
|---|---|---|
| NORA 근거 요약의 구 결과 제외·명시적 출처 조회 | 2 | 통과 |
| 지원하지 않는 구조 입력 | 1 | 통과 |
| Atorvastatin 출처 오류 경고 | 1 | 통과 |
| Caffeine 로컬 예시의 명시적 적용 | 1 | 통과 |
| 유연물질 개별 근거 분리·브롬 이름/구조 충돌 격리 | 2 | 통과 |
| Aniline 근거 구성 | 1 | 통과 |
| Atorvastatin 로컬 후보 적용 차단(추가) | 1 | 통과 |

병렬 UI 실행에서 생긴 지연의 원인은 확정하지 않았습니다. 직렬 재시험 통과는 병렬 실행의 성능이나 견고성을 보장하지 않으며, 이 부분은 잔여 한계로 남깁니다. Python 3.11 문법 검사는 소스 160개에서 오류 없이 통과했지만 실제 Python 3.11 실행 검증을 대신하지 않습니다.

최종 소스 SHA256 목록 197개에서 불일치는 0개였습니다. `git diff --check`는 읽기 지연 이후 세 명령 모두 최종 종료코드 0으로 완료했습니다. 별도로 배포 대상 Python 소스 32개 원문을 도구로 문자 검사하여 후행 공백 0개를 확인했습니다. 두 검사를 구분해 기록합니다.


- [최초 복사 소스 목록](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/full-regression-source-manifest.json)
- [최종 복사 소스 목록](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/final-source-manifest.json)
- [최종 시험 묶음 목록](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/final-test-shards.json)
- [내보내기 자료 무결성 시험](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/export-integrity.xml)
- [최종 묶음 0 결과](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/final-shard-0.xml)
- [최종 묶음 1 결과](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/final-shard-1.xml)
- [최종 묶음 2 결과](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/final-shard-2.xml)
- [직렬 재시험 결과](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/final-serial-rerun.xml)
- [직렬 재시험 항목](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/final-serial-rerun-nodes.json)
- [최종 실행 환경](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/final-test-environment.json)
- [Python 3.11 문법 검사](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/python311-syntax-check.json)
- [최종 기능 검증 통합 증거](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/final-functional-validation.json)

원 증거: [outputs/validation/structure-based-review/structure-audit.md](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/structure-audit.md), [outputs/validation/structure-based-review/structure-independent-probes.json](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/structure-independent-probes.json), [outputs/validation/structure-based-review/genotox-audit.md](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/genotox-audit.md), [outputs/validation/structure-based-review/genotox-audit.json](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/genotox-audit.json), [outputs/validation/structure-based-review/genotox-regression-results.xml](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/genotox-regression-results.xml), [outputs/validation/structure-based-review/impurity-audit.md](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/impurity-audit.md), [outputs/validation/structure-based-review/impurity-audit.json](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/impurity-audit.json), [outputs/validation/structure-based-review/disconnected-property-remediation.json](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/disconnected-property-remediation.json).

## 공개 앱 기준 자료과 배포 확인

수정 전 공개 앱의 Aniline 결과를 실제 UI에서 확보했습니다. 수정 전 기준 JSON에는 과거 근거 1개와 근거 객체 5개가 있으며, 새 reference/degradation/lookup 검토 버전은 없습니다. 이 관찰은 이전 배포본의 상태이며, 이번 로컬 수정이 공개 앱에 적용됐다는 증거가 아닙니다.

수정 전 기준 자료: [outputs/validation/structure-based-review/deployed-aniline-baseline.json](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/deployed-aniline-baseline.json).

PR 1을 병합하고 공개 앱 반영을 확인했습니다. 코드 커밋은 `2da81ea514ecc6170a08152c361f96fec64bd02d`, main 병합 커밋은 `8c338fe5ddc202f0108e2ac548df20e17db622c1`입니다. [병합 PR 1](https://github.com/lyn0109-Toxi/ToxiScope/pull/1).

공개 앱에서 Aniline을 다시 실행한 결과는 근거 객체 1개·과거 근거 0개·제외된 출처 결함 2개였습니다. 분해 산물은 0개, 격리 규칙은 2개였으며 세 검토 버전이 모두 현재값이었습니다. 내려받은 TXT는 JSON 설명문과 완전히 일치했고, 출처 제외와 탈탄산 격리 내용이 포함됐습니다. NORA 검토 대기열에도 제외 메타데이터 2개가 표시됐습니다. 이는 Aniline의 실제 배포 경로 확인이며, 미확인 물질 전체로 일반화하지 않습니다.

| 실행 환경 | Python | RDKit | Streamlit | numpy | pandas |
|---|---|---|---|---|---|
| 로컬 최종 회귀 | 3.14.4 | 2026.9.3 | 1.69.0 | 2.4.4 | 3.0.2 |
| 실제 공개 앱 JSON | 3.14.11 | 2026.9.3 | 1.69.0 | 2.6.0 | 3.1.2 |

`runtime.txt`의 Python 3.11은 선언 목표이며 실제 공개 앱의 Python이 아닙니다. Python 3.11 문법 검사는 실제 공개 앱 환경 확인과 별개의 제한된 검사입니다.

- [배포 Aniline JSON](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/deployed-aniline-remediated.json)
- [배포 Aniline TXT](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/deployed-aniline-review.txt)
- [배포 NORA JSON](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/deployed-aniline-nora.json)

### 추가 공개 앱 확인

| 사례 | 실제 화면·파일 관찰 | 해석 범위 |
|---|---|---|
| Atorvastatin 로컬 조회 | 외부 조회 동의 OFF에서 정상 후보 0개·출처 결함 1건 제외·적용 버튼 없음. 기존 Aniline 평가 유지 | 잘못된 로컬 구조의 적용 차단 확인 |
| Atorvastatin 이름 + 시험 그래프 CCO | 출처 결함 1건·물질 정보 SMILES 미확정. TXT=JSON 설명문이며 Atorvastatin 제외 및 탈탄산 격리 보존 | CCO는 의도적 시험 그래프이며 실제 Atorvastatin 구조 확증이 아님 |
| NaCl 한국어·영문 화면 | cLogP가 ‘—’, 적용범위 보류 안내, cLogP 차트 없음. 전체 구조 ClNa·58.44·단편 2개 표시 | 화면의 물성 보류와 전체 구조 계산 범위 확인 |
| NaCl 한국어·영문 JSON | 구조 감사에서 단편 2개, 언어 전후 `assessment` 원본 완전 동일 | 공개 JSON에 물성 프로필 필드가 없어 cLogP `null` 확인을 주장하지 않음 |
| 영문 잘못된 입력 | `not-a-smiles`에 아래 정확한 오류 표시. 이전 내보내기 버튼 0개·이전 구조 지도 0개 | 잘못된 입력을 완료된 음성/0개 결과로 표시하지 않고 구 출력 제거 |
| Acetaminophen 복구 | C8H9NO2·화면 MW 151.16. 공개 각조 참고자료 6개·목록 8행·4-아미노페놀 공개 시험 요약 5개, 오류 없이 내보내기 가능 | 참고자료 연결과 오류 후 정상 복구 확인. 실제 시료 검출·정량 아님 |
| 입력 수정 중 상태 | 구 저장 결과임을 표시하고 NORA 비활성화 | 현재 입력과 다른 결과의 재사용 경계 확인 |

오류 메시지: `Invalid or unsupported SMILES: SMILES parsing failed; no molecular graph was accepted.`

공개 NaCl JSON의 `structure_review`에는 물성 프로필이 포함되지 않습니다. 따라서 **공개 JSON의 cLogP가 `null`이라고 검증한 것은 아닙니다.** 내부 프로필의 `null` 처리 근거는 로컬 코드와 집중 회귀이며, 배포 근거는 한국어/영문 화면의 cLogP 보류·차트 제외 및 JSON 구조 단편/언어 전후 원본 동일성입니다.

- [배포 Atorvastatin 시험 JSON](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/deployed-atorvastatin-parent.json)
- [배포 Atorvastatin TXT](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/deployed-atorvastatin-review.txt)
- [배포 NaCl 한국어 JSON](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/deployed-salt-ko.json)
- [배포 NaCl 영문 JSON](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/deployed-salt-en.json)
- [배포 Acetaminophen 복구 JSON](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/deployed-acetaminophen-control.json)

검토 버전 변경에 따른 캐시·구 결과 재사용 차단은 로컬 회귀로 확인했습니다. 실제 공개 서버 갱신 직전부터 유지되던 구 세션은 새로고침 후 새 세션으로 검증했으므로, **실제 구 세션의 자동 초기화를 원격 입증했다고 주장하지 않습니다.** 입력 편집 중의 구 저장 결과 표시와 NORA 비활성화는 실제 화면에서 관찰했습니다.


이번 변경의 판별 버전은 다음과 같습니다.

- `reference_review_version`: `legacy-dossier-quarantine.2026-12-31.v1`
- `lookup_review_version`: `local-library-quarantine.2026-12-31.v1`
- `degradation_review_version`: `degradation-rule-quarantine.v1`

선정 배포 화면·내보내기 사례 확인을 완료했습니다. 이는 전체 입력 공간이나 전체 동시 사용 상황의 검증이 아니며, 독성 예측 모델·분해 경로·분석법 또는 규제 수용성의 검증을 뜻하지 않습니다.

실제 다운로드 파일을 대조한 10개 확인 항목이 모두 통과했습니다. 이는 Aniline 제외 자료·TXT 일치, Atorvastatin 구조 보류·TXT 제외 사유, 보류 규칙의 TXT/JSON 보존, NaCl 단편/언어 전후 원본, Acetaminophen 공개 자료 연결·4-아미노페놀 요약, NORA 제외 메타데이터의 보존에 관한 확인입니다. 이 10개를 pytest 본시험이나 부분시험 수에 더하지 않습니다. [실제 배포 통합 확인 증거](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/outputs/validation/structure-based-review/deployed-smoke-validation.json).

## 실제 사용 가능한 범위와 추가 검증

**조건부 사용 가능:** 입력 구조의 그래프 검토와 기술값 비교, 명시된 출처의 참고 후보·근거 검토, 제한적인 구조 경고의 확인, 격리 상태를 포함한 미검증 분해 가설 검토, 가정과 단위를 명시한 TTC 참고 환산, 검토 자료의 내보내기입니다. 구조 경고의 무매치는 음성 결과가 아니며, 누락 자료는 안전의 증거가 아닙니다.

**미지원:** 실제 시료의 약물 성분 확증, HPLC/LC-MS/NMR 기반 함량·유연물질 정량, 분석법 성능 자료 산출과 밸리데이션, 실측 노출 추정입니다.

**과학적 검증 미확립:** 검증된 최종 유전독성/QSAR 판정, 보편적인 분해 생성물 예측, 제품별 최종 ICH M7 분류·물질별 AI·규격 결정입니다. 이를 추가하려면 물질·종말점별 원시험 검토와 전문가 판단, 상보적인 독립 모델 및 AD/외부 성능 검증, 조건별 분해 실험과 구조 확인, 목적별 분석 원자료·표준품·검량선·성능 평가를 별도 과제로 수행해야 합니다.

Q3A/Q3B의 보고·확인·안전성 입증 기준은 적용 대상과 일일 용량 등 조건을 함께 검토해야 합니다. 앱의 참고 목록과 일반 TTC 계산을 제품별 실제 정량 결과나 최종 불순물 규격으로 사용할 수 없습니다. [ICH Q3A](https://ich.org/guidelines/q3a/), [ICH Q3B](https://ich.org/guidelines/q3b/), [ICH M7(R2)](https://www.fda.gov/media/170461/download).


## 잔여 한계

- 최초 병렬 UI 실행에서 발생한 제한시간 초과의 원인과 병렬 실행 견고성을 확정하지 않았습니다.
- 전체 회귀 환경과 실제 공개 앱의 Python 세부 버전 및 numpy/pandas 버전이 다릅니다. 공개 앱에서는 선정 사례를 확인했으며 전체 회귀를 다시 실행하지 않았습니다.
- 서버 갱신 직전 구 세션의 자동 초기화는 원격 입증하지 않았습니다. 로컬 버전 회귀와 실제 입력 편집 경계를 구분합니다.
- 독립 통계 모델·검증된 적용영역·외부 예측 성능, 분해 생성물의 실험적 확인, 시료 동정·함량·유연물질 정량과 분석법 밸리데이션, 제품별 전체 규제 검증은 미확립입니다.

## 최종 확인 기록

| 항목 | 최종 상태/증거 |
|---|---|
| 최종 브랜치 / 커밋 | main / 병합 `8c338fe5ddc202f0108e2ac548df20e17db622c1` (코드 `2da81ea514ecc6170a08152c361f96fec64bd02d`) |
| 전체 회귀 결과 | 최초 2,100개 중 2,092개 통과·8개 실패; 직렬 9개 통과. 최종 고유 본시험 2,101개·부분시험 31개 확인 |
| 복사 소스 목록·동일성 확인 | 최종 197개 SHA256 목록과 시험 2개 변경 반영, 불일치 0개 확인. 실행 앱 코드 유지 |
| 정적 검사·문법/공백 검사 | Python 3.11 문법 160개·소스 32개 후행 공백 0개·지연된 `git diff --check` 3개 명령 모두 종료코드 0 |
| 최종 소프트웨어 기능 검증 판정 | 최초 실패와 재시험 이력을 공개한 조건부 기능 확인. 병렬 UI 지연 원인·견고성 미확립은 잔여 한계 |
| 배포 커밋·배포 성공 | PR 1 병합·공개 앱 변경 반영 및 명시한 선정 사례 확인 완료 |
| 실제 Python/RDKit/Streamlit/numpy/pandas 실행 환경 | 공개 JSON 확인: 3.14.11 / 2026.9.3 / 1.69.0 / 2.6.0 / 3.1.2 |
| 근거/조회/분해 검토 버전 | 공개 Aniline JSON의 현재 3개 버전 확인 |
| Aniline·Atorvastatin·오류 입력 재검증 | 명시한 실제 UI·JSON·TXT 사례 확인 완료. 시험 그래프 CCO는 Atorvastatin 동일성 확증 아님 |
| 분해 격리·다단편 cLogP 화면/JSON | 격리·보류 및 한국어/영문 다단편 화면 확인. 공개 JSON cLogP null 확인은 주장하지 않음 |
| 한국어/영문·TXT/JSON·결과 재사용 경계 | Aniline/Atorvastatin TXT=JSON·NaCl 언어 전후 평가 동일·입력 편집 중 차단 확인. 실제 서버 갱신 직전 구 세션 초기화 원격 입증 없음 |
| 최종 판정 및 잔여 한계 | 명시한 기능 범위 내 조건부 사용. 다운로드 대조 10개 통과. 병렬 견고성·전체 예측 성능·과학적/분석법/규제 검증 미확립 |

기계 판독 요약: [docs/validation/structure-based-validation-2026-12-31-summary.json](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/docs/validation/structure-based-validation-2026-12-31-summary.json).
