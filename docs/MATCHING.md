# 외부 상품 매칭

90사이즈 비교 대상 10개는 `config/matching_targets.json`, 과거 SSG 옵션 확인 3건은 `config/external_offers.json`에 저장합니다.

```sh
python3 scripts/match_offers.py
```

`data/matching/report.json`에 연결 현황과 후보 검토 상태를 저장합니다. 현재 과거 옵션 확인은 3개이며, 다나와 상품 단위 연결은 11개입니다. [판매처 가격 비교](M3_DANAWA.md)

후보 상품은 브랜드·정확한 품번·색상·사이즈·구성과 해당 옵션의 가격을 확인한 뒤 비교 대상으로 연결합니다. 검색 가격과 선택 옵션의 가격은 별도로 관리합니다.

다나와 연결은 `config/danawa_products.json`에서 관리하며, 옵션 확인 결과를 상품 단위 가격과 구분합니다. 다음 단계는 동일 색상·사이즈의 가격 확인입니다. 네이버 쇼핑 검색 API는 2026-07-31 종료되어 기존 실행 명령을 비활성화했습니다.
