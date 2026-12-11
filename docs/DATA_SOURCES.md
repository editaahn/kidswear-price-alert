# 상품 데이터 경로 확인

2026-12-11: Danawa 플러그인 연결 후 기존 11개 품번·판매 가격 55건의 실제 응답을 확인했습니다. 네트워크 조회는 플러그인 서비스를 이용했고, Mac에서 응답을 저장·정리했습니다. [조회 결과](M3_DANAWA.md)

## 2026-12-10 직접 HTTP 점검 이력

확인일: 2026-12-10, 22:14–22:21 KST. HTTP 테스트는 사용자 로컬 Mac(macOS 26.6.2)의 curl에서 TLS 인증서를 검증하며 실행했습니다. 공개 화면은 Codex 내장 브라우저에서 확인했습니다. 공식 안내 확인과 실제 상품 응답 확인을 구분합니다.

## 결과

| 경로 | 현재 공식 안내 | 이번 실제 확인 | 다음 조건 |
|---|---|---|---|
| 쿠팡 파트너스 | 상품 검색 API·HMAC 인증·최종 승인 후 키 발급 안내 | 압소바 AB2672SE05, limit=1 검색 요청 → HTTP 401, `Request is not authorized` | 최종 승인된 본인 계정의 API 키 |
| 링크프라이스 | 핫딜·리얼핫딜 상품 API 안내 | 리얼핫딜 도구 → 로그인 화면 | 본인 계정에서 데이터 접근 권한과 피드 범위 확인 |
| 11번가 | 상품 조회·목록 API 소개, 2026-11 공지 확인 | 상품 조회 개발 가이드 → 로그인 창 | 로그인 후 타 판매자 상품 조회 범위와 키 발급 조건 확인 |
| 다나와 MCP | 2026-11-25 갱신 문서, 상품·판매처 가격 조회 도구 | Mac의 초기 연결 요청 → HTTP 403 | 허용된 AI 서비스 연결. 당시 플러그인 검색에서는 검색 결과 없음 |

**2026-12-10 직접 HTTP 점검의 실상품 응답은 0건이었습니다.** 인증·연결 거절은 상품 조회 성공으로 집계하지 않습니다. 문서 존재와 401 응답만으로 인증 후 상품 조회까지 검증됐다고 판단하지 않습니다. [응답 상태·시각·해시](../samples/source_access_checks.json)

다나와는 허용된 AI 서비스에서 대화형 상품 조회를 지원하는 경로입니다. 공식 문서상 로컬 IP 허용 신청과 프로그램의 대량·반복 호출을 지원하지 않으므로 일간 가격 갱신용 API로 선정하지 않았습니다. 쿠팡은 최종 승인 전 API 이용에 별도 문의가 필요한데, 현재는 개별 문의를 진행하지 않습니다.

링크프라이스는 여러 광고주의 추천 상품을 받는 후보입니다. 계정에서 압소바 상품 포함 여부, 품번 검색 가능 여부, 옵션·가격 필드와 이용 조건을 확인해야 연결 대상으로 결정할 수 있습니다. 추천 핫딜 피드를 전체 상품 검색 API로 간주하지 않습니다.

## 재현

아래 명령은 공급자별로 인증 없는 요청을 한 번 보내 접속 상태를 확인합니다. 새 실행에는 새 파일명을 사용합니다. 자동 재시도나 접근 제한 우회는 하지 않습니다.

```sh
python3 scripts/probe_product_sources.py coupang --output data/source-checks/coupang-new.json
python3 scripts/probe_product_sources.py danawa --output data/source-checks/danawa-new.json
```

쿠팡은 상품 검색 요청, 다나와는 상품 검색 이전의 MCP 초기 연결 요청입니다. 응답 시각·HTTP 상태·인증서 검증 결과·본문 해시를 저장합니다.

## 공식 출처

- [쿠팡 파트너스 API 현재 가이드·문서·플레이그라운드](https://partners.coupang.com/#help/open-api)
- [링크프라이스 상품 API 소개](https://www.linkprice.com/affiliate/views/affiliate_marketing/plus_service_api.html) · [현재 도구](https://ac.linkprice.net/toolboxes/real-hotdeal)
- [11번가 상품 API 소개](https://openapi.11st.co.kr/openapi/OpenApiServiceIntroduce.tmall?introduceType=PRODUCT)
- [다나와 MCP 운영 주소·접근 조건](https://mcp.ai.cowave.kr/docs)
- [네이버 쇼핑 검색 API 종료 공지](https://developers.naver.com/notice/article/32564): 2026-07-31 종료. 기존 호출 명령을 네트워크 요청 전에 종료하도록 변경했습니다.
