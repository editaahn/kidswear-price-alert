#!/usr/bin/env python3
"""Validate saved Danawa MCP responses and export a product-level price list offline."""
import argparse
import csv
import datetime as dt
import html
import json
from pathlib import Path
import re
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
MODEL = re.compile(r'(?<![A-Z0-9])(?:\d+)?AB[A-Z0-9]+(?:-[A-Z0-9]+)?')


def payload(response):
    if response.get('isError'):
        raise ValueError('MCP call returned an error')
    data = response.get('structuredContent')
    if not isinstance(data, dict) or data.get('success') is not True:
        raise ValueError('Missing successful structured MCP response')
    return data


def timestamp(value):
    parsed = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('Timezone required')
    return parsed


def amount(value, zero=False):
    if type(value) is int:
        number = value
    elif isinstance(value, str) and value.isdigit():
        number = int(value)
    else:
        return None
    return number if number >= (0 if zero else 1) else None


def source_url(value):
    parsed = urlparse(value or '')
    if parsed.scheme != 'https' or parsed.hostname != 'prod.danawa.com':
        raise ValueError('Expected original HTTPS Danawa purchase URL')
    return value


def review_reasons(target, product):
    reasons = []
    sku = target['sku']
    if product.get('brand_name') != target['brand']:
        reasons.append('brand_mismatch')
    if product.get('product_model') != sku:
        reasons.append('model_mismatch')
    tokens = MODEL.findall(product.get('prod_name', '').upper())
    if not tokens or any(token != sku for token in tokens):
        reasons.append('title_model_conflict')
    title = product.get('prod_name', '')
    if re.search(r'[2-9]\s*벌|두\s*벌|1\s*\+\s*1|[2-9]\s*종\s*세트.*쌍둥이', title):
        reasons.append('bundle_composition_review')
    return reasons


def offer(sku, company, observed_at):
    timestamp(observed_at)
    name = company.get('link_product_name', '')
    tokens = MODEL.findall(name.upper())
    identity = 'title_model_candidate' if tokens and all(t == sku for t in tokens) else 'review_required'
    price = amount(company.get('price'))
    shipping = amount(company.get('delivery_price'), zero=True)
    total = price + shipping if price is not None and shipping is not None else None
    if identity != 'title_model_candidate':
        total = None
    label = next((s for s in ('갤러리아', 'NS홈쇼핑', '롯데백화점', '현대백화점', '신세계본점') if s in name), None)
    extra = company.get('differential_delivery_price_message')
    return {
        'platform': company['shop_name'], 'company_code': company.get('company_code'),
        'listing_id': company.get('link_product_code'), 'listing_name': name,
        'purchase_url': source_url(company['purchase_link']), 'observed_at': observed_at,
        'seller_label_from_title': label, 'seller_id': None, 'seller_identity_verified': False,
        'identity_status': identity, 'price_kind': 'danawa_listed_price',
        'price_krw': price, 'mobile_price_krw': amount(company.get('mobile_price')),
        'shipping_krw': shipping, 'shipping_display': company.get('delivery_type'),
        'standard_total_krw': total,
        'coupon_hint_raw': company.get('coupon_message'),
        'coupon_download_flag': company.get('coupon_download_yn'),
        'promotion_price_krw': amount(company.get('promotion_price')),
        'member_price_krw': amount(company.get('member_price')),
        'card_terms_raw': company.get('nointerest_message'),
        'remote_shipping_terms_raw': extra,
        'needs_remote_shipping_review': bool(extra),
        'benefit_eligibility': 'unverified', 'option_state': 'unknown',
        'checkout_verified': False, 'eligible_for_price_alert': False,
    }


