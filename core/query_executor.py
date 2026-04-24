import csv
import io
import sqlite3
from pathlib import Path

from openpyxl import Workbook
from openpyxl.utils import get_column_letter

DB_PATH = Path(__file__).resolve().parent.parent / 'data' / 'drivee_case_dataset.sqlite'


def run_query(sql: str):
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute(sql)
    rows = cur.fetchall()
    columns = [d[0] for d in cur.description]
    con.close()
    return columns, [list(r) for r in rows]


def rows_to_csv(columns, rows, delimiter=';', excel_sep_hint=True) -> str:
    stream = io.StringIO(newline='')
    if excel_sep_hint:
        stream.write(f"sep={delimiter}\r\n")
    writer = csv.writer(stream, delimiter=delimiter, lineterminator='\r\n')
    writer.writerow(columns)
    writer.writerows(rows)
    return stream.getvalue()


def rows_to_xlsx_bytes(columns, rows, sheet_name='Report') -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name[:31]
    ws.append(columns)
    for row in rows:
        ws.append(list(row))
    for idx, col in enumerate(columns, start=1):
        max_len = len(str(col))
        for r in rows:
            val = r[idx - 1] if idx - 1 < len(r) else ''
            max_len = max(max_len, len(str(val)) if val is not None else 0)
        ws.column_dimensions[get_column_letter(idx)].width = min(max(max_len + 2, 12), 40)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
