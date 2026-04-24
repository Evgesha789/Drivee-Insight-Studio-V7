def choose_chart(plan: dict, columns: list, rows: list) -> dict:
    if not rows:
        return {'type': 'empty', 'labels': [], 'values': [], 'reason': 'Нет данных'}
    if len(columns) == 1 and len(rows[0]) == 1:
        return {'type': 'kpi', 'labels': [columns[0]], 'values': [rows[0][0]], 'reason': 'Один показатель лучше показать KPI-карточкой'}
    if plan.get('detail'):
        return {'type': 'table_only', 'labels': [], 'values': [], 'reason': 'Детальный список удобнее читать в таблице'}

    group = plan.get('group_by')
    labels = [str(r[0]) for r in rows]
    values = []
    for row in rows:
        try:
            values.append(float(row[1]) if row[1] is not None else 0)
        except Exception:
            values.append(0)

    if plan.get('compare'):
        chart_type = 'bar'
    elif group in ('date', 'week', 'month'):
        chart_type = 'area'
    elif group in ('channel', 'status', 'cancel_reason', 'segment') and len(rows) <= 6:
        chart_type = 'donut'
    elif max((len(x) for x in labels), default=0) > 14 or len(rows) > 6:
        chart_type = 'hbar'
    else:
        chart_type = 'bar'
    return {'type': chart_type, 'labels': labels, 'values': values, 'reason': 'Тип визуализации выбран по группировке и числу категорий'}
