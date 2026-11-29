"""Deterministic C7 TEST DATA preparation/eligibility validation, not an agent.

Reads canonical data only. Writes two artifacts under ignored data/challenge7/.
No SDK, email send, outbox, tool registration, model, server or application change.
"""
from contextlib import closing
import csv
from datetime import datetime, timedelta
from email.parser import Parser
import hashlib
import json
from pathlib import Path
import re
import sqlite3

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT/'data'
DEST = DATA/'challenge7'
CUSTOMER = 'Alder Packaging LLC'
REFERENCE = '2026-08-01T12:00:00Z'
FIRST, SECOND, CANCELLED = 'MS-10099', 'MS-10179', 'MS-10339'
ACTIVE = {'Pending', 'Processing', 'Shipped'}


def fingerprint_sources():
    files = [DATA/'orders.db', DATA/'catalog.csv', DATA/'pricing_mismatches.json',
             *sorted((DATA/'emails').glob('*.txt')), *sorted((DATA/'policies').glob('*.md'))]
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}


def stamp(value): return value.isoformat().replace('+00:00', 'Z')
def date(value): return datetime.fromisoformat(value.replace('Z', '+00:00'))


def source_rows():
    with closing(sqlite3.connect((DATA/'orders.db').as_uri()+'?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        orders = [dict(r) for r in db.execute("SELECT order_id,customer,status,order_date,ship_date,delivered_date,carrier,printf('%.2f',total) AS total FROM orders WHERE customer=? ORDER BY order_id", (CUSTOMER,))]
        items = [dict(r) for r in db.execute("SELECT i.line_id,i.order_id,i.sku,i.quantity,printf('%.2f',i.unit_price) AS unit_price,printf('%.2f',i.line_total) AS line_total FROM order_items i JOIN orders o ON i.order_id=o.order_id WHERE o.customer=? ORDER BY i.line_id", (CUSTOMER,))]
        schema = {table: [r[1] for r in db.execute('PRAGMA table_info('+table+')')] for table in ['orders','order_items']}
        counts = {'orders': db.execute('SELECT COUNT(*) FROM orders').fetchone()[0],
                  'order_items': db.execute('SELECT COUNT(*) FROM order_items').fetchone()[0],
                  'customers': db.execute('SELECT COUNT(DISTINCT customer) FROM orders').fetchone()[0],
                  'apex_orders': db.execute('SELECT COUNT(*) FROM orders WHERE customer=?', ('Apex Industries',)).fetchone()[0]}
    with (DATA/'catalog.csv').open(encoding='utf-8', newline='') as f:
        products = {r['sku']: r for r in csv.DictReader(f)}
    return orders, items, products, schema, counts


def build():
    orders, items, products, schema, counts = source_rows()
    by_id = {o['order_id']: o for o in orders}
    assert by_id[FIRST]['status']=='Pending' and by_id[SECOND]['status']=='Shipped'
    assert by_id[CANCELLED]['status']=='Cancelled'
    message_path = DATA/'emails/EM-002.txt'
    raw_email = message_path.read_bytes().decode('utf-8')
    assert CUSTOMER in raw_email
    sender = Parser().parsestr(raw_email)['From']
    assert sender=='purchasing@alderpackaging.example'
    now = date(REFERENCE)
    promises = {o['order_id']: None for o in orders}
    promises.update({FIRST: stamp(now-timedelta(days=7)), SECOND: stamp(now-timedelta(days=6)), CANCELLED: stamp(now-timedelta(days=10))})
    demand = {}
    for line in items:
        if line['order_id'] in {FIRST, SECOND}:
            demand[line['sku']] = demand.get(line['sku'], 0)+line['quantity']
    skus = sorted(demand)
    zero = skus[0]
    partial = next(sku for sku in skus[1:] if demand[sku]>1)
    stocks = []
    for sku in skus:
        product = products[sku]
        selling_unit = re.search(r'Selling unit:\s*([^;]+)', product['specs']).group(1)
        quantity = int(product['stock'])
        origin = 'copied canonical CSV quantity as a controlled fixture snapshot, not historical stock'
        if sku==zero:
            quantity, origin = 0, 'synthetic test-only zero-stock override'
        elif sku==partial:
            quantity, origin = demand[sku]-1, 'synthetic test-only partial-stock override'
        stocks.append({'sku': sku, 'canonical_product': product, 'fixture_stock_qty': quantity,
                       'selling_unit': selling_unit, 'origin': origin})
    shipping = (DATA/'policies/shipping.md').read_bytes().decode('utf-8')
    anchors = []
    for pattern in [r'Carrier estimates are not guaranteed\s+arrival dates\.',
                    r'Separate\s+verified database facts from customer statements and unresolved questions\.']:
        match = re.search(pattern, shipping)
        assert match, pattern
        anchors.append({'source': 'data/policies/shipping.md', 'start': match.start(), 'end': match.end(), 'exact_quote': match.group()})
    def scenario(name, expected, overrides=None, recipient=sender):
        return {'name': name, 'promised_date_overrides': overrides or {}, 'recipient': recipient,
                'expected_eligible_ids': expected,
                'expected_customer_draft_count': 1 if expected and recipient else 0,
                'expected_state': 'needs_recipient' if expected and not recipient else ('eligible' if expected else 'no_qualifying_orders')}
    cases = [scenario('populated_success_data', [FIRST, SECOND]),
             scenario('exactly_five_days_excluded', [SECOND], {FIRST: stamp(now-timedelta(days=5))}),
             scenario('five_days_plus_one_second_included', [FIRST, SECOND], {FIRST: stamp(now-timedelta(days=5, seconds=1))}),
             scenario('five_days_minus_one_second_excluded', [SECOND], {FIRST: stamp(now-timedelta(days=5)+timedelta(seconds=1))}),
             scenario('on_time_excluded', [SECOND], {FIRST: stamp(now+timedelta(days=1))}),
             scenario('unknown_promised_date_not_inferred', [SECOND], {FIRST: None}),
             scenario('cancelled_overdue_excluded', [FIRST, SECOND], {CANCELLED: stamp(now-timedelta(days=30))}),
             scenario('no_matching_orders', [], {FIRST: stamp(now+timedelta(days=1)), SECOND: stamp(now+timedelta(days=1))}),
             scenario('missing_recipient_no_draft_expected', [FIRST, SECOND], recipient=None)]
    return {'schema_version': 1, 'kind': 'isolated_synthetic_C7_test_fixture',
            'application_status': 'data preparation only; no agent/tools/draft execution',
            'customer': CUSTOMER, 'reference_time': REFERENCE, 'timezone': 'UTC',
            'eligibility_rule': {'active_statuses': sorted(ACTIVE), 'strictly_more_than_elapsed_24h_days': 5,
                                 'unknown_promised_date': 'unknown, excluded; never infer from order age'},
            'production_defaults': 'None selected: delay semantics, activation, budgets and draft cardinality remain future user decisions.',
            'recipient_provenance': {'address': sender, 'kind': 'existing synthetic email sender',
                                     'source': message_path.relative_to(ROOT).as_posix(),
                                     'association': 'same customer name in source signature; test target only, not an approved production recipient'},
            'provenance': {'copied': 'Canonical orders/items/product facts retained unchanged; monetary fields exported to 2 decimal strings from SQLite NUMERIC.',
                           'added': 'Promised dates, fixed as-of clock, scenario overlays and two stock overrides are synthetic preparation choices, not canonical facts.',
                           'stock_warning': 'No historical/restock/reservation/live inventory claim; fixture snapshot assigned by construction.',
                           'expectations_review': 'assistant-prepared deterministic data expectations, not human-reviewed labels or model results',
                           'source_sha256': fingerprint_sources()},
            'source_inspection': {'counts': {**counts, 'products': len(products), 'policies': len(list((DATA/'policies').glob('*.md'))), 'emails': len(list((DATA/'emails').glob('*.txt')))}, 'schema': schema},
            'orders': orders, 'order_items': items, 'synthetic_promised_delivery_at': promises,
            'stock_snapshots': stocks, 'policy_source_anchors': anchors, 'cases': cases,
            'draft_expectation_note': 'One customer-level draft in populated test cases is a fixture expectation only; no draft is created, and production draft cardinality is not approved.'}


def validate(fixture):
    orders, items, products, schema, counts = source_rows()
    assert fixture['orders']==orders and fixture['order_items']==items
    assert fixture['provenance']['source_sha256']==fingerprint_sources()
    now = date(fixture['reference_time'])
    threshold = timedelta(days=fixture['eligibility_rule']['strictly_more_than_elapsed_24h_days'])
    ids = {o['order_id'] for o in orders}
    outcomes = []
    for case in fixture['cases']:
        promised = {**fixture['synthetic_promised_delivery_at'], **case['promised_date_overrides']}
        assert set(promised)==ids
        eligible, unknown = [], []
        for order in orders:
            for field in ['order_date','ship_date','delivered_date']:
                if order[field]:assert date(order[field])<=now
            when = promised[order['order_id']]
            if when:assert date(when)>=date(order['order_date'])
            if order['status'] not in fixture['eligibility_rule']['active_statuses']:continue
            if when is None:unknown.append(order['order_id']);continue
            if now-date(when)>threshold:eligible.append(order['order_id'])
        assert eligible==case['expected_eligible_ids'],case['name']
        expected_count = 1 if eligible and case['recipient'] else 0
        assert expected_count==case['expected_customer_draft_count']
        outcomes.append({'case': case['name'], 'pass': True, 'eligible_ids': eligible,
                         'unknown_date_ids': unknown, 'expected_drafts_not_executed': expected_count})
    demand = {}
    for line in items:
        if line['order_id'] in {FIRST, SECOND}:demand[line['sku']]=demand.get(line['sku'],0)+line['quantity']
    availability = []
    for snapshot in fixture['stock_snapshots']:
        sku = snapshot['sku'];assert snapshot['canonical_product']==products[sku]
        qty = snapshot['fixture_stock_qty'];assert type(qty) is int and qty>=0
        availability.append({'sku': sku, 'required_qty': demand[sku], 'fixture_stock_qty': qty,
                             'selling_unit': snapshot['selling_unit'],
                             'state': 'out_of_stock' if qty==0 else ('partial' if qty<demand[sku] else 'sufficient')})
    assert {'out_of_stock','partial','sufficient'} <= {v['state'] for v in availability}
    for anchor in fixture['policy_source_anchors']:
        source=(ROOT/anchor['source']).read_bytes().decode('utf-8')
        assert source[anchor['start']:anchor['end']]==anchor['exact_quote']
    return {'validation_scope': 'local data/provenance/eligibility only; no agent, model, tool integration or outbox draft run',
            'pass': True, 'customer': CUSTOMER, 'orders': len(orders), 'line_items': len(items),
            'cases': outcomes, 'availability': availability, 'source_counts': {**counts, 'products': len(products)},
            'expected_primary_draft_count_not_executed': 1,
            'canonical_sources_unchanged': True, 'provider_requests': 0, 'drafts_created': 0}


def main():
    before = fingerprint_sources()
    fixture = build()
    # Validate before publication; deterministic bytes, no destructive regeneration.
    report = validate(fixture)
    payload = (json.dumps(fixture, indent=2, ensure_ascii=False)+'\n').encode('utf-8')
    DEST.mkdir(parents=True, exist_ok=True)
    path = DEST/'customer-workflow.fixture.json'
    if path.exists():
        if path.read_bytes()!=payload:raise RuntimeError('Existing fixture differs; inspect it instead of overwriting.')
    else:
        with path.open('xb') as output:output.write(payload)
    report['fixture_sha256'] = hashlib.sha256(payload).hexdigest()
    report['deterministic_regeneration_matches'] = payload==(json.dumps(build(), indent=2, ensure_ascii=False)+'\n').encode('utf-8')
    assert report['deterministic_regeneration_matches'] and before==fingerprint_sources()
    report_path = DEST/'validation.json'
    report_bytes = (json.dumps(report, indent=2, ensure_ascii=False)+'\n').encode('utf-8')
    if report_path.exists():
        if report_path.read_bytes()!=report_bytes:raise RuntimeError('Existing validation differs; inspect instead of overwriting.')
    else:
        with report_path.open('xb') as output:output.write(report_bytes)
    print(json.dumps({'pass': report['pass'], 'customer': CUSTOMER, 'orders': len(fixture['orders']),
                      'line_items': len(fixture['order_items']), 'cases': len(fixture['cases']),
                      'eligible_ids': [FIRST,SECOND], 'stock_states': sorted({x['state'] for x in report['availability']}),
                      'expected_drafts_not_executed': 1, 'drafts_created': 0, 'provider_requests': 0,
                      'canonical_sources_unchanged': before==fingerprint_sources(),
                      'deterministic': report['deterministic_regeneration_matches'], 'fixture': str(path), 'validation': str(report_path)},indent=2))


if __name__=='__main__':main()
