"""Append-only telemetry avoids Windows replacement races with live readers."""
import json
from pathlib import Path


def append_event(path, value):
    with Path(path).open('a',encoding='utf-8',newline='\n') as stream:
        stream.write(json.dumps(value,ensure_ascii=False)+'\n')


def read_snapshot(path):
    return json.loads(Path(path).read_bytes())


def read_latest_event(path):
    # Ignore an unfinished final line from a concurrent telemetry writer.
    for line in reversed(Path(path).read_bytes().splitlines(keepends=True)):
        if line.endswith(b'\n'):
            return json.loads(line)
    raise ValueError('no complete telemetry record yet')
