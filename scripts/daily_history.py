#!/usr/bin/env python3
"""Append fixed-cohort observations and export a local daily price history."""
import argparse
import collections
import contextlib
import datetime as dt
import fcntl
import hashlib
import html
import json
import pathlib
import platform
import sqlite3
import time
import urllib.parse
import uuid

try:
    from .collect_happyland import Collector, parse
except ImportError:
    from collect_happyland import Collector, parse

UTC = dt.timezone.utc
KST = dt.timezone(dt.timedelta(hours=9))
INTERVAL = dt.timedelta(hours=24)


def clock():
    return dt.datetime.now(UTC)


def iso(value):
    return value.astimezone(UTC).isoformat()


def timestamp(value):
    parsed = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('Timestamp requires a timezone')
    return parsed.astimezone(UTC)


def load_manifest(path):
    cohort = json.loads(pathlib.Path(path).read_text(encoding='utf-8'))
    if not isinstance(cohort, list) or len(cohort) != 20:
        raise ValueError('The fixed cohort must contain 20 products')
    if len({p['goods_no'] for p in cohort}) != 20 or len({p['sku'] for p in cohort}) != 20:
        raise ValueError('Duplicate product ID or SKU')
    for product in cohort:
        url = urllib.parse.urlparse(product['url'])
        if (url.scheme, url.netloc, url.path) != ('https', 'www.happylandmall.com', '/goods/goods_view.php'):
            raise ValueError('Unexpected product URL')
        if url.query != 'goodsNo=' + product['goods_no'] or not product['goods_no'].isdigit():
            raise ValueError('URL and product ID must match exactly')
    return cohort


