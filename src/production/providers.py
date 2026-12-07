"""Explicit configured Kimi transport; no implicit account/provider fallback.

Azure deployment uses Foundry managed identity. Historical direct Bedrock remains
an explicitly selected route. Scripted local fixtures are not provider evidence.
"""
from botocore.config import Config
from configuration import selected_account, make_aws_session
from gateway import Route, STRONG, ScriptedBackend, NotDispatched
from model import DeskError
from observability import instrument_client


class BedrockBackend:
    def __init__(self):
        self.route = Route('sugan-bedrock-kimi', 'bedrock', STRONG)
        self.sdk = None

    def client(self):
        selected = selected_account(purpose='chat')
        if (selected.name, selected.region, selected.model, getattr(selected, 'profile', None)) != (
                'sugan', 'us-east-1', STRONG, 'default'):
            raise DeskError('Service requires the confirmed sugan/default Bedrock Kimi deployment; no fallback.')
        if self.sdk is None:
            config = Config(region_name=selected.region, connect_timeout=10, read_timeout=60,
                            retries={'total_max_attempts': 1, 'mode': 'standard'})
            self.sdk = instrument_client(make_aws_session(selected).client('bedrock-runtime', config=config))
        return self.sdk

    def converse(self, payload):
        if payload.get('modelId') != STRONG: raise DeskError('Unapproved live service model.')
        return self.client().converse(**payload)

    def stream(self, payload):
        if payload.get('modelId') != STRONG: raise DeskError('Unapproved live service model.')
        # Eager dispatch: a generator must never disguise an ambiguous first-read
        # error as a proven pre-dispatch failure eligible for alternate generation.
        return self.client().converse_stream(**payload)['stream']


def backends(settings):
    if settings.provider_mode == 'scripted' and settings.environment == 'local':
        routes = {'primary': ScriptedBackend('sugan-scripted-primary'),
                  'fallback': ScriptedBackend('sugan-scripted-fallback')}
        names = ['primary', 'fallback']
    elif settings.provider_mode == 'foundry':
        from production.foundry import FoundryBackend
        routes={'primary':FoundryBackend(settings)};names=['primary']
    elif settings.provider_mode == 'bedrock':
        routes = {'primary': BedrockBackend()}; names = ['primary']
    else:
        raise DeskError('Unapproved service provider mode; no model/account/provider substitution.')
    return routes, {purpose: list(names) for purpose in ('chat', 'classify', 'extract', 'plan', 'eval')}
