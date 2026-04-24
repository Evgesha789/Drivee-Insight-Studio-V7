from __future__ import annotations
import re
from difflib import SequenceMatcher, get_close_matches
from core.schema_loader import SCHEMA, KNOWLEDGE, CITY_CATALOG
from core.utils import normalize_text, squeeze_repeats, uniq_keep_order


OUT_OF_DOMAIN_KEYWORDS = [
    'погода', 'курс валют', 'новости', 'политик', 'здоров', 'рецепт', 'музыка',
    'фильм', 'игра', 'анекдот', 'настроение аналитиков', 'как дела', 'кто президент',
    'письмо', 'стих', 'переведи'
]

DOMAIN_KEYWORDS = [
    'заказ', 'поезд', 'выруч', 'доход', 'оборот', 'отмен', 'город', 'канал',
    'категор', 'товар', 'услуг', 'статус', 'пользоват', 'регистрац', 'чек',
    'дистанц', 'сравн', 'таблиц', 'поля', 'база', 'причин', 'сегмент'
]

DEMO_SAFE_QUESTIONS = {
    'покажи выручку по городам за последнюю неделю',
    'топ-5 городов по отменам за последнюю неделю',
    'сравни количество заказов за эту неделю и прошлую',
    'покажи средний чек по категориям за месяц',
    'покажи последние 10 заказов в москве',
    'покажи структуру заказов по каналам за последнюю неделю',
}

def _domain_guard(q: str):
    if any(x in q for x in OUT_OF_DOMAIN_KEYWORDS) and not any(x in q for x in DOMAIN_KEYWORDS):
        return {
            'mode': 'clarify',
            'original': q,
            'clarification_message': 'Этот вопрос вне текущего MVP-домена. Я не буду выдумывать ответ. Задайте вопрос про заказы, выручку, отмены, города, категории или каналы.',
            'clarification_options': [
                'Покажи выручку по городам за последнюю неделю',
                'Топ-5 городов по отменам за последнюю неделю',
                'Покажи последние 10 заказов в Москве'
            ],
            'confidence': 0.18,
            'confidence_label': 'Низкая',
            'support_level': 'guarded',
            'demo_safe': False,
            'explanation': ['Честный отказ: запрос не относится к данным MVP.'],
        }
    return None



APPROVED_RULE_PATTERNS = [
    {
        'name': 'weekly_revenue_by_city',
        'patterns': [r'выруч.*город.*последн.*недел', r'выруч.*город.*за неделю', r'покажи.*выруч.*по городам'],
        'plan': {'metric': 'revenue', 'group_by': 'city', 'period': 'last_7_days', 'filters': {}, 'limit': 20, 'sort': 'desc', 'compare': False, 'detail': False, 'table': 'orders'}
    },
    {
        'name': 'weekly_cancels_top_city',
        'patterns': [r'топ\-?\d*.*город.*отмен.*последн.*недел', r'отмен.*город.*последн.*недел', r'топ.*отмен.*по городам'],
        'plan': {'metric': 'canceled_orders', 'group_by': 'city', 'period': 'last_7_days', 'filters': {}, 'limit': 5, 'sort': 'desc', 'compare': False, 'detail': False, 'table': 'orders'}
    },
    {
        'name': 'compare_weeks_orders',
        'patterns': [r'сравн.*заказ.*эту неделю.*прошл', r'сравн.*количеств.*заказ.*недел'],
        'plan': {'metric': 'orders_count', 'group_by': None, 'period': 'this_week', 'filters': {}, 'limit': None, 'sort': 'desc', 'compare': True, 'detail': False, 'table': 'orders'}
    },
    {
        'name': 'avg_check_by_category',
        'patterns': [r'средн.*чек.*катег.*месяц', r'чек.*по катег.*за месяц'],
        'plan': {'metric': 'avg_check', 'group_by': 'category', 'period': 'last_30_days', 'filters': {'status': 'completed'}, 'limit': 20, 'sort': 'desc', 'compare': False, 'detail': False, 'table': 'orders'}
    },
    {
        'name': 'recent_orders_by_city',
        'patterns': [r'последн.*заказ.*в ', r'покажи.*последн.*заказ'],
        'dynamic': 'recent_orders_by_city'
    },
    {
        'name': 'channel_structure_week',
        'patterns': [r'структур.*заказ.*канал.*последн.*недел', r'заказ.*канал.*последн.*недел'],
        'plan': {'metric': 'orders_count', 'group_by': 'channel', 'period': 'last_7_days', 'filters': {}, 'limit': 20, 'sort': 'desc', 'compare': False, 'detail': False, 'table': 'orders'}
    },
]

