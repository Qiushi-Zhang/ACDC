"""Durable aggregate API cost reservations, shared by every test and retry.

Amounts are integer microdollars. A crash or unknown transport outcome never
releases a reservation. Callers must reserve a conservative request ceiling
including tools before dispatch; this module does not itself send requests.
"""
from contextlib import contextmanager
from decimal import Decimal, ROUND_CEILING
import json
from pathlib import Path
import sqlite3


from .release import imports
from .agent.chat_design import DESIGN_PROVIDERS
imports()
from supervisor.budget import SpendLimit, AccountingFault


def microdollars(value):
    if isinstance(value, bool):
        raise ValueError('Boolean is not a monetary amount')
    amount = Decimal(str(value))
    if not amount.is_finite() or amount < 0:
        raise ValueError('Expected a finite nonnegative amount')
    return int((amount * 1_000_000).to_integral_value(rounding=ROUND_CEILING))


class BudgetLedger:
    def __init__(self, path, caps):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        normalized = normalize_caps(caps)
        with self.transaction() as db:
            db.execute('CREATE TABLE IF NOT EXISTS policy (id INTEGER PRIMARY KEY, caps TEXT NOT NULL, fault TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS calls (id TEXT PRIMARY KEY, provider TEXT NOT NULL, model TEXT NOT NULL, reserved INTEGER NOT NULL, actual INTEGER, status TEXT NOT NULL, receipt TEXT)')
            saved = db.execute('SELECT caps FROM policy WHERE id=1').fetchone()
            if saved and json.loads(saved[0]) != normalized:
                raise AccountingFault('Existing aggregate budget cannot be reset or changed')
            if not saved:
                db.execute('INSERT INTO policy VALUES (1, ?, NULL)', (json.dumps(normalized, sort_keys=True),))

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        try:
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def committed(db, provider):
        return db.execute('SELECT COALESCE(SUM(CASE WHEN actual IS NULL THEN reserved ELSE actual END),0) FROM calls WHERE provider=?', (provider,)).fetchone()[0]

    def reserve(self, request_id, provider, model, ceiling_usd):
        amount = microdollars(ceiling_usd)
        if not request_id or not model or amount <= 0:
            raise ValueError('Unique request ID, model and positive ceiling required')
        with self.transaction() as db:
            policy, fault = db.execute('SELECT caps,fault FROM policy WHERE id=1').fetchone()
            caps = json.loads(policy)
            if fault:
                raise AccountingFault('Accounting discrepancy must be resolved before further dispatch')
            if provider not in caps:
                raise ValueError('Unapproved provider')
            if db.execute('SELECT 1 FROM calls WHERE id=?', (request_id,)).fetchone():
                raise AccountingFault('Request ID already reserved; refusing possible duplicate dispatch')
            if caps[provider] is not None and self.committed(db, provider) + amount > caps[provider]:
                raise SpendLimit('Aggregate provider budget exhausted')
            db.execute('INSERT INTO calls VALUES (?, ?, ?, ?, NULL, ?, NULL)',
                       (request_id, provider, model, amount, 'RESERVED'))

    def mark_uncertain(self, request_id):
        with self.transaction() as db:
            row = db.execute('SELECT status FROM calls WHERE id=?', (request_id,)).fetchone()
            if not row:
                raise AccountingFault('Unknown request')
            if row[0] == 'SETTLED':
                raise AccountingFault('Cannot replace measured usage with uncertainty')
            db.execute('UPDATE calls SET status=? WHERE id=?', ('UNCERTAIN', request_id))

    def settle(self, request_id, actual_usd, receipt_sha256):
        actual = microdollars(actual_usd)
        if len(receipt_sha256) != 64 or any(c not in '0123456789abcdef' for c in receipt_sha256):
            raise ValueError('Provider usage receipt SHA256 required')
        exceeded = False
        with self.transaction() as db:
            row = db.execute('SELECT reserved,actual,status,receipt FROM calls WHERE id=?', (request_id,)).fetchone()
            if not row:
                raise AccountingFault('No pre-dispatch reservation')
            reserved, previous, status, receipt = row
            if status == 'SETTLED':
                if (previous, receipt) != (actual, receipt_sha256):
                    raise AccountingFault('Conflicting duplicate usage receipt')
                return
            db.execute('UPDATE calls SET actual=?,status=?,receipt=? WHERE id=?',
                       (actual, 'SETTLED', receipt_sha256, request_id))
            if actual > reserved:
                exceeded = True
                db.execute('UPDATE policy SET fault=? WHERE id=1', ('Usage exceeded pre-dispatch ceiling: ' + request_id,))
        if exceeded:
            raise AccountingFault('Measured overage preserved; all further API dispatch blocked')

    def snapshot(self):
        with self.transaction() as db:
            policy, fault = db.execute('SELECT caps,fault FROM policy WHERE id=1').fetchone()
            providers = {}
            for provider, cap in json.loads(policy).items():
                actual, reserved, count = db.execute(
                    'SELECT COALESCE(SUM(actual),0), COALESCE(SUM(CASE WHEN actual IS NULL THEN reserved ELSE 0 END),0), COUNT(*) FROM calls WHERE provider=?',
                    (provider,)).fetchone()
                providers[provider] = dict(cap_usd=None if cap is None else cap / 1e6, measured_usd=actual / 1e6,
                    reserved_or_uncertain_usd=reserved / 1e6, remaining_usd=None if cap is None else (cap-actual-reserved) / 1e6,
                    attempted_calls=count)
            return dict(providers=providers, accounting_fault=fault)


