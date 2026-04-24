from flask import Flask, render_template, request, jsonify, Response
from core.ai_planner import plan_question
from core.sql_builder import build_sql, build_info_answer
from core.guardrails import validate_sql, normalize_sql, ensure_safe_limit
from core.query_executor import run_query, rows_to_csv, rows_to_xlsx_bytes
from core.chart_builder import choose_chart
from core.insight_builder import build_insight
from core.report_service import save_report, list_reports, add_history_item, list_history

app = Flask(__name__)

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/ask', methods=['POST'])
def api_ask():
    payload = request.get_json(force=True) or {}
    question = (payload.get('question') or '').strip()
    if not question:
        return jsonify({'ok': False, 'error': 'Введите вопрос обычным языком.'}), 400

    plan = plan_question(question)

    if plan.get('mode') == 'clarify':
        return jsonify({
            'ok': False,
            'mode': 'clarify',
            'plan': plan,
            'clarification_message': plan.get('clarification_message'),
            'clarification_options': plan.get('clarification_options', []),
        })

    if plan.get('mode') == 'info':
        info = build_info_answer(plan)
        add_history_item({'question': question, 'mode': 'info', 'summary': info.get('title', '')})
        return jsonify({'ok': True, 'mode': 'info', 'question': question, 'plan': plan, 'info': info})

    sql = build_sql(plan)
    sql = ensure_safe_limit(normalize_sql(sql), plan)
    valid, message = validate_sql(sql)
    if not valid:
        return jsonify({'ok': False, 'mode': 'guardrail', 'error': message, 'plan': plan, 'sql': sql}), 400

    try:
        columns, rows = run_query(sql)
    except Exception as exc:
        return jsonify({'ok': False, 'mode': 'execution_error', 'error': f'Не удалось выполнить запрос: {exc}', 'plan': plan, 'sql': sql}), 400

    chart = choose_chart(plan, columns, rows)
    insight = build_insight(plan, columns, rows, chart)
    add_history_item({
        'question': question,
        'mode': 'query',
        'sql': sql,
        'rows_count': len(rows),
        'confidence': plan.get('confidence_label', 'Средняя'),
    })
    return jsonify({
        'ok': True,
        'mode': 'query',
        'question': question,
        'plan': plan,
        'sql': sql,
        'columns': columns,
        'rows': rows,
        'chart': chart,
        'insight': insight,
    })

@app.route('/api/save_report', methods=['POST'])
def api_save_report():
    payload = request.get_json(force=True) or {}
    save_report({
        'name': (payload.get('name') or '').strip() or 'Новый отчёт',
        'question': payload.get('question', ''),
        'sql': payload.get('sql', ''),
        'plan': payload.get('plan', {}),
        'chart': payload.get('chart', {}),
        'schedule': payload.get('schedule', ''),
    })
    return jsonify({'ok': True})

@app.route('/api/reports')
def api_reports():
    return jsonify({'ok': True, 'reports': list_reports()})

@app.route('/api/history')
def api_history():
    return jsonify({'ok': True, 'history': list_history()})

@app.route('/api/export_csv', methods=['POST'])
def api_export_csv():
    payload = request.get_json(force=True) or {}
    sql = payload.get('sql', '')
    if not sql:
        return jsonify({'ok': False, 'error': 'Нет SQL для экспорта.'}), 400
    valid, message = validate_sql(sql)
    if not valid:
        return jsonify({'ok': False, 'error': message}), 400
    columns, rows = run_query(sql)
    csv_text = rows_to_csv(columns, rows, delimiter=';', excel_sep_hint=True)
    csv_bytes = csv_text.encode('utf-8-sig')
    return Response(csv_bytes, mimetype='text/csv; charset=utf-8', headers={'Content-Disposition': 'attachment; filename=drivee_report.csv'})

@app.route('/api/export_xlsx', methods=['POST'])
def api_export_xlsx():
    payload = request.get_json(force=True) or {}
    sql = payload.get('sql', '')
    if not sql:
        return jsonify({'ok': False, 'error': 'Нет SQL для экспорта.'}), 400
    valid, message = validate_sql(sql)
    if not valid:
        return jsonify({'ok': False, 'error': message}), 400
    columns, rows = run_query(sql)
    data = rows_to_xlsx_bytes(columns, rows)
    return Response(data, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', headers={'Content-Disposition': 'attachment; filename=drivee_report.xlsx'})


@app.route('/api/demo_scenarios')
def api_demo_scenarios():
    from pathlib import Path
    import json
    cfg_path = Path(__file__).resolve().parent / 'core' / 'defense_config.json'
    cfg = json.loads(cfg_path.read_text(encoding='utf-8'))
    return jsonify({'ok': True, 'version': cfg.get('version'), 'items': cfg.get('approved_demo_questions', [])})

@app.route('/api/criteria')
def api_criteria():
    from pathlib import Path
    import json
    cfg_path = Path(__file__).resolve().parent / 'core' / 'defense_config.json'
    cfg = json.loads(cfg_path.read_text(encoding='utf-8'))
    return jsonify({'ok': True, 'items': cfg.get('criteria_map', [])})



@app.route('/api/demo_checklist')
def api_demo_checklist():
    items = [
        'Открыть V7 и проверить /api/health',
        'Показать approved demo-запрос',
        'Показать explainability-карточки',
        'Показать SQL preview',
        'Показать график и таблицу',
        'Сохранить отчёт',
        'Экспортировать в Excel',
    ]
    return jsonify({'ok': True, 'items': items})

@app.route('/api/health')
def api_health():
    return jsonify({'ok': True, 'version': 'v7-criteria-ultra', 'status': 'ready'})

if __name__ == '__main__':
    app.run(debug=True)