def _approved_rule_match(question: str, q: str, city_result=None, filters=None, limit=None):
    for rule in APPROVED_RULE_PATTERNS:
        for pattern in rule['patterns']:
            if re.search(pattern, q):
                if rule.get('dynamic') == 'recent_orders_by_city':
                    if city_result and city_result.get('status') == 'ok':
                        lim = limit or 10
                        plan = {'metric': None, 'group_by': None, 'period': 'all_time', 'filters': {'city': city_result['entry']['display_city'], 'region': city_result['entry']['region']}, 'limit': lim, 'sort': 'desc', 'compare': False, 'detail': True, 'table': 'orders'}
                    else:
                        continue
                else:
                    plan = dict(rule['plan'])
                return {
                    'mode': 'query',
                    'original': question,
                    **plan,
                    'confidence': 0.97,
                    'confidence_label': 'Высокая',
                    'support_level': 'approved',
                    'demo_safe': True,
                    'approved_rule': rule['name'],
                    'explanation': [
                        'Сработал approved demo-сценарий.',
                        'План построен по заранее проверенному шаблону.',
                    ],
                }
    return None

VALUE_FIELDS = ['region', 'channel', 'category', 'product_name', 'status', 'cancel_reason', 'segment']
DATA_SIGNAL_WORDS = ['выруч', 'заказ', 'поезд', 'отмен', 'чек', 'дистанц', 'клиент', 'пользоват', 'регистрац', 'канал', 'категор', 'город', 'регион']
QUERY_VOCAB = [
    'покажи', 'показать', 'последние', 'последний', 'топ', 'первые', 'сколько', 'сравни', 'сравнение',
    'заказы', 'заказов', 'заказ', 'поездки', 'поездок', 'поездка', 'выручка', 'доход', 'оборот',
    'отмены', 'отмена', 'средний', 'чек', 'категории', 'категориям', 'категория', 'города', 'городам',
    'городе', 'город', 'каналы', 'каналам', 'канал', 'неделя', 'неделю', 'месяц', 'месяца', 'месяцу',
    'дней', 'дня', 'день', 'статусы', 'статус', 'причины', 'причина', 'сегмент', 'сегменты', 'структура',
    'какие', 'есть', 'база', 'базе', 'посмотри', 'таблицы', 'поля', 'колонки', 'пользователи',
    'регистрации', 'дистанция', 'расстояние', 'активные', 'последнюю', 'текущую', 'прошлую', 'график'
]
STOP_TAIL = {'за', 'по', 'с', 'и', 'на', 'от', 'до', 'кроме', 'где', 'когда', 'если', 'только', 'у', 'из'}
PREPOSITIONS = ('в', 'во', 'по', 'из', 'для', 'на')
MANUAL_CITY_ALIASES = {
    'питер': 'Санкт-Петербург', 'спб': 'Санкт-Петербург', 'санкт петер': 'Санкт-Петербург', 'петербург': 'Санкт-Петербург',
    'мск': 'Москва', 'москва': 'Москва', 'москве': 'Москва', 'екб': 'Екатеринбург',
    'белорецк': 'Белорецк', 'белорецке': 'Белорецк',
    'нижний новгород': 'Нижний Новгород', 'нижнем новгороде': 'Нижний Новгород', 'н новгород': 'Нижний Новгород',
}


