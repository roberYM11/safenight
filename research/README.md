# SafeNight 연구 자료

[전체 파이프라인](../README.md) · [지도용 모델 학습](../backend/src/safenight_backend/rf/training.py) · [검증 결과](../docs/evidence/)

| 폴더 | 내용 |
|---|---|
| [data](data/) | 날짜와 목적에 따라 분리한 입력 자료, 원본 대조 기록, 빈 응답 양식 |
| [preprocessing](preprocessing/) | 2025년 관측 복원과 2026년 위치 병합 노트북 |
| [scoring](scoring/) | 지도 입력 비교와 연구용 점수 보정 |
| [people_count](people_count/README.md) | 야간 영상 검출과 공식 보행자 주석을 이용한 평가 |
| [perception](perception/) | 별도 체감 평가를 받았을 때 실행하는 연구 코드. 현재 응답 0건 |
| [tests](tests/) | 전처리와 응답 자료 검사, 노트북 결과 재현 |

## 2025년 10월 12일 관측 복원

저장소 루트에서 다음 명령을 실행하면 [보관한 관측·시설 자료](data/score_inputs.csv)로 [연구용 CSV](data/score_research.csv)를 다시 만든다. 원래의 대용량 센서 파일 없이도 실행할 수 있다.

```sh
uv run research/preprocessing/prepare_score_research.py
uv run --project backend --python 3.12 --locked python -m pytest -q research/tests
```

[출처와 SHA-256](data/score_research.provenance.json)에 기록한 원본 세 파일이 모두 있으면 `uv run research/preprocessing/prepare_score_research.py <원본_폴더>`로 관측·시설 자료까지 복원할 수 있다.

1. `SDot_and_Loc.csv`의 원래 행 번호로 `raw_sdot.csv`에 연결한다. 헤더는 58열이고 데이터 행은 64열이다. 끝의 6개가 비어 있는지 검사한 뒤 열 이름으로 조도와 소음의 최대·평균·최솟값을 읽는다. 예전 연구 파일의 조도에는 소음이, 소음에는 진동 Y축의 1,000배가 들어 있었다.
2. `test_SDOT_ALL.csv`에서 시각과 좌표를 대조한 뒤 반경 25m의 CCTV·가로등·보안등 집계만 가져온다. 당시 집계가 남은 3,713행이 출발점이다. 이 수는 설치 기록 수이며 실제 장치 수는 확인하지 못했다.
3. 조도가 빠진 94행과 국내 좌표 범위를 벗어난 11행을 제외한다. 같은 센서와 시각에 측정값·위치·시설 집계가 모두 같은 378행은 한 건씩만 남기도록 제거한다. 같은 키에서 값이 충돌하면 실행을 중단한다. 결과는 652개 센서의 3,230행이다.
4. 소음 변동을 최대와 최소 차이의 4분의 1로 근사하고 [기존 산식](../docs/scoring-and-serving.md)으로 환경점수를 다시 계산한다. 과거 목표값은 읽지 않는다. [지도 학습 자료](../backend/data/training/environment_proxy.csv)와 센서·시각별 키, 좌표, 조도·소음 평균, 반올림한 목표값이 하나라도 다르면 저장을 중단한다.

## 지도 모델의 입력 비교

[비교 코드](scoring/compare_map_inputs.py)는 저장된 센서 분할을 읽고 일곱 가지 방법을 같은 644건에서 비교한다. 두 평균과 시설 세 종류를 넣은 결과는 0.4075점이다. [입력과 오차 전체](../docs/evidence/map-feature-comparison.csv)

```sh
uv run --project backend --python 3.12 --locked python research/scoring/compare_map_inputs.py
```

같은 자료로 다시 학습했을 때 조도·소음 관련 변수 일곱 개를 사용한 실험의 오차는 macOS에서 7.9743점, Linux에서 7.9745점이었다. 두 환경 모두 첫 화면의 비교표와 소수 둘째 자리까지 일치한다. 코드는 결과를 해당 환경의 저장값과 대조한다.

## RF·PDP 점수 비교

[RF·PDP 노트북](scoring/safenight-pdp-score-research.ipynb)은 2025년 10월 12일의 조도·소음·시설 기록으로 만든 환경점수를 얼마나 잘 재현하는지 비교한다. 이 실험에 쓰는 열 가지 입력 중 실제 지도 RF는 평균 조도와 평균 소음만 사용한다. 2026년 병합 결과는 이 연구의 학습에 들어가지 않는다.

