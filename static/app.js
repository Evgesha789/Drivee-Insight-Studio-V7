const questionEl = document.getElementById('question');
const askBtn = document.getElementById('askBtn');
const clearBtn = document.getElementById('clearBtn');
const saveBtn = document.getElementById('saveBtn');
const csvBtn = document.getElementById('csvBtn');
const xlsxBtn = document.getElementById('xlsxBtn');
const explainGrid = document.getElementById('explainGrid');
const traceList = document.getElementById('traceList');
const sqlBox = document.getElementById('sqlBox');
const resultTable = document.getElementById('resultTable');
const chartSurface = document.getElementById('chartSurface');
const kpiStrip = document.getElementById('kpiStrip');
const kpiBox = document.getElementById('kpiBox');
const rowsInfo = document.getElementById('rowsInfo');
const reportsList = document.getElementById('reportsList');
const historyList = document.getElementById('historyList');
const confidenceBadge = document.getElementById('confidenceBadge');
const supportBadge = document.getElementById('supportBadge');
const criteriaList = document.getElementById('criteriaList');
const statusChip = document.getElementById('statusChip');
const clarifyBox = document.getElementById('clarifyBox');
const infoPanel = document.getElementById('infoPanel');
const insightPanel = document.getElementById('insightPanel');
const demoChecklist = document.getElementById('demoChecklist');

let lastState = null;

document.querySelectorAll('.template-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    questionEl.value = btn.dataset.fill;
    askBtn.click();
  });
});

askBtn.addEventListener('click', askQuestion);
clearBtn.addEventListener('click', clearScreen);
saveBtn.addEventListener('click', saveReport);
csvBtn.addEventListener('click', () => exportFile('/api/export_csv', 'csv'));
xlsxBtn.addEventListener('click', () => exportFile('/api/export_xlsx', 'xlsx'));

async function askQuestion() {
  const question = questionEl.value.trim();
  if (!question) return;
  statusChip.textContent = 'Анализирую запрос…';
  clearTransient();

  const res = await fetch('/api/ask', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({question})
  });
  const data = await res.json();

  if (!res.ok) {
    if (data.mode === 'clarify') {
      statusChip.textContent = 'Нужно уточнение';
      renderPlan(data.plan);
      showClarification(data);
      return;
    }
    statusChip.textContent = 'Ошибка';
    sqlBox.textContent = data.sql || data.error || 'Ошибка запроса';
    rowsInfo.textContent = 'Ошибка';
    return;
  }

  if (data.mode === 'info') {
    statusChip.textContent = 'Справка';
    renderPlan(data.plan);
    renderInfo(data.info);
    lastState = null;
    saveBtn.disabled = true;
    csvBtn.disabled = true;
    xlsxBtn.disabled = true;
    await refreshLists();
    return;
  }

  statusChip.textContent = 'Результат готов';
  renderPlan(data.plan);
  sqlBox.textContent = data.sql;
  drawResult(data);
  renderInsight(data.insight);
  infoPanel.classList.add('hidden');
  lastState = data;
  saveBtn.disabled = false;
  csvBtn.disabled = false;
  xlsxBtn.disabled = false;
  await refreshLists();
}

function clearTransient() {
  clarifyBox.classList.add('hidden');
  clarifyBox.innerHTML = '';
  infoPanel.classList.add('hidden');
  infoPanel.innerHTML = '';
  if (insightPanel) { insightPanel.classList.add('hidden'); insightPanel.innerHTML = ''; }
  kpiStrip.classList.add('hidden');
  kpiStrip.innerHTML = '';
  kpiBox.classList.add('hidden');
  kpiBox.innerHTML = '';
}

function clearScreen() {
  questionEl.value = '';
  statusChip.textContent = 'Готова к запросу';
  explainGrid.innerHTML = '';
  traceList.innerHTML = '<li>Ожидаю запрос.</li>';
  sqlBox.textContent = 'Ожидаю запрос…';
  resultTable.innerHTML = '';
  chartSurface.innerHTML = '<div class="empty-chart">Пока нет визуализации — задай запрос.</div>';
  rowsInfo.textContent = 'Нет данных';
  if (supportBadge) { supportBadge.textContent = 'Demo-safe: ожидание'; supportBadge.className = 'support-badge'; }
  confidenceBadge.textContent = 'Средняя уверенность';
  confidenceBadge.className = 'confidence medium';
  saveBtn.disabled = true;
  csvBtn.disabled = true;
  xlsxBtn.disabled = true;
  lastState = null;
  clearTransient();
}

