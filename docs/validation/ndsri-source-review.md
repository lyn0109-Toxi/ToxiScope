# NDSRI·물질별 AI 자료집 확장: 원문·선택 기준·재현

검토일: 2026-12-31. 자료 버전: `ndsri-catalogue.2026-12-31.v1`. 이 작업은 공식 표의 구조와 양의 수치 lifetime AI를 전사하고 기술적으로 바인딩한다. 새 AI·CPCA·read-across·최종 ICH M7 class·제품별 허용 규격을 도출하지 않는다.

## 확정된 수록 범위

기존 6개 소분자·FDA/EMA 12개 record의 ID와 모든 필드를 그대로 보존했다. 추가 record는 121개(EMA 110, FDA 11)이며, 전체는 **133 records / 116개 고유 source graph**이다. [자료집](../../core/data/nitrosamine_intake_sources.json), [행별 선택 audit](../../outputs/validation/ndsri-review/catalogue-source-audit.json).

| 구분 | 고유 graph | 기관별 record |
|---|---:|---:|
| 기존 소분자 reference | 6 | 12 |
| 공식 약물 관계가 교차 확인된 NDSRI | **37** | **48: EMA 37 + FDA 11** |
| EMA 수치·정확 구조는 있으나 NDSRI 관계를 추가 확정하지 않은 항목 | 73 | 73 |
| 전체 | **116** | **133** |

`group='ndsri'`는 FDA `Source` 열의 명시적인 약물 관계와 동일 구조 또는 확정 CAS/이름의 연결 근거가 있는 행에만 부여했다. EMA 행에는 연결된 FDA 표·행·Source 값과 image URL을 기록한다. 이름의 `N-nitroso-` 접두어만으로 분류하지 않는다. EMA-only 관계 미확정 73개는 `group='source_not_classified'`로 검색 자료에 남기며 NDSRI 수에 넣지 않는다. API가 목록에 있다는 사실이 실제 제품의 불순물 존재·형성·안전을 입증하지 않는다.

신규 121 records 중 CAS가 공식 행에 수록된 것은 44개, 원문의 `NA`인 것은 77개다. 후자는 `cas='Not assigned in source'`, `cas_status='not_listed'`, `source_cas_literal='NA'`로 보존한다. 가짜 CAS를 생성하지 않는다. 이 EMA 행들의 동일성 기준은 명시된 단일 source graph이며 CAS registry를 독립 확인했다는 주장은 하지 않는다. FDA AI 추가는 확정된 EMA CAS와 공식 이름/원문 image graph 연결이 있는 행으로 한정했다.

## 공식 원자료 확인

