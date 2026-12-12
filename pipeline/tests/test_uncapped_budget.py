import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from mechascent.budget import BudgetLedger, SpendLimit, AccountingFault, authorize_policy_change
from mechascent.config import ROOT, load, validate
from mechascent.api import BudgetedAPI

class DollarPolicyTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/'ledger.sqlite'
        self.caps={'openai':50,'anthropic':50};self.none={'openai':None,'anthropic':None}
    def tearDown(self):self.temp.cleanup()
    def rows(self):
        with sqlite3.connect(self.path) as db:return db.execute('SELECT * FROM calls ORDER BY id').fetchall()
    def test_new_profile_only_changes_dollars_and_name(self):
        old=load(ROOT/'config/fable-medium-067.json');new=load(ROOT/'config/fable-medium-069.json')
        self.assertEqual(new['provider_caps_usd'],self.none)
        for k in old:
            if k not in ('name','provider_caps_usd'):self.assertEqual(old[k],new[k])
    def test_unlimited_still_records_large_spend(self):
        api=BudgetedAPI(self.path,self.none,Path(self.temp.name)/'api')
        api.ledger.reserve('a','anthropic','claude-fable-5-2',1000000)
        api.ledger.settle('a',1000000,'a'*64)
        snap=api.ledger.snapshot()['providers']['anthropic']
        self.assertEqual(snap['measured_usd'],1000000);self.assertIsNone(snap['cap_usd']);self.assertIsNone(snap['remaining_usd'])
        json.dumps(snap,allow_nan=False)
    def test_explicit_change_preserves_all_history(self):
        ledger=BudgetLedger(self.path,self.caps);ledger.reserve('paid','anthropic','m',49);ledger.settle('paid',46.656197,'a'*64)
        ledger.reserve('uncertain','openai','m',9.273792);ledger.mark_uncertain('uncertain');before=self.rows()
        with self.assertRaises(SpendLimit):ledger.reserve('denied','anthropic','m',4)
        with self.assertRaises(AccountingFault):BudgetLedger(self.path,self.none)
        authorize_policy_change(self.path,self.caps,self.none,'Explicit user request to remove dollar caps and fresh start')
        self.assertEqual(before,self.rows())
        new=BudgetLedger(self.path,self.none);new.reserve('next','anthropic','m',60)
        self.assertEqual(new.snapshot()['providers']['openai']['reserved_or_uncertain_usd'],9.273792)
        with sqlite3.connect(self.path) as db:
            row=db.execute('SELECT old_caps,new_caps,authorization FROM policy_history').fetchone()
        self.assertEqual(json.loads(row[0]),{'anthropic':50000000,'openai':50000000});self.assertEqual(json.loads(row[1]),self.none)
    def test_capped_path_still_blocks(self):
        ledger=BudgetLedger(self.path,self.caps);ledger.reserve('a','anthropic','m',50)
        with self.assertRaises(SpendLimit):ledger.reserve('b','anthropic','m',1)
    def test_live_reservation_blocks_policy_change(self):
        ledger=BudgetLedger(self.path,self.caps);ledger.reserve('a','anthropic','m',1)
        with self.assertRaises(AccountingFault):authorize_policy_change(self.path,self.caps,self.none,'authorized')
        self.assertEqual(ledger.snapshot()['providers']['anthropic']['cap_usd'],50)
    def test_uncapped_does_not_suppress_accounting_faults(self):
        ledger=BudgetLedger(self.path,self.none);ledger.reserve('a','anthropic','m',1)
        with self.assertRaises(AccountingFault):ledger.settle('a',2,'a'*64)
        with self.assertRaises(AccountingFault):ledger.reserve('b','anthropic','m',1)
    def test_duplicate_dispatch_still_blocked(self):
        ledger=BudgetLedger(self.path,self.none);ledger.reserve('a','openai','m',1)
        with self.assertRaises(AccountingFault):ledger.reserve('a','openai','m',1)
    def test_wrong_old_policy_or_empty_authorization_blocked(self):
        BudgetLedger(self.path,self.caps)
        with self.assertRaises(AccountingFault):authorize_policy_change(self.path,{'anthropic':51,'openai':50},self.none,'authorized')
        with self.assertRaises(ValueError):authorize_policy_change(self.path,self.caps,self.none,'')
    def test_invalid_caps_remain_rejected(self):
        for bad in [0,-1,True,'unlimited',float('inf')]:
            c=load(ROOT/'config/fable-medium-069.json');c['provider_caps_usd']['openai']=bad
            with self.assertRaises(ValueError):validate(c)

if __name__=='__main__':unittest.main()
