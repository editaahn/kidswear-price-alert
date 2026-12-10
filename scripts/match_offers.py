#!/usr/bin/env python3
"""Build a review queue from official targets, saved mappings and API candidates."""
import argparse
import html
import json
from pathlib import Path
import re
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]


def clean_title(value):
    return html.unescape(re.sub(r'<[^>]*>', '', str(value)))


def candidate(target, item):
    title = clean_title(item.get('title', ''))
    sku = target['sku'].upper()
    exact = bool(re.search(r'(?<![A-Z0-9])' + re.escape(sku) + r'(?![A-Z0-9])', title.upper()))
    reasons = []
    if not exact:
        reasons.append('model_not_exact')
    brand = clean_title(item.get('brand', '')).strip()
    if brand != target['brand']:
        reasons.append('brand_missing_or_conflicting')
    if re.search(r'1\s*\+\s*1|[2-9]\s*벌|\bSET\b|세트\s*구성\s*선택', title, re.I):
        reasons.append('bundle_review')
    link = str(item.get('link', ''))
    if urlparse(link).scheme not in ('http', 'https') or not urlparse(link).netloc:
        reasons.append('invalid_source_url')
    try:
        price = int(item.get('lprice', 0))
    except (ValueError, TypeError):
        price = 0
    if price <= 0:
        reasons.append('price_unknown')
    return {
        'sku': target['sku'], 'title': title, 'url': link,
        'platform': 'NAVER Shopping Search API',
        'mall_name': clean_title(item.get('mallName', '')),
        'seller_id': None, 'product_id': str(item.get('productId', '')),
        'search_price_krw': price if price > 0 else None,
        'price_kind': 'search_lprice', 'color': None, 'size': None,
        'option_state': 'unknown', 'composition_state': 'needs_review',
        'match_status': 'review_required' if reasons else 'option_review_required',
        'review_reasons': reasons, 'eligible_for_price_alert': False,
    }


def build_report(targets, mappings, candidates):
    by_sku = {r['sku']: r for r in mappings}
    rows = []
    for target in targets:
        mapping = by_sku.get(target['sku'])
        options = [c for c in candidates if c['sku'] == target['sku']]
        rows.append({**target, 'status': 'historical_option_match' if mapping else 'candidate_search_pending',
                     'saved_mapping': mapping, 'candidates': options})
        if options and not mapping:
            rows[-1]['status'] = 'option_review_required'
    return {'target_count': len(targets),
            'historical_matched_count': sum(r['saved_mapping'] is not None for r in rows),
            'candidate_count': len(candidates), 'products': rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidates', type=Path)
    parser.add_argument('--output', type=Path, default=ROOT / 'data/matching/report.json')
    args = parser.parse_args()
    targets = json.loads((ROOT / 'config/matching_targets.json').read_text())
    mappings = json.loads((ROOT / 'config/external_offers.json').read_text())
    candidates = json.loads(args.candidates.read_text())['candidates'] if args.candidates else []
    report = build_report(targets, mappings, candidates)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({k: v for k, v in report.items() if k != 'products'}, ensure_ascii=False))


if __name__ == '__main__':
    main()