def _value_maps():
    maps = {}
    for field in VALUE_FIELDS:
        vals = SCHEMA['distinct'].get(field, [])
        norm_map = {}
        for val in vals:
            norm = normalize_text(str(val))
            if norm:
                norm_map[norm] = val
                if '-' in norm:
                    norm_map[norm.replace('-', ' ')] = val
        maps[field] = norm_map
    return maps


def _prepositional_form(token: str) -> list[str]:
    token = normalize_text(token)
    forms = []
    if token.endswith('а') or token.endswith('я'):
        forms += [token[:-1] + 'е']
    elif token.endswith('ь'):
        forms += [token[:-1] + 'и', token[:-1] + 'е']
    elif token.endswith('ий'):
        forms += [token[:-2] + 'ем']
    elif token.endswith('ый') or token.endswith('ой'):
        forms += [token[:-2] + 'ом']
    elif token and token[-1] not in 'аеёиоуыэюя':
        forms += [token + 'е']
    return forms


def _city_aliases(base_city: str) -> set[str]:
    base = normalize_text(base_city).replace('-', ' ')
    aliases = {base, base.replace('  ', ' '), squeeze_repeats(base)}
    tokens = base.split()
    if len(tokens) == 1:
        aliases.update(_prepositional_form(tokens[0]))
    elif base == 'ростов на дону':
        aliases.add('ростове на дону')
    else:
        prep_tokens = []
        for t in tokens:
            forms = _prepositional_form(t)
            prep_tokens.append(forms[0] if forms else t)
        aliases.add(' '.join(prep_tokens))
    aliases |= {a.replace(' - ', '-').replace(' ', '-') for a in list(aliases) if ' ' in a and len(a.split()) <= 3}
    aliases |= {a.replace('-', ' ') for a in list(aliases) if '-' in a}
    return {a.strip() for a in aliases if a.strip()}


def _correct_typos(q: str) -> str:
    tokens = normalize_text(q).split()
    fixed = []
    for token in tokens:
        if len(token) < 4 or token.isdigit():
            fixed.append(token)
            continue
        if token in QUERY_VOCAB:
            fixed.append(token)
            continue
        sq = squeeze_repeats(token)
        if sq in QUERY_VOCAB:
            fixed.append(sq)
            continue
        close = get_close_matches(sq, QUERY_VOCAB, n=1, cutoff=0.83)
        fixed.append(close[0] if close else token)
    return ' '.join(fixed)


def _score(a: str, b: str) -> float:
    return SequenceMatcher(None, normalize_text(a), normalize_text(b)).ratio()


def _best_matches(candidate: str, aliases: list[str], limit: int = 6):
    cand = normalize_text(candidate)
    cand_sq = squeeze_repeats(candidate)
    scored = []
    for alias in aliases:
        sc = max(_score(cand, alias), _score(cand_sq, alias), _score(cand, squeeze_repeats(alias)))
        if sc >= 0.72:
            scored.append((sc, alias))
    scored.sort(reverse=True)
    return [alias for _, alias in scored[:limit]]


VALUE_MAPS = _value_maps()
CITY_BY_ALIAS: dict[str, list[dict]] = {}
for entry in CITY_CATALOG:
    for alias in _city_aliases(entry['city']) | _city_aliases(entry['display_city']):
        CITY_BY_ALIAS.setdefault(alias, []).append(entry)
for alias, target_city in MANUAL_CITY_ALIASES.items():
    for entry in CITY_CATALOG:
        if entry['display_city'] == target_city or entry['city'] == target_city:
            CITY_BY_ALIAS.setdefault(normalize_text(alias), []).append(entry)
ALL_CITY_ALIASES = sorted(set(CITY_BY_ALIAS.keys()), key=len, reverse=True)


def _detect_info_intent(q: str):
    for key, value in KNOWLEDGE['help_keywords'].items():
        if key in q:
            return value
    return None


