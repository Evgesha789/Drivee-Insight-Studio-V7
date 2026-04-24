FORBIDDEN = ['drop', 'delete', 'update', 'insert', 'alter', 'truncate', 'pragma', 'attach', 'detach', '--', '/*', '*/']
ALLOWED_TABLES = ['orders', 'users', 'products', 'cities', 'base']
DISCOURAGED_PATTERNS = ['select *', 'cross join', 'union select']
MAX_LENGTH = 3200
SAFE_ROW_LIMIT = 200


def normalize_sql(sql: str) -> str:
    return ' '.join((sql or '').replace('\n', ' ').split())


def ensure_safe_limit(sql: str, plan: dict | None = None) -> str:
    s = normalize_sql(sql)
    if ' limit ' in s.lower():
        return s
    if (plan or {}).get('detail'):
        return s + f' LIMIT {SAFE_ROW_LIMIT}'
    if ' group by ' in s.lower():
        return s + f' LIMIT {SAFE_ROW_LIMIT}'
    return s


def validate_sql(sql: str):
    if not sql:
        return False, 'Пустой SQL-запрос.'
    s = normalize_sql(sql).lower().strip()
    if len(s) > MAX_LENGTH:
        return False, 'SQL слишком длинный для V3. Сузьте запрос.'
    if ';' in s:
        return False, 'Разрешён только один SELECT-запрос без точки с запятой.'
    if not s.startswith('with') and not s.startswith('select'):
        return False, 'Разрешены только SELECT-запросы и CTE.'
    for word in FORBIDDEN:
        if word in s:
            return False, f'Guardrails заблокировали опасный элемент: {word}'
    for pattern in DISCOURAGED_PATTERNS:
        if pattern in s:
            return False, f'Guardrails заблокировали тяжёлый паттерн: {pattern}'
    if ' from ' not in s:
        return False, 'SQL не содержит FROM.'
    if not any(tbl in s for tbl in ALLOWED_TABLES):
        return False, 'SQL обращается к недопустимым таблицам.'
    return True, 'OK'
