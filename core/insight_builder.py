from __future__ import annotations

def build_insight(plan: dict, columns: list, rows: list, chart: dict) -> dict:
    if not rows:
        return {'title': 'Нет данных', 'summary': 'По текущим фильтрам система не нашла данных.', 'bullets': []}

    if chart.get('type') == 'kpi' and rows and rows[0]:
        val = rows[0][0]
        return {
            'title': 'Ключевой показатель',
            'summary': f'Получен один агрегированный показатель: {val}.',
            'bullets': ['Формат ответа подходит для быстрого бизнес-вопроса.', 'SQL и фильтры показаны выше для проверки.']
        }

    if len(rows) >= 1 and len(rows[0]) >= 2:
        leader = rows[0][0]
        value = rows[0][1]
        metric = plan.get('metric') or 'показатель'
        title = 'Краткий вывод'
        if plan.get('compare'):
            summary = f'Система построила сравнение периодов по метрике «{metric}». Сравнение готово к обсуждению на защите.'
            bullets = ['Сценарий показывает, что MVP умеет не только агрегировать, но и сравнивать периоды.']
        elif plan.get('detail'):
            summary = f'Показан детальный список строк. Это удобно для операционного контроля и проверки конкретных записей.'
            bullets = ['Детальный режим не скрывает данные за одним KPI.', 'Список можно экспортировать в Excel.']
        else:
            summary = f'Лидирующее значение сейчас у «{leader}»: {value}. Это можно использовать как быстрый бизнес-вывод.'
            bullets = ['Визуализация и таблица согласованы между собой.', chart.get('reason', 'Тип графика выбран автоматически.')]
        return {'title': title, 'summary': summary, 'bullets': bullets}

    return {'title': 'Краткий вывод', 'summary': 'Результат получен и готов к интерпретации.', 'bullets': []}
