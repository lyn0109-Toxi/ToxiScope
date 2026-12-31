# 유전독성 구조 경고 확장: 출처·범위·모티프 시험

검토일: 2026-12-31. 규칙 버전: `expanded-mechanistic-alerts.2026-12-31.v1`.

이 문서는 수작업으로 작성한 그래프 질의의 범위와 소프트웨어 시험을 설명합니다. **규칙 일치는 시험 양성·독성 확률·최종 ICH M7 분류가 아닙니다.** 문헌의 규칙군을 참고했지만 Kazius, Benigni/Bossa, Toxtree 또는 다른 제품의 전체 알고리즘을 복제하거나 그 예측 성능·적용영역을 승계하지 않습니다.

## 구현과 연결 계약

- [구조 경고 정의](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/core/structural_alerts.py): 신규 구조 경고 15개, 기존 5개 규칙의 표시·출처·범위 메타데이터, 별도 전구체 맥락 3개를 정의합니다.
- `expanded_alert_catalogue(legacy_rules)`는 원본 사전을 수정하지 않고 기존 5개 이름을 보존한 20개 규칙 사전을 반환합니다. `PRECURSOR_CONTEXT_RULES`는 이 사전에 합치지 않습니다.
- 각 규칙은 `category_id`, `category_label`, `label`, `scope`, `exclusions`, `limitations`, `source_urls`, `review_type`, `requires_compound_specific_intake_review`를 제공합니다. 한글/영문 설명은 별도로 작성했습니다.
- 실행 결과에는 사용한 SMARTS와 메타데이터를 **실행 당시 스냅샷**으로 복사해야 합니다. 이후 현재 규칙집으로 과거 결과를 보완하거나 과거 일치를 새 결과처럼 표시하면 안 됩니다.
- 기존 `Aromatic Amine`의 질의는 방향족 탄소에 결합한 중성 1·2차 아민 및 대응 양성자화형으로 정련했습니다. 이종 방향족 고리의 탄소 결합도 포함합니다. 아미드·술폰아미드는 제외하고, 중성 3차 아민과 양성자화 3차 아민을 모두 이 규칙에서 제외합니다. 강제로 중성화하거나 입력 구조를 교체하지 않습니다.
- 이 정련은 방향족 아민의 표시 원자 범위도 기존 고리 포함 질의에서 N–방향족 C 두 원자로 바꿉니다. 새 규칙 버전과 규칙 지문으로 과거 매핑의 재사용을 차단해야 합니다.

## 추가 규칙의 해석 경계

| 규칙 | 인식하는 그래프 | 주요 제외·보류 |
|---|---|---|
| N-Nitroso Compound | N–N=O 및 N+=N–O−; 니트로사민·니트로사미드와 표현된 다른 N-니트로소형 | 니트로·니트라민·유리 아질산염·방향족 C–N=O를 구분. 모든 공명·양성자화·대사 경로를 포괄하지 않음 |
| Hydrazine / Hydrazide N-N | 중성·양성자화 포화 N–N | 히드라지드도 포함하는 넓은 검토 모티프. 모든 하위군에 시험 양성을 일반화하지 않음 |
| Aromatic Azo | 두 방향족 탄소 사이 C–N=N–C | 모든 아조 화합물·염료를 포괄하지 않으며 환원 생성물을 예측하지 않음 |
| Alkyl Azoxy | 한쪽 이상 sp3 탄소 치환기를 갖는 C–N=N+(O−)–C | 다이아릴형·아조·아민 N-옥사이드와 구분 |
| Diaryl Azoxy | 두 방향족 탄소 치환기의 아족시 | 알킬 아족시의 TTC 예외를 자동 승계하지 않음 |
| Diazo / Diazonium | C=N+=N− 또는 C–N+≡N | 아조·아지드·니트로사민과 구분; 모든 단명 반응종을 포괄하지 않음 |
| Aromatic Nitroso | 방향족 C–N=O | N–N=O, 니트로, 고리 N-옥사이드와 구분 |
| Aromatic N-O Amine | 방향족 탄소 결합 N–O | 넓은 히드록실아민/O-치환 모티프이며 실제 대사 활성화를 확정하지 않음 |
| Beta-Haloethyl Amine | 아민 N–sp3 C–sp3 C–Cl/Br/I | 아미드·술폰아미드·구아니딘 N 제외. 실제 머스터드 동일성·고리화·반응속도 미확립 |
| Alkyl Sulfonate Ester | sp3 C–O–S(=O)2–C | 술폰산·술폰산염·술폰아미드 및 아릴 O-에스터를 이 질의에서 제외 |
| Dialkyl Sulfate | 양쪽 O에 sp3 탄소가 결합한 황산 다이에스터 | 황산·무기 황산염·알킬 수소황산 제외 |
| Alpha-Beta Unsaturated Carbonyl | O=C–C=C | 에스터·아미드 등을 포함하는 넓은 친전자 구조 검토. 모든 일치를 Ames 양성으로 해석하지 않음 |
| Aliphatic Aldehyde | 포름알데하이드 또는 지방족 C–CHO | 방향족 직결 알데하이드·케톤·산·에스터·아미드·포밀 할라이드 제외 |
| Beta-Lactone | 탄소 3개·산소 1개의 4원 고리 에스터 | γ/δ-락톤·β-락탐·고리 탄산염과 구분 |
| Nitramine | 중성 N–N+(=O)O− | N-니트로소로 재명명하지 않으며 해당 TTC 예외를 자동 승계하지 않음 |

