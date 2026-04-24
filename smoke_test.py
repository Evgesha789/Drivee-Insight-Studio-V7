from core.ai_planner import plan_question
from core.sql_builder import build_sql
from core.guardrails import validate_sql, ensure_safe_limit, normalize_sql
from core.query_executor import run_query

TESTS = [
    'Покажи выручку по городам за последнюю неделю',
    'Топ-5 городов по отменам за последнюю неделю',
    'Сравни количество заказов за эту неделю и прошлую',
    'Покажи средний чек по категориям за месяц',
    'Покажи последние 10 заказов в Москве',
    'Покажи структуру заказов по каналам за последнюю неделю',
    'Как настроение у аналитиков',
]

for q in TESTS:
    plan = plan_question(q)
    print()
    print('Q:', q)
    print('MODE:', plan['mode'])
    print('SUPPORT:', plan.get('support_level'))
    if plan['mode'] == 'query':
        sql = ensure_safe_limit(normalize_sql(build_sql(plan)), plan)
        ok, msg = validate_sql(sql)
        print('SQL VALID:', ok, msg)
        cols, rows = run_query(sql)
        print('ROWS:', len(rows), 'FIRST_COLS:', cols[:4])
    else:
        print(plan.get('clarification_message') or plan.get('info_kind'))
print()
print('Smoke test done.')
