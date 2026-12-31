# NDSRI PNG·PDF 내보내기 검증

검토일: 2026-12-31. 기준 commit: `2a8e657f623604c2e48d17e7b04bb61bee9f4957`.

**상태: 고유 primary 2,961개와 별도 subtest 31개 최종 통과. 공개 앱의 PNG·PDF 실제 다운로드 확인 완료.** 이 문서는 내보내기 파일의 소프트웨어 동작, 표시 내용 및 출처 연결을 검증한다. 독성 예측 성능, 원 독성시험, 제품별 위험 또는 규제 수용성을 인증하지 않는다.

## 검증 대상

선택된 NDSRI의 구조 경고·기관별 공식 lifetime AI·ICH M7 근거 경로를 같은 범위로 비교한 PNG와 PDF다. 화면의 검색어·기관·언어·선택 그래프·현재 검토 패키지에 결합하며, 저장 직전에 현재 원문과 계산 정책을 다시 확인한다. 현재 비교 범위는 37개 정규 그래프·48개 기관별 참고 행이며 전체 자료집과 구분한다.

파일은 공식 참고값을 프로젝트 한도로 채택하거나 최종 ICH M7 class를 결정하지 않는다. 구조 경고 일치와 독성시험, CPCA 범주와 ICH M7 class, 조건부 후보와 최종 분류를 구분해야 한다. 입력 근거가 없거나 실행이 보류된 경우를 음성·0건·안전으로 치환해서는 안 된다.

## 독립 경계 시험 결과

| 범위 | 확인 사항 |
| --- | --- |
| 화면·저장 범위 | 통과: 2종 선택의 PDF에서 선택 원문 ID만 포함, 37구조·48기관행 전체 수와 선택 수 구분 |
| 원문 신선도 | 통과: 자료집 변경·불가용·규칙 정책 변경 후 기존 snapshot의 검증/PNG/PDF 거부 |
| 변조된 표시값 | 통과: 복사한 AI·후보/최종 class·원자 위치·건수·hash 및 JSON 변조 거부; checksum까지 다시 만든 변조도 거부 |
| 기관 분리 | 통과: Diclofenac EMA 78000 ng/day·FDA 1500 ng/day·원문 ID/날짜 별도 유지 |
| 검토 범위 | 통과: 현재 합성 사용자 기록은 같은 구조·EMA 행에만 연결, FDA는 미검토 유지; 입력 패키지 보존 |
| 미검토 근거 | 통과: 기본 후보/최종 class·채택 AI 없음, 통계 QSAR 미실행, 일반 TTC 보류 유지 |
| PNG | 통과: KO/EN 실제 PNG 서명·크기·내용 decode; 12종/18기관행 PNG 1796×1604와 2종/4기관행 PNG 2126×696 육안 확인 |
| PDF | 통과: 한글 Unicode·공식 ID/날짜·AI 추출 및 PDF 내 차트 RGB 픽셀이 실제 PNG와 같음; 임의 PNG 거부 |
| 안전한 문구 | 통과: `<b>`·`<img src>`·`file:`가 포함된 사용자 문구를 그대로 출력하고 HTTP/모델 실행 없음 |
| 레이아웃 | 통과: 1종 보고서 8페이지와 최대 12종 보고서 51페이지를 렌더, 59페이지의 페이지 밖 텍스트 블록 0·표 헤더 반복·한글·강조 구조 확인 |

합성 시험·적절성 확인·URL은 소프트웨어 경계 조건을 실행하는 fixture다. 실제 독성시험을 검토했거나 해당 물질이 그 결과를 가진다는 주장이 아니다. 전수 참고 행, 반복 실행과 집중 시험은 전체 pytest 사례에 중복 가산하지 않는다.

## 실행 결과

[독립 안전 시험](../../tests/test_ndsri_export_safety.py)은 별도 cache-free 소스에서 **29 passed, 실패·오류·skip 0, 69.08초**다. 초기 17개 부분 실행과 중간 PDF 코드에서의 29개 반복 실행은 추가 가산하지 않는다. 최종 PDF 구현 SHA-256은 `28d86a4d4603fa031a718a6ed3f3971db158fce836e62b9aba96a06c97f7bf0f`다. [JUnit 원본](../../outputs/validation/ndsri-export/safety-focused.xml), [11개 소스·테스트·자료집·폰트의 hash manifest](../../outputs/validation/ndsri-export/independent-frozen-source-manifest.json), [실제 파일·페이지 검증 manifest](../../outputs/validation/ndsri-export/independent-render-manifest.json)를 보존했다.

내보내기는 불변 snapshot의 query·기관·언어·focus·패키지와 현재 계산 결과를 다시 비교한 후 파일을 생성한다. PNG에는 선택 전체 이름/API/그래프 ID와 참고 ID·출처·정책·source fingerprint가 포함된 메타데이터가 들어간다. 화면 차트와 같은 축약 축 라벨은 유지하며 PDF의 물질별 본문에는 전체 이름·정규 구조·규칙 ID·일치 원자·원문 근거를 제공한다. 출처별 AI와 ICH M7 충족·부족 기준, 사용자 입력 출처·적절성 확인·검토자·메모를 분리한다.