def _has_data_signal(q: str) -> bool:
    return any(word in q for word in DATA_SIGNAL_WORDS)


def _detect_unsupported(q: str, info_intent: str | None) -> bool:
    if info_intent:
        return False
    if _has_data_signal(q):
        return False
    return any(key in q for key in KNOWLEDGE.get('unsupported_keywords', []))


def _extract_city_candidates(q: str) -> list[str]:
    candidates = []
    words = q.split()
    for i, word in enumerate(words):
        if word in PREPOSITIONS and i + 1 < len(words):
            chunk = []
            for nxt in words[i + 1:i + 6]:
                if nxt in STOP_TAIL or nxt.isdigit():
                    break
                chunk.append(nxt)
            if chunk:
                for j in range(1, min(4, len(chunk)) + 1):
                    candidates.append(' '.join(chunk[:j]))
    return uniq_keep_order([c for c in candidates if len(c) >= 2])


def _resolve_alias_to_entries(alias: str) -> list[dict]:
    entries = CITY_BY_ALIAS.get(alias, [])
    uniq = []
    seen = set()
    for item in entries:
        if item['display_city'] not in seen:
            uniq.append(item)
            seen.add(item['display_city'])
    return uniq


def _finalize_city(entries: list[dict], token: str, fuzzy=False):
    if not entries:
        return {'status': 'none'}
    if len(entries) == 1:
        return {'status': 'ok', 'entry': entries[0], 'matched_token': token, 'fuzzy': fuzzy}
    return {'status': 'ambiguous', 'token': token, 'options': [m['display_city'] for m in entries[:6]]}


def _find_city(q: str):
    for alias in ALL_CITY_ALIASES:
        if alias and re.search(r'(?<!\w)' + re.escape(alias) + r'(?!\w)', q):
            return _finalize_city(_resolve_alias_to_entries(alias), alias, fuzzy=False)
    candidates = _extract_city_candidates(q)
    suggestions = []
    for cand in candidates:
        sq = squeeze_repeats(cand)
        for probe in uniq_keep_order([normalize_text(cand), sq]):
            if probe in CITY_BY_ALIAS:
                return _finalize_city(_resolve_alias_to_entries(probe), cand, fuzzy=True)
        close = get_close_matches(sq, ALL_CITY_ALIASES, n=5, cutoff=0.74) or _best_matches(sq, ALL_CITY_ALIASES)
        if close:
            scored_aliases = sorted([(max(_score(sq, alias), _score(cand, alias)), alias) for alias in close], reverse=True)
            top_score, top_alias = scored_aliases[0]
            top_entries = _resolve_alias_to_entries(top_alias)
            second_score = scored_aliases[1][0] if len(scored_aliases) > 1 else 0.0
            if top_entries and len(top_entries) == 1 and top_score >= 0.82 and (top_score - second_score) >= 0.05:
                return _finalize_city(top_entries[:1], cand, fuzzy=True)
            seen = set()
            for _, alias in scored_aliases:
                for item in _resolve_alias_to_entries(alias):
                    if item['display_city'] not in seen:
                        seen.add(item['display_city'])
                        suggestions.append(item['display_city'])
    if suggestions:
        return {'status': 'unknown_suggest', 'token': candidates[0] if candidates else '', 'options': uniq_keep_order(suggestions)[:6]}
    return {'status': 'none'}


def _find_values(q: str):
    found = {}
    city_result = _find_city(q)
    if city_result['status'] == 'ok':
        found['city'] = city_result['entry']['display_city']
        found['region'] = city_result['entry']['region']
    for field, mapping in VALUE_MAPS.items():
        for norm, original in mapping.items():
            if norm and norm in q:
                found[field] = original
                break
    for key, status in KNOWLEDGE.get('status_keywords', {}).items():
        if key in q:
            found['status'] = status
    return found, city_result