def build(snapshot, targets):
    manifest = {p['sku']: p for p in targets}
    searches = {s['sku']: s for s in snapshot['searches']}
    products, reviews = [], []
    for sku, search in searches.items():
        if sku not in manifest:
            raise ValueError('Product is outside the fixed official manifest')
        for product in payload(search['response'])['search_result']['search_list']:
            reasons = review_reasons(manifest[sku], product)
            if reasons:
                reviews.append({'sku': sku, 'source_model': product.get('product_model'),
                                'source_name': product.get('prod_name'), 'reasons': reasons})
    for result in snapshot['mall_results']:
        sku = result['sku']
        search = searches[sku]
        data = payload(search['response'])
        malls = payload(result['response'])
        product_id = str(malls['prod_id'])
        candidates = [p for p in data['search_result']['search_list']
                      if p['product_ref'].split('.')[0] == product_id]
        if len(candidates) != 1:
            raise ValueError('Mall response does not identify one searched product')
        product = candidates[0]
        reasons = review_reasons(manifest[sku], product)
        if reasons:
            raise ValueError('Unreviewed catalog identity: ' + ','.join(reasons))
        observed = result['retrieved_at']
        search_time = data.get('groups', [{}])[0].get('retrieved_at') or search['retrieved_at']
        gap = (timestamp(observed) - timestamp(search_time)).total_seconds()
        if not 0 <= gap <= 1800:
            raise ValueError('Search and mall observations must be within the 30-minute snapshot period')
        offers = [offer(sku, c, observed) for c in malls['company']]
        offers.sort(key=lambda o: (o['standard_total_krw'] is None, o['standard_total_krw'] or 0, o['platform']))
        keys = [(o['company_code'], o['listing_id']) for o in offers]
        if len(keys) != len(set(keys)):
            raise ValueError('Duplicate channel listing in mall response')
        totals = [o['standard_total_krw'] for o in offers if o['standard_total_krw'] is not None]
        products.append({
            'sku': sku, 'brand': manifest[sku]['brand'], 'name': manifest[sku]['name'],
            'official_url': manifest[sku]['url'], 'danawa_product_id': product_id,
            'source_url': source_url(product['purchase_link']),
            'source_model': product['product_model'], 'source_name': product['prod_name'],
            'catalog_match_status': 'exact_brand_model', 'option_match_status': 'unverified',
            'composition_match_status': 'unverified', 'search_observed_at': search_time,
            'observed_at': observed, 'search_representative_price_krw': amount(product.get('min_price')),
            'provider_other_price_krw': amount(malls.get('other_price')),
            'lowest_known_channel_total_krw': min(totals) if totals else None,
            'channel_price_spread_krw': max(totals)-min(totals) if totals else None,
            'offer_count': len(offers), 'channel_count': len({o['platform'] for o in offers}),
            'lowest_price_claim': False, 'offers': offers,
        })
    skus = [p['sku'] for p in products]
    if len(skus) != len(set(skus)):
        raise ValueError('Duplicate product in comparison')
    return {
        'schema_version': 1, 'source': 'Danawa MCP', 'currency': 'KRW',
        'observed_on_kst': max(timestamp(p['observed_at']) for p in products).astimezone(
            dt.timezone(dt.timedelta(hours=9))).date().isoformat() if products else None,
        'comparison_scope': 'product_level_channel_prices',
        'execution_mode': 'user_requested_plugin_queries',
        'network_execution': 'Danawa plugin service; local Mac stores and processes responses',
        'search_call_count': len(snapshot['searches']), 'mall_call_count': len(snapshot['mall_results']),
        'product_count': len(products), 'multi_channel_product_count': sum(p['channel_count'] >= 2 for p in products),
        'offer_count': sum(p['offer_count'] for p in products),
        'platform_count': len({o['platform'] for p in products for o in p['offers']}),
        'products': products, 'review_candidates': reviews,
    }


def money(value):
    return f'{value:,}원' if value is not None else '확인 필요'


