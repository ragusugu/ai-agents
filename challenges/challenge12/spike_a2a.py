"""Actual SDK card/discovery/send-message spike over loopback HTTP; no model."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from multi_agent.a2a_service import PricingService
import httpx
with PricingService(lambda job:{'pricing':[],'handle':job['handle']}) as service:
    assert httpx.get(service.url+'/.well-known/agent-card.json',trust_env=False).status_code==401
    response=service.call({'handle':'batch-000','sha256':'a'*64})
    assert response=={'pricing':[],'handle':'batch-000'}
    assert service.requests==1
    print('A2A1.0 SDK discovery/send-message/auth passed over actual loopback HTTP; no model calls.')
assert not service.thread.is_alive()
print('Owned service cleanup passed.')
