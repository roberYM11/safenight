# 잠실역의 81.0점은 어디에서 왔을까?

[SafeNight 소개](../README.md)　 [시연 영상 14초](assets/safenight-demo.mp4)　 [검색 결과 확대](assets/safenight-place-map.png)

<p align="center">
  <a href="assets/safenight-demo.mp4"><img src="assets/safenight-demo.gif" width="286" alt="잠실역을 검색하고 지도에서 관측값과 센서 위치를 확인하는 화면"></a>
</p>

시연에서 잠실역을 검색했을 때 주변 조도는 **0.7 lx**, 소음은 **47 dB**로 표시됐다. 이때 지도가 참고한 센서는 8곳이었고 가장 가까운 센서까지도 304 m 떨어져 있었다. 화면에 표시된 81.0점은 이 여덟 곳의 점수를 거리별로 다르게 반영한 값이다. 이 점수를 안전할 확률 81%로 해석할 수는 없다. 학습 자료는 야간 다섯 시간대에 한정되지만 지도는 낮에도 조회할 수 있어 관측 시각을 함께 확인해야 한다.

## 점수를 계산하는 순서

1. 장소 이름을 좌표로 바꾸고 반경 1.5 km 안에서 조건을 만족하는 가까운 센서를 최대 8곳까지 고른다. 측정 후 30시간이 넘거나 필요한 값이 빠진 관측은 제외한다. 쓸 수 있는 센서가 없으면 점수를 비워 둔다.
2. 각 센서의 평균 조도와 평균 소음으로 그 지점의 환경점수를 추정한다. 지도에 함께 표시하는 주변 시설 수와 구역 인구는 별도로 조회한다.
3. 검색 위치에서 센서까지의 거리로 각 점수의 비중을 정한다. 가까울수록 비중이 크고 25 m 이내에는 같은 비중을 둔다.

예를 들어 50 m 떨어진 센서의 점수가 80점, 100 m 떨어진 센서의 점수가 60점이라고 가정하자. 거리가 절반이면 비중이 네 배가 된다. 단순히 평균하면 70점이지만 거리까지 고려하면 **(4 × 80 + 60) ÷ 5 = 76점**이다. 이 숫자는 가중치를 설명하기 위한 예시다.

[검색 좌표 처리](../cloud/app/server/place-search.ts)　 [센서 선택과 거리 계산](../cloud/app/server/location-assessment.ts)　 [점수 계산식](scoring-and-serving.md)

## 자료가 바뀌면 지도도 바뀐다

처음에는 CSV를 교체해 지도를 갱신했다. 같은 시각에 측정한 값이 나중에 정정되면 어떤 값이 달라졌는지 알기 어려웠다. 지금은 응답 원문을 파일 저장소에 두고, 측정 시각과 자료 공개 시각을 구분해 이력을 남긴다. 한 번에 받아야 하는 자료가 모두 확인돼야 지도에 새 값을 표시한다.

한번은 마지막 페이지를 저장한 직후 수집을 중단했다가 다시 실행했더니 존재하지 않는 다음 페이지를 요청했다. 저장한 행 수와 전체 행 수가 같으면 수집을 마치도록 고치고 [중단 후 재개 시험](../cloud/tests/cloud-store.test.mjs)을 추가했다.

[Fig. 1　수집과 조회 원본](assets/pipeline-collection.png)　 [Fig. 2　학습과 모델 교체 원본](assets/pipeline-training.png)

## 코드와 분석 기록

[두 그림의 단계별 설명](database-structure.md) · [연구 폴더 안내](../research/README.md) · [제출용 실적 설명서](reports/SafeNight_실적설명서.pdf)

- **웹 지도** — [클라우드 지도](../cloud/README.md), [로컬 Python 서버](../backend/README.md), [로컬 React 화면](../frontend/README.md)
- **데이터** — [서울시 공개 자료와 기준일](data-sources.md), [수집과 저장 구조](database-structure.md), [센서 위치 병합](../research/preprocessing/safenight-data-integration.ipynb)
- **모델** — [변수별 비교 코드](../research/scoring/compare_map_inputs.py), [점수 보정 노트북](../research/scoring/safenight-pdp-score-research.ipynb), [모델 검증과 교체](model-replacement.md)
- **야간 영상** — [검출 방법과 실행 순서](../research/people_count/README.md), [공개 영상 평가 코드](../research/people_count/verify.py)

[제작 당시 실적 설명서](project-achievements.md)는 2026년 11월 4일 기준이다. 이후 추가한 영상 분석은 별도로 실행한다. [체감 안전도 연구](perception-study.md)는 응답을 확보했을 때 사용할 실험 설계로, 공개 자료에 연결된 [평가 응답은 0건](evidence/perception-status.json)이다.

[접근 권한이 있는 계정으로 지도 열기](https://safenight-seoul-2026.true-tang-8939.chatgpt.site/)　 [지도 출처 © OpenStreetMap 기여자](https://www.openstreetmap.org/copyright)