def _detect_period(q: str):
    detail_limit_phrase = bool(re.search(r'последн\w*\s+\d+\s+(заказ|поезд|строк|запис)', q))
    if 'сегодня' in q: return 'today'
    if 'вчера' in q: return 'yesterday'
    if 'эта недел' in q or 'текущая недел' in q: return 'this_week'
    if 'прошлая недел' in q: return 'last_week'
    if not detail_limit_phrase and 'за неделю' in q or 'последнюю неделю' in q or 'последняя недел' in q: return 'last_7_days'
    if 'две недел' in q or '14 дней' in q: return 'last_14_days'
    if 'месяц' in q and ('этот' in q or 'текущ' in q): return 'this_month'
    if 'прошлый месяц' in q: return 'last_month'
    if not detail_limit_phrase and ('за 30 дней' in q or 'за последние 30 дней' in q or ('последн' in q and '30' in q and 'дн' in q)): return 'last_30_days'
    if 'за месяц' in q or 'последний месяц' in q: return 'last_30_days'
    m = re.search(r'за\s+(\d+)\s+дн', q)
    if m: return f'last_{int(m.group(1))}_days'
    return 'all_time'


def _detect_limit(q: str):
    for pattern in (r'топ\s*[- ]?(\d+)', r'первые\s+(\d+)', r'последние\s+(\d+)'):
        m = re.search(pattern, q)
        if m:
            return int(m.group(1))
    return None


def _detect_sort(q: str):
    if 'миним' in q or 'меньше всего' in q or 'наименьш' in q:
        return 'asc'
    if 'максим' in q or 'больше всего' in q or 'топ' in q or 'самые' in q:
        return 'desc'
    return 'desc'


def _detect_metric(q: str, info_intent: str | None, detail: bool):
    found = []
    for key, metric in KNOWLEDGE['metric_keywords'].items():
        if key in q:
            found.append(metric)
    if 'средн' in q and 'дистанц' in q:
        found = [m for m in found if m != 'avg_check'] + ['avg_distance']
    if info_intent or detail:
        return None, found
    if 'продаж' in q and not found:
        return 'ambiguous_sales', []
    if not found:
        if ('сколько' in q or 'количество' in q or 'число' in q) and ('заказ' in q or 'поезд' in q):
            return 'orders_count', []
        if ('сколько' in q or 'количество' in q) and ('пользовател' in q or 'клиент' in q):
            return 'users_count', []
        return None, []
    uniq = []
    for item in found:
        if item not in uniq:
            uniq.append(item)
    return uniq[0], uniq


def _detect_group(q: str, info_intent: str | None):
    if info_intent:
        return None
    for key, group in KNOWLEDGE['group_keywords'].items():
        if key in q:
            return group
    if 'городов' in q or ('топ' in q and 'город' in q): return 'city'
    if 'регионов' in q or ('топ' in q and 'регион' in q): return 'region'
    if 'категорий' in q or ('топ' in q and 'категор' in q): return 'category'
    if 'каналов' in q or ('топ' in q and 'канал' in q) or 'структур' in q and 'канал' in q: return 'channel'
    if 'причин' in q: return 'cancel_reason'
    if 'статусов' in q: return 'status'
    return None


def _detect_detail(q: str):
    return any(key in q for key in KNOWLEDGE['detail_keywords'])


def _detect_compare(q: str):
    return 'сравн' in q or 'по сравнению' in q or 'против' in q


def _detect_table(metric: str | None, group_by: str | None, q: str):
    if metric in ('users_count', 'registrations') or group_by == 'segment':
        return 'users'
    if 'пользовател' in q and metric == 'orders_count' and not group_by:
        return 'users'
    return 'orders'