def render(report):
    esc = html.escape
    sections = []
    for p in report['products']:
        rows = []
        for o in p['offers']:
            seller = esc(o['seller_label_from_title'] or '판매자 미확인')
            note = '조건 확인' if o['coupon_hint_raw'] else '—'
            if o['needs_remote_shipping_review']:
                note += ' · 지역 배송비 확인'
            rows.append(f'<tr><td><a href="{esc(o["purchase_url"], quote=True)}" target="_blank" rel="noopener noreferrer">{esc(o["platform"])}</a><small>{seller}</small></td><td>{money(o["price_krw"])}</td><td>{money(o["shipping_krw"])}</td><td class="total">{money(o["standard_total_krw"])}</td><td>{note}</td></tr>')
        sections.append(f'''<article data-search="{esc(p['sku']+' '+p['name'], quote=True)}">
<div class="product-head"><div><div class="sku">{esc(p['sku'])}</div><h2>{esc(p['name'].replace('[압소바] ', '').replace(p['sku'], '').strip())}</h2></div>
<div class="best"><small>조회 채널 중 상품가+일반배송비</small><strong>{money(p['lowest_known_channel_total_krw'])}</strong></div></div>
<div class="meta">{p['channel_count']}개 채널 · {esc(timestamp(p['observed_at']).astimezone(dt.timezone(dt.timedelta(hours=9))).strftime('%m/%d %H:%M'))} 확인 · 색상·사이즈 확인 필요</div>
<details><summary>판매처별 가격 보기</summary><div class="table-wrap"><table><thead><tr><th>판매처·채널</th><th>상품가</th><th>일반배송비</th><th>합계</th><th>혜택 조건</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<p class="links"><a href="{esc(p['source_url'], quote=True)}" target="_blank" rel="noopener noreferrer">다나와 원문</a> · <a href="{esc(p['official_url'], quote=True)}" target="_blank" rel="noopener noreferrer">공식몰 기준 상품</a></p>
<p class="meta">검색 대표가 {money(p['search_representative_price_krw'])} · 실제 판매자와 구성은 원문에서 확인하세요.</p></details></article>''')
    return '''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>압소바 판매처별 가격 비교</title><style>
*{box-sizing:border-box}body{margin:0;background:#f5f6f4;color:#20332a;font:15px/1.6 -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo",sans-serif}main{max-width:1050px;margin:auto;padding:44px 24px}h1{font-size:34px;letter-spacing:-1.5px;margin:8px 0}header p{max-width:760px;color:#526159}a{color:#246c54}small{display:block;font-size:12px;color:#64736b}.eyebrow{font-size:12px;font-weight:700;letter-spacing:2px;color:#478267}.stats{display:flex;flex-wrap:wrap;gap:12px;margin:24px 0}.stat{flex:1;min-width:150px;background:#e6eee7;border-radius:12px;padding:14px 18px}.stat b{font-size:26px;display:block}.controls{display:flex;gap:10px;flex-wrap:wrap;margin:22px 0}input{flex:1;min-width:230px;padding:12px 16px;border:1px solid #c7d4cb;border-radius:8px;font:inherit}button{border:1px solid #c7d4cb;background:white;border-radius:8px;padding:8px 14px;color:#20332a;cursor:pointer}article{background:white;border:1px solid #dce3dd;border-radius:14px;padding:20px 24px;margin:14px 0}.product-head{display:flex;gap:20px;justify-content:space-between;align-items:center}h2{font-size:21px;letter-spacing:-.5px;margin:3px 0}.sku{font-size:12px;color:#5a7061;letter-spacing:1px}.best{text-align:right}.best strong{font-size:25px;color:#28644b}.meta{font-size:12px;color:#65766a;margin-top:8px}summary{cursor:pointer;font-weight:600;margin-top:16px;color:#28644b}.table-wrap{overflow:auto}table{border-collapse:collapse;width:100%;font-size:14px;white-space:nowrap;margin-top:16px}th{text-align:left;font-size:12px;color:#64736b;background:#f4f7f4}td,th{padding:11px;border-bottom:1px solid #e8ede8}.total{font-weight:700}.links{font-size:13px;margin-bottom:0}.notice{padding:14px 18px;background:#edf1ec;border-radius:10px;font-size:13px}.footer{font-size:12px;color:#65766a;margin:28px 0}[hidden]{display:none!important}@media(max-width:600px){main{padding:24px 14px}h1{font-size:28px}article{padding:16px}.product-head{align-items:flex-start}.best strong{font-size:20px}.best small{max-width:130px}h2{font-size:18px}}
</style><main><header><div class="eyebrow">KIDSWEAR / M3</div><h1>압소바 판매처별 가격 비교</h1><p>기존 공식몰 기준 상품을 다나와 품번과 연결했습니다. 같은 상품의 판매채널별 표시 가격을 한눈에 비교합니다.</p></header>''' + f'''
<div class="stats"><div class="stat"><b>{report['product_count']}</b>연결된 품번</div><div class="stat"><b>{report['multi_channel_product_count']}</b>2개 이상 채널 비교</div><div class="stat"><b>{report['offer_count']}</b>판매 가격 항목</div></div>
<div class="notice">{esc(report['observed_on_kst'] or '관측일 미확인')} 관측 · 상품가와 일반배송비를 더한 비교용 합계입니다. 색상·사이즈별 재고, 구성, 쿠폰·카드 적용 조건은 원문에서 확인하세요.</div>
<div class="controls"><input id="query" type="search" placeholder="상품명 또는 품번 검색" aria-label="상품 검색"><button id="expand">모두 펼치기</button><button id="collapse">모두 접기</button></div><div id="products">{''.join(sections)}</div>
<p class="footer">출처: Danawa MCP · 사용자 요청에 따른 검색 {report['search_call_count']}회, 판매처 가격 조회 {report['mall_call_count']}회. 다나와 검색 대표가와 채널 합계는 별도 값입니다. SSG 계열 채널 등은 동일 판매자의 상품을 함께 표시할 수 있습니다. <a href="comparison.json">JSON</a> · <a href="comparison.csv">CSV</a></p></main>''' + '''<script>
document.querySelector('#query').addEventListener('input',e=>{const q=e.target.value.toLowerCase();document.querySelectorAll('article').forEach(a=>a.hidden=!a.dataset.search.toLowerCase().includes(q))});
document.querySelector('#expand').onclick=()=>document.querySelectorAll('article:not([hidden]) details').forEach(d=>d.open=true);
document.querySelector('#collapse').onclick=()=>document.querySelectorAll('details').forEach(d=>d.open=false);
</script></html>'''