def normalize_caps(caps):
    if (not isinstance(caps, dict) or len(caps) != 2 or 'openai' not in caps
            or not caps.keys() <= DESIGN_PROVIDERS | {'openai', 'anthropic'}):
        raise ValueError('Exactly two supported provider dollar policies are required')
    normalized = {p: None if v is None else microdollars(v) for p,v in caps.items()}
    if any(v == 0 for v in normalized.values()):
        raise ValueError('Caps must be positive or null for uncapped')
    return normalized


def authorize_policy_change(path, expected_caps, new_caps, authorization):
    """Explicit operator action, never invoked implicitly by a runner.

    Keep every historical call and accounting fault; append the prior/new policy.
    No change is allowed while a request is in flight. Historical uncertain
    reservations remain in the ledger and continue to be reported separately.
    """
    if not isinstance(authorization, str) or not authorization.strip():
        raise ValueError('Explicit authorization description required')
    ledger = BudgetLedger(path, expected_caps)
    expected, replacement = normalize_caps(expected_caps), normalize_caps(new_caps)
    with ledger.transaction() as db:
        old, fault = db.execute('SELECT caps,fault FROM policy WHERE id=1').fetchone()
        if json.loads(old) != expected:
            raise AccountingFault('Policy changed during authorization')
        if fault:
            raise AccountingFault('Resolve accounting discrepancy before changing policy')
        if db.execute("SELECT COUNT(*) FROM calls WHERE status='RESERVED'").fetchone()[0]:
            raise AccountingFault('Cannot change policy with an in-flight reservation')
        if expected == replacement:
            raise ValueError('Policy is already selected')
        db.execute('CREATE TABLE IF NOT EXISTS policy_history (id INTEGER PRIMARY KEY, changed_at TEXT NOT NULL, old_caps TEXT NOT NULL, new_caps TEXT NOT NULL, authorization TEXT NOT NULL)')
        db.execute("INSERT INTO policy_history(changed_at,old_caps,new_caps,authorization) VALUES (strftime('%Y-%m-%dT%H:%M:%fZ','now'),?,?,?)", (old,json.dumps(replacement,sort_keys=True),authorization))
        db.execute('UPDATE policy SET caps=? WHERE id=1',(json.dumps(replacement,sort_keys=True),))
    return BudgetLedger(path,new_caps).snapshot()
