# 유전독성 구조 경고·로컬 Ames QSAR 확장 검증

검토일: 2026-12-31. **기능 검증 및 공개 배포의 선택 시나리오 확인 완료.** 전체 frozen 회귀 후 완전한 영향 파일 재시험으로 이전 결과를 대체해 최종 고유 primary 2,525개와 별도 subtest 31개가 모두 통과했다. 단일 전체 all-pass 실행은 아니다. 모델 예측 성능·생물학적 타당성·규제 수용성을 확립한 기록은 아니다.

기준 소스는 `57861ad545e714d0a56cbbcfe3c8e5dd1230f2cd`이며 작성 중 브랜치는 `codex/genotox-qsar-expansion`이다. 작성 시점 HEAD와 `origin/main`은 모두 이 기준 커밋이었다. 기능 커밋은 `88a573d22bf3a57f8924fcb762dcfd12d727376e`, 최종 코드·공개 확인 커밋은 `d5ba01888061e09e1055f3e29c26fc0460d11855`이다. [PR #2](https://github.com/lyn0109-Toxi/ToxiScope/pull/2)와 후속 입력 보류 상태 보완을 배포했다. 기존 [구조 기반 기능 검증 보고서](structure-based-validation-2026-12-31.md)와 요약 JSON은 역사 기록으로 보존한다. 기존 보고서의 “5개 규칙·통계 모델 없음”은 그 시점의 상태이고, 이번 구현의 검증 결과로 덮어쓰지 않는다.

## 기능과 해석 범위

| 구분 | 이번 구현 | 해석 경계 |
|---|---|---|
| 구조 경고 | 기존 이름 5개와 신규 15개를 포함한 20개 수작업 SMARTS | 그래프 모티프의 일치이며 시험 양성·독성 확률·최종 ICH M7 분류가 아님 |
| 니트로소·고효력 맥락 | N-니트로소와 알킬 아족시, α-탄소/H 맥락, 별도 전구체 3개 | CPCA 점수·효력 범주·물질별 AI·실제 형성을 계산하지 않음 |
| 통계적 Ames 검토 | 실제 VEGA 1.2.6의 `MUTA_KNN` 1.0.1 로컬 kNN/read-across | 특정 종말점의 모델 보고값. 원시험·전체 유전독성·독립 상보성 검증과 구분 |
| 그래픽 | 실행 스냅샷에 묶인 구조·범주별 건수, 방법 지도, ADI 및 보류 상태 | 막대 길이·경고 수는 위험·효력·확률이 아님 |
| 보고·NORA | 현재 입력·모델·버전·원 패킷을 재확인한 별도 모델 항목 | 모델 메타데이터·reference observation을 고객 시료 시험이나 신규 원시험으로 승계하지 않음 |

이 앱은 HPLC/LC-MS/NMR 원자료를 이용한 시료 성분 확증, 유연물질 정량, 분석법 밸리데이션 또는 실험적 유전독성 시험을 수행하지 않는다. 이번 작업은 구조와 출처를 검토하는 의사결정 지원 기능의 확장이다.

## 20개 구조 경고와 니트로사민 경계

규칙 버전은 `expanded-mechanistic-alerts.2026-12-31.v1`, 평가 정책은 `expanded-genotox-review.v1`이다. 기존 5개 이름은 Aromatic Amine, Fused-Ring Aromatic Amine, Nitro Group, Epoxide / Aziridine, Alkyl Halide / Acyl Halide이다. 신규 15개는 아래와 같다.

| 구조군 | 신규 규칙 |
|---|---|
| N-니트로소·N–O | N-Nitroso Compound, Aromatic Nitroso, Aromatic N-O Amine, Nitramine |
| N–N·아조·아족시 | Hydrazine / Hydrazide N-N, Aromatic Azo, Alkyl Azoxy, Diaryl Azoxy, Diazo / Diazonium |
| 알킬화·친전자 구조 | Beta-Haloethyl Amine, Alkyl Sulfonate Ester, Dialkyl Sulfate |
| 카르보닐·고리 | Alpha-Beta Unsaturated Carbonyl, Aliphatic Aldehyde, Beta-Lactone |

방향족 아민은 방향족 탄소에 결합한 중성 1·2차 아민과 대응 양성자화형을 인식하도록 정련했다. 아미드·술폰아미드와 중성/양성자화 3차 아민을 이 규칙에서 제외한다. 이종 방향족 탄소 결합을 포함하며, 표시 원자 범위는 N–방향족 C 두 원자로 바뀌었다. 새 버전·질의 지문과 실행 스냅샷을 사용해 과거 원자 매핑을 재사용하지 않도록 한다.

각 규칙은 한글/영문 이름, 범주, 범위·제외·한계와 출처를 갖는다. 중복 일치가 가능하므로 20개는 독립 시험이나 독립 모델 20개를 뜻하지 않는다. 일부 규칙은 넓은 반응성 검토 모티프이며 모든 일치를 Ames 양성으로 일반화하지 않는다. 모티프별 원문 검토 수준과 제외 예시는 [출처·모티프 검토](expanded-alert-source-review.md)에 기록했다.

N–N=O 및 표현된 전하 분리형을 N-니트로소로 찾되, 니트로·니트라민·방향족 C-니트로소·아질산염을 구분한다. α-H가 없다고 자동 음성으로 바꾸지 않는다. α-탄소/H 표시는 입력 그래프의 맥락이며 대사 활성화·CPCA 적격성·점수·AI 계산이 아니다. 니트로사미드 등 다른 N-니트로소 하위군에 일반 니트로사민 접근법을 자동 적용하지 않는다. [FDA 니트로사민 지침](https://www.fda.gov/media/141720/download), [FDA CPCA 설명](https://www.fda.gov/drugs/spotlight-cder-science/determining-recommended-acceptable-intake-limits-n-nitrosamine-impurities-pharmaceuticals).

표현된 N-니트로소 또는 알킬 아족시가 있으면 일반 TTC 섭취량·농도 계산값을 보류한다. 모델 음성이 이 보류를 해제하지 않는다. 검토 질의를 실행할 수 없는 경우도 일반 TTC를 보류한다. 다이아릴 아족시·니트라민에 해당 플래그를 자동 승계하지 않으며, 아플라톡신 유사 구조를 포함한 모든 코호트 예외를 포괄하지 않는다. 플래그 부재가 일반 TTC 적용 가능성을 확정하지 않는다. [ICH M7(R2), 3절·7절](https://www.fda.gov/media/170461/download).

2차 아민, 3차 아민, 아질산염/아질산의 3개 질의는 **별도 전구체 맥락**이며 20개 경고 수에 넣지 않는다. 서로 다른 단편에 아민과 아질산염이 함께 있어도 새 니트로사민을 생성하거나 실제 형성을 확정하지 않는다. 입력 단편·전하·동위원소를 보존한다.

## 실제 무료 로컬 모델

기본 통계 경로는 공식 VEGA 1.2.6의 Ames KNN/Read-Across 1.0.1(`MUTA_KNN`)이다. 공식 배포물은 무료 GPL3 소프트웨어로 안내된다. 저장소는 VEGA 엔진·모델·학습 자료를 포함하거나 재호스팅하지 않으며, 사용자가 요청하면 공식 고정 URL에서 받는다. Java 브리지와 출처·라이선스 고지는 [연동 고지](../../scripts/vega/THIRD_PARTY_NOTICES.md)에 있다. [공식 다운로드](https://www.vegahub.eu/download/vega-qsar-download/), [공식 KNN QMRF](https://www.vegahub.eu/vegahub-dwn/qmrf/QMRF_KNN_MUTA.pdf).

| 항목 | 고정 값 또는 실행 정책 |
|---|---|
| 어댑터 | `vega-knn-adapter.2026-12-31.v1` / `vega-ames-qsar.v1` |
| 공식 ZIP SHA256 | `4de584c739754b5dbf10a66e2dbb29ec6b28eb14b5f89d18dc65ec0d630b7b48` |
| 공식 JAR SHA256 | `67766ce739ed9ec280c563e4873071028a5d642b8d79fb130096523e70fca6b1` |
| Java | 17 이상. 실제 로컬 probe는 Temurin 17.0.21.1 사용 |
| 구조 전달 | 별도 로컬 Java 프로세스의 stdin. 외부 예측 API로 SMILES 전송하지 않음 |
| 실행 경계 | JVM 힙 384 MB, CPU 1개 지정, 동시 모델 실행 1개, 기본 30초/최대 60초, stdout/stderr 각각 1,000,000 bytes 제한 |
| 입력 정책 | 단일·총전하 0·탄소 포함·동위원소 미표지·허용 원소 그래프. 염 제거·중성화·부모 선택 없음 |
| 크기 경계 | 중원자 200개 이하. 실행 보호 한계이며 검증된 모델 적용영역이 아님 |

구조 선별만으로 Java 실행·다운로드를 시작하지 않도록 기본 상태를 `not_performed`로 두고 별도의 모델 실행 버튼을 제공한다. `packages.txt`에 `default-jdk-headless` 의존성을 준비했고 어댑터는 Java 17 이상을 확인한다. 배포 실제 버전은 별도로 기록한다. 공개 서버의 실제 Java 21.0.13.1 설치와 모델 실행을 확인했다. 공개 서버 부하 적합성은 평가하지 않았다.

원 보고 분류와 앱이 사용할 수 있는 신호를 분리한다. 이 어댑터는 ADI가 유한한 0.9 이상이고 입력·모델·버전·처리 후 그래프가 일치할 때만 모델 분류를 사용 가능한 신호로 표시한다. 0.65 이상 0.9 미만은 적용영역 밖일 가능성, 0.65 미만은 영역 밖으로 표시하며, 누락·비정상 값도 해석을 보류한다. **ADI는 변이원성·안전의 확률이 아니다.** 원 분류는 추적을 위해 별도 보존한다. [공식 KNN QMRF](https://www.vegahub.eu/vegahub-dwn/qmrf/QMRF_KNN_MUTA.pdf).

QMRF의 모델 개발자 보고 성능과 적용영역 자료는 이번 앱에서 재현한 검증 결과가 아니다. 외부 검증 원자료·독립 시험 보고서를 재검토하거나 민감도·특이도·확률 보정을 새로 평가하지 않았다. QMRF 3.5절의 rat-carcinogenicity 문구와 Ames 본문 사이의 문서 불일치도 한계로 남긴다. CAESAR는 경고와 SVM의 혼합이고 조사 중 JAR/QMRF 버전 차이도 있어 이번 기본 통계 경로에 포함하지 않았다. 상세 조사와 개발자 보고치의 출처는 [모델 조사 기록](../../outputs/validation/genotox-expansion/model-feasibility.md)에 있다.

보고·첨부 단계는 원 패킷을 다시 해석해 입력 canonical SMILES/지문, 엔진 처리 후 그래프, 현재 어댑터·모델·JAR 버전을 확인한다. 첨부된 낙관적 `prediction`·ADI·분류·AI 필드를 그대로 신뢰하지 않는다. 모델 참조 자료의 `experimental` 값은 원시험 검토가 안 된 bundled reference observation으로 분리한다. 모델 결과는 새 Ames 시험·고객 시료 관찰·최종 Class 5·물질별 허용섭취량으로 승계하지 않는다. 이전 Aniline 자료 격리 정책도 유지한다.

## 그래픽·보고·NORA

[대시보드](../../presentation/genotox_dashboard.py)는 구조 규칙, 로컬 모델, 시험·출처 근거를 나란히 표시한다. 범주 막대는 저장된 실행 스냅샷의 실제 일치/완료/오류 건수로 작성하며 현재 규칙집을 과거 결과에 소급하지 않는다. 입력·규칙 버전이 맞지 않거나 실행 목록이 없는 이전 결과는 원본을 archive하고 현재 결과·내보내기에서 재실행을 요구한다. 독립 NTR/BE 작업을 함께 지우지 않도록 시험한다.

새 [PNG 방법 지도](../../assets/genotox-methods-guide-v1.png)는 장식용이며 검증·위험·양성/음성을 나타내지 않는다. 순차적인 강조 애니메이션은 방법 안내에만 적용하고 과학 데이터는 움직이지 않는다. 앱의 모션 설정과 `prefers-reduced-motion`을 존중한다. 모델 미수행·오류·입력 미지원·영역 밖 상태는 음성으로 표시하지 않는다.

NORA는 저장된 모델 패킷을 Java/네트워크 실행 없이 재검증하고, 기존 study record와 별도로 설명한다. 실제 모델 패킷 9개를 사용한 smoke에서 study record 불변성과 원본 불변성을 확인했다. Acetaminophen의 기존 5개 study record는 그대로 유지됐고, 나머지 8개 사례는 0개였다. 이 확인은 원시험의 독립 검증이나 해당 study record의 과학적 정확성을 승인하지 않는다.

## 소프트웨어 검증 결과

[최종 회귀 집계](../../outputs/validation/genotox-expansion/final-regression-summary.json)는 **최종 고유 primary 2,525 passed + 별도 31 subtests passed**를 기록한다. 전체 frozen 실행 후 완전한 영향 파일 재시험이 이전 파일 결과를 대체했으며 이름이 바뀐 이전 5개 사례도 제거했다. 단일 전체 all-pass invocation이 아니다. 집중·rerun·subtest·smoke 건수를 primary 총수에 더하지 않는다.

| 실행 | 기록된 결과 | 범위 |
|---|---|---|
| [전체 frozen shard 1](../../outputs/validation/genotox-expansion/full-regression-1.xml) | 1,171 passed / 1 failed | Primary 1,172 |
| [전체 frozen shard 2](../../outputs/validation/genotox-expansion/full-regression-2.xml) | 1,337 primary passed / 1 failed + 31 subtests passed | Primary 1,338, XML tests=1,369 |
| [원자 기대값 수정 후 두 파일 전체](../../outputs/validation/genotox-expansion/expectation-fix-tests.xml) | **33 passed** | 두 최초 실패 포함 |
| [최종 raw replay 영향 파일](../../outputs/validation/genotox-expansion/final-replay-tests.xml) | **72 passed** | dashboard 57 + controls 6 + stale UI 9; Java/네트워크 없이 실행 |
| 안전성 집중, `/private/tmp/toxiscope-qsar-integrated-safety.xml` | **100 passed** | 독립 첨부 30개 포함, 초기 4실패 수정 후 통과 |
| 구조 모티프, `/private/tmp/toxiscope-expanded-alerts.xml` | 195 passed | 그래프 질의 fixture, 생물학적 성능 세트 아님 |
| [VEGA 어댑터](../../outputs/validation/genotox-expansion/qsar-vega-tests.xml) | 46 passed | 입력/버전/그래프·ADI·시간/출력·설치 경계 |
| [모델 보고 회귀](../../outputs/validation/genotox-expansion/qsar-reporting-tests.xml) | 122 passed | 구식 no-stat 문구 3개 제외한 당시 집중 실행 |
| [NORA](../../outputs/validation/genotox-expansion/nora-model-tests.xml) | 103 passed | 모델/시험 출처 분리·불변성·이전 기능 |
| [정책 unit](../../outputs/validation/genotox-expansion/qsar-policy-regression-unit.xml) | 51 primary + 29 subtests passed | XML tests=80 |
| [정책 UI](../../outputs/validation/genotox-expansion/qsar-policy-regression-ui.xml) | 6 passed | 현재 모델 미수행 정책 |
| [표시 문구](../../outputs/validation/genotox-expansion/screening-label-tests.xml) | 76 passed | 당시 집중 회귀 |

전체 최초 결과는 2,510 primary 중 2,508 passed / 2 failed였다. 기존 고리 포함 7원자 기대값이 새 N–방향족 C 두 원자 매핑을 반영하지 못했고, 다른 기대값은 신규 beta-haloethyl 경고의 trusted atom을 빠뜨렸다. 제품 코드 변경 없이 현재 스냅샷·원자 감사의 정확한 범위를 반영한 뒤 두 파일 33개가 통과했다. 최초 실패 기록도 보존한다.

독립 첨부 QA 초기 30개는 26 passed / 4 failed였다. 모의 완료 패킷이 실행 어댑터의 단일·중성·동위원소 미표지 입력 정책을 우회한 3개와 반복 TTC 사유 중복 1개였다. 공통 입력 정책과 사유 중복 제거 후 안전성 100개에서 첨부 30개를 포함해 모두 통과했다. 실제 엔진이 미지원 입력을 예측한 관찰이 아니다. 계산 모델을 포괄하는 source-tier 문구도 적용했다.

최종 QA는 raw ADI/model key 변조 시 대시보드·JSON과 TXT의 해석 불일치를 발견했다. UI·대시보드가 보고 계층과 같은 순수 원 패킷 재해석을 사용하도록 수정했고, 최종 72개 영향 파일 시험을 통과했다. [실제 패킷 9개 replay smoke](../../outputs/validation/genotox-expansion/dashboard-packet-replay-smoke.json)도 원본 불변·첨부와 같은 결과·Java/네트워크 미실행을 확인했다. 일부 이전 미지원 패킷은 최종 replay에서 failed로 거부되며 음성으로 대체하지 않는다.

## 실제 로컬 모델·앱 연동

[실제 엔진 9개 probe](../../outputs/validation/genotox-expansion/vega-actual-model-probes.json)는 기술 실행·입력 바인딩 시험이며 정확도·민감도·특이도 평가 세트가 아니다. NDMA와 nitroso probe는 모델 보고 양성/ADI 0.946·0.902, nitrobenzene·ethanol·acetaminophen은 모델 보고 음성/ADI 1.0이었다. Nitrobenzene의 구조 규칙 일치와 모델 음성은 공존하며 전체 음성·안전 결론을 만들지 않는다. 염·동위원소·총전하 입력은 실행 전 보류했고 입체 fixture는 엔진이 처리한 그래프 변화로 보류했다.

[전체 Streamlit AppTest 실제 연동](../../outputs/validation/genotox-expansion/actual-app-model-validation.json)은 별도 버튼으로 NDMA 모델을 실행했다. **20개 규칙, 모델 보고 양성, ADI 0.946**이었고 6개 확인 항목이 모두 true였다: 명시적 실행, UI/JSON 모델 일치, TXT/JSON narrative 일치, N-니트로소 TTC 보류, 최종 class 미할당, 그래프 보존. [Evidence JSON](../../outputs/validation/genotox-expansion/actual-app-ndma-evidence.json), [review TXT](../../outputs/validation/genotox-expansion/actual-app-ndma-review.txt)를 보존했다. 로컬 AppTest이며 공개 서버 검증은 아니다.

[제한 적용 후 NDMA 재실행](../../outputs/validation/genotox-expansion/vega-final-adapter-ndma.json)도 양성/ADI 0.946/그래프 일치를 보고했다. [새 캐시 설치](../../outputs/validation/genotox-expansion/vega-runtime-install-validation.json)는 배포물 무결성·브리지 준비 완료 14.42초를 기록했다. 일부 이전 패킷의 provenance 필드명 source_offer_url은 당시 원본대로 보존하며 현재 소스는 vendor_source_contact_url을 사용한다. [자원 probe](../../outputs/validation/genotox-expansion/vega-resource-probe.txt)의 macOS 단일 NDMA 최대 RSS는 126,468,096 bytes였으며 공개 서버 부하 시험이 아니다.

[대시보드 실제 패킷 smoke](../../outputs/validation/genotox-expansion/dashboard-actual-model-smoke.json)와 [NORA smoke](../../outputs/validation/genotox-expansion/nora-actual-model-smoke.json)는 전체 유전독성 결론을 생성하지 않고 원본·기존 study record를 보존했다. 모델 개발자 외부 성능·원시험·독립 상보성·보정 확률·nitrosamine-wide 적용성·CPCA·물질별 AI는 이번에 확립하지 않았다.

## 최종 상태와 공개 배포 확인

[소스 manifest](../../outputs/validation/genotox-expansion/final-source-manifest.json)를 준비했다. Java 배포 의존성은 default-jdk-headless이며 실행 시 최소 Java 17을 확인한다. 실제 배포 버전은 로컬 버전에서 추정하지 않는다.

<!-- DEPLOYMENT_STATUS_START -->
| 영역 | 상태 |
|---|---|
| 최종 고유 회귀 | **2,525 primary passed + 별도 31 subtests passed; frozen 전체 + 완전한 영향 파일 재시험, 단일 전체 all-pass 실행은 아님** |
| 집중 회귀 | **안전성 100 / replay 72 / 기대값 보완 파일 33 / 보류 상태·모델 경로 187 passed; 중복 합산하지 않음** |
| 실제 로컬 앱 | **6/6 checks passed; NDMA positive / ADI 0.946** |
| 공개 앱 | **선택 시나리오 9/9 확인; Java 21.0.13.1 / Python 3.14.11 / RDKit 2026.9.3 / Streamlit 1.69.0** |
| 최종 코드 | [`d5ba018`](https://github.com/lyn0109-Toxi/ToxiScope/commit/d5ba01888061e09e1055f3e29c26fc0460d11855) |
| 독립 예측 성능·상보성·확률 보정·최종 ICH class·물질별 AI | **확립하지 않음** |
<!-- DEPLOYMENT_STATUS_END -->

배포 커밋·관찰한 런타임·증거 경로는 위 블록과 [요약 JSON](genotox-qsar-expansion-2026-12-31-summary.json)의 deployment에 기록했다. 오류·timeout의 모의 회귀와 공개 서버의 선택 시나리오 확인을 구분한다. 이전 [구조 기반 검증](structure-based-validation-2026-12-31.md)은 역사 기록으로 보존한다.

공개 서버에서 NDMA는 모델 보고 양성/ADI 0.946, 니트로벤젠은 구조 경고와 모델 음성/ADI 1.000을 별도 표시했다. `CCO.Cl`은 실행·해석을 보류하고 `unsupported_input` 사유를 유지했다. 입력 변경 시 모델 버튼 비활성화, 한글·영문 결과와 PNG/차트, NORA의 모델/시험 분리 표시를 확인했다. 실제 NDMA TXT와 JSON narrative가 일치한다. [배포 확인 요약](../../outputs/validation/genotox-expansion/production-validation-summary.json), [NDMA](../../outputs/validation/genotox-expansion/production-ndma.json), [니트로벤젠](../../outputs/validation/genotox-expansion/production-nitrobenzene.json), [미지원 입력](../../outputs/validation/genotox-expansion/production-unsupported.json).

공개 점검에서 미지원 입력이 일반 오류로 표시된 보존 문제를 발견해 입력 연결 검증은 유지하면서 미수행 사유를 보존하도록 보완했다. [후속 187개 회귀](../../outputs/validation/genotox-expansion/unsupported-state-regression.xml)가 통과했다. 기본 패키지 설치는 Debian 공식 의존성을 확인해 선택했다([Debian 12](https://packages.debian.org/bookworm/default-jdk-headless), [Debian 13](https://packages.debian.org/trixie/default-jdk-headless)).
