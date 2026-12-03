"""Report actual registry outcomes without changing execution or native results."""
import json


def argument_preview(value):
    hidden = {'body', 'text', 'content', 'code', 'password', 'token', 'secret', 'authorization', 'api_key'}
    def safe(item, depth=0):
        if depth > 2: return '[nested value omitted]'
        if isinstance(item, dict):
            return {key: '[omitted]' if any(word in key.casefold() for word in hidden) else safe(val, depth+1)
                    for key, val in list(item.items())[:8]}
        if isinstance(item, list): return [safe(val, depth+1) for val in item[:3]]
        if isinstance(item, str): return item[:80]+('…' if len(item) > 80 else '')
        return item
    rendered = json.dumps(safe(value), ensure_ascii=False, default=str)
    return rendered[:237]+'…' if len(rendered) > 240 else rendered


def execute_with_progress(registry, call, progress=None):
    activity = {'tool': call['name'], 'call_id': call['toolUseId']}
    if progress:
        progress({'kind': 'tool_call', **activity, 'status': 'running'})
    try:
        result = registry.execute(call)
    except (Exception, KeyboardInterrupt) as exc:
        # A result did not return durably; effects may still need inspection.
        status = 'interrupted' if isinstance(exc, KeyboardInterrupt) else 'unconfirmed'
        if progress:
            progress({'kind': 'tool_result', **activity, 'status': status})
        raise
    if progress:
        native = result['toolResult']
        payload = native['content'][0]['json']
        progress({'kind': 'tool_result', **activity,
                  'status': 'completed' if native['status'] == 'success' else 'failed',
                  'error_code': payload.get('error', {}).get('code')})
    return result
