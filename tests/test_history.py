import datetime as dt
import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from scripts.daily_history import History, changes, validate_payload, load_manifest, collect, execution_lock

START = dt.datetime(2026, 12, 10, 8, 0, tzinfo=dt.timezone.utc)
PRODUCT = {'goods_no': '1', 'sku': 'TEST01', 'name': '샘플', 'url': 'https://example.invalid'}


def payload(price=10000, state='selectable_displayed'):
    return {'name': '샘플', 'sku': 'TEST01', 'sale_price_krw': price, 'size90_status': state,
            'options': [{'color': '레드', 'size': '90', 'label': '레드:90', 'state': state, 'additional_price_krw_candidate': 0}]}


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.h = History(pathlib.Path(self.temp.name) / 'history.sqlite3')

    def tearDown(self):
        self.h.db.close()
        self.temp.cleanup()

    def start(self, at=START, cohort=None):
        return self.h.begin(cohort or [PRODUCT], at)[0]

    def test_finished_run_is_retained_and_daily_guard_prevents_duplicate(self):
        run = self.start()
        self.h.record(run['id'], PRODUCT, START, payload())
        self.h.finish(run['id'], 'completed', START + dt.timedelta(minutes=4))
        duplicate, due = self.h.begin([PRODUCT], START + dt.timedelta(hours=23))
        self.assertIsNone(duplicate)
        self.assertEqual(due, START + dt.timedelta(hours=24))
        tomorrow = self.start(START + dt.timedelta(days=1))
        self.h.record(tomorrow['id'], PRODUCT, START + dt.timedelta(days=1), payload(9000))
        self.assertEqual(self.h.db.execute('SELECT count(*) FROM observations').fetchone()[0], 2)
        stored = self.h.db.execute('SELECT events FROM observations WHERE run_id=?', (tomorrow['id'],)).fetchone()[0]
        self.assertEqual(json.loads(stored)[0], {'type': 'price_changed', 'before': 10000, 'after': 9000})

    def test_interrupted_run_resumes_same_id_and_skips_stored_observation(self):
        run = self.start()
        self.h.record(run['id'], PRODUCT, START, payload())
        resumed = self.start(START + dt.timedelta(hours=1))
        self.assertEqual(run['id'], resumed['id'])
        self.assertFalse(self.h.record(run['id'], PRODUCT, START, payload(1)))
        self.assertEqual(self.h.db.execute('SELECT price FROM observations').fetchone()[0], 10000)

    def test_failure_is_unknown_and_does_not_overwrite_previous_price(self):
        run = self.start()
        self.h.record(run['id'], PRODUCT, START, payload())
        self.h.finish(run['id'], 'completed', START)
        tomorrow = self.start(START + dt.timedelta(days=1))
        self.h.record(tomorrow['id'], PRODUCT, START + dt.timedelta(days=1), error_code='timeout')
        row = self.h.report([PRODUCT])['products'][0]['observation']
        self.assertEqual(row['status'], 'failed')
        self.assertIsNone(row['price'])
        self.assertEqual(row['size90_status'], 'unknown')
        self.assertEqual(self.h.db.execute("SELECT price FROM observations WHERE status='success'").fetchone()[0], 10000)

    def test_import_is_idempotent_and_does_not_set_daily_timer(self):
        record = dict(payload(), goods_no='1', observed_at=START.isoformat())
        first, added = self.h.import_snapshot([PRODUCT], [record], 'a' * 64)
        same, added_again = self.h.import_snapshot([PRODUCT], [record], 'a' * 64)
        self.assertTrue(added)
        self.assertFalse(added_again)
        self.assertEqual(first, same)
        self.assertIsNotNone(self.start(START + dt.timedelta(hours=1)))
        self.assertEqual(self.h.db.execute('SELECT count(*) FROM observations').fetchone()[0], 1)

    def test_cohort_cannot_change_mid_run(self):
        self.start()
        with self.assertRaises(ValueError):
            self.start(cohort=[dict(PRODUCT, sku='DIFFERENT')])

    def test_report_counts_three_daily_runs_separately_from_import(self):
        self.h.import_snapshot([PRODUCT], [dict(payload(), goods_no='1', observed_at=(START-dt.timedelta(days=1)).isoformat())], 'a'*64)
        for i in range(3):
            run = self.start(START + dt.timedelta(days=i))
            self.h.record(run['id'], PRODUCT, START + dt.timedelta(days=i), payload())
            self.h.finish(run['id'], 'completed', START + dt.timedelta(days=i, minutes=4))
        report = self.h.report([PRODUCT])
        self.assertEqual(report['observation_count'], 4)
        self.assertEqual(report['qualifying_daily_runs'], 3)


    def test_partial_historical_import_resumes(self):
        second = dict(PRODUCT, goods_no='2', sku='TEST02')
        records = [dict(payload(), goods_no='1', observed_at=START.isoformat()),
                   dict(payload(), goods_no='2', sku='TEST02', observed_at=START.isoformat())]
        run_id, _ = self.h.import_snapshot([PRODUCT, second], records, 'b'*64)
        self.h.db.execute("UPDATE runs SET status='running' WHERE id=?", (run_id,))
        self.h.db.execute('DELETE FROM observations WHERE run_id=? AND goods_no=?', (run_id, '2'))
        self.h.db.commit()
        resumed, _ = self.h.import_snapshot([PRODUCT, second], records, 'b'*64)
        self.assertEqual(run_id, resumed)
        self.assertEqual(len(self.h.completed_ids(run_id)), 2)

    def test_access_denial_stops_host_and_records_remaining_unknown(self):
        class DeniedCollector:
            requests = 0
            def __init__(self, directory): pass
            def policy(self, fresh): pass
            def get(self, url, label):
                DeniedCollector.requests += 1
                raise RuntimeError(json.dumps({'http_status': 403}))
        second = dict(PRODUCT, goods_no='2', sku='TEST02')
        with patch('scripts.daily_history.Collector', DeniedCollector), patch('scripts.daily_history.clock', return_value=START):
            result = collect(self.h, [PRODUCT, second], pathlib.Path(self.temp.name))
        report = self.h.report([PRODUCT, second])
        self.assertEqual(result['status'], 'blocked')
        self.assertEqual(DeniedCollector.requests, 1)
        self.assertEqual(report['runs'][0]['failed'], 1)
        self.assertEqual(report['runs'][0]['skipped'], 1)
        self.assertTrue(all(p['observation']['size90_status']=='unknown' for p in report['products']))

    def test_older_import_is_not_compared_with_future_price(self):
        run = self.start()
        self.h.record(run['id'], PRODUCT, START, payload(9000))
        self.h.finish(run['id'], 'completed', START)
        record = dict(payload(12000), goods_no='1', observed_at=(START-dt.timedelta(days=1)).isoformat())
        imported, _ = self.h.import_snapshot([PRODUCT], [record], 'c'*64)
        stored = self.h.db.execute('SELECT events FROM observations WHERE run_id=?', (imported,)).fetchone()[0]
        self.assertEqual(json.loads(stored), [])

    def test_concurrent_lock_is_rejected(self):
        with execution_lock(pathlib.Path(self.temp.name)):
            with self.assertRaisesRegex(RuntimeError, 'already running'):
                with execution_lock(pathlib.Path(self.temp.name)):
                    self.fail('second process lock was acquired')


class ChangeTests(unittest.TestCase):
    def test_realistic_price_and_stock_changes(self):
        events = changes(payload(10000), payload(9000, 'sold_out_displayed'))
        self.assertEqual({e['type'] for e in events}, {'price_changed', 'size90_changed', 'options_changed'})

    def test_option_order_is_not_a_change(self):
        first = payload()
        first['options'].append(dict(first['options'][0], color='블루'))
        other = dict(first, options=list(reversed(first['options'])))
        self.assertEqual(changes(first, other), [])

    def test_sku_mismatch_and_unreadable_options_fail(self):
        with self.assertRaisesRegex(ValueError, 'sku_mismatch'):
            validate_payload(PRODUCT, dict(payload(), sku='TEST01SET'))
        with self.assertRaisesRegex(ValueError, 'options_unreadable'):
            validate_payload(PRODUCT, payload(state='unknown'))

    def test_price_change_without_successful_prior_observation_is_not_invented(self):
        self.assertEqual(changes(None, payload()), [])

    def test_shipped_manifest_is_exactly_twenty_safe_product_urls(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        self.assertEqual(len(load_manifest(root/'config/happyland_products.json')), 20)


if __name__ == '__main__':
    unittest.main()
