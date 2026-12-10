import copy
import json
from pathlib import Path
import unittest
from scripts.collect_happyland import parse
from scripts.compare_snapshots import compare


def product_markup(options, purchase_button=True):
    """Handwritten synthetic markup; no downloaded retailer HTML."""
    button = '<button class="btn_add_order">구매하기</button>' if purchase_button else ''
    return f'''<form id="frmView"><div class="item_detail_tit"><h3>샘플 상하 TEST01</h3></div>
    <dl><dt>모델명</dt><dd>TEST01</dd></dl><dl><dt>판매가</dt><dd>12,000원</dd></dl>
    <select name="optionSnoInput"><option value="">선택</option>{options}</select>{button}</form>'''


class OptionParsingTests(unittest.TestCase):
    def test_listed_size_is_not_available_when_option_says_sold_out(self):
        body = product_markup('<option disabled value="1||0||||0^|^레드:90">레드:90 [품절]</option>')
        body += '<table><tr><th>치수</th><td>80,90</td></tr></table>'
        self.assertEqual(parse(body, 'fixture')['size90_status'], 'sold_out_displayed')

    def test_other_size_does_not_mean_size_90_sold_out(self):
        result = parse(product_markup('<option value="1||0||||3^|^레드:80">레드:80</option>'), 'fixture')
        self.assertEqual(result['size90_status'], 'not_offered')

    def test_absent_options_are_unknown(self):
        self.assertEqual(parse(product_markup(''), 'fixture')['size90_status'], 'unknown')

    def test_missing_purchase_button_is_not_positive_availability(self):
        result = parse(product_markup('<option value="1||0||||3^|^레드:90">레드:90</option>', False), 'fixture')
        self.assertEqual(result['size90_status'], 'unknown')


class ComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / 'samples/comparison.json'
        cls.records = json.loads(path.read_text(encoding='utf-8'))['records']

    def test_historical_differences(self):
        self.assertEqual([compare(r)['difference_krw'] for r in self.records], [20280, 360, 21480])

    def test_model_suffix_is_not_silently_removed(self):
        record = copy.deepcopy(self.records[0]); record['external_model_field'] += '1'
        with self.assertRaises(ValueError): compare(record)

    def test_bundle_model_is_not_same_single_product(self):
        record = copy.deepcopy(self.records[0]); record['external_model_field'] += 'SET'
        with self.assertRaises(ValueError): compare(record)

    def test_unknown_availability_is_not_comparable(self):
        record = copy.deepcopy(self.records[0]); record['official_option_state'] = 'unknown'
        with self.assertRaises(ValueError): compare(record)

    def test_stale_pair_is_not_compared(self):
        record = copy.deepcopy(self.records[0]); record['external_observed_at'] = '2026-12-09T01:00:00+09:00'
        with self.assertRaises(ValueError): compare(record)


if __name__ == '__main__': unittest.main()
