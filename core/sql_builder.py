from __future__ import annotations
from core.schema_loader import SCHEMA, KNOWLEDGE

METRIC_SQL = {
    'revenue': 'ROUND(SUM(base.revenue_rub), 2)',
    'orders_count': 'COUNT(*)',
    'canceled_orders': "SUM(CASE WHEN base.status='canceled' THEN 1 ELSE 0 END)",
    'completed_orders': "SUM(CASE WHEN base.status='completed' THEN 1 ELSE 0 END)",
    'avg_check': 'ROUND(AVG(base.revenue_rub), 2)',
    'avg_distance': 'ROUND(AVG(base.distance_km), 2)',
    'active_users': 'COUNT(DISTINCT base.user_id)',
    'users_count': 'COUNT(*)',
    'registrations': 'COUNT(*)',
    'cancel_rate': "ROUND(100.0 * SUM(CASE WHEN base.status='canceled' THEN 1 ELSE 0 END) / NULLIF(COUNT(*),0), 2)",
}

DIM_SQL = {
    'city': 'base.city',
    'region': 'base.region',
    'channel': 'base.channel',
    'category': 'base.category',
    'product_name': 'base.product_name',
    'status': 'base.status',
    'cancel_reason': "CASE WHEN TRIM(COALESCE(base.cancel_reason,''))='' THEN 'без причины' ELSE base.cancel_reason END",
    'segment': 'base.segment',
    'date': "date(base.event_date)",
    'week': "strftime('%Y-W%W', base.event_date)",
    'month': "strftime('%Y-%m', base.event_date)",
}

DISPLAY_NAMES = {
    'city': 'city', 'region': 'region', 'channel': 'channel', 'category': 'category', 'product_name': 'product_name',
    'status': 'status', 'cancel_reason': 'cancel_reason', 'segment': 'segment', 'date': 'date', 'week': 'week', 'month': 'month'
}


def _base_cte(plan: dict) -> str:
    if plan['table'] == 'users':
        return """
WITH base AS (
    SELECT
        user_id,
        city,
        region,
        registration_date AS event_date,
        segment
    FROM users
)
""".strip()
    return """
WITH base AS (
    SELECT
        o.order_id,
        o.user_id,
        o.city,
        o.region,
        o.created_at AS event_date,
        o.product_id,
        o.product_name,
        o.category,
        o.channel,
        o.distance_km,
        o.revenue_rub,
        o.status,
        o.cancel_reason,
        u.segment
    FROM orders o
    LEFT JOIN users u ON u.user_id = o.user_id
)
""".strip()


def _period_clause(period: str) -> str:
    if period == 'today':
        return "date(base.event_date) = date('now')"
    if period == 'yesterday':
        return "date(base.event_date) = date('now','-1 day')"
    if period == 'this_week':
        return "date(base.event_date) >= date('now','weekday 1','-7 day')"
    if period == 'last_week':
        return "date(base.event_date) >= date('now','weekday 1','-14 day') AND date(base.event_date) < date('now','weekday 1','-7 day')"
    if period == 'last_7_days':
        return "date(base.event_date) >= date('now','-7 day')"
    if period == 'last_14_days':
        return "date(base.event_date) >= date('now','-14 day')"
    if period == 'this_month':
        return "strftime('%Y-%m', base.event_date) = strftime('%Y-%m','now')"
    if period == 'last_month':
        return "strftime('%Y-%m', base.event_date) = strftime('%Y-%m', date('now','start of month','-1 month'))"
    if period.startswith('last_') and period.endswith('_days'):
        n = int(period.split('_')[1])
        return f"date(base.event_date) >= date('now','-{n} day')"
    if period == 'last_30_days':
        return "date(base.event_date) >= date('now','-30 day')"
    return '1=1'


def _filters_clause(plan: dict) -> list[str]:
    filters = [_period_clause(plan.get('period', 'all_time'))]
    for field, value in (plan.get('filters') or {}).items():
        safe = str(value).replace("'", "''")
        if field in ('city','region','channel','category','product_name','status','segment'):
            filters.append(f"base.{field} = '{safe}'")
        elif field == 'cancel_reason':
            filters.append(f"base.cancel_reason = '{safe}'")
    return filters


