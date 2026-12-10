# 외부 상품 매칭

90사이즈 기준으로 비교할 상품 10개를 `config/matching_targets.json`에 저장했습니다. 기존 SSG 옵션 확인 3건은 `config/external_offers.json`에서 판매 URL·점포 표기·관측 시각을 재사용합니다.

## 현재 연결 현황

```sh
python3 scripts/match_offers.py
```

`data/matching/report.json`에 대상별 연결 현황과 후보 검토 상태를 저장합니다. 현재는 대상 10개, 과거 옵션 확인 3개입니다. 과거 확인 건수와 현재 가격 확인 건수를 구분합니다.

## 후보 검색

[네이버 공식 쇼핑 검색 API](https://developers.naver.com/docs/serviceapi/search/shopping/shopping.md)의 검색 결과를 품번별로 가져옵니다. 개발자 센터에서 발급한 키를 로컬 환경 변수 `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET`에 설정한 뒤 실행합니다.

```sh
python3 scripts/search_naver.py --output data/matching/naver-20261210.json
python3 scripts/match_offers.py --candidates data/matching/naver-20261210.json
```

한 번 실행할 때 10개 품번을 각 1회 검색하고 요청 사이에 2초를 둡니다. 오류 응답에서는 중단하며 그때까지의 결과를 저장합니다. 새 실행에는 새 파일명을 사용합니다. 키는 출력 파일에 저장하지 않습니다.

검색 결과의 `lprice`는 후보 가격입니다. 품번이 같아도 색상·사이즈·구성과 해당 옵션의 가격이 확인되어야 비교 대상으로 승격합니다. 브랜드 누락, 품번 접미사, 두 벌 묶음은 검토 사유를 표시합니다. 판매 플랫폼·몰 이름·실제 판매자 ID도 별도 필드로 관리합니다.

## 다음 확인

네이버 API 키를 설정하면 10개 품번의 후보 검색부터 실행할 수 있습니다. 이후 허용된 데이터 경로에서 정확한 옵션을 확인하고 저장된 연결을 갱신합니다. SSG의 페이지 하단 스크래핑 금지 안내를 확인하여 기존 3건의 자동 갱신은 비활성 상태로 보존했습니다.
