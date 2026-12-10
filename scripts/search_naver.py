#!/usr/bin/env python3
"""Discover candidates through the official Naver API, one request per target."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import time
from urllib.parse import urlencode

try:
    from .match_offers import ROOT, candidate
except ImportError:
    from match_offers import ROOT, candidate

ENDPOINT = 'https://openapi.naver.com/v1/search/shop.json'


def search(target, client_id, client_secret):
    # Headers travel on stdin, never in process arguments, logs or saved output.
    if any(c in client_id + client_secret for c in '\r\n"\\'):
        raise ValueError('Invalid API credential format')
    url = ENDPOINT + '?' + urlencode({'query': target['brand'] + ' ' + target['sku'],
                                      'display': 10, 'start': 1, 'sort': 'sim',
                                      'exclude': 'used:rental:cbshop'})
    config = f'header = "X-Naver-Client-Id: {client_id}"\nheader = "X-Naver-Client-Secret: {client_secret}"\n'
    response = subprocess.run(['/usr/bin/curl', '--config', '-', '--silent', '--show-error',
                               '--proto', '=https', '--connect-timeout', '10', '--max-time', '30',
                               '--write-out', '\n%{http_code}', url], input=config,
                              text=True, capture_output=True)
    if response.returncode:
        raise RuntimeError(f'API transport failed (curl {response.returncode})')
    body, status = response.stdout.rsplit('\n', 1)
    if status != '200':
        raise RuntimeError(f'API HTTP {status}; stopped without retry')
    return json.loads(body)['items']


def run(targets, output, client_id, client_secret):
    if not client_id or not client_secret:
        raise ValueError('Set NAVER_CLIENT_ID and NAVER_CLIENT_SECRET locally before searching')
    if not 1 <= len(targets) <= 20:
        raise ValueError('Select 1–20 fixed targets')
    if output.exists():
        raise ValueError('Choose a new output path to preserve previous observations')
    result = {'source': ENDPOINT, 'started_at': dt.datetime.now(dt.timezone.utc).isoformat(),
              'request_count': 0, 'candidates': [], 'queries': [], 'status': 'running'}
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        for index, target in enumerate(targets):
            if index:
                time.sleep(2)
            observed = dt.datetime.now(dt.timezone.utc).isoformat()
            result['request_count'] += 1
            items = search(target, client_id, client_secret)
            result['queries'].append({'sku': target['sku'], 'observed_at': observed, 'result_count': len(items)})
            result['candidates'].extend({**candidate(target, item), 'observed_at': observed} for item in items)
        result['status'] = 'complete'
    except (RuntimeError, ValueError, KeyError) as error:
        result['status'] = 'failed'
        result['error'] = str(error) if isinstance(error, RuntimeError) else 'Invalid API response'
    result['finished_at'] = dt.datetime.now(dt.timezone.utc).isoformat()
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    targets = json.loads((ROOT / 'config/matching_targets.json').read_text())
    try:
        result = run(targets, args.output, os.environ.get('NAVER_CLIENT_ID'), os.environ.get('NAVER_CLIENT_SECRET'))
    except ValueError as error:
        parser.exit(2, str(error) + '\n')
    print(json.dumps({key: result[key] for key in ('status', 'request_count')}, ensure_ascii=False))
    if result['status'] != 'complete':
        parser.exit(1, result['error'] + '\n')


if __name__ == '__main__':
    main()
