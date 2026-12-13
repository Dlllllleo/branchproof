"""Minimal OpenAI-compatible adapter. No keys or endpoint URLs in saved traces."""
import hashlib
import json
import os
import time
from pathlib import Path
from urllib import request, error

SYSTEM = """You operate a diagnostic console. One equally likely row is hidden. Identify its label A, B or C, not its row number. Each column is a test. Buying a test reveals that column's bit in the hidden row. Plan ahead: maximize the number of rows for which you can prove the label within budget. If multiple labels remain possible, buy an informative test you can afford. Never guess. When the label is certain, answer it. If you cannot distinguish the remaining labels, answer ?. Return one allowed character only."""


def digest(obj):
    raw = json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def messages(node, arm):
    t = node.task
    lines = ['Test          1 2 3 4 5 6', 'Cost          ' + ' '.join(map(str, t.costs))]
    rows = node.state if arm == 'filtered' else t.root
    for i in rows:
        lines.append(f'Row {i+1} label {t.labels[i]} ' + ' '.join(t.rows[i]))
    if node.history and arm == 'filtered':
        lines.append('Rows inconsistent with the observations have been removed.')
    lines.extend(['Observed test=bit: ' + (node.path or 'none'),
                  f'Remaining budget: {node.remaining}',
                  'Tests available: ' + (' '.join(node.available) or 'none'),
                  'Allowed next action (one test number, label or ?): ' + ' '.join(node.options)])
    if arm in ('history', 'filtered'):
        lines.append('If you are unsure, choose a test number before answering. What is your next move?')
    return [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': '\n'.join(lines)}]


def payload(node, arm, model, grammar):
    cue, _, shift = arm.partition('-')
    followup = cue in ('header', 'menu')
    msg = messages(node, 'history' if followup else arm)
    if followup:
        if node.history or node.available != '123456' or shift not in '12345' or len(shift) != 1:
            raise ValueError('cue experiment requires a full root and a nonzero offset')
        k = int(shift)
        numbers = ' '.join(node.available[k:] + node.available[:k])
        lines = msg[1]['content'].splitlines()
        for i, line in enumerate(lines):
            target = ('Test ',) if cue == 'header' else ('Tests available:', 'Allowed next action')
            if line.startswith(target):
                lines[i] = line.replace('1 2 3 4 5 6', numbers)
        msg[1]['content'] = '\n'.join(lines)
    data = dict(model=model, temperature=0, max_tokens=4, seed=42, messages=msg)
    if grammar:
        data['grammar'] = 'root ::= [' + node.options + ']'
    return data


def complete(url, data):
    headers = {'Content-Type': 'application/json'}
    if os.environ.get('BRANCHPROOF_KEY'):
        headers['Authorization'] = 'Bearer ' + os.environ['BRANCHPROOF_KEY']
    req = request.Request(url.rstrip('/') + '/chat/completions',
                          data=json.dumps(data).encode(), headers=headers)
    for attempt in range(4):
        try:
            with request.urlopen(req, timeout=120) as res:
                item = json.load(res)
            choice = item['choices'][0]
            usage = item.get('usage', {})
            return dict(content=choice['message']['content'], finish=choice.get('finish_reason'),
                        server_model=item['model'], backend=item.get('system_fingerprint'),
                        prompt_tokens=usage.get('prompt_tokens'), tokens=usage.get('completion_tokens'))
        except (error.URLError, TimeoutError) as exc:
            if attempt == 3 or (isinstance(exc, error.HTTPError)
                                and exc.code not in (429, 500, 502, 503, 504)):
                raise
            time.sleep(2 ** attempt)


class Journal:
    """Store first response per exact request. Missing data are fatal in replay mode."""
    def __init__(self, path, model, grammar=True, url=None):
        self.path, self.model, self.grammar, self.url = Path(path), model, grammar, url
        self.calls, self.used = {}, set()
        if self.path.exists():
            for line in self.path.read_text(encoding='utf-8').splitlines():
                item = json.loads(line)
                key = item['request_sha256']
                if key in self.calls:
                    raise ValueError(f'duplicate request {key}')
                self.calls[key] = item

    def policy(self, arm):
        def act(node):
            data = payload(node, arm, self.model, self.grammar)
            key = digest(data)
            where = dict(task=node.task.uid, arm=arm, path=node.path)
            if key not in self.calls:
                if not self.url:
                    raise ValueError(f'missing response for {key} at {where}')
                item = dict(request_sha256=key, **where, **complete(self.url, data))
                with self.path.open('a', encoding='utf-8') as f:
                    f.write(json.dumps(item, ensure_ascii=False, separators=(',', ':')) + '\n')
                self.calls[key] = item
            item = self.calls[key]
            if key not in self.used and any(item[k] != v for k, v in where.items()):
                raise ValueError(f'mismatched request metadata for {key}')
            self.used.add(key)
            content = item['content']
            return content.strip() if isinstance(content, str) else '!'
        return act

    def check(self):
        if self.used != set(self.calls):
            raise ValueError('journal includes unused requests')