function renderPlan(plan) {
  explainGrid.innerHTML = [
    card('Режим', labelize(plan.mode || 'query')),
    card('Метрика', labelize(plan.metric || '—')),
    card('Группировка', labelize(plan.group_by || 'без группировки')),
    card('Период', labelize(plan.period || 'all_time')),
    card('Фильтры', renderFilters(plan.filters || {})),
    card('Источник', labelize(plan.table || (plan.info_kind ? 'справка' : '—'))),
    card('Лимит', plan.limit || 'без лимита'),
    card('Сравнение', plan.compare ? 'да' : 'нет'),
    card('Support level', labelize(plan.support_level || 'flex'))
  ].join('');

  renderSupport(plan);

  const confidence = Number(plan.confidence || 0);
  confidenceBadge.textContent = `${plan.confidence_label || 'Средняя'} уверенность · ${confidence.toFixed(2)}`;
  confidenceBadge.className = 'confidence ' + (confidence >= 0.82 ? 'high' : (confidence >= 0.58 ? 'medium' : 'low'));

  const trace = plan.explanation || [];
  traceList.innerHTML = trace.length ? trace.map(x => `<li>${escapeHtml(x)}</li>`).join('') : '<li>Ожидаю запрос.</li>';
}

function renderFilters(filters) {
  const entries = Object.entries(filters || {});
  if (!entries.length) return 'нет';
  return entries.map(([k, v]) => `${labelize(k)}=${v}`).join(', ');
}

function showClarification(data) {
  clarifyBox.classList.remove('hidden');
  clarifyBox.innerHTML = `
    <h4>Нужно уточнение</h4>
    <div>${escapeHtml(data.clarification_message || 'Система не уверена в трактовке запроса.')}</div>
    <div class="clarify-actions">
      ${(data.clarification_options || []).map(option => `<button type="button" data-clarify="${escapeAttr(option)}">${escapeHtml(option)}</button>`).join('')}
    </div>
  `;
  for (const btn of clarifyBox.querySelectorAll('[data-clarify]')) {
    btn.addEventListener('click', () => {
      questionEl.value = btn.dataset.clarify;
      askBtn.click();
    });
  }
}

function renderInfo(info) {
  rowsInfo.textContent = 'Справка';
  sqlBox.textContent = 'SQL не нужен — это справочный ответ по схеме данных.';
  resultTable.innerHTML = '';
  chartSurface.innerHTML = '<div class="empty-chart">Для справочного ответа график не нужен.</div>';
  kpiBox.classList.add('hidden');
  infoPanel.classList.remove('hidden');
  if (insightPanel) { insightPanel.classList.add('hidden'); insightPanel.innerHTML = ''; }

  let html = `<div class="info-title">${escapeHtml(info.title || 'Справка')}</div>`;
  if (info.description) html += `<div class="info-copy">${escapeHtml(info.description)}</div>`;

  if (Array.isArray(info.items)) {
    if (info.items.length && typeof info.items[0] === 'object') {
      html += '<div class="info-list">';
      for (const item of info.items) {
        html += `<div class="info-card"><strong>${escapeHtml(item.table || 'Элемент')}</strong><div>${escapeHtml((item.columns || []).join(', '))}</div></div>`;
      }
      html += '</div>';
    } else {
      html += `<div class="chip-wrap">${info.items.map(v => `<span class="chip">${escapeHtml(String(v))}</span>`).join('')}</div>`;
    }
  }
  infoPanel.innerHTML = html;
}

function drawResult(data) {
  rowsInfo.textContent = `Строк: ${data.rows.length} · Колонок: ${data.columns.length}`;
  drawTable(data.columns, data.rows);
  drawSummaryKpis(data.columns, data.rows, data.chart);
  drawChart(data.chart);
}

function drawTable(columns, rows) {
  if (!columns.length) {
    resultTable.innerHTML = '';
    return;
  }
  let html = '<thead><tr><th class="row-index">#</th>' + columns.map(c => `<th>${escapeHtml(labelize(c))}</th>`).join('') + '</tr></thead>';
  html += '<tbody>' + rows.map((r, idx) => '<tr>' + `<td class="row-index">${idx + 1}</td>` + r.map((v, i) => `<td class="${cellClass(columns[i], v)}">${renderCell(columns[i], v)}</td>`).join('') + '</tr>').join('') + '</tbody>';
  resultTable.innerHTML = html;
}


