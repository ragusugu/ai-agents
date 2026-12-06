"""Price actual Bedrock counter shapes, never silently discount unknown cache rates."""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / 'src/model.py').exists():
    sys.path.insert(0, str(ROOT / 'src'))
    import model as provider
else:
    sys.path.insert(0, str(ROOT))
    import desk as provider


class CacheCost(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {'DESK_PRICE_IN':'4.40','DESK_PRICE_OUT':'22',
                                     'DESK_PRICE_CACHE_READ':'.22','DESK_PRICE_CACHE_WRITE':'5.50'}, clear=True)
        env.start(); self.addCleanup(env.stop)

    def test_observed_kimi_cache_write_usage_is_fully_priced(self):
        self.assertEqual(provider.estimate_cost({'inputTokens':7,'outputTokens':595,'cacheReadInputTokens':0,'cacheWriteInputTokens':540}), '$0.016091')

    def test_cache_read_write_and_uncached_input_are_disjoint_charges(self):
        self.assertEqual(provider.estimate_cost({'inputTokens':1000000,'outputTokens':1000000,'cacheReadInputTokens':1000000,'cacheWriteInputTokens':1000000}), '$32.120000')

    def test_missing_rate_does_not_claim_a_numeric_cached_cost(self):
        for key,counter in [('DESK_PRICE_CACHE_READ','cacheReadInputTokens'),('DESK_PRICE_CACHE_WRITE','cacheWriteInputTokens')]:
            with self.subTest(key=key),patch.dict(os.environ,{key:''}):
                self.assertIn('n/a',provider.estimate_cost({'inputTokens':7,'outputTokens':2,counter:100}))

    def test_zero_cache_counters_need_no_cache_rates_and_zero_rate_is_valid(self):
        with patch.dict(os.environ,{'DESK_PRICE_CACHE_READ':'','DESK_PRICE_CACHE_WRITE':''}):
            self.assertEqual(provider.estimate_cost({'inputTokens':12,'outputTokens':3}), '$0.000119')
        with patch.dict(os.environ,{'DESK_PRICE_CACHE_READ':'0'}):
            self.assertEqual(provider.estimate_cost({'inputTokens':0,'outputTokens':0,'cacheReadInputTokens':100}), '$0.000000')

    def test_bad_cache_rates_and_reported_counters_are_rejected(self):
        for key in ('DESK_PRICE_CACHE_READ','DESK_PRICE_CACHE_WRITE'):
            for value in ('NaN','Infinity','-1','invalid'):
                with self.subTest(key=key,value=value),patch.dict(os.environ,{key:value}):
                    with self.assertRaises(provider.DeskError): provider.configured_prices()
        for value in (-1,True,1.5,'2'):
            with self.subTest(counter=value):
                with self.assertRaises(provider.DeskError): provider.estimate_cost({'inputTokens':7,'outputTokens':2,'cacheWriteInputTokens':value})

if __name__=='__main__': unittest.main()
