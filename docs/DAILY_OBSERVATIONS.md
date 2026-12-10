# 일간 가격 관측

`config/happyland_products.json`의 압소바 상품 20개를 같은 URL로 다시 확인합니다.

```sh
python3 scripts/daily_history.py run
```

완료된 일간 관측 시작 시각으로부터 24시간 후 다음 회차를 만듭니다. 실행 도중 멈추면 같은 명령으로 남은 상품부터 이어갑니다.

## 기록 보기

```sh
python3 scripts/daily_history.py report
```

- `data/history/history.html`: 회차별 성공률과 상품별 최근 가격·90사이즈 상태
- `data/history/latest.json`: 누적 관측 요약
- `data/history/history.sqlite3`: 회차·상품 관측·변화 이벤트
- `data/history/runs/`: 회차별 응답 근거와 요청 기록

가격·옵션 변화는 직전 유효 관측과 비교합니다. 조회 실패는 오류 원인과 `unknown` 상태로 저장하고 이전 정상 관측을 보존합니다.

## 기존 기록 가져오기

20개 전체의 관측 JSON을 가져올 수 있습니다. 같은 파일을 다시 가져오면 기존 이력을 재사용합니다.

```sh
python3 scripts/daily_history.py import --input /path/to/products.json
```

가져온 기록과 새 일간 관측은 각각 구분합니다. M2의 통과 목표는 하루 간격 관측 3회, 회차별 20개 중 19개 이상 성공입니다.

## 실행 예약

Codex의 로컬 일간 작업에서 저장소를 작업 위치로 선택하고 `python3 scripts/daily_history.py run`을 실행합니다. 완료 후 `report`로 결과표를 갱신합니다. 일정은 Codex 예약 작업에서 관리합니다.