function drawSummaryKpis(columns, rows, chart) {
  if (!rows || !rows.length) {
    kpiStrip.classList.add('hidden');
    kpiStrip.innerHTML = '';
    return;
  }
  const cards = [];
  cards.push(miniKpi('Строк в ответе', rows.length));
  if (chart && chart.values && chart.values.length) {
    const vals = chart.values.map(Number).filter(v => Number.isFinite(v));
    if (vals.length) {
      const total = vals.reduce((a,b) => a+b, 0);
      const max = Math.max(...vals);
      cards.push(miniKpi('Сумма по графику', formatNumber(total)));
      cards.push(miniKpi('Максимум', formatNumber(max)));
    }
  } else if (rows[0].length === 1) {
    cards.push(miniKpi('Значение', renderPlain(rows[0][0])));
  } else {
    cards.push(miniKpi('Первая колонка', labelize(columns[0])));
    cards.push(miniKpi('Вторая колонка', labelize(columns[1] || '—')));
  }
  kpiStrip.classList.remove('hidden');
  kpiStrip.innerHTML = cards.slice(0,3).join('');
}

function miniKpi(label, value) {
  return `<div class="kpi-mini"><div class="k-label">${escapeHtml(String(label))}</div><div class="k-value">${escapeHtml(String(value))}</div></div>`;
}

function renderPlain(value) {
  if (typeof value === 'number' || /^-?\d+(\.\d+)?$/.test(String(value))) return formatNumber(value);
  return String(value ?? '—');
}

function drawChart(chart) {
  chartSurface.innerHTML = '';
  kpiBox.classList.add('hidden');
  if (!chart || chart.type === 'empty') {
    chartSurface.innerHTML = '<div class="empty-chart fade-in">Нет данных для визуализации.</div>'; 
    return;
  }
  if (chart.type === 'table_only') {
    chartSurface.innerHTML = '<div class="empty-chart fade-in">Для детального списка основной упор сделан на таблицу.</div>'; 
    return;
  }
  if (chart.type === 'kpi') {
    kpiBox.classList.remove('hidden');
    kpiBox.innerHTML = `<div class="kpi-value">${formatNumber(chart.values[0])}</div><div class="kpi-label">${escapeHtml(labelize(chart.labels[0]))}</div>`;
    chartSurface.innerHTML = '<div class="empty-chart fade-in">KPI показан отдельной карточкой выше.</div>'; 
    return;
  }
  if (chart.type === 'bar') {
    chartSurface.innerHTML = verticalBarChart(chart.labels, chart.values);
  } else if (chart.type === 'hbar') {
    chartSurface.innerHTML = horizontalBarChart(chart.labels, chart.values);
  } else if (chart.type === 'line') {
    chartSurface.innerHTML = lineChart(chart.labels, chart.values, false);
  } else if (chart.type === 'area') {
    chartSurface.innerHTML = lineChart(chart.labels, chart.values, true);
  } else if (chart.type === 'donut') {
    chartSurface.innerHTML = donutChart(chart.labels, chart.values);
  }
}

function verticalBarChart(labels, values) {
  const max = Math.max(...values, 1);
  const cols = labels.map((label, i) => {
    const pct = Math.max(4, (values[i] / max) * 100);
    return `
      <div class="vbar-col">
        <div class="vbar-value">${formatNumber(values[i])}</div>
        <div class="vbar-stick"><div class="vbar-fill" style="height:${pct}%"></div></div>
        <div class="vbar-label">${escapeHtml(shorten(label, 14))}</div>
      </div>`;
  }).join('');
  return `<div class="vbars fade-in">${cols}</div>`;
}

function horizontalBarChart(labels, values) {
  const max = Math.max(...values, 1);
  const bars = labels.map((label, i) => {
    const pct = Math.max(4, (values[i] / max) * 100);
    return `<div class="bar-card"><div class="bar-meta"><span>${escapeHtml(label)}</span><strong>${formatNumber(values[i])}</strong></div><div class="bar-track"><div class="bar-fill" style="width:${pct}%"></div></div></div>`;
  }).join('');
  return `<div class="hbar-chart fade-in">${bars}</div>`;
}

function lineChart(labels, values, area = false) {
  const width = 820, height = 320, pad = 34;
  const max = Math.max(...values, 1);
  const step = labels.length > 1 ? (width - pad * 2) / (labels.length - 1) : 0;
  const points = labels.map((_, i) => {
    const x = pad + i * step;
    const y = height - pad - (values[i] / max) * (height - pad * 2);
    return [x, y];
  });
  const poly = points.map(p => p.join(',')).join(' ');
  const areaPoly = `${pad},${height - pad} ${poly} ${pad + (labels.length - 1) * step},${height - pad}`;
  const circles = points.map((p, i) => `<circle cx="${p[0]}" cy="${p[1]}" r="4"></circle><text x="${p[0]}" y="${height - 8}" text-anchor="middle">${escapeHtml(shorten(labels[i], 10))}</text>`).join('');
  return `<svg viewBox="0 0 ${width} ${height}" class="${area ? 'area-svg' : 'line-svg'} fade-in">${area ? `<polygon points="${areaPoly}"></polygon>` : ''}<polyline points="${poly}" fill="none"></polyline>${circles}</svg>`;
}

