# 상품 데이터 경로 확인

2026-12-11: Danawa 플러그인 연결 후 기존 11개 품번·판매 가격 55건의 실제 응답을 확인했습니다. 네트워크 조회는 플러그인 서비스를 이용했고, Mac에서 응답을 저장·정리했습니다. [조회 결과](M3_DANAWA.md)

## 외부 판매처 일간 갱신 점검 — 2026-12-11

사용자 Mac(macOS 26.6.2)의 curl로 다나와 후보 55건을 판매 채널 12개·서비스 9개로 묶어 접속 조건을 확인했습니다. TLS 인증서 검증을 사용했습니다.

| 판매처 | 후보 수 | 확인 결과 |
|---|---:|---|
| G마켓 | 10 | 일반 수집기 robots 허용. 상품 1건은 HTTP 403·Cloudflare challenge |
| 옥션 | 10 | 일반 수집기 robots 허용. 상품 1건은 HTTP 403·Cloudflare challenge |
| 롯데ON·롯데백화점 | 8 | 일반 수집기 robots 전체 제한 |
| 11번가 | 5 | 일반 수집기 robots 전체 제한 |
| 홈&쇼핑 | 2 | 일반 수집기 robots 전체 제한 |
| GS SHOP | 3 | 일반 수집기 robots 전체 제한 |
| 현대Hmall | 1 | robots 주소 이전 후 새 호스트에서 일반 수집기 전체 제한 확인 |
| 신세계라이브쇼핑 | 1 | 일반 수집기 robots 전체 제한 |
| SSG.COM·신세계몰·이마트몰 | 15 | 앞서 확인한 명시적 스크래핑 금지 정책 적용 |

새 외부 판매처의 일간 갱신 연결은 **0곳**입니다. 색상·사이즈별 현재 가격과 재고를 성공적으로 읽은 판매처가 없어 예약 대상에 추가하지 않았습니다. 접속 제한 결과는 재고 `unknown`으로 보존합니다. 기존 공식몰 20개 일간 갱신은 계속 운영합니다.

[55건 접근 점검 결과](../samples/external_access_20261211.json) · [옥션 이용약관](https://policy.auction.co.kr/terms-policy/use-terms)

다음 명령은 판매처별 robots를 한 번씩 조회합니다. `--probe-products`를 추가하면 robots가 허용한 G마켓·옥션 상품을 각 1건만 확인하며, 제한 응답에 재시도하지 않습니다. 원본 응답은 Git에서 무시하는 `data/`에 저장합니다.

```sh
python3 scripts/audit_external_sources.py --output data/external-checks-new/audit.json
```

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