def _approved_scenario(plan: dict) -> str | None:
    if plan.get('detail') and plan.get('filters', {}).get('city') and plan.get('limit'):
        return 'detail_city_orders'
    if plan.get('metric') == 'revenue' and plan.get('group_by') == 'city' and plan.get('period') == 'last_7_days':
        return 'weekly_revenue_by_city'
    if plan.get('metric') == 'canceled_orders' and plan.get('group_by') == 'city' and plan.get('period') == 'last_7_days':
        return 'weekly_cancels_top_city'
    if plan.get('compare') and plan.get('metric') in ('orders_count', 'revenue', 'canceled_orders', 'avg_check'):
        return 'compare_periods'
    if plan.get('metric') == 'avg_check' and plan.get('group_by') == 'category':
        return 'avg_check_by_category'
    if plan.get('metric') == 'orders_count' and plan.get('group_by') == 'channel':
        return 'orders_by_channel'
    return None


def _clarify_city(question: str, city_result: dict):
    if city_result['status'] == 'ambiguous':
        return {
            'mode': 'clarify', 'original': question,
            'clarification_message': 'Найдено несколько городов с таким названием. Уточните регион.',
            'clarification_options': [question + ' — ' + option for option in city_result.get('options', [])],
            'confidence': 0.32, 'confidence_label': 'Низкая',
            'explanation': ['Название города неоднозначно.'],
        }
    if city_result['status'] == 'unknown_suggest':
        return {
            'mode': 'clarify', 'original': question,
            'clarification_message': 'Город не найден точно. Возможно, вы имели в виду один из вариантов ниже.',
            'clarification_options': [question + ' — ' + option for option in city_result.get('options', [])],
            'confidence': 0.28, 'confidence_label': 'Низкая',
            'explanation': ['Город распознан с ошибкой или опечаткой; показаны похожие варианты.'],
        }
    return None


def _clarify_low_signal(question: str, explanation: list[str]):
    return {
        'mode': 'clarify', 'original': question,
        'clarification_message': 'Чтобы не придумывать ответ, мне нужно чуть больше конкретики. Выберите безопасный рабочий сценарий или уточните метрику.',
        'clarification_options': KNOWLEDGE.get('safe_clarify_suggestions', []),
        'confidence': 0.22, 'confidence_label': 'Низкая',
        'explanation': explanation + ['Запрос слишком общий, поэтому система запросила уточнение вместо недостоверного ответа.'],
    }


