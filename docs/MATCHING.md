# 외부 상품 매칭

90사이즈 비교 대상 10개는 `config/matching_targets.json`, 과거 SSG 옵션 확인 3건은 `config/external_offers.json`에 저장합니다.

```sh
python3 scripts/match_offers.py
```

`data/matching/report.json`에 연결 현황과 후보 검토 상태를 저장합니다. 현재 대상 10개, 과거 옵션 확인 3개입니다.

후보 상품은 브랜드·정확한 품번·색상·사이즈·구성과 해당 옵션의 가격을 확인한 뒤 비교 대상으로 연결합니다. 검색 가격과 선택 옵션의 가격은 별도로 관리합니다.

다음 단계는 [데이터 공급 경로 검증 결과](DATA_SOURCES.md)에 따라 계정으로 이용 가능한 공식 상품 데이터를 확인하는 것입니다. 네이버 쇼핑 검색 API는 2026-07-31 종료되어 기존 실행 명령을 비활성화했습니다.
