"""Provider-native call identity checks, independent of business operations."""
import re
from model import DeskError


def checked_calls(response):
    calls = [b['toolUse'] for b in response['message']['content'] if 'toolUse' in b]
    ids = [c.get('toolUseId') for c in calls]
    if any(not isinstance(i, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', i) for i in ids) or len(ids) != len(set(ids)):
        raise DeskError('Missing, invalid or duplicate tool-use IDs; no tool batch executed.')
    if any(not isinstance(c.get('name'), str) or not c['name'] for c in calls):
        raise DeskError('Invalid tool name; no tool batch executed.')
    return calls