def export(report, output):
    output.mkdir(parents=True, exist_ok=True)
    (output / 'comparison.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    (output / '가격비교.html').write_text(render(report))
    with (output / 'comparison.csv').open('w', newline='', encoding='utf-8-sig') as handle:
        writer = csv.writer(handle)
        writer.writerow(['품번', '상품명', '판매채널', '상품가', '일반배송비', '비교용합계', '옵션상태', '확인시각', '판매링크'])
        for p in report['products']:
            for o in p['offers']:
                writer.writerow([p['sku'], p['name'], o['platform'], o['price_krw'], o['shipping_krw'], o['standard_total_krw'], '미확인', o['observed_at'], o['purchase_url']])


def validate_report(report):
    if report.get('source') != 'Danawa MCP' or report.get('schema_version') != 1:
        raise ValueError('Expected a saved Danawa comparison report')
    for p in report['products']:
        if p['source_model'] != p['sku'] or p['option_match_status'] != 'unverified':
            raise ValueError('Product identity or option scope is inconsistent')
        source_url(p['source_url'])
        for o in p['offers']:
            source_url(o['purchase_url'])
            if o['eligible_for_price_alert'] or o['checkout_verified']:
                raise ValueError('Product-level prices cannot establish option or checkout availability')
            if o['standard_total_krw'] is not None:
                if amount(o['price_krw']) is None or amount(o['shipping_krw'], zero=True) is None:
                    raise ValueError('A known total requires a price and shipping')
                if o['standard_total_krw'] != o['price_krw'] + o['shipping_krw']:
                    raise ValueError('Incorrect price plus shipping total')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('--manifest', type=Path, default=ROOT / 'config/happyland_products.json')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--from-report', action='store_true', help='Render a saved normalized report without network calls')
    args = parser.parse_args()
    data = json.loads(args.snapshot.read_text())
    report = data if args.from_report else build(data, json.loads(args.manifest.read_text()))
    validate_report(report)
    export(report, args.output)
    print(json.dumps({k: v for k, v in report.items() if k not in ('products', 'review_candidates')}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
