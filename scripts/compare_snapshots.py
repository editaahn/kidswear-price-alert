#!/usr/bin/env python3
"""Validate historical observations and report differences; no network calls."""
import argparse
import datetime as dt
import json


def observed_time(value):
    parsed = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('Observation timestamp must include timezone')
    return parsed


def compare(record):
    sku = record['sku']
    if record.get('match_status') != 'exact_model_color_size':
        raise ValueError('Unreviewed identity cannot be compared automatically')
    if record['official_model_field'] != sku or record['external_model_field'] != sku:
        raise ValueError('Exact model mismatch; do not strip suffixes or bundle markers')
    if not record.get('color') or not record.get('size'):
        raise ValueError('Color and size are required')
    if record.get('official_option_state') != 'selectable_displayed':
        raise ValueError('Official option is not confirmed selectable on page')
    if record.get('external_option_state') != 'selected_in_browser':
        raise ValueError('External option has not been selected in browser')
    official = record['official_price_krw']
    external = record['external_selected_total_krw']
    if type(official) is not int or official <= 0:
        raise ValueError('Official price must be a positive integer')
    if type(external) is not int or external <= 0:
        raise ValueError('External price must be a positive integer')
    gap = abs((observed_time(record['official_observed_at']) - observed_time(record['external_observed_at'])).total_seconds())
    if gap > 600:
        raise ValueError('Observation gap exceeds this PoC comparison limit of 10 minutes')
    return {
        'sku': sku, 'color': record['color'], 'size': record['size'],
        'official_price_krw': official, 'external_selected_total_krw': external,
        'difference_krw': official - external,
        'difference_percent': round((official - external) / official * 100, 2),
        'observation_gap_seconds': round(gap, 1),
        'checkout_verified': record.get('checkout_verified', False),
        'lowest_price_claim': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sample_file')
    args = parser.parse_args()
    with open(args.sample_file, encoding='utf-8') as handle:
        sample = json.load(handle)
    print(json.dumps({'historical_only': True, 'comparisons': [compare(r) for r in sample['records']]}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