function donutChart(labels, values) {
  const total = values.reduce((a, b) => a + b, 0) || 1;
  const radius = 70;
  const circumference = 2 * Math.PI * radius;
  const colors = ['#7aa2ff', '#9e7cff', '#34d0b4', '#ffb84f', '#ff7d7d', '#8be9fd'];
  let offset = 0;
  const segs = values.map((v, i) => {
    const frac = v / total;
    const dash = `${frac * circumference} ${circumference}`;
    const seg = `<circle r="${radius}" cx="110" cy="110" fill="transparent" stroke="${colors[i % colors.length]}" stroke-width="22" stroke-dasharray="${dash}" stroke-dashoffset="${-offset}" transform="rotate(-90 110 110)"></circle>`;
    offset += frac * circumference;
    return seg;
  }).join('');
  const legend = labels.map((l, i) => `<div class="legend-item"><span class="legend-dot" style="background:${colors[i % colors.length]}"></span>${escapeHtml(l)} — ${formatNumber(values[i])}</div>`).join('');
  return `<div class="donut-wrap fade-in"><svg viewBox="0 0 220 220" class="donut-svg">${segs}<circle r="48" cx="110" cy="110" fill="#0d1730"></circle><text x="110" y="106" text-anchor="middle">${formatNumber(total)}</text><text x="110" y="124" text-anchor="middle">всего</text></svg><div class="legend">${legend}</div></div>`;
}

async function saveReport() {
  if (!lastState) return;
  const name = prompt('Название отчёта', lastState.question || 'Новый отчёт');
  if (name === null) return;
  const schedule = prompt('Расписание (необязательно)', 'Каждый понедельник 09:00') || '';
  await fetch('/api/save_report', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      name,
      question: lastState.question,
      sql: lastState.sql,
      plan: lastState.plan,
      chart: lastState.chart,
      schedule
    })
  });
  statusChip.textContent = 'Отчёт сохранён';
  await refreshLists();
}

async function exportFile(url, kind) {
  if (!lastState) return;
  const res = await fetch(url, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({sql: lastState.sql})
  });
  if (!res.ok) return;
  const blob = await res.blob();
  const href = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = href;
  a.download = kind === 'xlsx' ? 'drivee_report.xlsx' : 'drivee_report.csv';
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(href);
}

async function refreshLists() {
  const [reportsRes, historyRes] = await Promise.all([fetch('/api/reports'), fetch('/api/history')]);
  const reports = await reportsRes.json();
  const history = await historyRes.json();
  renderReports(reports.reports || []);
  renderHistory(history.history || []);
}

function renderReports(items) {
  if (!items.length) {
    reportsList.innerHTML = '<div class="empty-state">Сохранённых отчётов пока нет.</div>';
    return;
  }
  reportsList.innerHTML = items.map(item => `
    <div class="report-item" data-question="${escapeAttr(item.question || '')}">
      <div class="report-name">${escapeHtml(item.name || 'Отчёт')}</div>
      <div class="report-question">${escapeHtml(item.question || '')}</div>
      <div class="report-time">${escapeHtml(item.schedule || 'Без расписания')} · ${escapeHtml(item.created_at || '')}</div>
    </div>
  `).join('');
  reportsList.querySelectorAll('.report-item').forEach(el => {
    el.addEventListener('click', () => {
      questionEl.value = el.dataset.question;
      askBtn.click();
    });
  });
}

function renderHistory(items) {
  if (!items.length) {
    historyList.innerHTML = '<div class="empty-state">История запросов пока пуста.</div>';
    return;
  }
  historyList.innerHTML = items.map(item => `
    <div class="history-item" data-question="${escapeAttr(item.question || '')}">
      <div class="history-q">${escapeHtml(item.question || '')}</div>
      <div class="history-meta">${escapeHtml(item.mode || 'query')} · ${escapeHtml(item.created_at || '')}</div>
    </div>
  `).join('');
  historyList.querySelectorAll('.history-item').forEach(el => {
    el.addEventListener('click', () => {
      questionEl.value = el.dataset.question;
      askBtn.click();
    });
  });
}

