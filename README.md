# Kidswear Price Alert

브랜드·사이즈·가격 조건에 맞는 아동복을 찾고, 같은 상품의 판매처별 가격을 비교하는 프로젝트입니다.

## 진행 상황

- 해피랜드몰 압소바 상품 20개 기준 정보 수집
- SSG.COM의 같은 품번·색상·90사이즈 상품 3건 가격 비교
- 고정 상품의 일간 갱신·관측 이력 저장 기능 구현
- 다나와 MCP로 기존 상품 11개 연결·판매처 가격 55건 비교

[마일스톤](https://github.com/editaahn/kidswear-price-alert/milestones) · [진행 중인 작업](https://github.com/editaahn/kidswear-price-alert/issues) · [자동 검사](https://github.com/editaahn/kidswear-price-alert/actions)

## 빠른 시작

Python 3.11 이상에서 실행합니다.

```sh
python3 -m unittest discover -s tests -v
python3 scripts/compare_snapshots.py samples/comparison.json
```

## 로컬 수집

Mac의 기본 curl을 사용합니다. 먼저 상품 2개를 확인한 뒤 최대 20개를 저장하고 재조회합니다.

```sh
python3 scripts/collect_happyland.py --stage pilot --output data/run
python3 scripts/collect_happyland.py --stage collect --output data/run
python3 scripts/collect_happyland.py --stage refresh --output data/run
```

결과는 `data/run`에 저장됩니다.

## 일간 갱신

```sh
python3 scripts/daily_history.py run
```

[관측 이력 사용법](docs/DAILY_OBSERVATIONS.md)

## 관련 자료

- [개발 로드맵](docs/ROADMAP.md)
- [데이터 모델](docs/DATA_MODEL.md)
- [2026-12-10 가격 비교 샘플](samples/comparison.json)
- [다나와 판매처 가격 비교](docs/M3_DANAWA.md)
- [외부 상품 매칭 사용법](docs/MATCHING.md)
- [공식 데이터 경로 확인 결과](docs/DATA_SOURCES.md)
