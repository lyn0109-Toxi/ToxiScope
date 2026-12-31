# 니트로사민 물질별 허용섭취량: 공식 출처 검토

확인일: 2026-12-31. 이 기록은 **공식 표에 게시된 lifetime AI의 전사·동일성 확인**이다. 허용섭취량을 새로 산출하거나 제품별 적용성, 시험 결과, 최종 ICH M7 class 또는 출하 적합성을 결정하지 않는다.

## 확인한 현재 값

[FDA 현행 AI 페이지](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/cder-nitrosamine-impurity-acceptable-intake-limits)의 Table 1·2는 2026-09-24 갱신본이다. [EMA 공식 안내](https://www.ema.europa.eu/en/human-regulatory-overview/post-authorisation/referral-procedures-human-medicines/nitrosamine-impurities/nitrosamine-impurities-guidance-marketing-authorisation-holders)가 연결한 [Appendix 1 Rev.14 XLSX](https://www.ema.europa.eu/en/documents/other/appendix-1-acceptable-intakes-established-n-nitrosamines_en.xlsx)를 직접 내려받아 `N-nitrosamines` 시트의 아래 행과 열을 확인했다. 6개 물질에 대해 FDA·EMA를 합치지 않은 12개 record를 [JSON](../../core/data/nitrosamine_intake_sources.json)에 기록했다.

| 물질 | CAS | FDA / EMA lifetime AI (ng/day) | 게시된 근거 | EMA 행 |
|---|---|---:|---|---:|
| NDMA | 62-75-9 | 96 / 96 | FDA Table 2 compound-specific; EMA TD50 근거 설명 | 142 |
| NDEA | 55-18-5 | 26.5 / 26.5 | FDA Table 2 compound-specific; EMA TD50 근거 설명 | 139 |
| NMBA | 61445-55-4 | 1500 / 1500 | FDA Table 1 / EMA CPCA category 4 | 205 |
| NMPA | 614-00-6 | 100 / 100 | FDA Table 1 / EMA CPCA category 2 | 206 |
| NIPEA / NEIPA | 16339-04-1 | 400 / 400 | FDA Table 1 / EMA CPCA category 3 | 153 |
| NDIPA | 601-77-4 | 1500 / 1500 | FDA Table 1 / EMA CPCA category 5 | 141 |

이 6개에서는 현재 두 기관 값이 같지만 서로 다른 출처·적용 체계를 보존한다. 예전 FDA 자료의 NMBA 96, NMPA·NIPEA·NDIPA 26.5를 현재 값으로 재사용하지 않는다. CPCA category는 게시된 칸의 값이며 앱이 계산한 범주도 ICH M7 impurity class도 아니다. NDMA·NDEA의 원 독성 시험을 이번 작업에서 재평가하지 않았다.

EMA의 이름은 B열, SMILES는 D열, CAS는 E열, CPCA category는 H열, AI는 I열, 설명은 J열이다. NDMA·NDEA의 J열은 CPDB harmonic-mean TD50 자료를 근거로 설명하며, 네 CPCA 행은 H열의 범주와 I열 값을 함께 확인했다. read-across 근거를 임의로 추정한 행, 모호한 이성질체·혼합물, 임시 한도는 추가하지 않았다.

## 동일성과 물성

고정된 위 6개 CAS로 공식 PubChem PUG REST를 조회해 단일 CID, SMILES, 분자식, 분자량을 확인하고 EMA 원표의 CAS·SMILES와 비교했다. 사용자가 입력한 구조를 전송하지 않았다. [NDMA CID6124](https://pubchem.ncbi.nlm.nih.gov/compound/6124), [NDEA CID5921](https://pubchem.ncbi.nlm.nih.gov/compound/5921), [NMBA CID43659](https://pubchem.ncbi.nlm.nih.gov/compound/43659), [NMPA CID11957](https://pubchem.ncbi.nlm.nih.gov/compound/11957), [NIPEA CID27824](https://pubchem.ncbi.nlm.nih.gov/compound/27824), [NDIPA CID11758](https://pubchem.ncbi.nlm.nih.gov/compound/11758).

각 record는 해당 PubChem record URL과 실제 사용한 CAS 기반 property API URL, 응답 SHA256을 갖는다. 분자량은 PubChem property이며 고객 시료의 실측값으로 표시하지 않는다. NMPA의 Kekulé SMILES와 방향족 소문자 SMILES는 RDKit 정규 그래프로 비교한다. 단편 제거·염의 부모 선택·중성화·유사 구조 대체를 이 자료집이 허용하지 않는다.

## 날짜와 버전의 보존

FDA record의 `source_date=2026-09-24`는 Table 1·2의 표시된 갱신일이다. EMA record의 `source_date=2026-10-13`은 공식 landing page의 Appendix 1 갱신일이며 workbook 표제의 날짜와 구분한다. 모든 `retrieved_on`은 2026-12-31이다.

EMA landing metadata는 `EMA/42261/2025 Rev.14`를 표시하지만 실제 XLSX 표제는 `EMA/CHMP/219920/2026/Rev. 14`, 날짜는 2026-10-01이었다. 두 차이를 임의로 통일하지 않고 별도 필드로 기록했다. 다운로드한 XLSX는 4,617,944 bytes, SHA256은 `f9ce9fdf32e67d34b5805e326aa3d81fe74f315e65a32b746af1280407cf0c5e`였다. 각 EMA record에 sheet/row/cell을 남겨 동일 버전에서 재확인할 수 있게 했다.

## 적용 전에 남는 조건

이 자료집은 lifetime reference 값만 보존한다. FDA 페이지의 2026-09-24 LTL 업데이트와 [EMA Q&A Rev.24, 2026-11-03, Q24](https://www.ema.europa.eu/en/documents/opinion-any-scientific-matter/nitrosamines-emea-h-a53-1490-questions-answers-marketing-authorisation-holders-applicants-chmp-opinion-article-53-regulation-ec-no-726-2004-referral-nitrosamine-impurities-human-medicinal-products_en.pdf)는 일부 단기 투여의 조정을 다룬다. 이 JSON은 기간 배수를 적용하지 않으며, 제품·기간의 적격성 검토를 대신하지 않는다. 여러 불순물의 노출 배분, 투여 경로·적용 범위, 공인된 제품별 규격과 임시 공급 부족 한도도 별도로 확인해야 한다.

모델 음성은 GLP enhanced Ames 시험이 아니다. FDA는 대체 한도에 enhanced Ames 외 추가 안전성 자료를 요구할 수 있다고 설명하므로, 일반 QSAR·규칙 미일치·불완전한 시험 요약만으로 AI를 1500 ng/day로 올리지 않는다. 이 자료집에 없는 물질은 기본 TTC 적용 가능·안전·부재로 판단하지 않는다. [FDA 안전성 시험 절](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/cder-nitrosamine-impurity-acceptable-intake-limits).

## 검증

[시험](../../tests/test_nitrosamine_intake_sources.py)은 현재 표에서 별도로 전사한 golden 값과 basis/category, CAS checksum, PubChem CID·분자식·분자량·정규 구조, 기관별 분리, 날짜·원표 위치·한계 문구를 확인한다. 이 시험은 전사와 데이터 계약의 소프트웨어 확인이며 AI의 독립 독성학적 도출이나 원시험 재현이 아니다. 앱의 검토 엔진·화면·보고서 연결은 이 자료집 검증과 별도 통합 시험 대상이다.

실행 결과: **42 passed**, 0.80초. Python3.14.4 / RDKit2026.09.3 환경에서 `PYTHONDONTWRITEBYTECODE=1 /private/tmp/toxiscope-structure-validation-venv/bin/python -m pytest tests/test_nitrosamine_intake_sources.py -q --junitxml=/private/tmp/toxiscope-nitrosamine-intake-sources.xml`로 실행했다. XML은 임시 경로에 보존했으며 이 42개를 후속 통합 시험과 중복 합산하지 않는다. JSON 파싱, Python3.11 문법 호환 및 trailing whitespace 검사도 통과했다.
