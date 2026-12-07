"""Pure native response validation; independent of transport and billing.

Usage can be known even for an invalid response. Callers settle it separately and
only publish a replay cache after the entire protocol has passed validation.
"""
import json
from model import DeskError


def _object(pairs):
    value = {}
    for key, item in pairs:
        if key in value: raise ValueError('duplicate key')
        value[key] = item
    return value


def validate_message(message, stop):
    if not isinstance(message, dict) or message.get('role') != 'assistant':
        raise DeskError('Gateway response has no assistant message.')
    blocks = message.get('content')
    if not isinstance(blocks, list) or not blocks:
        raise DeskError('Gateway response has no completed content.')
    tools = []; text = []
    for block in blocks:
        if not isinstance(block, dict) or len(block) != 1:
            raise DeskError('Gateway content block is malformed.')
        if 'text' in block:
            if not isinstance(block['text'], str): raise DeskError('Invalid gateway text.')
            text.append(block['text'])
        elif 'toolUse' in block:
            call = block['toolUse']
            if (not isinstance(call, dict) or not all(isinstance(call.get(k), str) and call[k].strip()
                    for k in ('toolUseId', 'name')) or not isinstance(call.get('input'), dict)):
                raise DeskError('Gateway tool call is incomplete.')
            tools.append(call['toolUseId'])
        elif 'reasoningContent' not in block:
            raise DeskError('Unsupported gateway content block.')
    if len(tools) != len(set(tools)):
        raise DeskError('Duplicate native gateway tool call identity.')
    if stop == 'tool_use':
        if not tools: raise DeskError('Gateway tool stop has no complete call.')
    elif stop not in {'end_turn', 'stop_sequence'} or tools or not ''.join(text).strip():
        raise DeskError('Gateway response is incomplete; draft not cached.')
    try: json.dumps(message, allow_nan=False)
    except (ValueError, TypeError) as exc: raise DeskError('Invalid native gateway JSON.') from exc


class StreamProtocol:
    def __init__(self):
        self.started = False; self.stop = None; self.blocks = {}; self.closed = set()
        self.metadata = False

    def observe(self, event):
        if not isinstance(event, dict) or len(event) != 1:
            raise DeskError('Malformed gateway stream event.')
        if 'metadata' in event:
            if self.metadata: raise DeskError('Duplicate gateway usage metadata.')
            self.metadata = True
            return
        if self.metadata or self.stop is not None:
            raise DeskError('Gateway content after completion.')
        if 'messageStart' in event:
            if self.started or self.blocks or event['messageStart'].get('role') != 'assistant':
                raise DeskError('Invalid gateway message start.')
            self.started = True
            return
        if not self.started: raise DeskError('Gateway stream omitted message start.')
        if 'messageStop' in event:
            self.stop = event['messageStop'].get('stopReason')
            return
        kind = next(iter(event))
        if kind not in {'contentBlockStart', 'contentBlockDelta', 'contentBlockStop'}:
            raise DeskError('Unexpected gateway stream event; draft not cached.')
        value = event[kind]; index = value.get('contentBlockIndex')
        if type(index) is not int or index < 0 or index > 1024 or index in self.closed:
            raise DeskError('Invalid gateway content block identity.')
        if kind == 'contentBlockStart':
            if index in self.blocks: raise DeskError('Duplicate gateway content block start.')
            start = value.get('start', {})
            if set(start) != {'toolUse'}: raise DeskError('Unsupported gateway block start.')
            tool = start['toolUse']
            self.blocks[index] = {'toolUse': {'toolUseId': tool.get('toolUseId'),
                                            'name': tool.get('name'), 'input': ''}}
        elif kind == 'contentBlockStop':
            if index not in self.blocks: raise DeskError('Unknown gateway block stop.')
            self.closed.add(index)
        else:
            delta = value.get('delta', {})
            if not isinstance(delta, dict) or len(delta) != 1:
                raise DeskError('Invalid gateway content delta.')
            tag = next(iter(delta))
            if tag not in {'text', 'toolUse', 'reasoningContent'}:
                raise DeskError('Unsupported gateway delta.')
            if tag == 'toolUse':
                if index not in self.blocks or 'toolUse' not in self.blocks[index]:
                    raise DeskError('Gateway tool arguments have no native call identity.')
                part = delta[tag].get('input')
                if not isinstance(part, str): raise DeskError('Invalid gateway tool JSON fragment.')
                self.blocks[index]['toolUse']['input'] += part
            elif tag == 'text':
                if not isinstance(delta[tag], str): raise DeskError('Invalid gateway text delta.')
                block = self.blocks.setdefault(index, {'text': ''})
                if 'text' not in block: raise DeskError('Mixed gateway block types.')
                block['text'] += delta[tag]
            else:
                block = self.blocks.setdefault(index, {'reasoningContent': {}})
                if 'reasoningContent' not in block: raise DeskError('Mixed gateway block types.')

    def finish(self):
        if (not self.started or not self.metadata or self.stop is None or not self.blocks
                or set(self.blocks) != self.closed or sorted(self.blocks) != list(range(len(self.blocks)))):
            raise DeskError('Gateway stream is incomplete; draft not cached.')
        content = []
        for index in sorted(self.blocks):
            block = self.blocks[index]
            if 'toolUse' in block:
                call = dict(block['toolUse'])
                try: call['input'] = json.loads(call['input'], object_pairs_hook=_object)
                except (ValueError, TypeError) as exc: raise DeskError('Invalid gateway native tool JSON.') from exc
                content.append({'toolUse': call})
            else: content.append(block)
        validate_message({'role': 'assistant', 'content': content}, self.stop)
