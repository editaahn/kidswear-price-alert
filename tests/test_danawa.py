import copy
import json
from pathlib import Path
import unittest

from scripts.compare_danawa import build, offer, review_reasons, validate_report

ROOT = Path(__file__).resolve().parents[1]


class DanawaTests(unittest.TestCase):
    def setUp(self):
        self.target = {'sku': 'AB2672SE05', 'brand': '압소바', 'name': '로단 상하',
                       'url': 'https://example.com/official'}
        self.product = {'product_ref': '123.1.request', 'product_model': 'AB2672SE05',
                        'prod_name': '로단 상하 AB2672SE05', 'brand_name': '압소바',
                        'purchase_link': 'https://prod.danawa.com/info/?pcode=123&rid=request', 'min_price': '10000'}
        self.company = {'shop_name': '합성 판매처', 'company_code': 'TEST', 'link_product_code': '1',
                        'link_product_name': '로단 상하 AB2672SE05', 'price': 10000,
                        'delivery_price': 3000, 'coupon_message': '20%^9',
                        'purchase_link': 'https://prod.danawa.com/bridge/loadingBridge.html?rid=request&pcode=123'}
        self.time = '2026-12-11T03:00:00+00:00'

    def snapshot(self):
        return {'searches': [{'sku': self.target['sku'], 'retrieved_at': self.time, 'response': {
            'structuredContent': {'success': True, 'search_result': {'search_list': [self.product]},
                                  'groups': [{'retrieved_at': self.time}]}}}],
            'mall_results': [{'sku': self.target['sku'], 'retrieved_at': self.time, 'response': {
                'structuredContent': {'success': True, 'prod_id': 123, 'company': [self.company], 'other_price': 10000}}}]}

    def test_catalog_model_and_title_conflicts_require_review(self):
        for model, title in [('AB2672SE05A', '로단 AB2672SE05A'),
                             ('AB2672SE05', '로단 AB2672SE05-RE'),
                             ('AB2672SE05', '로단 2종세트 쌍둥이선물 AB2672SE05')]:
            with self.subTest(model=model, title=title):
                p = dict(self.product, product_model=model, prod_name=title)
                self.assertTrue(review_reasons(self.target, p))

    def test_shipping_is_added_and_coupon_codes_are_not_arithmetic(self):
        o = offer(self.target['sku'], self.company, self.time)
        self.assertEqual(o['standard_total_krw'], 13000)
        self.assertEqual(o['coupon_hint_raw'], '20%^9')
        self.assertFalse(o['eligible_for_price_alert'])
        self.assertEqual(o['option_state'], 'unknown')
        self.assertEqual(o['purchase_url'], self.company['purchase_link'])

    def test_missing_shipping_is_not_free(self):
        self.company.pop('delivery_price')
        self.assertIsNone(offer(self.target['sku'], self.company, self.time)['standard_total_krw'])

    def test_wrong_merchant_model_cannot_win(self):
        self.company['link_product_name'] = '로단 1AB2672SE05'
        o = offer(self.target['sku'], self.company, self.time)
        self.assertEqual(o['identity_status'], 'review_required')
        self.assertIsNone(o['standard_total_krw'])

    def test_mall_response_must_match_the_searched_product(self):
        snapshot = self.snapshot()
        snapshot['mall_results'][0]['response']['structuredContent']['prod_id'] = 999
        with self.assertRaisesRegex(ValueError, 'one searched product'):
            build(snapshot, [self.target])

    def test_old_or_future_pair_and_duplicate_listings_are_rejected(self):
        for observed in ('2026-12-11T02:59:59+00:00', '2026-12-11T03:31:00+00:00'):
            snapshot = self.snapshot()
            snapshot['mall_results'][0]['retrieved_at'] = observed
            with self.assertRaisesRegex(ValueError, '30-minute'):
                build(snapshot, [self.target])
        snapshot = self.snapshot()
        snapshot['mall_results'][0]['response']['structuredContent']['company'].append(copy.deepcopy(self.company))
        with self.assertRaisesRegex(ValueError, 'Duplicate channel listing'):
            build(snapshot, [self.target])

    def test_saved_result_contains_ten_multi_channel_products_with_unverified_options(self):
        report = json.loads((ROOT / 'samples/danawa_comparison_20261211.json').read_text())
        validate_report(report)
        baseline = {p['sku'] for p in json.loads((ROOT / 'config/happyland_products.json').read_text())}
        self.assertGreaterEqual(report['multi_channel_product_count'], 10)
        self.assertEqual(len({p['sku'] for p in report['products']}), report['product_count'])
        self.assertTrue({p['sku'] for p in report['products']} <= baseline)
        self.assertEqual(sum(len(p['offers']) for p in report['products']), report['offer_count'])
        for p in report['products']:
            self.assertEqual(p['sku'], p['source_model'])
            self.assertEqual(p['option_match_status'], 'unverified')
            self.assertFalse(p['lowest_price_claim'])
            for o in p['offers']:
                self.assertFalse(o['eligible_for_price_alert'])
                if o['standard_total_krw'] is not None:
                    self.assertEqual(o['standard_total_krw'], o['price_krw'] + o['shipping_krw'])

    def test_saved_report_cannot_promote_candidate_to_buyable_alert(self):
        report = build(self.snapshot(), [self.target])
        report['products'][0]['offers'][0]['eligible_for_price_alert'] = True
        with self.assertRaisesRegex(ValueError, 'cannot establish'):
            validate_report(report)


if __name__ == '__main__':
    unittest.main()