한글 글꼴은 함께 배포한 Noto Sans KR의 static TrueType다. 필수 한글 cmap·`glyf`·비가변 여부와 fsType 0을 확인했고 OFL 원문·원본/파생 파일 hash·도출 이력을 동봉했다. 사용자 글꼴 범위 밖 문자는 조용히 누락하지 않고 `[U+코드]`로 표시한다.

[1종 보고서 렌더](../../outputs/validation/ndsri-export/diclofenac-ko-contact-sheet.png)와 [12종 보고서 전체 페이지 배치](../../outputs/validation/ndsri-export/selected12-ko-contact-sheet.png)를 검토했다. 실제 시료·시험 결과가 없는 기본 미검토 보고서다. 최종 결과는 [기계 판독 요약](ndsri-export-validation-2026-12-31-summary.json)에 기록한다.

## 전체 회귀와 최종 소스

기존 2,861개 사례를 이번 소스에서 다시 실행했다. 첫 실행은 2,858 passed와 기존 NTR 화면 3건의 `AppTest script run timed out after 3(s)`였다. 해당 3건은 코드와 timeout을 바꾸지 않고 같은 소스에서 별도 실행해 모두 통과했다. 동시 실행 부하는 가능한 설명이지만 확정 원인으로 단정하지 않는다. 최초 실패와 재실행 결과를 모두 보존한다.

최종 글꼴·PDF 배치·다운로드 입력 연결 수정 뒤 내보내기 100개와 기존 비교 화면 31개를 포함한 **131개를 재실행해 모두 통과**했다. 두 전체 회귀 XML, NTR 재실행 XML, 최종 집중 실행 XML의 `(classname, name)`별 마지막 결과 합집합은 최종 collect-only 2,961개와 정확히 일치하며 누락·추가·미해결 실패는 0이다. 별도 subtest 31개는 primary에 더하지 않는다. [회귀 집계와 원본 XML](../../outputs/validation/ndsri-export/regression-summary.json)에 실행 시간·최초 실패 위치·hash를 기록했다. 이전 작업의 통과 수와 이번 반복 실행 수는 중복 가산하지 않았다.

구현 commit은 [`11c58109`](https://github.com/lyn0109-Toxi/ToxiScope/commit/11c58109d0d4ffda78ac967f88f769365ebd126c), 배포 merge는 [`870467a9`](https://github.com/lyn0109-Toxi/ToxiScope/commit/870467a92504d4a967138ca0b4e98faa5e856a22), 변경 검토는 [PR #6](https://github.com/lyn0109-Toxi/ToxiScope/pull/6)이다. 최종 소스 manifest의 12개 파일이 검사 사본과 일치하고 기존 과학 core·자료집·앱 연결의 8개 파일은 기준 소스와 같다.

## 해석 근거

공식 자료집의 출처와 snapshot 날짜·행 위치를 보고서에 포함한다. FDA·EMA 원문 AI가 다를 때 각각 보존하며, 일반 TTC의 자동 적용·새 CPCA·LTL 조정·모델 실행·최종 분류를 내보내기가 추가하지 않는다. 원문 공지의 최신성·실제 시료의 동정·함량·프로젝트 적용성·최종 규제 판단은 별도 검토 대상이다.

## 배포 확인

[공개 앱](https://toxiguard-ai-toxiscope.streamlit.app/)의 `NDSRI 자료집 → 전체 너비 비교차트 보기 → PNG·PDF 만들기`에서 Desloratadine과 Diclofenac의 두 구조를 선택했다. `비교 차트 PNG 저장`과 `검토 근거 PDF 저장`으로 실제 파일을 받았다.

PNG는 1796×704, 111,181 bytes이고 선택 구조 2개·기관별 기록 4개·한글·현재 출처 hash 메타데이터를 확인했다. PDF는 13쪽, 224,766 bytes다. 모든 선택 원문 ID, 기관별 AI·단위·검토 근거를 포함하고 PDF 내 차트의 RGB 픽셀이 다운로드 PNG와 완전히 같다. 13쪽을 렌더했으며 페이지 밖 텍스트 블록은 0이다. [다운로드 검증 manifest](../../outputs/validation/ndsri-export/production-download-manifest.json)와 [실제 화면](../../outputs/validation/ndsri-export/production-download-controls.jpg)을 보존한다.

공개 앱에서 받은 PDF 13쪽도 각각 열어 한글·구조 원자 번호·표·페이지 머리말과 꼬리말을 육안 검수했다. 글리프 깨짐·겹침·잘림·표 행 고립은 발견하지 못했다.

다운로드는 화면의 선택 범위를 따르며 최대 12종을 한 번에 저장한다. 구조·기관·언어·검토 입력이나 계산 정책이 달라지면 준비 파일이 무효화된다. 로컬 앱에서 미연결 상태와 실제 분석 패키지가 연결된 상태의 다운로드, 언어 변경 시 이전 다운로드 제거도 확인했다.