def manifest_hash(cohort):
    return hashlib.sha256(json.dumps(cohort, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def option_signature(payload):
    return sorted((o.get('color') or '', o.get('size') or '', o.get('label') or '',
                   o.get('state') or 'unknown', str(o.get('additional_price_krw_candidate')))
                  for o in payload.get('options', []))


def changes(previous, current):
    if not previous:
        return []
    events = []
    for key, event in [('sale_price_krw', 'price_changed'), ('size90_status', 'size90_changed')]:
        if previous.get(key) != current.get(key):
            events.append({'type': event, 'before': previous.get(key), 'after': current.get(key)})
    if option_signature(previous) != option_signature(current):
        events.append({'type': 'options_changed', 'before': previous.get('options'), 'after': current.get('options')})
    return events


class History:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS runs(
          id TEXT PRIMARY KEY, kind TEXT NOT NULL, source_key TEXT UNIQUE,
          manifest_hash TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT,
          status TEXT NOT NULL, expected INTEGER NOT NULL, reason TEXT, metrics TEXT);
        CREATE TABLE IF NOT EXISTS observations(
          run_id TEXT REFERENCES runs(id), goods_no TEXT, sku TEXT,
          observed_at TEXT NOT NULL, status TEXT NOT NULL, price INTEGER,
          size90_status TEXT NOT NULL, payload TEXT, error_code TEXT, error_detail TEXT,
          events TEXT NOT NULL, PRIMARY KEY(run_id,goods_no));
        CREATE INDEX IF NOT EXISTS observations_product ON observations(goods_no,observed_at);
        ''')

    def begin(self, cohort, at):
        fingerprint = manifest_hash(cohort)
        running = self.db.execute("SELECT * FROM runs WHERE kind='daily' AND status='running' ORDER BY started_at DESC LIMIT 1").fetchone()
        if running:
            if running['manifest_hash'] != fingerprint:
                raise ValueError('Active run has a different cohort')
            return dict(running), None
        last = self.db.execute("SELECT * FROM runs WHERE kind='daily' ORDER BY started_at DESC LIMIT 1").fetchone()
        if last and timestamp(last['started_at']) + INTERVAL > at:
            return None, timestamp(last['started_at']) + INTERVAL
        run_id = at.strftime('%Y%m%dT%H%M%SZ') + '-' + uuid.uuid4().hex[:8]
        self.db.execute('INSERT INTO runs(id,kind,manifest_hash,started_at,status,expected) VALUES (?,?,?,?,?,?)',
                        (run_id, 'daily', fingerprint, iso(at), 'running', len(cohort)))
        self.db.commit()
        return dict(self.db.execute('SELECT * FROM runs WHERE id=?', (run_id,)).fetchone()), None

    def completed_ids(self, run_id):
        return {row[0] for row in self.db.execute('SELECT goods_no FROM observations WHERE run_id=?', (run_id,))}

    def record(self, run_id, product, at, payload=None, error_code=None, error_detail=None, skipped=False):
        if product['goods_no'] in self.completed_ids(run_id):
            return False
        status = 'success' if payload is not None else ('skipped' if skipped else 'failed')
        previous = self.db.execute("SELECT payload FROM observations WHERE goods_no=? AND status='success' AND observed_at<? ORDER BY observed_at DESC LIMIT 1", (product['goods_no'], iso(at))).fetchone()
        events = changes(json.loads(previous[0]) if previous else None, payload) if payload else []
        self.db.execute('INSERT INTO observations VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                        (run_id, product['goods_no'], product['sku'], iso(at), status,
                         payload.get('sale_price_krw') if payload else None,
                         payload.get('size90_status', 'unknown') if payload else 'unknown',
                         json.dumps(payload, ensure_ascii=False) if payload else None,
                         error_code, error_detail, json.dumps(events, ensure_ascii=False)))
        self.db.commit()
        return True

    def finish(self, run_id, status, at, reason=None, metrics=None):
        self.db.execute('UPDATE runs SET status=?,finished_at=?,reason=?,metrics=? WHERE id=?',
                        (status, iso(at), reason, json.dumps(metrics or {}), run_id))
        self.db.commit()

    def import_snapshot(self, cohort, records, source_key):
        existing = self.db.execute('SELECT id FROM runs WHERE source_key=?', (source_key,)).fetchone()
        if existing and self.db.execute('SELECT status FROM runs WHERE id=?', (existing[0],)).fetchone()[0] == 'completed':
            return existing[0], False
        indexed = {p['goods_no']: p for p in cohort}
        if len(records) != len(cohort) or {r['goods_no'] for r in records} != set(indexed):
            raise ValueError('Historical snapshot must match the full fixed cohort')
        for record in records:
            if record['sku'] != indexed[record['goods_no']]['sku'] or record.get('sale_price_krw') is None:
                raise ValueError('Historical product identity or price mismatch')
            timestamp(record['observed_at'])
        at = min(timestamp(r['observed_at']) for r in records)
        run_id = 'import-' + source_key[:20]
        if not existing:
            self.db.execute('INSERT INTO runs(id,kind,source_key,manifest_hash,started_at,status,expected) VALUES (?,?,?,?,?,?,?)',
                            (run_id, 'historical', source_key, manifest_hash(cohort), iso(at), 'running', len(cohort)))
            self.db.commit()
        for record in records:
            self.record(run_id, indexed[record['goods_no']], timestamp(record['observed_at']), payload=record)
        self.finish(run_id, 'completed', max(timestamp(r['observed_at']) for r in records))
        return run_id, True

    def report(self, cohort):
        runs = []
        for row in self.db.execute('SELECT * FROM runs ORDER BY started_at'):
            run = dict(row)
            counts = dict(self.db.execute('SELECT status,count(*) FROM observations WHERE run_id=? GROUP BY status', (run['id'],)).fetchall())
            run.update(success=counts.get('success', 0), failed=counts.get('failed', 0), skipped=counts.get('skipped', 0))
            run['success_rate'] = round(run['success'] / run['expected'], 4)
            run['metrics'] = json.loads(run['metrics'] or '{}')
            run['event_counts'] = dict(collections.Counter(e['type'] for r in self.db.execute('SELECT events FROM observations WHERE run_id=?', (run['id'],)) for e in json.loads(r[0])))
            runs.append(run)
        latest = []
        for product in cohort:
            row = self.db.execute('SELECT * FROM observations WHERE goods_no=? ORDER BY observed_at DESC LIMIT 1', (product['goods_no'],)).fetchone()
            record = dict(row) if row else {'status': 'unobserved', 'price': None, 'size90_status': 'unknown'}
            if row:
                record['payload'] = json.loads(record['payload']) if record['payload'] else None
                record['events'] = json.loads(record['events'])
            latest.append(dict(product, observation=record))
        daily = [r for r in runs if r['kind'] == 'daily']
        qualifying = [r for r in daily if r['status'] == 'completed' and r['success_rate'] >= 0.95]
        last = daily[-1] if daily else None
        return {'generated_at': iso(clock()), 'cohort_size': len(cohort), 'observation_count': self.db.execute('SELECT count(*) FROM observations').fetchone()[0],
                'daily_runs': len(daily), 'qualifying_daily_runs': len(qualifying), 'target_daily_runs': 3,
                'next_due_at': iso(timestamp(last['started_at']) + INTERVAL) if last else None,
                'runs': runs, 'products': latest}


@contextlib.contextmanager
def execution_lock(directory):
    with (directory / '.daily.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError('A daily collection is already running')
        yield


def validate_payload(product, payload):
    if payload.get('sku') != product['sku']:
        raise ValueError('sku_mismatch')
    if not payload.get('name') or type(payload.get('sale_price_krw')) is not int or payload['sale_price_krw'] <= 0:
        raise ValueError('required_field_missing')
    if payload.get('size90_status') not in ('selectable_displayed', 'sold_out_displayed', 'not_offered'):
        raise ValueError('options_unreadable')


def atomic_text(path, content):
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(content, encoding='utf-8')
    temporary.replace(path)


def export(history, cohort, directory):
    report = history.report(cohort)
    atomic_text(directory / 'latest.json', json.dumps(report, ensure_ascii=False, indent=2))
    labels = {'selectable_displayed': '선택 가능 표시', 'sold_out_displayed': '품절 표시', 'not_offered': '90 옵션 미제공', 'unknown': '확인 불가'}
    esc = lambda value: html.escape(str(value if value is not None else '—'))
    rows = []
    for p in report['products']:
        o = p['observation']
        when = timestamp(o['observed_at']).astimezone(KST).strftime('%m/%d %H:%M') if o.get('observed_at') else '—'
        event = ', '.join(e['type'] for e in o.get('events', [])) or '동일'
        if o['status'] != 'success':
            event = o.get('error_code', '대기')
        rows.append('<tr>' + ''.join('<td>' + value + '</td>' for value in [f'<a href="{esc(p["url"])}">{esc(p["name"])}</a>', esc(p['sku']), f'{o["price"]:,}원' if o['price'] else '확인 불가', labels.get(o['size90_status'], '확인 불가'), esc(when), esc(event)]) + '</tr>')
    run_rows = []
    for r in reversed(report['runs']):
        when = timestamp(r['started_at']).astimezone(KST).strftime('%m/%d %H:%M')
        duration = r['metrics'].get('collection_seconds', '—')
        run_rows.append(f'<tr><td>{esc(when)}</td><td>{"일간" if r["kind"]=="daily" else "기존 기록"}</td><td>{r["success"]}/{r["expected"]}</td><td>{r["failed"]}</td><td>{r["skipped"]}</td><td>{esc(duration)}</td><td>{esc(r["status"])}</td></tr>')
    page = '''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>압소바 가격 갱신 이력</title><style>body{font:15px/1.65 system-ui;background:#f5f7f5;color:#20372d;padding:25px}main{max-width:1250px;margin:auto}table{border-collapse:collapse;background:white;width:100%;font-size:13px}td,th{text-align:left;padding:12px;border-bottom:1px solid #ddd}th{background:#e3ece5}a{color:#245c42}.wrap{overflow:auto}h2{margin-top:32px}</style><main><h1>압소바 가격 갱신 이력</h1>'''
    page += f'<p>고정 상품 {len(cohort)}개 · 누적 관측 {report["observation_count"]}건 · 일간 검증 {report["qualifying_daily_runs"]}/{report["target_daily_runs"]}회</p><p>가격과 옵션은 각 관측 시점의 페이지 표시 기준입니다.</p>'
    page += '<h2>관측 회차</h2><div class="wrap"><table><tr><th>시작(KST)</th><th>종류</th><th>성공</th><th>실패</th><th>중단 대기</th><th>수집 시간(초)</th><th>상태</th></tr>' + ''.join(run_rows) + '</table></div>'
    page += '<h2>상품별 최근 상태</h2><div class="wrap"><table><tr><th>상품</th><th>품번</th><th>판매가</th><th>90사이즈</th><th>확인(KST)</th><th>직전 유효 관측 대비</th></tr>' + ''.join(rows) + '</table></div></main></html>'
    atomic_text(directory / 'history.html', page)
    return report


def collect(history, cohort, directory):
    run, next_due = history.begin(cohort, clock())
    if run is None:
        return {'status': 'not_due', 'next_due_at': iso(next_due)}
    run_dir = directory / 'runs' / run['id']
    run_dir.mkdir(parents=True, exist_ok=True)
    collector = Collector(run_dir)
    start = time.monotonic()
    reason = None
    interrupted = False
    transport_failures = 0
    try:
        collector.policy(True)
        for product in cohort:
            if product['goods_no'] in history.completed_ids(run['id']):
                continue
            try:
                response, body = collector.get(product['url'], product['goods_no'])
                payload = parse(body, product['url'])
                validate_payload(product, payload)
                payload.update(http=response, observed_at=response['observed_at'])
                history.record(run['id'], product, timestamp(response['observed_at']), payload=payload)
                transport_failures = 0
                print(json.dumps({'sku': product['sku'], 'status': 'success', 'price': payload['sale_price_krw']}, ensure_ascii=False), flush=True)
            except ValueError as exc:
                history.record(run['id'], product, clock(), error_code='parse_error', error_detail=str(exc))
            except RuntimeError as exc:
                detail = str(exc)
                try:
                    error = json.loads(detail)
                except ValueError:
                    error = {}
                status = error.get('http_status')
                history.record(run['id'], product, clock(), error_code='http_error' if status else 'access_error', error_detail=detail)
                transport_failures += 1
                if status in (403, 418, 429) or (status and 300 <= status < 400) or 'policy' in detail or 'restriction page' in detail or transport_failures >= 3:
                    reason = 'access_stop: ' + detail
                    break
    except KeyboardInterrupt:
        interrupted = True
    except Exception as exc:
        reason = 'policy_or_runtime_error: ' + str(exc)
    if interrupted:
        elapsed = round(time.monotonic() - start, 2)
        previous_metrics = json.loads(run.get('metrics') or '{}')
        previous_metrics['collection_seconds'] = round(previous_metrics.get('collection_seconds', 0) + elapsed, 2)
        history.db.execute('UPDATE runs SET metrics=? WHERE id=?', (json.dumps(previous_metrics), run['id']))
        history.db.commit()
        return {'status': 'interrupted', 'run_id': run['id']}
    if reason:
        for product in cohort:
            history.record(run['id'], product, clock(), error_code='run_stopped', error_detail=reason, skipped=True)
    ledger = run_dir / 'requests.jsonl'
    requests = [json.loads(line) for line in ledger.read_text().splitlines()] if ledger.exists() else []
    previous_metrics = json.loads(run.get('metrics') or '{}')
    metrics = {'collection_seconds': round(previous_metrics.get('collection_seconds', 0) + time.monotonic() - start, 2), 'wall_seconds': round((clock() - timestamp(run['started_at'])).total_seconds(), 2), 'requests': len(requests), 'received_bytes': sum(r.get('bytes', 0) for r in requests),
               'http_seconds': round(sum(r.get('elapsed_seconds', 0) for r in requests), 3), 'environment': platform.platform(), 'transport': 'macOS /usr/bin/curl'}
    successes = history.db.execute("SELECT count(*) FROM observations WHERE run_id=? AND status='success'", (run['id'],)).fetchone()[0]
    status = 'blocked' if reason else ('completed' if successes / len(cohort) >= 0.95 else 'degraded')
    history.finish(run['id'], status, clock(), reason, metrics)
    return {'status': status, 'run_id': run['id']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['run', 'report', 'import'])
    parser.add_argument('--manifest', type=pathlib.Path, default=pathlib.Path(__file__).resolve().parents[1] / 'config/happyland_products.json')
    parser.add_argument('--data-dir', type=pathlib.Path, default=pathlib.Path(__file__).resolve().parents[1] / 'data/history')
    parser.add_argument('--input', type=pathlib.Path)
    args = parser.parse_args()
    cohort = load_manifest(args.manifest)
    args.data_dir.mkdir(parents=True, exist_ok=True)
    with execution_lock(args.data_dir):
        history = History(args.data_dir / 'history.sqlite3')
        try:
            if args.command == 'import':
                if not args.input:
                    parser.error('--input is required for import')
                raw = args.input.read_bytes()
                run_id, added = history.import_snapshot(cohort, json.loads(raw), hashlib.sha256(raw).hexdigest())
                result = {'status': 'imported' if added else 'already_imported', 'run_id': run_id}
            elif args.command == 'run':
                result = collect(history, cohort, args.data_dir)
            else:
                result = {'status': 'reported'}
            report = export(history, cohort, args.data_dir)
            print(json.dumps(dict(result, observation_count=report['observation_count'], daily_runs=report['daily_runs'], qualifying_daily_runs=report['qualifying_daily_runs'], next_due_at=report['next_due_at']), ensure_ascii=False), flush=True)
            return 1 if result['status'] in ('blocked', 'interrupted', 'degraded') else 0
        finally:
            history.db.close()


if __name__ == '__main__':
    raise SystemExit(main())
