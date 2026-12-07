"""Actual ledger facts survive overruns; proven pre-dispatch failures release holds."""
from dataclasses import replace
from datetime import datetime,timezone,timedelta
from decimal import Decimal
import os
from pathlib import Path
import sys
import unittest
import uuid

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from identity import Principal,AccessError
from model import DeskError
from production.bootstrap import read_env
from production.store import Store
from production.worker import Worker
from service_configuration import Settings


class UsageService(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get('DESK_C15_INTEGRATION')!='1':raise unittest.SkipTest('Explicit usage ledger integration gate.')
    def setUp(self):
        self.store=Store(read_env(ROOT/'.desk/c15/gateway.env')['DESK_GATEWAY_DATABASE_URL']);self.addCleanup(self.store.close)
        self.p=Principal(user='usage-'+uuid.uuid4().hex,tenant=str(uuid.uuid4()),scopes=frozenset({'costs:read'}))
    def report(self):return self.store.costs(self.p,datetime.now(timezone.utc)-timedelta(minutes=1),datetime.now(timezone.utc)+timedelta(minutes=1))
    def test_overrun_records_actuals_before_rejecting_and_is_not_cached(self):
        request=self.store.reserve(self.p,'overrun','fixture','fixture-model','fixture',Decimal('.1'))
        usage={'inputTokens':100,'outputTokens':20,'cacheReadInputTokens':30,'cacheWriteInputTokens':40}
        with self.assertRaises(AccessError):self.store.settle(self.p,request,usage,Decimal('.2'),receipt=('key','hash',{'unaccepted':True}))
        report=self.report()[0]
        self.assertEqual(report['reported_usd'],Decimal('.2'));self.assertEqual(report['held_usd'],0)
        self.assertEqual(report['cache_read_tokens'],30);self.assertEqual(report['cache_write_tokens'],40)
        self.assertEqual(report['reservation_overruns'],1);self.assertIsNone(self.store.cache(self.p,'key','hash'))
        with self.assertRaises(AccessError):self.store.reserve(self.p,'next','fixture','fixture','fixture',Decimal('.01'),user_usd=Decimal('.2'))
    def test_proven_not_dispatched_releases_hold_without_fabricated_usage(self):
        request=self.store.reserve(self.p,'before','fixture','fixture','fixture',Decimal('.1'),user_usd=Decimal('.1'),tenant_usd=Decimal('.1'))
        self.store.uncertain(self.p,request,'ControlledConnectFailure',known_not_dispatched=True)
        self.assertEqual(self.report()[0]['held_usd'],0)
        self.store.reserve(self.p,'allowed-next','fixture','fixture','fixture',Decimal('.1'),user_usd=Decimal('.1'),tenant_usd=Decimal('.1'))
        self.assertEqual(self.report()[0]['held_usd'],Decimal('.1'))
    def test_invalid_cache_counter_keeps_unknown_usage_reserved(self):
        request=self.store.reserve(self.p,'invalid','fixture','fixture','fixture',Decimal('.1'))
        with self.assertRaises(DeskError):self.store.settle(self.p,request,{'inputTokens':1,'outputTokens':1,'cacheReadInputTokens':-1},Decimal('.01'))
        self.assertEqual(self.report()[0]['held_usd'],Decimal('.1'));self.assertEqual(self.report()[0]['reported_usd'],0)
    def test_unbound_or_scripted_job_never_becomes_native_paid_work(self):
        settings=replace(Settings.load(ROOT/'.desk/c15/worker.env',component='worker'),provider_mode='bedrock')
        worker=Worker(settings,tenant=self.p.tenant)
        try:
            with self.assertRaises(DeskError):worker.job_settings(self.p,{'runtime':{}})
            with self.assertRaises(DeskError):worker.job_settings(self.p,{'runtime':{'provider_mode':'scripted','model':'us.moonshotai.kimi-k3.1'}})
        finally:worker.close()


if __name__=='__main__':unittest.main()