def _build_compare_sql(plan: dict) -> str:
    metric_expr = METRIC_SQL.get(plan.get('metric') or 'orders_count', 'COUNT(*)')
    group_alias = None
    period = plan.get('period')
    if period in ('this_month', 'last_month'):
        case_expr = "CASE WHEN strftime('%Y-%m', base.event_date) = strftime('%Y-%m','now') THEN 'Текущий месяц' WHEN strftime('%Y-%m', base.event_date) = strftime('%Y-%m', date('now','start of month','-1 month')) THEN 'Прошлый месяц' END"
        where = "(strftime('%Y-%m', base.event_date) = strftime('%Y-%m','now') OR strftime('%Y-%m', base.event_date) = strftime('%Y-%m', date('now','start of month','-1 month')))"
    else:
        case_expr = "CASE WHEN date(base.event_date) >= date('now','-7 day') THEN 'Текущая неделя' WHEN date(base.event_date) >= date('now','-14 day') AND date(base.event_date) < date('now','-7 day') THEN 'Прошлая неделя' END"
        where = "date(base.event_date) >= date('now','-14 day')"
    return f"""
{_base_cte(plan)}
SELECT period, {metric_expr} AS value
FROM (
  SELECT {case_expr} AS period, base.*
  FROM base
  WHERE {where}
) base
WHERE period IS NOT NULL
GROUP BY period
ORDER BY CASE period WHEN 'Текущая неделя' THEN 1 WHEN 'Текущий месяц' THEN 1 ELSE 2 END
""".strip()


def _build_detail_sql(plan: dict) -> str:
    filters = ' AND '.join(_filters_clause(plan))
    limit = int(plan.get('limit') or 20)
    if plan['table'] == 'users':
        return f"""
{_base_cte(plan)}
SELECT base.user_id, base.city, base.region, date(base.event_date) AS registration_date, base.segment
FROM base
WHERE {filters}
ORDER BY date(base.event_date) DESC
LIMIT {limit}
""".strip()
    return f"""
{_base_cte(plan)}
SELECT base.order_id, datetime(base.event_date) AS created_at, base.city, base.product_name, base.category, base.channel, base.status, base.revenue_rub, base.distance_km, base.cancel_reason
FROM base
WHERE {filters}
ORDER BY datetime(base.event_date) DESC
LIMIT {limit}
""".strip()


def build_sql(plan: dict) -> str:
    if plan.get('compare'):
        return _build_compare_sql(plan)
    if plan.get('detail'):
        return _build_detail_sql(plan)

    filters = ' AND '.join(_filters_clause(plan))
    metric_key = plan.get('metric') or 'orders_count'
    metric_expr = METRIC_SQL.get(metric_key, 'COUNT(*)')
    group_by = plan.get('group_by')
    sort = 'ASC' if plan.get('sort') == 'asc' else 'DESC'
    limit = plan.get('limit')

    if group_by:
        dim_expr = DIM_SQL[group_by]
        alias = DISPLAY_NAMES[group_by]
        sql = f"""
{_base_cte(plan)}
SELECT {dim_expr} AS {alias}, {metric_expr} AS value
FROM base
WHERE {filters}
GROUP BY {alias}
ORDER BY value {sort}
""".strip()
        if limit:
            sql += f" LIMIT {int(limit)}"
        return sql

    return f"""
{_base_cte(plan)}
SELECT {metric_expr} AS value
FROM base
WHERE {filters}
""".strip()


def build_info_answer(plan: dict) -> dict:
    kind = plan.get('info_kind')
    if kind == 'capabilities':
        return {
            'title': 'Что умеет система',
            'description': 'Ниже — реальные сценарии, которые поддерживает V4.3 на этой базе.',
            'items': [
                'выручка, количество заказов, отмены, успешные заказы',
                'средний чек, средняя дистанция, пользователи, регистрации',
                'разрезы: город, регион, канал, категория, товар, статус, причина отмены, сегмент',
                'периоды: сегодня, вчера, эта неделя, прошлая неделя, месяц, последние N дней',
                'детальные запросы: последние N заказов в городе',
                'сравнение текущей и прошлой недели или месяца',
            ],
        }
    if kind == 'metrics':
        items = []
        for metric, label in KNOWLEDGE.get('metric_labels', {}).items():
            items.append({'table': metric, 'columns': [label]})
        return {'title': 'Доступные метрики', 'description': 'Это реальные метрики, которые понимает V4.3.', 'items': items}
    if kind == 'tables':
        tables = []
        for name, cols in SCHEMA['tables'].items():
            tables.append({'table': name, 'columns': [c['name'] for c in cols]})
        return {
            'title': 'Что есть в базе',
            'description': 'Ниже перечислены таблицы и их основные поля.',
            'items': tables,
        }
    values = SCHEMA['distinct'].get(kind, [])
    title_map = {
        'city': 'Доступные города',
        'region': 'Доступные регионы',
        'channel': 'Доступные каналы',
        'category': 'Доступные категории',
        'status': 'Доступные статусы',
        'cancel_reason': 'Причины отмен',
        'segment': 'Сегменты пользователей',
        'columns': 'Основные поля таблиц',
    }
    if kind == 'columns':
        items = []
        for name, cols in SCHEMA['tables'].items():
            items.append({'table': name, 'columns': [c['name'] for c in cols]})
        return {'title': title_map.get(kind, 'Справочник'), 'description': 'Поля по каждой таблице.', 'items': items}
    return {
        'title': title_map.get(kind, 'Справочник значений'),
        'description': 'Это справочная информация, которую понимает V4.',
        'items': values,
    }