### 평가 해석

좌표를 학습 390곳, 보정 131곳, 평가 131곳으로 나눴다. 평가 647행에서 지점별 비중을 같게 둔 평균절대오차는 RF 0.3575점, 보정한 식 0.2870점이었다. 이 분할에서 원래 산식과의 오차가 19.7% 줄었다. 가로등이 기록된 보정 지점은 세 곳뿐이므로 가로등 계수를 일반화하기 어렵다. 실제 보행 위험과의 관계는 따로 검증해야 한다.

[방법별 오차](../docs/notebook-results/results.csv) · [시설 수 증가에 따른 역전 검사](../docs/notebook-results/constraints.csv) · [결과 그래프](../docs/notebook-results/core-results.png)

### 실행 환경에 따른 차이

같은 647건으로 평가했지만 재학습 결과는 실행 환경에 따라 달랐다. 수치 차이의 정확한 원인은 확인하지 못했다. 두 경우 모두 보정 후 오차가 줄었고, 시설 기록만 늘렸을 때 환경점수가 오히려 떨어진 경우는 보정 후 0건이었다.

| 실행 환경 | 기본 모델 오차 | 보정 후 오차 | 보정 전 역전 횟수 |
|---|---:|---:|---:|
| [macOS에서 기록한 결과](../docs/notebook-results/results.csv) | 0.3575점 | 0.2870점 | 1,779건 |
| [Linux에서 기록한 결과](../docs/notebook-results/linux-x86_64/results.csv) | 0.3621점 | 0.2890점 | 1,833건 |

[Linux 실행 로그](https://github.com/roberYM11/safenight/actions/runs/52099162824/job/161095759261)에서 두 노트북은 끝까지 실행됐고, macOS 표와 비교하는 단계에서 차이가 확인됐다. [Linux 기록](../docs/notebook-results/linux-x86_64/)은 당시 출력된 자릿수를 그대로 보존했다. 센서 병합 결과는 두 환경에 공통된 표와 대조하고, 재학습한 점수와 역전 횟수는 해당 환경의 표와 대조한다.

## 2026년 11월 3일 위치 병합

2026년 11월 3일의 센서 관측을 위치 목록과 연결했다. CCTV 설치 기록은 완전히 같은 10행을 지우고 원본 행 번호를 남겼다. 어느 단계에서 관측이 빠졌는지는 병합 결과의 `filter_rows`에서 볼 수 있다. [병합 노트북](preprocessing/safenight-data-integration.ipynb) · [입력 파일과 해시](data/merge/manifest.json) · [병합 결과](../docs/notebook-results/merge-quality.json)

## 두 노트북 실행 방법

저장소 루트에서 아래 명령을 실행한 뒤 Jupyter에서 같은 Python 환경을 선택한다. 두 노트북은 `research/data/`의 CSV를 읽고 결과를 `docs/notebook-results/`에 저장한다.

```sh
uv venv --python 3.11
uv pip install -r research/requirements.txt
```

두 노트북의 코드를 순서대로 실행하고 저장된 표와 대조하려면 다음 명령을 쓴다. 검사용 결과는 임시 폴더에 생성한다.

```sh
uv run --python 3.11 --with-requirements research/requirements.txt python research/tests/run_notebooks.py
```

## 야간 사진과 영상에서 사람 수 세기

[실행 방법과 비교 결과](people_count/README.md) · [검출 코드](people_count/count.py) · [평가 재현](people_count/verify.py)

사전 학습한 모델로 한 화면에 보이는 인원을 센다. 확대 전후의 오차를 공개 야간 영상 두 개에서 확인했다. 지도 모델과 독립적으로 실행한다.

## 체감 안전도 실험

[perceived_safety.py](perception/perceived_safety.py)는 위 두 노트북과 분리해 실행한다. 센서와 시설 자료로 기존 산식 점수를 계산한 뒤, 별도로 수집한 사람의 응답이 있는 장면에서 산식·직접 예측·잔차 보정을 비교한다. 기본 응답 파일은 비어 있어 학습이 보류된다.

```sh
uv run --project backend --python 3.12 --locked python -m research.perception.perceived_safety
```

[설문 문항과 실행 안내](../docs/perception-study.md) · [관측 양식](data/templates/observations.csv) · [응답 양식](data/templates/ratings.csv)
