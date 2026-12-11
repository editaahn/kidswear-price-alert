import json
import pathlib
import tempfile
import unittest
from scripts.audit_external_sources import ROOT, audit, load_response, permitted


class ExternalAccessTests(unittest.TestCase):
    def test_declared_collector_cannot_borrow_search_bot_permission(self):
        body = 'User-agent: Googlebot\nAllow: /\n\nUser-agent: *\nDisallow: /'
        self.assertFalse(permitted({'http_status': 200}, body, 'https://shop.example/product/1'))
        self.assertTrue(permitted({'http_status': 200}, 'User-agent: *\nAllow: /', 'https://shop.example/product/1'))

    def test_unavailable_policy_fails_closed(self):
        for status, body in [(403, ''), (301, ''), (200, '<html>error</html>')]:
            self.assertFalse(permitted({'http_status': status}, body, 'https://shop.example/product/1'))

    def test_challenge_is_not_stock_observation(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = pathlib.Path(temp)
            (directory / 'item.gmarket.co.kr.body').write_text('User-agent: *\nAllow: /')
            (directory / 'item.gmarket.co.kr.headers').write_text('HTTP/2 200\n')
            (directory / 'gmarket-product.body').write_text('<html>Challenge</html>')
            (directory / 'gmarket-product.headers').write_text('HTTP/2 403\ncf-mitigated: challenge\n')
            snapshot = {'products': [{'sku': 'AB2672SE05', 'offers': [{'platform': 'G마켓', 'listing_id': '4904022370'}]}]}
            report = audit(snapshot, directory, cached=True)
            row = report['sources'][0]
            self.assertEqual(row['status'], 'access_restricted')
            self.assertEqual(row['stock_state'], 'unknown')
            self.assertFalse(row['scheduled'])
            self.assertEqual(report['enabled_daily_source_count'], 0)

    def test_all_candidate_rows_are_accounted_for(self):
        report = json.loads((ROOT / 'samples/external_access_20261211.json').read_text())
        self.assertEqual(sum(row['candidate_count'] for row in report['sources']), 55)
        self.assertEqual(report['platform_count'], 12)
        self.assertTrue(all(row['stock_state'] == 'unknown' for row in report['sources']))
        self.assertEqual(sum(row['status'] == 'access_restricted' for row in report['sources']), 2)
