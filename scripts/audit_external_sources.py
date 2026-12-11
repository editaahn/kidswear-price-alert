#!/usr/bin/env python3
"""Bounded local-Mac preflight for the saved Danawa candidate cohort."""
import argparse
import collections
import datetime as dt
import hashlib
import json
import pathlib
import platform
import re
import subprocess
import time
import urllib.robotparser

UA = 'KidswearPoC-Diagnostic/1.0'
ROOT = pathlib.Path(__file__).resolve().parents[1]
# Distinct platform labels can share a service and its access decision.
SOURCES = {
    '옥션': ('itempage3.auction.co.kr', '/DetailView.aspx?itemno={id}'),
    'G마켓': ('item.gmarket.co.kr', '/Item?goodscode={id}'),
    '11번가': ('www.11st.co.kr', '/products/{id}'),
    '롯데ON': ('www.lotteon.com', '/p/product/productDetail?pdNo={id}'),
    '롯데백화점': ('www.lotteon.com', '/p/product/productDetail?pdNo={id}'),
    '홈&쇼핑': ('www.hnsmall.com', '/goods/{id}'),
    'GS SHOP': ('www.gsshop.com', '/prd/prd.gs?prdid={id}'),
    '현대Hmall': ('www.hmall.com', '/'),
    '주식회사 신세계라이브쇼핑': ('www.shinsegaetvshopping.com', '/'),
}
SSG = {'SSG.COM', '신세계몰', '이마트몰'}

def load_response(directory, stem):
    # Also supports the original diagnostic cache naming.
    body = directory / (stem + '.body')
    if not body.exists():
        body = directory / (stem + ('.robots' if stem.startswith(('www.', 'item.', 'itempage')) else '.html'))
    headers_path = pathlib.Path(str(body) + '.headers')
    if not headers_path.exists():
        headers_path = directory / (stem + '.headers')
    headers = headers_path.read_text(errors='replace') if headers_path.exists() else ''
    statuses = re.findall(r'^HTTP/\S+ (\d+)', headers, re.M)
    content = body.read_bytes() if body.exists() else b''
    return {'http_status': int(statuses[-1]) if statuses else None,
            'response_date': next((line.split(':', 1)[1].strip() for line in headers.splitlines() if line.lower().startswith('date:')), None),
            'challenge': bool(re.search(r'^cf-mitigated:\s*challenge', headers, re.I | re.M)),
            'sha256': hashlib.sha256(content).hexdigest(), 'bytes': len(content)}, content.decode('utf-8', errors='replace')

def fetch(url, directory, stem):
    directory.mkdir(parents=True, exist_ok=True)
    body, headers = directory / (stem + '.body'), directory / (stem + '.headers')
    result = subprocess.run([
        '/usr/bin/curl', '--silent', '--show-error', '--connect-timeout', '10',
        '--max-time', '25', '--max-filesize', '3000000', '--proto', '=https',
        '--user-agent', UA, '--dump-header', str(headers), '--output', str(body),
        '--write-out', '%{http_code}', url], capture_output=True, text=True)
    # Do not retain response cookies or curl's certificate/network metadata in reports.
    if headers.exists():
        headers.write_text('\n'.join(line for line in headers.read_text(errors='replace').splitlines()
                                     if not line.lower().startswith('set-cookie:')))
    response, text = load_response(directory, stem)
    response.update(curl_exit_code=result.returncode, error=result.stderr.strip() or None)
    return response, text

def permitted(response, body, url):
    if response.get('curl_exit_code', 0) or response['http_status'] != 200 or '<html' in body.lower():
        return False
    parser = urllib.robotparser.RobotFileParser()
    parser.parse(body.splitlines())
    return parser.can_fetch(UA, url)

def audit(snapshot, directory, cached=False, probe=False):
    groups = collections.defaultdict(list)
    for product in snapshot['products']:
        for offer in product['offers']:
            groups[offer['platform']].append((product, offer))
    rows, policies, product_probes = [], {}, {}
    for channel, offers in groups.items():
        row = {'platform': channel, 'candidate_count': len(offers),
               'scheduled': False, 'option_match_status': 'unverified', 'stock_state': 'unknown'}
        if channel in SSG:
            row.update(status='policy_restricted', reason='Previously verified explicit scraping prohibition',
                       evidence_url='https://www.ssg.com/')
        else:
            host, path = SOURCES[channel]
            product_url = 'https://' + host + path.format(id=offers[0][1]['listing_id'])
            if host not in policies:
                policies[host] = (load_response(directory, host) if cached else
                                  fetch('https://' + host + '/robots.txt', directory, host))
            response, body = policies[host]
            row.update(robots_url='https://' + host + '/robots.txt', robots_response=response,
                       tested_product_url=product_url)
            if not permitted(response, body, product_url):
                row.update(status='robots_disallowed' if response['http_status'] == 200 and '<html' not in body.lower()
                           else 'policy_unavailable', reason='No permission for the declared collector user-agent')
            elif channel in ('옥션', 'G마켓') and (probe or cached):
                stem = 'auction-product' if channel == '옥션' else 'gmarket-product'
                if host not in product_probes:
                    if not cached:
                        time.sleep(10)
                    product_probes[host] = load_response(directory, stem) if cached else fetch(product_url, directory, stem)
                pr, _ = product_probes[host]
                row['product_response'] = pr
                row.update(status='access_restricted' if pr['http_status'] in (401, 403, 429) or pr['challenge']
                           else 'needs_option_and_terms_validation',
                           reason='Product response requires a separate successful option and terms check')
            else:
                row.update(status='needs_option_and_terms_validation', reason='Robots access alone is insufficient')
        rows.append(row)
    return {'schema_version': 1, 'checked_at': dt.datetime.now(dt.timezone.utc).isoformat(),
            'execution_environment': platform.platform(), 'transport': 'local Mac /usr/bin/curl, verified TLS',
            'mode': 'cached_response_replay' if cached else 'live_bounded_preflight',
            'user_agent': UA, 'candidate_count': sum(r['candidate_count'] for r in rows),
            'platform_count': len(rows), 'enabled_daily_source_count': 0, 'sources': rows}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=pathlib.Path, default=ROOT / 'samples/danawa_comparison_20261211.json')
    parser.add_argument('--output', type=pathlib.Path, required=True)
    parser.add_argument('--cached-dir', type=pathlib.Path)
    parser.add_argument('--probe-products', action='store_true', help='One product request per permitted Gmarket/Auction host; no retries or redirects')
    args = parser.parse_args()
    if args.cached_dir and args.probe_products:
        parser.error('Cached replay and live probes cannot be combined')
    directory = args.cached_dir or args.output.parent / 'raw'
    report = audit(json.loads(args.input.read_text()), directory, cached=bool(args.cached_dir), probe=args.probe_products)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({k: report[k] for k in ('candidate_count', 'platform_count', 'enabled_daily_source_count')}, ensure_ascii=False))

if __name__ == '__main__':
    main()