function renderCell(column, value) {
  if (value === null || value === undefined) return '—';
  if (column === 'status') {
    const cls = String(value) === 'completed' ? 'completed' : (String(value) === 'canceled' ? 'canceled' : '');
    return `<span class="status-pill ${cls}">${escapeHtml(String(value))}</span>`;
  }
  if (typeof value === 'number' || /^-?\d+(\.\d+)?$/.test(String(value))) {
    return escapeHtml(formatNumber(value));
  }
  return escapeHtml(String(value));
}

function cellClass(column, value) {
  if (column === 'status') return 'status-cell';
  if (typeof value === 'number' || /^-?\d+(\.\d+)?$/.test(String(value))) return 'num-cell';
  return '';
}

function card(label, value) {
  return `<div class="explain-card"><div class="explain-label">${escapeHtml(label)}</div><div class="explain-value">${escapeHtml(String(value))}</div></div>`;
}

function labelize(value) {
  const map = {
    query: 'запрос', info: 'справка', approved: 'demo-safe', flex: 'гибкий', guarded: 'осторожный', city: 'город', region: 'регион', channel: 'канал', category: 'категория',
    product_name: 'товар', cancel_reason: 'причина отмены', status: 'статус', segment: 'сегмент', date: 'дата', week: 'неделя', month: 'месяц',
    orders_count: 'количество заказов', revenue: 'выручка', canceled_orders: 'отмены', completed_orders: 'успешные заказы', avg_check: 'средний чек',
    avg_distance: 'средняя дистанция', active_users: 'активные пользователи', users_count: 'пользователи', registrations: 'регистрации',
    all_time: 'за всё время', this_week: 'эта неделя', last_week: 'прошлая неделя', last_7_days: 'последние 7 дней', last_14_days: 'последние 14 дней', last_30_days: 'последние 30 дней',
    orders: 'orders', users: 'users'
  };
  return map[value] || String(value);
}

function shorten(value, max) {
  const str = String(value);
  return str.length > max ? str.slice(0, max - 1) + '…' : str;
}

function escapeHtml(value) {
  return String(value)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function escapeAttr(value) {
  return escapeHtml(value).replaceAll('`', '&#96;');
}

function formatNumber(value) {
  const num = Number(value);
  if (!Number.isFinite(num)) return String(value);
  return new Intl.NumberFormat('ru-RU', {maximumFractionDigits: 2}).format(num);
}


function renderSupport(plan) {
  if (!supportBadge) return;
  const level = plan.support_level || (plan.demo_safe ? 'approved' : 'flex');
  const labels = {approved: 'Approved demo', flex: 'Flex query', guarded: 'Guarded'};
  supportBadge.textContent = labels[level] || 'Flex query';
  supportBadge.className = 'support-badge ' + level;
}

async function refreshCriteria() {
  if (!criteriaList) return;
  try {
    const res = await fetch('/api/criteria');
    const data = await res.json();
    const items = data.items || [];
    criteriaList.innerHTML = items.map(x => `
      <div class="criteria-item">
        <strong>${escapeHtml(x.criterion)}</strong>
        <span>${escapeHtml(x.how)}</span>
      </div>
    `).join('');
  } catch (e) {
    criteriaList.innerHTML = '<div class="empty-state">Критерии недоступны.</div>';
  }
}



function renderInsight(insight) {
  if (!insightPanel) return;
  if (!insight || (!insight.summary && !(insight.bullets || []).length)) {
    insightPanel.classList.add('hidden');
    insightPanel.innerHTML = '';
    return;
  }
  insightPanel.classList.remove('hidden');
  insightPanel.innerHTML = `
    <div class="insight-title">${escapeHtml(insight.title || 'Краткий вывод')}</div>
    <div class="insight-summary">${escapeHtml(insight.summary || '')}</div>
    <ul class="insight-bullets">${(insight.bullets || []).map(x => `<li>${escapeHtml(x)}</li>`).join('')}</ul>
  `;
}

async function refreshChecklist() {
  if (!demoChecklist) return;
  try {
    const res = await fetch('/api/demo_checklist');
    const data = await res.json();
    demoChecklist.innerHTML = (data.items || []).map(x => `<div class="criteria-item"><strong>Шаг</strong><span>${escapeHtml(x)}</span></div>`).join('');
  } catch (e) {
    demoChecklist.innerHTML = '<div class="empty-state">Чеклист недоступен.</div>';
  }
}

refreshLists();
refreshCriteria();
refreshChecklist();
clearScreen();
