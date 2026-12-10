import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.match_offers import ROOT, build_report, candidate
from scripts.search_naver import run, search


class MatchingTests(unittest.TestCase):
    def setUp(self):
        self.target = {'sku': 'AB2672SE05', 'brand': '압소바'}
        self.item = {'title': '압소바 로단 <b>AB2672SE05</b>', 'brand': '압소바',
                     'lprice': '114920', 'link': 'https://example.com/product/1',
                     'mallName': '판매처', 'productId': '123'}

    def test_exact_search_result_still_needs_option_review(self):
        result = candidate(self.target, self.item)
        self.assertEqual(result['match_status'], 'option_review_required')
        self.assertFalse(result['eligible_for_price_alert'])
        self.assertEqual(result['option_state'], 'unknown')

    def test_model_suffix_and_embedded_model_are_not_exact(self):
        for title in ('AB2672SE051', 'AB2672SE05SET', 'XAB2672SE05'):
            with self.subTest(title=title):
                self.item['title'] = title
                self.assertIn('model_not_exact', candidate(self.target, self.item)['review_reasons'])

    def test_two_outfit_bundle_requires_review(self):
        self.item['title'] += ' 1+1 2벌'
        self.assertIn('bundle_review', candidate(self.target, self.item)['review_reasons'])

    def test_unknown_brand_price_and_url_require_review(self):
        self.item.update(brand='', lprice='0', link='javascript:alert(1)')
        reasons = candidate(self.target, self.item)['review_reasons']
        self.assertEqual(set(reasons), {'brand_missing_or_conflicting', 'price_unknown', 'invalid_source_url'})

    def test_ten_targets_are_not_ten_verified_matches(self):
        targets = json.loads((ROOT / 'config/matching_targets.json').read_text())
        mappings = json.loads((ROOT / 'config/external_offers.json').read_text())
        report = build_report(targets, mappings, [])
        self.assertEqual(report['target_count'], 10)
        self.assertEqual(report['historical_matched_count'], 3)
        self.assertTrue(all(not m['automatic_refresh_enabled'] for m in mappings))
        self.assertEqual(len({t['sku'] for t in targets}), 10)


class SearchTests(unittest.TestCase):
    def test_missing_keys_make_no_requests(self):
        with tempfile.TemporaryDirectory() as tmp, patch('scripts.search_naver.search') as fetch:
            with self.assertRaises(ValueError):
                run([{'sku': 'TEST'}], Path(tmp)/'result.json', None, None)
            fetch.assert_not_called()

    def test_api_limit_stops_and_preserves_partial_results(self):
        target = {'sku': 'TEST', 'brand': '압소바'}
        with tempfile.TemporaryDirectory() as tmp, patch('scripts.search_naver.time.sleep'), patch(
            'scripts.search_naver.search', side_effect=[[], RuntimeError('API HTTP 429; stopped without retry')]
        ) as fetch:
            output = Path(tmp)/'result.json'
            result = run([target]*3, output, 'test-id', 'test-secret')
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(result['status'], 'failed')
            self.assertEqual(len(result['queries']), 1)
            self.assertTrue(output.exists())
            self.assertNotIn('test-secret', output.read_text())

    def test_observations_are_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp, patch('scripts.search_naver.search') as fetch:
            output = Path(tmp)/'result.json'
            output.write_text('previous')
            with self.assertRaises(ValueError):
                run([{'sku': 'TEST'}], output, 'id', 'secret')
            self.assertEqual(output.read_text(), 'previous')
            fetch.assert_not_called()

    def test_credentials_not_passed_as_process_arguments(self):
        response = type('Response', (), {'returncode': 0, 'stdout': '{"items": []}\n200'})()
        with patch('scripts.search_naver.subprocess.run', return_value=response) as execute:
            search({'sku': 'TEST', 'brand': '압소바'}, 'test-id', 'test-secret')
            self.assertNotIn('test-secret', str(execute.call_args.args))
            self.assertIn('test-secret', execute.call_args.kwargs['input'])


if __name__ == '__main__':
    unittest.main()
