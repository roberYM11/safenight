# SafeNight 실행 도구

지도 요청은 [클라우드 서버](../cloud/app/server/)가 처리하고, 학습과 검증은 [Python 코드](../backend/scripts/)가 담당한다. 이 폴더에는 자료를 확인하거나 저장소의 그림을 다시 만드는 도구를 모았다.

## 수집 자료 확인

- [시설 목록 수집](collect-context-mirror.mjs)은 [시설 수집 작업](../.github/workflows/collect-facilities.yml)에서 실행한다.
- [시설 자료 정리](refresh-context-data.mjs)와 [인구 구역 경계 정리](refresh-population-areas.mjs)는 지도에 쓰는 위치 자료를 준비한다.
- [원천 응답 확인](probe_sources.py)은 공개 자료의 응답 형식을 점검한다.

## 그림 재현

저장소 최상위에서 `python3 scripts/readme_figures.py`를 실행하면 관측표와 지도 모델을 읽어 센서 위치 그림과 Fig. 3을 만든다. Fig. 1과 Fig. 2의 원본 파일은 변경하지 않는다.

[두 센서의 점수 비교](render-case-comparison.mjs)와 [체감 평가 설계](render-perception-pipeline.mjs)는 [공통 그리기 코드](night-figure.mjs)를 사용한다.

[입력별 오차 재현](../research/scoring/compare_map_inputs.py) · [연구 실행 방법](../research/README.md)
