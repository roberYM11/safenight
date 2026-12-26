# SafeNight 연구 자료

## 야간 사진과 영상에서 사람 수 세기

[실행 방법과 비교 결과](people_count/README.md) · [검출 코드](people_count/count.py) · [평가 재현](people_count/verify.py)

사전 학습한 모델로 한 화면에 보이는 인원을 센다. 확대 전후의 오차를 공개 야간 영상 두 개에서 확인했다. 지도 모델과 독립적으로 실행한다.

## 체감 안전도 실험

[perceived_safety.py](perceived_safety.py)는 아래 두 노트북과 분리해 실행한다. 센서와 시설 자료로 기존 산식 점수를 계산한 뒤, 별도로 수집한 사람의 응답이 있는 장면에서 산식·직접 예측·잔차 보정을 비교한다. 기본 응답 파일은 비어 있어 학습이 보류된다.

```sh
uv run --project backend --python 3.12 --locked python notebooks/perceived_safety.py
```

[설문 문항과 실행 안내](../docs/perception-study.md) · [관측 양식](data/templates/observations.csv) · [응답 양식](data/templates/ratings.csv)

## 기존 분석 노트북 실행 방법

저장소 루트에서 아래 명령을 실행한 뒤 Jupyter에서 같은 Python 환경을 선택한다. 두 노트북은 `notebooks/data/`의 CSV를 읽고 결과를 `docs/notebook-results/`에 저장한다.

```sh
uv venv --python 3.11
uv pip install -r notebooks/requirements.txt
```

## 데이터 병합

2026년 11월 3일의 센서 관측을 위치 목록과 연결했다. CCTV 설치 기록은 완전히 같은 10행을 지우고 원본 행 번호를 남겼다. 어느 단계에서 관측이 빠졌는지는 병합 결과의 `filter_rows`에서 볼 수 있다. [병합 노트북](safenight-data-integration.ipynb) · [입력 파일과 해시](data/merge/manifest.json) · [병합 결과](../docs/notebook-results/merge-quality.json)

## RF·PDP 점수 비교

[RF·PDP 노트북](safenight-pdp-score-research.ipynb)은 2025년 10월 12일의 조도·소음·시설 기록으로 만든 환경점수를 얼마나 잘 재현하는지 비교한다. 이 실험에 쓰는 열 가지 입력 중 실제 지도 RF는 평균 조도와 평균 소음만 사용한다. 위의 2026년 병합 결과는 이 연구의 학습에 들어가지 않는다.

### 전처리 재현

저장소 루트에서 다음 명령을 실행하면 [보관한 관측·시설 자료](data/score_inputs.csv)로 [연구용 CSV](data/score_research.csv)를 다시 만든다. 원래의 대용량 센서 파일 없이도 실행할 수 있다.

```sh
uv run notebooks/prepare_score_research.py
uv run --with pytest python -m pytest -q notebooks/test_prepare_score_research.py
```

[출처와 SHA-256](data/score_research.provenance.json)에 기록한 원본 세 파일이 모두 있으면 `uv run notebooks/prepare_score_research.py <원본_폴더>`로 관측·시설 자료까지 복원할 수 있다.

1. `SDot_and_Loc.csv`의 원래 행 번호로 `raw_sdot.csv`에 연결한다. 헤더는 58열이고 데이터 행은 64열이다. 끝의 6개가 비어 있는지 검사한 뒤 열 이름으로 조도와 소음의 최대·평균·최솟값을 읽는다. 예전 연구 파일의 조도에는 소음이, 소음에는 진동 Y축의 1,000배가 들어 있었다.
2. `test_SDOT_ALL.csv`에서 시각과 좌표를 대조한 뒤 반경 25m의 CCTV·가로등·보안등 집계만 가져온다. 당시 집계가 남은 3,713행이 출발점이다. 이 수는 설치 기록 수이며 실제 장치 수는 확인하지 못했다.
3. 조도가 빠진 94행과 국내 좌표 범위를 벗어난 11행을 제외한다. 같은 센서와 시각에 측정값·위치·시설 집계가 모두 같은 378행은 한 건씩만 남기도록 제거한다. 같은 키에서 값이 충돌하면 실행을 중단한다. 결과는 652개 센서의 3,230행이다.
4. 소음 변동을 최대와 최소 차이의 4분의 1로 근사하고 [기존 산식](../docs/scoring-and-serving.md)으로 환경점수를 다시 계산한다. 과거 목표값은 읽지 않는다. [지도 학습 자료](../backend/data/training/environment_proxy.csv)와 센서·시각별 키, 좌표, 조도·소음 평균, 반올림한 목표값이 하나라도 다르면 저장을 중단한다.

### 평가 해석

좌표를 학습 390곳, 보정 131곳, 평가 131곳으로 나눴다. 평가 647행에서 지점별 비중을 같게 둔 평균절대오차는 RF 0.3575점, 보정한 식 0.2870점이었다. 이 분할에서 원래 산식과의 오차가 19.7% 줄었다. 가로등이 기록된 보정 지점은 세 곳뿐이므로 가로등 계수를 일반화하기 어렵다. 실제 보행 위험과의 관계는 따로 검증해야 한다.

[방법별 오차](../docs/notebook-results/results.csv) · [시설 수 증가에 따른 역전 검사](../docs/notebook-results/constraints.csv) · [결과 그래프](../docs/notebook-results/core-results.png)
