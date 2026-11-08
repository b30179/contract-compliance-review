"""导出通知失败／成功／幂等证据；只用合成账户、内存SQLite和模拟mailer。"""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out-dir', type=Path, required=True)
    args = parser.parse_args()
    output = args.out_dir.resolve()
    output.mkdir(parents=True, exist_ok=False)
    from tests.test_w16_notification_status import (
        api_notification_projection, notes, notification_fixture, run,
    )
    from src.ui.workspace import notification_table
    receipt = {'recorded_at': datetime.now().astimezone().isoformat(), 'command': sys.argv,
               'head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
               'scope': '仅合成夹具；mailer不发网络请求；API证据为实际响应notifications字段的完整投影，省略身份字段',
               'scenarios': [], 'exit_code': None}
    display = []
    for name, outcome in (('failure', TimeoutError('private-account@private.invalid raw protocol body')),
                          ('success', {'status': 'sent', 'accepted': True})):
        with notification_fixture(outcome) as fixture:
            first = run(fixture)
            before = notes(fixture)
            fixture['mailer'].outcome = {'status': 'sent', 'accepted': True}
            second = run(fixture)
            projection = api_notification_projection(fixture)
            assert projection['notifications'] == before == notes(fixture)
            assert fixture['mailer'].attempts == 1
            raw = json.dumps(projection, ensure_ascii=False, indent=2)
            assert '@' not in raw and 'private.invalid' not in raw
            (output / (name + '_response.json')).write_text(raw + '\n', encoding='utf-8')
            email = next(row for row in before if row['channel'] == 'email')
            in_app = next(row for row in before if row['channel'] == 'in_app')
            if name == 'failure':
                assert email['status'] == 'failed_not_retried'
                assert email['message'] == in_app['message'] + '（发送失败：连接超时）'
                display.extend((in_app, email))
            else:
                assert email['status'] == 'accepted_by_smtp' and '（发送失败：' not in email['message']
                display.append(email)
            receipt['scenarios'].append({'name': name, 'status': email['status'], 'message': email['message'],
                                         'first_created_count': first['created_count'],
                                         'second_created_count': second['created_count'],
                                         'second_email_duplicate_or_changed_count': second['email_duplicate_or_changed_count'],
                                         'mailer_attempts': fixture['mailer'].attempts,
                                         'notification_count': len(before), 'unchanged_after_repeat': True})
    (output / 'notifications.html').write_text(notification_table(display), encoding='utf-8')
    receipt['exit_code'] = 0
    receipt['finished_at'] = datetime.now().astimezone().isoformat()
    receipt['file_sha256'] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in output.iterdir()}
    (output / 'checks.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(receipt, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