[EMA 현재 안내](https://www.ema.europa.eu/en/human-regulatory-overview/post-authorisation/referral-procedures-human-medicines/nitrosamine-impurities/nitrosamine-impurities-guidance-marketing-authorisation-holders)에서 Appendix 1 Rev.14 XLSX와 2026-10-13 갱신일을 재확인했다. [공식 XLSX](https://www.ema.europa.eu/en/documents/other/appendix-1-acceptable-intakes-established-n-nitrosamines_en.xlsx)의 `N-nitrosamines` 시트 256개 데이터 행을 전수 처리했다. B 이름, D SMILES, E CAS, G source, H CPCA category, I AI, J note를 사용했다. 그림 OCR이나 제3자 구조 대체는 하지 않았다.

EMA landing metadata의 reference는 `EMA/42261/2025 Rev.14`, 실제 workbook 표제는 `EMA/CHMP/219920/2026/Rev. 14`, 표제 날짜는 2026-10-01이다. 서로 다른 날짜/reference를 통일하지 않고 원래 수준대로 기록했다.

[FDA 현재 공식 페이지](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/cder-nitrosamine-impurity-acceptable-intake-limits)의 Table 1·2는 2026-09-24 갱신본이다. 두 표 295개 데이터 행을 검토했다. FDA AI는 FDA의 실제 숫자에서 읽었고 EMA 값을 FDA 값으로 차용하지 않았다. Table 1의 공식 NCATS image URL에 포함된 source SMILES를 EMA source graph와 정확히 비교했다. 표시용 atom-map 번호는 비교 때만 제거하고 해당 사실을 기록했다. 원문 stereo·전하·단편을 지우거나 중성화하지 않았다.

Table 2는 독립된 정확 이름과 확정 EMA CAS 연결을 요구했다. 이 엄격한 선택에서는 신규 Table 2 record를 추가하지 않았다. SVG-only 링크에서 SMILES를 읽을 수 없거나 원문 식별이 확정되지 않는 행은 추측하지 않았다. Table 3의 한시적 interim 한도 9개는 lifetime 자료로 옮기지 않았다.

기관별 값·근거가 다를 수 있다. 아래는 같은 source graph로 확인됐지만 **선택 기관을 바꾸어 적용하거나 큰 값을 자동 선택해서는 안 되는** 예다.

| 동일 graph의 원문 명칭 | EMA ng/day / 근거 | FDA ng/day / 근거 |
|---|---|---|
| N-nitroso-diclofenac | 78000 / 게시된 read-across | 1500 / CPCA |
| N-nitroso-N-desmethyl-diphenhydramine | 100 / 게시된 read-across | 26.5 / CPCA |
| N-nitroso-nortriptyline / FDA desmethyl-amitriptyline | 18 / CPCA | 26.5 / CPCA |

## 보류·제외 기준

원문 AI가 `NMI`, Q3A/B 관리 문구, 공란 또는 양의 유한 숫자가 아니면 수치 AI로 치환하지 않는다. EMA에는 이 범주 20행이 있었다. `Other N-nitroso-structures` 시트는 이번 nitrosamine/NDSRI 선택 범위에서 제외했다. 복수 fragment, 미지정 잠재 입체중심·기하입체, 복합 이름/이성질체, 잘못되거나 모호한 CAS literal, source 이름의 spreadsheet-range artifact와 원문 구조 불일치를 보류한다. 명시적으로 CAS 미등재인 `NA`와 잘못된 CAS 값은 구분한다.

같은 기관·같은 source graph가 여러 행에 있으면 AI·basis·CPCA category·적용 맥락이 모두 같을 때만 source 행·이름을 보존해 병합한다. 하나라도 다르면 해당 후보들을 제외한다. 서로 다른 기관의 차이는 병합하지 않는다. 구체적인 행별 결과와 서로 겹칠 수 있는 제외 사유의 건수는 audit JSON에 있다. 사유 건수를 더해 제외 행 수로 해석하지 않는다.

초기 RDKit 파싱 중심 후보 139 records 중 6 records가 앱의 엄격한 `stereo_preservation` 검사를 통과하지 못했다. builder에 `core.structure.canonical_molecule_from_smiles` 전수 검사를 추가했다. 앞서 다른 사유로 보류된 행까지 포함하면 원문 EMA strict-failure는 11행이다. 해당 **원문 SMILES와 실패 이유를 audit에 남기고 제외**했으며 입체 표시를 삭제해 통과시키지 않았다. 최종 133 records 모두 앱 strict audit를 통과했고 실제 loader는 `current`, 133 records를 반환했다.

## 재현과 무결성

[재현 builder](../../scripts/build_ndsri_catalogue.py)는 고정된 공식 URL 또는 로컬 source 파일을 사용한다. source hash가 달라지면 실패하며 새 원문·날짜·버전 검토를 요구한다. 네트워크 옵션은 두 고정 공공 자료만 받고 사용자 구조를 전송하지 않는다.

| 원자료 | SHA256 |
|---|---|
| EMA XLSX | `f9ce9fdf32e67d34b5805e326aa3d81fe74f315e65a32b746af1280407cf0c5e` |
| FDA HTML | `1ec04c98f4740d99039c0d28b1353858f115e0846700f0ba3bfb78f88cf780c2` |

로컬 재현 예:

```text
PYTHONDONTWRITEBYTECODE=1 python scripts/build_ndsri_catalogue.py \
  --ema-xlsx /path/to/ema-appendix1.xlsx \
  --fda-html /path/to/fda-ai.html \
  --output /tmp/catalogue.json --audit /tmp/source-audit.json
```

명시적 공공 자료 다운로드는 `--download-dir /tmp/ndsri-official-sources`를 사용할 수 있다. 기존 12개 ID의 record를 현재 자료집에서 읽어 그대로 보존하므로 확장 자료집을 base로 사용한 재실행도 가능하다. audit에는 원자료·builder·앱 strict parser의 hash, RDKit 버전과 출력 자료집 hash를 기록한다. 동일 app parser/RDKit 환경에서의 재현이며 모든 RDKit 버전 사이의 동일 출력을 주장하지 않는다.

현재 정적·재현 확인은 **통과**했다. 동일 원자료와 현재 확장 자료집을 base로 재실행한 자료집·audit가 모두 바이트 단위로 같았다. 기존 12개 record의 모든 필드 유지, 기관/정규 graph pair 133개 중복 없음, 모든 AI 양의 유한 값, 전체 133개 앱 strict audit 통과, loader `current` 133개를 확인했다. JSON 파싱·Python3.11 문법·trailing whitespace 검사도 통과했다. 현재 자료집 SHA256은 `ea5de931ccb96ffb9ee9f8dd6b18e066c400600c6e1e9080e7547118c136a61d`다.

앱의 검색·시나리오·분류 매트릭스·공개 배포 통합 시험과 생물학적 검증은 별도 과제다. 이 재현·전사 검사를 예측 성능이나 규제 적합성 검증으로 합산하지 않는다.