여러 규칙이 같은 부분 구조를 포함할 수 있습니다. 예를 들어 니트라민은 기존 니트로 규칙과, 융합고리 방향족 아민은 일반 방향족 아민 규칙과 중복될 수 있습니다. **일치 규칙·범주의 건수는 독립 시험 수나 위험·효력 점수가 아닙니다.**

## 니트로사민과 일반 TTC의 경계

ICH M7(R2)의 일반 TTC를 모든 구조에 적용할 수는 없습니다. N-니트로소와 알킬 아족시 등이 해당 예외 검토 대상입니다. 이번 구현은 그중 표현된 N-니트로소 및 알킬 아족시 모티프에서 `requires_compound_specific_intake_review=True`를 제공합니다. 실제 허용섭취량·효력 범주·최종 물질 동일성을 이 값으로 결정하지 않습니다. [ICH M7(R2), FDA 최종본, 3절 및 7절](https://www.fda.gov/media/170461/download).

니트로사민 검토에는 α-탄소의 수소, 치환기, 정확한 화학종 및 사용할 접근법의 적용 범위가 중요합니다. 니트로사미드·니트로소구아니딘·다른 N-니트로소 화합물을 모두 동일한 니트로사민 CPCA 대상으로 취급하면 안 됩니다. 본 모티프 질의는 CPCA 적격성, 점수·범주·허용섭취량을 계산하지 않습니다. α-H가 없는 니트로사민도 구조 모티프를 인식하되 자동 안전·음성으로 변경하지 않습니다. [FDA 니트로사민 관리 지침, 2024 개정2판](https://www.fda.gov/media/141720/download), [FDA CDER Science의 CPCA 개발·적용 설명](https://www.fda.gov/drugs/spotlight-cder-science/determining-recommended-acceptable-intake-limits-n-nitrosamine-impurities-pharmaceuticals).

아플라톡신 유사 구조나 모든 코호트 예외를 포괄하는 탐지기는 아닙니다. 두 플래그가 없다는 이유로 일반 TTC의 적용 가능성이 확정되지 않습니다.

## 전구체 맥락은 현재 니트로사민 경고와 분리

별도 전구체 질의는 2차 아민, 3차 아민, 표현된 아질산염/아질산입니다. 이들은 공정·보관 조건을 검토할 출발점이며 현재 니트로사민·변이원성 양성을 뜻하지 않습니다. 아민과 아질산염이 입력의 서로 다른 단편에 함께 있어도 새 공유결합 생성물을 만들거나 니트로사민 형성을 확정하지 않습니다. 실제 농도, 반응 조건, 공정·안정성 자료 및 분석 결과가 필요합니다. 4차 암모늄, 아미드 용매 분해, 모든 전구체·생성 경로는 이 세 질의가 포괄하지 않습니다. [FDA 니트로사민 관리 지침 3절](https://www.fda.gov/media/141720/download).

## 출처 검토 수준

| 출처 | 확인한 범위 | 이번 구현이 주장하지 않는 것 |
|---|---|---|
| [ICH M7(R2), 2023](https://www.fda.gov/media/170461/download) | 공식 PDF의 전체 평가·전문가 검토 및 코호트 경계 | 최종 분류·규제 적합성·물질별 허용섭취량 |
| [FDA 니트로사민 지침, 2024 개정2판](https://www.fda.gov/media/141720/download) | 공식 PDF의 니트로사민·전구체·개별 관리 맥락 | 이번 코드가 지침 전체 또는 CPCA를 구현했다는 주장 |
| [Kazius 등, 2005, PMID15634026](https://pubmed.ncbi.nlm.nih.gov/15634026/) / [원문](https://ics.uci.edu/~baldig/learning/Bursi/source/jm040835a.pdf) | 문헌의 모티프군·기전적 맥락; 도표·표의 서술 범위 | 논문의 29개 규칙 복제·연구 데이터 재사용·성능 수치 승계 |
| [JRC43157, 2008](https://publications.jrc.ec.europa.eu/repository/handle/JRC43157) | 공식 검색 색인의 보고서 정보와 규칙 기반 도구 설명 | 원문 전체·정확한 원 규칙을 검토했다는 주장. 직접 원문 endpoint는 일시 중단 안내로 연결됨 |

질의 SMARTS는 이 프로젝트에서 별도로 작성했습니다. 출처가 존재한다는 사실과 이 구현의 질의·생물학적 예측이 검증됐다는 사실은 구분합니다.

## 모티프 소프트웨어 검증

[시험 파일](/Users/leeyoung-nam/Desktop/ToxiGuard/Venture/ToxiScope/tests/test_expanded_alerts.py)의 195개 항목이 통과했습니다. 실행 환경은 Python3.14.4, RDKit2026.09.3이며, XML 기록은 `/private/tmp/toxiscope-expanded-alerts.xml`입니다. 부모 작업의 통합 시험과 중복될 수 있으므로 개수를 합산하지 않습니다.

명령:

```text
PYTHONDONTWRITEBYTECODE=1 /private/tmp/toxiscope-structure-validation-venv/bin/python -m pytest tests/test_expanded_alerts.py -q --junitxml=/private/tmp/toxiscope-expanded-alerts.xml
```

시험은 다음을 구분합니다.

- NDMA/NDEA형·고리 니트로사민·니트로사미드·전하 분리 표현·대응 양성자화·동위원소·염 단편.
- N-니트로소와 니트로·니트라민·방향족 니트로소·유리 아질산염·아민 N-옥사이드의 혼동 차단.
- 비반응 혼합 입력의 단편 보존과 전구체/현재 N-니트로소 일치의 분리.
- 중성·양성자화 1/2차 방향족 아민의 인식과 양성자화 3차 아민의 잘못된 승계 차단.
- 알킬/다이아릴 아족시, 디아조/디아조늄/아지드, 술폰산 에스터/염/술폰아미드, 황산 다이에스터/무기염, 락톤 고리 크기, 카르보닐 인접 환경의 경계.
- 엄격 파싱을 거친 정규 그래프의 원자 인덱스 범위, 다국어·출처 메타데이터, 사전 복사·상태 독립성.

모티프 시험의 일치/미일치는 **질의가 의도한 그래프를 인식했는지**를 뜻합니다. 실제 시험 양성/음성 라벨의 검증 세트가 아니므로, 195개 통과를 정확도·민감도·특이도·검증된 적용영역이나 의약품 규제 수용성으로 발표하면 안 됩니다. 일반화·외부 성능·조건별 반응성 및 전문가 검토는 별도 검증 과제입니다.