def plan_question(question: str) -> dict:
    q_original = normalize_text(question)
    guarded_plan = _domain_guard(q_original)
    if guarded_plan:
        guarded_plan['original'] = question
        return guarded_plan
    q = _correct_typos(q_original)
    explanation = []
    confidence = 0.58
    if q != q_original:
        explanation.append(f'Исправлены опечатки: «{q_original}» → «{q}».')
        confidence += 0.03

    info_intent = _detect_info_intent(q)
    if info_intent:
        return {'mode': 'info', 'original': question, 'info_kind': info_intent, 'confidence': 0.95, 'confidence_label': 'Высокая', 'explanation': ['Распознан вопрос о схеме/справочниках данных.'], 'support_level': 'approved'}

    if _detect_unsupported(q, info_intent):
        return {
            'mode': 'clarify', 'original': question,
            'clarification_message': 'Этот вопрос выходит за рамки текущих данных MVP. Я умею работать с метриками заказов, выручкой, отменами, пользователями, периодами и городами.',
            'clarification_options': KNOWLEDGE.get('safe_clarify_suggestions', []),
            'confidence': 0.18, 'confidence_label': 'Низкая',
            'explanation': explanation + ['Обнаружена тема вне поддерживаемого домена MVP, поэтому ответ не был сгенерирован.'],
            'support_level': 'guarded'
        }

    detail = _detect_detail(q)
    metric, metric_candidates = _detect_metric(q, info_intent, detail)
    group_by = _detect_group(q, info_intent)
    compare = _detect_compare(q)
    period = _detect_period(q)
    limit = _detect_limit(q)
    sort = _detect_sort(q)
    filters, city_result = _find_values(q)

    approved_plan = _approved_rule_match(question, q, city_result=city_result, filters=filters, limit=limit)
    if approved_plan:
        if q != q_original:
            approved_plan['explanation'].insert(0, f'Исправлены опечатки: «{q_original}» → «{q}».')
        return approved_plan

    city_clarify = _clarify_city(question, city_result)
    if city_clarify:
        city_clarify['explanation'] = explanation + city_clarify.get('explanation', [])
        city_clarify['support_level'] = 'guarded'
        return city_clarify

    if metric == 'ambiguous_sales':
        return {
            'mode': 'clarify', 'original': question,
            'clarification_message': 'Под «продажами» можно понимать выручку или количество заказов. Что именно показать?',
            'clarification_options': [question + ' по выручке', question + ' по количеству заказов'],
            'confidence': 0.33, 'confidence_label': 'Низкая',
            'explanation': explanation + ['Найдена неоднозначная формулировка «продажи».'],
            'support_level': 'guarded'
        }

    if compare and not metric:
        return {
            'mode': 'clarify', 'original': question,
            'clarification_message': 'Для сравнения периодов мне нужна конкретная метрика. Что сравнить: выручку, количество заказов, отмены или средний чек?',
            'clarification_options': [
                'Сравни количество заказов за эту неделю и прошлую',
                'Сравни выручку за эту неделю и прошлую',
                'Сравни средний чек за эту неделю и прошлую'
            ],
            'confidence': 0.31, 'confidence_label': 'Низкая',
            'explanation': explanation + ['Распознан сравнительный вопрос без явной метрики.'],
            'support_level': 'guarded'
        }

    if len(metric_candidates) > 1 and not detail:
        return {
            'mode': 'clarify', 'original': question,
            'clarification_message': 'В вопросе сразу несколько метрик. Лучше уточнить, что нужно посчитать в первую очередь.',
            'clarification_options': [question + ' — только выручка', question + ' — только количество заказов'],
            'confidence': 0.36, 'confidence_label': 'Низкая',
            'explanation': explanation + ['Найдено несколько возможных метрик.'],
            'support_level': 'guarded'
        }

    if not detail and not metric and not group_by and not filters and not compare:
        return _clarify_low_signal(question, explanation)

    if detail:
        explanation.append('Распознан детальный запрос со списком строк, а не только агрегат.')
        confidence += 0.08
    if metric:
        explanation.append(f'Найдена метрика: {metric}')
        confidence += 0.10
    if group_by:
        explanation.append(f'Найдена группировка: {group_by}')
        confidence += 0.08
    if period != 'all_time':
        explanation.append(f'Найден период: {period}')
        confidence += 0.08
    if filters:
        shown = []
        for k, v in filters.items():
            if k == 'region' and 'city' in filters:
                continue
            shown.append(f'{k}={v}')
        if shown:
            explanation.append('Найдены фильтры: ' + ', '.join(shown))
            confidence += 0.06
        if city_result.get('fuzzy'):
            explanation.append(f'Город найден с учётом опечатки/алиаса: {filters.get("city")}')
            confidence += 0.02
    if compare:
        explanation.append('Распознан сравнительный сценарий.')
        confidence += 0.06
    if limit:
        explanation.append(f'Найден лимит: {limit}')
        confidence += 0.04

    table = _detect_table(metric, group_by, q)
    if table == 'users':
        confidence += 0.05
    if detail and not limit:
        limit = 20
    elif not limit and group_by:
        limit = 20

    plan = {
        'mode': 'query', 'original': question, 'metric': metric, 'group_by': group_by, 'period': period,
        'filters': filters, 'limit': limit, 'sort': sort, 'compare': compare, 'detail': detail,
        'table': table, 'confidence': round(max(0.0, min(confidence, 0.97)), 2),
        'explanation': explanation,
    }
    score = plan['confidence']
    plan['confidence_label'] = 'Высокая' if score >= 0.82 else ('Средняя' if score >= 0.58 else 'Низкая')
    plan['approved_scenario'] = _approved_scenario(plan)
    plan['support_level'] = 'approved' if plan['approved_scenario'] else 'flex'
    if plan['approved_scenario']:
        plan['explanation'].append('Запрос попадает в один из demo-safe сценариев MVP.')
    return plan
