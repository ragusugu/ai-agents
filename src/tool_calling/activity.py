"""Report actual registry outcomes without changing execution or native results."""


def activity_event(call, kind, status, **extra):
    """Keep the existing message contract alongside structured activity fields."""
    states = {'running': 'Running', 'completed': 'Completed', 'failed': 'Failed',
              'interrupted': 'Interrupted', 'unconfirmed': 'Completion not confirmed',
              'waiting_approval': 'Awaiting approval', 'reused': 'Reused recorded result'}
    label = call['name'].replace('__', ' / ').replace('_', ' ')
    message = f"Tool · {label} · {states[status]}"
    if status == 'failed' and extra.get('error_code'):
        message += ' ('+str(extra['error_code']).replace('_', ' ')+')'
    return {'kind': kind, 'tool': call['name'], 'call_id': call['toolUseId'],
            'status': status, 'message': message, **extra}


def execute_with_progress(registry, call, progress=None):
    if progress:
        progress(activity_event(call, 'tool_call', 'running'))
    try:
        result = registry.execute(call)
    except (Exception, KeyboardInterrupt) as exc:
        # A result did not return durably; effects may still need inspection.
        status = 'interrupted' if isinstance(exc, KeyboardInterrupt) else 'unconfirmed'
        if status != 'interrupted' and getattr(registry, 'waiting', None):
            status = 'waiting_approval'
        if progress:
            progress(activity_event(call, 'tool_result', status))
        raise
    if progress:
        native = result['toolResult']
        payload = native['content'][0]['json']
        status = 'completed' if native['status'] == 'success' else 'failed'
        if getattr(registry, 'last_execution_reused', False):
            status = 'reused'
        progress(activity_event(call, 'tool_result', status,
                               error_code=payload.get('error', {}).get('code')))
    return result
