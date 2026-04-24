import json
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent / 'state'
REPORTS_PATH = BASE / 'saved_reports.json'
HISTORY_PATH = BASE / 'query_history.json'


def _read_list(path: Path):
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding='utf-8'))


def _write_list(path: Path, data: list):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def list_reports():
    return _read_list(REPORTS_PATH)


def save_report(report: dict):
    reports = list_reports()
    report['created_at'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    reports.insert(0, report)
    _write_list(REPORTS_PATH, reports[:50])


def list_history():
    return _read_list(HISTORY_PATH)


def add_history_item(item: dict):
    history = list_history()
    item['created_at'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    history.insert(0, item)
    _write_list(HISTORY_PATH, history[:50])
