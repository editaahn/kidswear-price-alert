#!/usr/bin/env python3
"""One unauthenticated access check per provider; never bypasses access controls."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import tempfile
from urllib.parse import urlencode

PROBES = {
    'coupang': {
        'url': 'https://api-gateway.coupang.com/v2/providers/affiliate_open_api/apis/openapi/v1/products/search?' +
               urlencode({'keyword': '압소바 AB2672SE05', 'limit': 1}),
        'method': 'GET',
        'documentation': 'https://partners.coupang.com/#help/open-api',
        'purpose': 'Unauthenticated product search access check',
    },
    'danawa': {
        'url': 'https://mcp.ai.cowave.kr/mcp', 'method': 'POST',
        'documentation': 'https://mcp.ai.cowave.kr/docs',
        'purpose': 'Local MCP connection check, before any product query',
        'body': {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {
            'protocolVersion': '2025-03-26', 'capabilities': {},
            'clientInfo': {'name': 'kidswear-price-alert-probe', 'version': '0.1'}}},
    },
}


def classify(status, body, transport_code=0):
    if transport_code:
        return 'transport_error'
    if status in (401, 403):
        return 'access_denied'
    # An accessible server or HTML shell does not establish live product access.
    if status != 200:
        return 'http_error'
    try:
        payload = json.loads(body)
    except (ValueError, TypeError):
        return 'non_json_response'
    if not isinstance(payload, dict) or payload.get('error') or payload.get('code') == 'ERROR':
        return 'application_error'
    return 'response_requires_review'


def probe(provider, output):
    if output.exists():
        raise ValueError('Choose a new output path to preserve previous evidence')
    spec = PROBES[provider]
    with tempfile.TemporaryDirectory() as tmp:
        response_path = Path(tmp) / 'response'
        command = ['/usr/bin/curl', '--silent', '--show-error', '--proto', '=https',
                   '--connect-timeout', '10', '--max-time', '25', '--max-filesize', '1048576',
                   '--output', str(response_path), '--write-out', '%{json}']
        if spec['method'] == 'POST':
            command += ['--request', 'POST', '--header', 'Content-Type: application/json',
                        '--header', 'Accept: application/json, text/event-stream',
                        '--data-binary', json.dumps(spec['body'])]
        started = dt.datetime.now(dt.timezone.utc).isoformat()
        response = subprocess.run(command + [spec['url']], text=True, capture_output=True)
        metadata = json.loads(response.stdout) if response.stdout else {}
        body = response_path.read_bytes() if response_path.exists() else b''
    record = {
        'provider': provider, 'purpose': spec['purpose'], 'documentation': spec['documentation'],
        'url': spec['url'], 'method': spec['method'], 'started_at': started,
        'finished_at': dt.datetime.now(dt.timezone.utc).isoformat(),
        'execution_environment': {'system': platform.system(), 'macos': platform.mac_ver()[0]},
        'request_count': 1, 'authentication': 'none', 'curl_exit_code': response.returncode,
        'http_status': metadata.get('http_code'), 'tls_verify_result': metadata.get('ssl_verify_result'),
        'response_bytes': len(body), 'response_sha256': hashlib.sha256(body).hexdigest(),
        'result': classify(metadata.get('http_code'), body, response.returncode),
        'product_response_verified': False,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n')
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('provider', choices=PROBES)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        record = probe(args.provider, args.output)
    except ValueError as error:
        parser.exit(2, str(error) + '\n')
    print(json.dumps(record, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
