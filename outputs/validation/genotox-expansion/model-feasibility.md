# 무료 로컬 Ames QSAR 엔진 조사

검토일: 2026-12-31. 공식 엔진의 로컬 기술 실행과 입력·응답 바인딩을 확인했다. 새로운 모델 성능 검증이나 ICH M7 적합성 선언은 아니다.

## 현재 권고

공식 VEGA1.2.6의 **KNN/Read-Across1.0.1**을 별도 로컬 프로세스로 호출하는 어댑터를 구현했다. 확장 SMARTS와 데이터 기반 모델 결과를 구분하고, 엔진 미설치·모델 오류·적용영역 바깥을 별도로 표시한다. 사용자의 SMILES는 로컬 stdin으로만 전달하며 외부 API로 전송하지 않는다.

VEGA CAESAR 2.1.13은 SVM과 구조 경고를 결합한 모델이다. 따라서 전체 CAESAR 결과를 순수 통계 모델 또는 확장 SMARTS와 완전히 독립인 방법이라고 표시하면 안 된다. [공식 QMRF](https://www.vegahub.eu/vegahub-dwn/qmrf/QMRF_MutaAmes_CAESAR.pdf).

## 접근 가능한 소프트웨어

- [VEGA 공식 다운로드](https://www.vegahub.eu/download/vega-qsar-download/)는 로컬 실행과 GPL3 배포를 명시한다. 소스는 개발자에게 요청하도록 되어 있다. 코드·모델을 재배포할 경우 GPL 고지 및 해당 소스 제공 의무에 맞는 경로를 확인해야 한다. 현재 GUI는 1.2.6, Java17 이상이다. 첫 실행 때 일부 추가 파일을 내려받을 수 있으므로 다운로드 경로와 시간 제한도 필요하다.
- [공식 모델/QMRF 목록](https://www.vegahub.eu/portfolio-item/vega-qsar-models-qrmf/)에는 CAESAR2.1.13, KNN1.0.1, SARpy1.0.8, ISS1.0.3, CONSENSUS1.0.4가 구분되어 있다. KNN은 별도 데이터 기반 경로로 평가 가능하나 엔진 실행 여부·AD·원문 모델 결과를 확인해야 한다.
- 논문 저자의 [무료 GPL3 CLI wrapper](https://github.com/ideaconsult/quarkus-vega-cli/tree/main/vega-wrapper-app)는 Java17+, Maven3.8+로 빌드하며 VEGA1.2.4와의 호환만 시험했다고 명시한다. wrapper 약20MB 외 별도 VEGA JAR이 필요하다. `--list-models`, 모델ID·입력SMILES파일·출력경로·fast-mode 인수가 문서화되어 있다. 최신1.2.6 호환을 아직 실행 검증하지 않았다.
- 별도 상용 [Kode VEGA Toolkit](https://chm.kode-solutions.net/pf/vega-toolkit/)은 CLI/REST를 제공하지만 무료 사용권을 확인하지 못했으므로 현재 기본 경로로 선택하지 않는다.

## 다운로드 크기 확인

공식 HTTPS 요청이며 인증서 검증을 해제하지 않았다. Python 표준 인증서 설정은 issuer 오류를 냈으나 시스템 인증서 검증을 사용하는 curl은 정상 응답했다.

| 공식 자료 | Content-Length | 상태 |
|---|---:|---|
| `vega-gui-1.2.6.zip` | 228,650,644 bytes | HEAD200; 전체 미다운로드 |
| `VEGA-GUI-1.2.4.zip` | 385,267,199 bytes | HEAD200; 전체 미다운로드 |
| 1.2.6 ZIP 목차 | 131,072 bytes | Range206으로 마지막128KiB만 조회 |

1.2.6 ZIP은 8개 항목이며 주 JAR은 압축228,647,007bytes, 해제246,447,550bytes다. 초기 탐색 제한100MB를 넘어 root의 범위 재검토 후250MB까지 공식 자료 다운로드를 허용했다. 이 크기는 사용자 비용 제한을 뜻하지 않는다. 목차 원본은 `/private/tmp/toxiscope-vega-feasibility/vega126-directory.json`에 보존했다. 이후 공식 ZIP과42.8MB Temurin17 JRE를 임시 폴더에 받아 검증했다. GUI를 띄우거나 약7GB Conda/Python 모델 설치를 실행하지 않았다.

공식 ZIP SHA256은 `4de584c739754b5dbf10a66e2dbb29ec6b28eb14b5f89d18dc65ec0d630b7b48`, JAR은 `67766ce739ed9ec280c563e4873071028a5d642b8d79fb130096523e70fca6b1`이다. 고정 배포물의 다운로드·추출·무결성 검증·브리지 컴파일을 새 캐시에서 실제 수행했으며14.42초에 완료했다. [설치 증거](vega-runtime-install-validation.json).

## 공개 데이터로 신규 모델을 만드는 대안

[Hansen 원 저자 벤치마크](https://doc.ml.tu-berlin.de/toxbenchmark/index.html)는 6512개 구조와 Ames 이진 결과, 문헌 출처, 지정5-fold 분할을 공개한다. 평가 비교에는 지정 분할과 train-only 전처리를 요구한다. 페이지에 명시적인 재배포 라이선스는 찾지 못했다.

[TDC 공식 Ames 페이지](https://tdcommons.ai/single_pred_tasks/tox/)는 네 논문의 집계와7255개 항목, random/scaffold 분할을 설명하지만 데이터 라이선스는 `Not Specified`로 표시한다. TDC 코드의 MIT 라이선스를 데이터의 라이선스로 간주해서는 안 된다. 제3자 데이터 카드의 CC BY 표시만으로 이 불확실성을 해소하지 않는다. Tox21은 Ames 종말점이 아니므로 대체 학습 자료로 쓰지 않는다.

현재 환경에 scikit-learn1.8.0/RDKit2026.09.3이 있으므로 학습 자체는 가능하지만, 원자료·결측·중복·상충 라벨·scaffold 누출·외부 검증·단일균주/S9 조건과 니트로사민의 표현 범위를 재검토해야 한다. 지금 임의의 소규모 자료로 분류기를 만들고 이를 검증된 QSAR로 제시하지 않는다.

## 모델 성능 자료의 해석

CAESAR 공식 QMRF는 학습3367개와시험837개를 기술한다. `Suspicious` 제외 시험798개에 정확도0.83·민감도0.90·특이도0.74를 보고한다. 별도 외부 자료 중 ADI≥0.9인3106개는 민감도0.83·특이도0.82·정확도0.83·MCC0.61이며, 외부 원자료 전체는 공개되어 있지 않다. 이는 개발자 보고치이며 이번 앱에서 재현한 성능이 아니다. ADI<0.7의 저신뢰성, 무기물·비표준원소·염 형태의 적용 한계를 그대로 유지해야 한다. [QMRF §5–7](https://www.vegahub.eu/vegahub-dwn/qmrf/QMRF_MutaAmes_CAESAR.pdf).

니트로사민에 대한 Ames/일반 QSAR 결과를 물질별 허용섭취량이나 최종 ICH M7 class로 자동 변환하지 않는다. 일반 통계 모델의 N-nitrosamine 적용영역이 확립됐는지도 별도로 검토한다.

## 실제 엔진과 소프트웨어 검증

기본 KNN은 공식 [QMRF1.0.1](https://www.vegahub.eu/vegahub-dwn/qmrf/QMRF_KNN_MUTA.pdf)와 실행 모델 버전이 일치했다. 최대4개 이웃과 유사도 기준으로 분류하는 데이터 기반 read-across다. ADI0.9 이상은 모델의 적용영역 안,0.65–0.9는 영역 밖일 가능성,0.65 미만은 영역 밖이다. 이는 확률이 아니며, 이 어댑터는0.9 미만/미확인 때 원 보고값만 보존하고 사용 가능한 신호를 `undetermined`로 보류한다. 원 보고 외부 검증의 AD 안2437개에서 민감도0.62·특이도0.84·정확도0.81·MCC0.40이며, 원자료가 공개되지 않아 이번 앱에서 재현하지 않았다. QMRF§3.5의 rat-carcinogenicity 문구와 다른 Ames 본문 간 불일치도 한계에 남겼다.

- `tests/test_qsar_vega.py`: 46개 통과. 외국 구조/모델/버전, 처리 후 그래프 변화, 비정상 ADI, 제한시간, 과다 출력, 미설치·손상된 모델과 명시적 다운로드 경계를 확인했다. [JUnit](qsar-vega-tests.xml).
- 모델 보고·게이트와 기존 TTC/source/degradation/downstream 회귀:122개 통과, 구식 no-stat 문구를 강제하는3개 케이스 제외. 새 `tests/test_qsar_model_reporting.py`는 저장된 raw packet 재해석·외국 입력/버전·ADI별 보류·metadata gate·미검토 reference observation 분리·N-nitroso TTC 재적용을 확인한다. 패킷 fixture는 소프트웨어 논리 시험이며 생물학적 성능 시험이 아니다. [JUnit](qsar-reporting-tests.xml).
- 실제9개 사례: NDMA·새 nitroso 구조는 모델 양성, ethanol/APAP/nitrobenzene은 모델 음성 보고. 이들 실행과 별도로 염·동위원소·총전하 입력은 실행 전 보류했고, 입체 구조는 엔진이 입체 정보를 삭제해 보류했다. 모델 출력의 재현·입력 바인딩을 확인한 것이며 이9개를 민감도·정확도 데이터로 해석하지 않는다. [원 결과](vega-actual-model-probes.json).
- NDMA: KNN 보고 양성/ADI0.946/이웃4개. 구조 규칙의 경고와 nitrobenzene 모델 음성은 불일치할 수 있으며 어느 쪽도 전체 안전·음성 판정으로 합치지 않는다.
- 최종 출력 스풀·시간/크기 제한 수정 후 NDMA 재실행도 양성/ADI0.946/동일 그래프 바인딩을 확인했다. [최종 어댑터 결과](vega-final-adapter-ndma.json).
- 위 실제 NDMA 결과를 새 보고 계층에서 재해석한 [TXT](vega-ndma-report.txt)와 [worker JSON](vega-ndma-worker-report.json)은 raw/usable model signal, ADI의 비확률 의미, model/engine/adapter/SHA/입력 바인딩과 공식 출처를 분리한다. 기능·추적 metadata gate가 pass여도 과학적 검증·독립성·ICH class gate는 review로 남고 generic TTC는 계속 보류된다.
- Java 최대 힙384MB, JVM 동시 실행1개, 설치 잠금, 모델30초 기본/최대60초, stdout/stderr 스풀 및 각각1MB 경계로 제한했다. macOS 단일 NDMA 실행의 최대 RSS는126,468,096bytes(약120.6MiB)였다. 이는 공개 서버의 부하·견고성 시험은 아니다. [자원 관찰](vega-resource-probe.txt).

CAESAR 탐색 실행은 최신 JAR에서2.1.14였으나 웹 QMRF는2.1.13이었다. 모델 자체도 SVM+경고의 혼합이므로 기본 통계 경로에 넣지 않았다. NDMA CAESAR의 experimental-value 표시는 별도 데이터베이스 관찰이며 새 예측 또는 원시험 검증으로 취급하지 않는다.

## 남은 검증

새 모델 학습·학습 원자료 재배포·유저 SMILES 외부 전송·GUI/Conda 모델 설치·외부 예측 성능 재현은 수행하지 않았다. 기본 시스템 Java는1.8.0_513이며 이번 실제 실행은 체크섬을 확인한 임시 Temurin17.0.21.1 JRE였다. 공개 앱은 별도의 Java17 배포 의존성과 실제 서버 점검이 필요하다. 원시험 검토, 니트로사민별 적용성·허용섭취량, 독립 방법의 상보성과 최종 규제 수용성은 확립되지 않았다.
