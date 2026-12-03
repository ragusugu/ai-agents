"""Report actual registry outcomes without changing execution or native results."""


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
