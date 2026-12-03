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


def _execute_with_progress(registry, call, progress=None):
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
        if payload.get('data', {}).get('workflow_status') == 'waiting_approval':
            status = 'waiting_approval'
        if getattr(registry, 'last_execution_reused', False):
            status = 'reused'
        progress(activity_event(call, 'tool_result', status,
                               error_code=payload.get('error', {}).get('code')))
    return result


def execute_with_progress(registry, call, progress=None):
    from observability import span
    from opentelemetry.trace import Status,StatusCode
    with span('execute_tool '+call['name'],{'gen_ai.operation.name':'execute_tool','gen_ai.tool.name':call['name'],'desk.tool.call_id':call.get('toolUseId','unknown')})as active:
        result=_execute_with_progress(registry,call,progress)
        if result['toolResult']['status']!='success':active.set_status(Status(StatusCode.ERROR))
        return result
