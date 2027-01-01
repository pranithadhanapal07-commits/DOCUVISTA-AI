/* =========================================================
   DOCUVISTA AI — Interactive SaaS Frontend Application
   ========================================================= */

(() => {
  'use strict';

  const state = {
    user: null,
    capabilities: null,
    view: 'dashboard',
    documents: [],
    selectedDocId: null,
    selectedDocDetail: null,
    intelTab: 'summary',
    ruleFilter: 'ALL',
    riskFilter: 'ALL',
    compareResult: null,
    decisionBrief: null,
    libFilters: { q: '', category: 'All', status: 'All', sort: 'created_desc' },
    activityQuery: '',
  };

  const VIEW_META = {
    dashboard: { title: 'Dashboard', sub: 'Overview of your document intelligence workspace' },
    library: { title: 'Document Library', sub: 'Search, filter, preview, download, and manage uploaded files' },
    upload: { title: 'Upload Documents', sub: 'Add PDF, DOCX, TXT, Markdown, CSV, or image documents' },
    intelligence: { title: 'Document Intelligence', sub: 'Summaries, plain-language explanations, entities, translations & checklists' },
    ruletrace: { title: 'RuleTrace Evidence', sub: 'Verify every extracted claim against exact source quotes and page numbers' },
    chat: { title: 'AI Document Chat', sub: 'Ask questions strictly grounded in your uploaded document' },
    risks: { title: 'Risk Inspector', sub: 'Automated flags for obligations, contradictions, and missing details' },
    compare: { title: 'Compare Documents', sub: 'Side-by-side diff for changed terms, dates, amounts, and conflicts' },
    decision: { title: 'Decision Assistant', sub: 'Structured 6-part decision brief without deciding on your behalf' },
    activity: { title: 'Activity Timeline', sub: 'Searchable audit history of uploads, analyses, chats, and comparisons' },
    profile: { title: 'My Profile', sub: 'Manage your account identity, role, language, and password' },
    settings: { title: 'Settings & Privacy', sub: 'Inspect AI engine status, database mode, and export your data' },
  };

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  function esc(val) {
    return String(val ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function formatBytes(bytes) {
    const n = Number(bytes || 0);
    if (n < 1024) return `${n} B`;
    if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
    return `${(n / (1024 * 1024)).toFixed(2)} MB`;
  }

  function formatDate(iso) {
    if (!iso) return '—';
    try {
      const d = new Date(iso);
      return d.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
    } catch {
      return String(iso);
    }
  }

  function renderSimpleMarkdown(text) {
    const safe = esc(text || '');
    return safe
      .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
      .replace(/\*([^*]+)\*/g, '<em>$1</em>')
      .replace(/^- (.+)$/gm, '• $1')
      .replace(/\n/g, '<br>');
  }

  function toast(message, kind = 'info') {
    const wrap = $('#toast-container');
    const el = document.createElement('div');
    el.className = `toast ${kind}`;
    const icon = kind === 'success' ? '✓' : kind === 'error' ? '!' : kind === 'warn' ? '⚠' : 'ℹ';
    el.innerHTML = `<strong>${icon}</strong><span>${esc(message)}</span>`;
    wrap.appendChild(el);
    setTimeout(() => {
      el.style.opacity = '0';
      el.style.transition = 'opacity .25s ease';
      setTimeout(() => el.remove(), 260);
    }, 3800);
  }

  async function api(url, opts = {}) {
    const init = { credentials: 'same-origin', ...opts };
    if (init.body && typeof init.body === 'object' && !(init.body instanceof FormData)) {
      init.headers = { 'Content-Type': 'application/json', ...(init.headers || {}) };
      init.body = JSON.stringify(init.body);
    }
    const res = await fetch(url, init);
    const contentType = res.headers.get('content-type') || '';
    const data = contentType.includes('application/json') ? await res.json() : await res.text();
    if (!res.ok) {
      const errMsg = (data && typeof data === 'object' && data.error) ? data.error : `Request failed (${res.status})`;
      const err = new Error(errMsg);
      err.status = res.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  // Modal helpers
  function openModal({ title, bodyHtml, footerHtml = '' }) {
    $('#modal-title').textContent = title;
    $('#modal-body').innerHTML = bodyHtml;
    $('#modal-footer').innerHTML = footerHtml;
    $('#modal-backdrop').classList.remove('hidden');
  }
  function closeModal() {
    $('#modal-backdrop').classList.add('hidden');
    $('#modal-body').innerHTML = '';
    $('#modal-footer').innerHTML = '';
  }

  function showSourceHighlightModal(docDetail, pageNum, quote) {
    const pages = (docDetail && docDetail.pages) || [];
    const page = pages.find((p) => Number(p.page_number) === Number(pageNum)) || pages[0];
    if (!page) {
      toast('Source page text is not available.', 'warn');
      return;
    }
    const rawText = page.text || '';
    const escapedText = esc(rawText);
    let highlighted = escapedText;
    const cleanQuote = String(quote || '').trim();
    if (cleanQuote && cleanQuote.length >= 6 && !cleanQuote.startsWith('Not specified')) {
      // If contradiction quotes two clauses joined by "vs.", try highlighting the first quoted segment
      let target = cleanQuote;
      const m = cleanQuote.match(/"([^"]{8,})"/);
      if (m) target = m[1];
      const targetEsc = esc(target);
      const idx = escapedText.toLowerCase().indexOf(targetEsc.toLowerCase());
      if (idx !== -1) {
        highlighted =
          escapedText.slice(0, idx) +
          `<mark class="highlight-mark">${escapedText.slice(idx, idx + targetEsc.length)}</mark>` +
          escapedText.slice(idx + targetEsc.length);
      }
    }
    openModal({
      title: `Source Inspector — ${docDetail.document.file_name} (Page ${page.page_number})`,
      bodyHtml: `
        <p class="muted" style="margin-bottom:10px;">Verified verbatim text from Page ${esc(page.page_number)} of your uploaded document.</p>
        <div class="page-viewer-text">${highlighted}</div>
      `,
      footerHtml: `<button class="btn btn-secondary" id="modal-done-btn">Close</button>`,
    });
    $('#modal-done-btn')?.addEventListener('click', closeModal);
    const mark = $('#modal-body .highlight-mark');
    if (mark) mark.scrollIntoView({ block: 'center', behavior: 'smooth' });
  }

  // Screen switching
  function showScreen(screen) {
    $('#boot-loader').classList.add('hidden');
    $('#landing-view').classList.toggle('hidden', screen !== 'landing');
    $('#auth-view').classList.toggle('hidden', screen !== 'auth');
    $('#app-view').classList.toggle('hidden', screen !== 'app');
  }

  function openAuthTab(tab) {
    $('#auth-alert').classList.add('hidden');
    $$('.auth-tab').forEach((b) => b.classList.toggle('active', b.dataset.authTab === tab));
    $('#login-form').classList.toggle('hidden', tab !== 'login');
    $('#signup-form').classList.toggle('hidden', tab !== 'signup');
    $('#forgot-panel').classList.toggle('hidden', tab !== 'forgot');
  }

  function showAuthAlert(msg, kind = 'error') {
    const el = $('#auth-alert');
    el.className = `alert alert-${kind}`;
    el.textContent = msg;
    el.classList.remove('hidden');
  }

  function updateUserChrome() {
    if (!state.user) return;
    $('#sidebar-user-name').textContent = state.user.full_name || state.user.email;
    $('#sidebar-user-role').textContent = state.user.role_type || 'Member';
    $('#user-avatar').textContent = (state.user.full_name || state.user.email || 'U').trim().charAt(0).toUpperCase();
    const badge = $('#engine-badge');
    if (state.capabilities) {
      const live = state.capabilities.gemini_configured;
      badge.textContent = live ? '✦ Gemini Live' : '● Local Evidence Engine';
      badge.className = `badge ${live ? 'badge-lavender' : 'badge-sky'}`;
      badge.title = state.capabilities.ai_label;
    }
  }

  function closeMobileSidebar() {
    $('#sidebar').classList.remove('open');
    $('#sidebar-overlay').classList.add('hidden');
  }

  async function refreshDocumentsList() {
    const q = new URLSearchParams(state.libFilters).toString();
    const res = await api(`/api/documents?${q}`);
    state.documents = res.documents || [];
    if (state.selectedDocId && !state.documents.some((d) => d.id === state.selectedDocId)) {
      state.selectedDocId = state.documents[0]?.id || null;
      state.selectedDocDetail = null;
    }
    if (!state.selectedDocId && state.documents.length) {
      state.selectedDocId = state.documents[0].id;
    }
    return state.documents;
  }

  async function ensureSelectedDocDetail(language = null) {
    if (!state.documents.length) {
      await refreshDocumentsList();
    }
    if (!state.selectedDocId) return null;
    const url = language
      ? `/api/documents/${encodeURIComponent(state.selectedDocId)}?language=${encodeURIComponent(language)}`
      : `/api/documents/${encodeURIComponent(state.selectedDocId)}`;
    const detail = await api(url);
    state.selectedDocDetail = detail;
    return detail;
  }

  async function navigate(view, opts = {}) {
    if (opts.docId) {
      state.selectedDocId = opts.docId;
      state.selectedDocDetail = null;
    }
    if (opts.intelTab) state.intelTab = opts.intelTab;
    state.view = VIEW_META[view] ? view : 'dashboard';
    closeMobileSidebar();

    $$('.nav-item').forEach((btn) => btn.classList.toggle('active', btn.dataset.nav === state.view));
    $('#page-title').textContent = VIEW_META[state.view].title;
    $('#page-subtitle').textContent = VIEW_META[state.view].sub;

    const root = $('#workspace-content');
    root.innerHTML = `<div style="display:flex;align-items:center;gap:12px;padding:40px 0;color:var(--navy-500);"><span class="spinner spinner-sm"></span> Loading ${esc(VIEW_META[state.view].title)}…</div>`;

    try {
      switch (state.view) {
        case 'dashboard': await renderDashboard(root); break;
        case 'library': await renderLibrary(root); break;
        case 'upload': renderUpload(root); break;
        case 'intelligence': await renderIntelligence(root); break;
        case 'ruletrace': await renderRuleTrace(root); break;
        case 'chat': await renderChat(root); break;
        case 'risks': await renderRisks(root); break;
        case 'compare': await renderCompare(root); break;
        case 'decision': await renderDecision(root); break;
        case 'activity': await renderActivity(root); break;
        case 'profile': renderProfile(root); break;
        case 'settings': await renderSettings(root); break;
      }
      root.scrollTop = 0;
      window.scrollTo({ top: 0 });
    } catch (err) {
      if (err.status === 401) {
        state.user = null;
        showScreen('auth');
        showAuthAlert('Your session expired. Please sign in again.');
        return;
      }
      root.innerHTML = `<div class="alert alert-error"><strong>Could not load view:</strong> ${esc(err.message)}</div>`;
    }
  }

  function renderDocPickerBar(currentDocId, extraHtml = '') {
    if (!state.documents.length) return '';
    const options = state.documents
      .map((d) => `<option value="${esc(d.id)}" ${d.id === currentDocId ? 'selected' : ''}>${esc(d.file_name)} (${esc(d.category)})</option>`)
      .join('');
    return `
      <div class="card" style="padding:14px 18px;margin-bottom:16px;display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between;">
        <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;flex:1;min-width:240px;">
          <label for="global-doc-select" style="font-size:13px;font-weight:700;color:var(--navy-800);">Active Document:</label>
          <select id="global-doc-select" class="input-inline" style="max-width:360px;">${options}</select>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">${extraHtml}</div>
      </div>`;
  }

  function bindGlobalDocPicker(onChange) {
    $('#global-doc-select')?.addEventListener('change', async (e) => {
      state.selectedDocId = e.target.value;
      state.selectedDocDetail = null;
      state.decisionBrief = null;
      await onChange();
    });
  }

  function renderEmptyDocsCard(title, message) {
    return `
      <div class="empty-state">
        <div class="es-icon">📂</div>
        <h3>${esc(title)}</h3>
        <p>${esc(message)}</p>
        <div style="display:flex;gap:10px;justify-content:center;flex-wrap:wrap;">
          <button class="btn btn-primary" data-goto="upload">Upload a Document</button>
          <button class="btn btn-secondary" id="seed-samples-btn">Load 3 Sample Documents</button>
        </div>
      </div>`;
  }

  function bindEmptyDocActions() {
    $$('[data-goto]').forEach((b) => b.addEventListener('click', () => navigate(b.dataset.goto)));
    $('#seed-samples-btn')?.addEventListener('click', async () => {
      try {
        const res = await api('/api/documents/seed-samples', { method: 'POST' });
        toast(res.message || 'Sample documents loaded.', 'success');
        await refreshDocumentsList();
        navigate(state.view);
      } catch (err) {
        toast(err.message, 'error');
      }
    });
  }

  // =========================================================
  // CHARTS (Pure crisp SVG — zero external charting library needed)
  // =========================================================
  function buildDonutSvg(items) {
    const total = items.reduce((a, b) => a + b.count, 0);
    if (!total) return `<p class="muted" style="text-align:center;padding:30px 0;">Upload documents to see category distribution.</p>`;
    const palette = ['#0ea5e9', '#8b5cf6', '#38bdf8', '#6366f1', '#14b8a6', '#f59e0b', '#ec4899'];
    const r = 46;
    const c = 2 * Math.PI * r;
    let offset = 0;
    const slices = items.map((it, i) => {
      const frac = it.count / total;
      const dash = frac * c;
      const color = palette[i % palette.length];
      const svg = `<circle cx="64" cy="64" r="${r}" fill="none" stroke="${color}" stroke-width="18" stroke-dasharray="${dash} ${c}" stroke-dashoffset="${-offset}" transform="rotate(-90 64 64)"/>`;
      offset += dash;
      return svg;
    }).join('');
    const legend = items.slice(0, 5).map((it, i) => `
      <div style="display:flex;align-items:center;justify-content:space-between;font-size:12.5px;margin-bottom:5px;gap:8px;">
        <span style="display:flex;align-items:center;gap:6px;"><span style="width:9px;height:9px;border-radius:3px;background:${palette[i % palette.length]};display:inline-block;"></span>${esc(it.category)}</span>
        <strong>${it.count}</strong>
      </div>`).join('');
    return `
      <div style="display:flex;align-items:center;gap:16px;flex-wrap:wrap;">
        <svg viewBox="0 0 128 128" width="124" height="124" aria-label="Documents by category">
          <circle cx="64" cy="64" r="${r}" fill="none" stroke="#eaf2ff" stroke-width="18"/>
          ${slices}
          <text x="64" y="61" text-anchor="middle" font-size="19" font-weight="800" fill="#0b1936">${total}</text>
          <text x="64" y="76" text-anchor="middle" font-size="9.5" fill="#5c7298">DOCS</text>
        </svg>
        <div style="flex:1;min-width:130px;">${legend}</div>
      </div>`;
  }

  function buildActivityBarsSvg(series) {
    if (!series || !series.length) {
      return `<p class="muted" style="text-align:center;padding:30px 0;">Activity will appear as you process documents and ask questions.</p>`;
    }
    const max = Math.max(1, ...series.map((s) => s.count));
    const W = 280;
    const H = 120;
    const slot = W / Math.max(series.length, 1);
    const barW = Math.min(24, Math.max(10, slot - 8));
    const bars = series.map((s, i) => {
      const h = Math.max(6, Math.round((s.count / max) * 86));
      const x = i * slot + (slot - barW) / 2;
      const y = 96 - h;
      const lbl = String(s.day).slice(5);
      return `<g>
        <rect x="${x.toFixed(1)}" y="${y}" width="${barW.toFixed(1)}" height="${h}" rx="5" fill="url(#barGrad)"/>
        <text x="${(x + barW / 2).toFixed(1)}" y="112" text-anchor="middle" font-size="8.5" fill="#5c7298">${esc(lbl)}</text>
        <title>${esc(s.day)}: ${s.count} action(s)</title>
      </g>`;
    }).join('');
    return `
      <svg viewBox="0 0 ${W} ${H}" width="100%" height="128" aria-label="Processing activity chart">
        <defs><linearGradient id="barGrad" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#0ea5e9"/><stop offset="100%" stop-color="#8b5cf6"/></linearGradient></defs>
        <line x1="0" y1="96" x2="${W}" y2="96" stroke="#dbe7f6"/>
        ${bars}
      </svg>`;
  }

  // =========================================================
  // VIEW: DASHBOARD
  // =========================================================
  async function renderDashboard(root) {
    const data = await api('/api/dashboard');
    state.user = data.user;
    state.capabilities = data.capabilities;
    updateUserChrome();

    const s = data.stats;
    const rb = s.risk_breakdown || { high: 0, medium: 0, low: 0 };
    const totalRisks = Math.max(1, rb.high + rb.medium + rb.low);
    const recent = data.recent_documents || [];

    const dlHtml = (s.upcoming_deadlines || []).length
      ? s.upcoming_deadlines.map((d) => `
          <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;padding:10px 0;border-bottom:1px solid var(--border-soft);">
            <div>
              <strong style="font-size:13.5px;color:var(--navy-950);">${esc(d.date_text)} · ${esc(d.label)}</strong>
              <div style="font-size:12px;color:var(--navy-500);">${esc(d.file_name)} (Page ${esc(d.page_number)})</div>
            </div>
            <button class="badge ${d.urgency === 'urgent' ? 'badge-rose' : d.urgency === 'recurring' ? 'badge-lavender' : 'badge-sky'}" style="border:none;cursor:pointer;" data-open-doc="${esc(d.document_id)}">${esc(d.urgency)}</button>
          </div>`).join('')
      : `<p class="muted">No deadlines extracted yet.</p>`;

    const alertHtml = (s.high_alerts || []).length
      ? s.high_alerts.map((a) => `
          <div style="padding:10px 12px;border-radius:10px;background:var(--rose-bg);border:1px solid var(--rose-bd);margin-bottom:8px;">
            <div style="display:flex;justify-content:space-between;gap:8px;align-items:center;">
              <strong style="font-size:13px;color:#881337;">${esc(a.title)}</strong>
              <button class="link-btn" style="color:var(--rose-tx);" data-risk-doc="${esc(a.document_id)}">Inspect →</button>
            </div>
            <div style="font-size:12px;color:#9f1239;margin-top:3px;">${esc(a.file_name)} · Page ${esc(a.page_number || 1)}</div>
          </div>`).join('')
      : `<p class="muted">No high-priority alerts flagged.</p>`;

    const recentRows = recent.map((d) => `
      <tr>
        <td><strong style="cursor:pointer;color:var(--sky-700);" data-open-doc="${esc(d.id)}">${esc(d.file_name)}</strong></td>
        <td><span class="badge badge-navy">${esc(d.category)}</span></td>
        <td>${esc(d.page_count)}p · ${esc(d.word_count)}w</td>
        <td>${d.risk_high_count > 0 ? `<span class="badge badge-rose">${d.risk_high_count} High</span>` : `<span class="badge badge-emerald">Clear</span>`}</td>
        <td><span class="badge badge-sky">${esc(d.status)}</span></td>
      </tr>`).join('');

    root.innerHTML = `
      <div class="welcome-banner">
        <div>
          <h2>Welcome back, ${esc((state.user.full_name || '').split(' ')[0] || 'there')} ✨</h2>
          <p>Analyze documents, verify clauses with RuleTrace, catch contradictions, and make evidence-backed decisions.</p>
        </div>
        <div class="banner-actions">
          ${s.total_documents === 0 ? `<button class="btn btn-secondary" id="dash-seed-btn">Load Sample Docs</button>` : ''}
          <button class="btn btn-primary" data-goto="upload">＋ Upload Document</button>
        </div>
      </div>

      <div class="kpi-grid">
        <div class="kpi-card">
          <div class="kpi-top"><span class="kpi-label">Documents Processed</span><span>📄</span></div>
          <div class="kpi-value">${s.total_documents}</div>
          <div class="kpi-sub">${s.total_pages} page(s) · ${s.total_words.toLocaleString()} words</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-top"><span class="kpi-label">RuleTrace Evidence</span><span>🔗</span></div>
          <div class="kpi-value">${s.evidence_count}</div>
          <div class="kpi-sub">Source-pinned citations verified</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-top"><span class="kpi-label">High-Priority Flags</span><span>🛡️</span></div>
          <div class="kpi-value" style="color:${rb.high ? 'var(--rose-tx)' : 'var(--emerald-tx)'};">${rb.high}</div>
          <div class="kpi-sub">${rb.medium} medium · ${rb.low} low informational</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-top"><span class="kpi-label">Checklist Progress</span><span>✅</span></div>
          <div class="kpi-value">${s.checklist_done}/${s.checklist_total}</div>
          <div class="kpi-sub">${s.chat_questions} chat Q&amp;As · ${s.comparisons_count} comparisons</div>
        </div>
      </div>

      <div class="charts-grid">
        <div class="card">
          <div class="card-title-row"><h3>Documents by Category</h3><span class="badge badge-sky">Live</span></div>
          ${buildDonutSvg(s.categories || [])}
        </div>
        <div class="card">
          <div class="card-title-row"><h3>Processing Activity</h3><span class="badge badge-lavender">Recent</span></div>
          ${buildActivityBarsSvg(s.activity_series || [])}
        </div>
        <div class="card">
          <div class="card-title-row"><h3>Risk Flag Breakdown</h3><span class="badge badge-navy">Informational</span></div>
          <div style="padding-top:10px;">
            <div class="bar-row"><span class="bar-label" style="color:var(--rose-tx);">HIGH</span><div class="bar-track"><div class="bar-fill" style="width:${(rb.high/totalRisks)*100}%;background:#e11d48;"></div></div><span class="bar-count">${rb.high}</span></div>
            <div class="bar-row"><span class="bar-label" style="color:var(--amber-tx);">MEDIUM</span><div class="bar-track"><div class="bar-fill" style="width:${(rb.medium/totalRisks)*100}%;background:#f59e0b;"></div></div><span class="bar-count">${rb.medium}</span></div>
            <div class="bar-row"><span class="bar-label" style="color:var(--sky-700);">LOW</span><div class="bar-track"><div class="bar-fill" style="width:${(rb.low/totalRisks)*100}%;background:#0ea5e9;"></div></div><span class="bar-count">${rb.low}</span></div>
            <p class="muted" style="font-size:12px;margin-top:12px;">Flags identify clauses worth reviewing — not definitive legal conclusions.</p>
          </div>
        </div>
      </div>

      <div class="dash-grid">
        <div class="card">
          <div class="card-title-row"><h3>Upcoming &amp; Key Deadlines</h3><button class="link-btn" data-goto="intelligence">View details →</button></div>
          ${dlHtml}
        </div>
        <div class="card">
          <div class="card-title-row"><h3>High-Priority Alerts</h3><button class="link-btn" data-goto="risks">Risk Inspector →</button></div>
          ${alertHtml}
        </div>
      </div>

      <div class="dash-grid">
        <div class="card">
          <div class="card-title-row"><h3>Recent Documents</h3><button class="link-btn" data-goto="library">Open library →</button></div>
          ${recent.length ? `<div class="table-wrap"><table><thead><tr><th>Document</th><th>Category</th><th>Size</th><th>Flags</th><th>Status</th></tr></thead><tbody>${recentRows}</tbody></table></div>` : renderEmptyDocsCard('No documents yet', 'Upload your first PDF, DOCX, TXT, or image file — or load 3 sample docs to explore every AI tool immediately.')}
        </div>
        <div class="card">
          <div class="card-title-row"><h3>Quick AI Tools</h3></div>
          <div class="shortcuts-grid">
            <button class="shortcut-btn" data-goto="intelligence"><strong>🧠 Intelligence</strong><span>Summary &amp; Tamil/Hindi</span></button>
            <button class="shortcut-btn" data-goto="ruletrace"><strong>🔗 RuleTrace</strong><span>Verify source quotes</span></button>
            <button class="shortcut-btn" data-goto="chat"><strong>💬 AI Chat</strong><span>Ask cited questions</span></button>
            <button class="shortcut-btn" data-goto="risks"><strong>🛡️ Risk Inspector</strong><span>Spot contradictions</span></button>
            <button class="shortcut-btn" data-goto="compare"><strong>⚖️ Compare</strong><span>Side-by-side diff</span></button>
            <button class="shortcut-btn" data-goto="decision"><strong>🧭 Decision Brief</strong><span>Structured next steps</span></button>
          </div>
        </div>
      </div>
    `;

    $$('[data-goto]', root).forEach((b) => b.addEventListener('click', () => navigate(b.dataset.goto)));
    $$('[data-open-doc]', root).forEach((b) => b.addEventListener('click', () => navigate('intelligence', { docId: b.dataset.openDoc })));
    $$('[data-risk-doc]', root).forEach((b) => b.addEventListener('click', () => navigate('risks', { docId: b.dataset.riskDoc })));
    $('#dash-seed-btn')?.addEventListener('click', async () => {
      const res = await api('/api/documents/seed-samples', { method: 'POST' });
      toast(res.message, 'success');
      await refreshDocumentsList();
      renderDashboard(root);
    });
    bindEmptyDocActions();
  }

  // =========================================================
  // VIEW: UPLOAD
  // =========================================================
  function renderUpload(root) {
    const langs = (state.capabilities?.supported_languages || [{ name: 'English', native: 'English' }])
      .map((l) => `<option value="${esc(l.name)}" ${l.name === (state.user?.preferred_language || 'English') ? 'selected' : ''}>${esc(l.name)} (${esc(l.native)})</option>`)
      .join('');
    const maxMb = state.capabilities?.max_upload_mb || 15;

    root.innerHTML = `
      <div class="card" style="max-width:860px;">
        <div class="card-title-row">
          <div>
            <h3>Upload Documents for Intelligent Analysis</h3>
            <p class="muted">Supports PDF, DOCX, TXT, Markdown, CSV, PNG, JPG, JPEG, WEBP (up to ${maxMb} MB each). SHA-256 duplicate detection included.</p>
          </div>
          <button class="btn btn-secondary btn-sm" id="upload-seed-btn">Load Sample Docs</button>
        </div>

        <div class="field-row" style="margin-bottom:16px;">
          <label class="field" style="margin-bottom:0;">
            <span>Default explanation language</span>
            <select id="upload-language">${langs}</select>
          </label>
          <label class="checkbox-row" style="align-self:end;margin-bottom:10px;">
            <input type="checkbox" id="upload-allow-dup">
            <span>Allow uploading duplicate files</span>
          </label>
        </div>

        <div class="dropzone" id="dropzone" role="button" tabindex="0">
          <div class="dz-icon">☁️</div>
          <h3>Drag &amp; drop documents here</h3>
          <p>or click to browse from your computer</p>
          <span class="btn btn-secondary btn-sm">Choose Files</span>
          <input type="file" id="file-input" multiple accept=".pdf,.docx,.txt,.md,.csv,.png,.jpg,.jpeg,.webp" hidden>
        </div>

        <div id="upload-queue" style="margin-top:16px;"></div>
        <div id="upload-results" style="margin-top:16px;"></div>
      </div>

      <div class="card" style="max-width:860px;margin-top:16px;">
        <h3>Processing Pipeline</h3>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;margin-top:12px;">
          <div style="padding:12px;background:var(--powder-50);border-radius:11px;"><strong style="font-size:13px;">1. Page Extraction</strong><div class="muted" style="font-size:12px;">Preserves exact page numbers &amp; tables</div></div>
          <div style="padding:12px;background:var(--powder-50);border-radius:11px;"><strong style="font-size:13px;">2. Entity &amp; Dates</strong><div class="muted" style="font-size:12px;">Deadlines, amounts, parties, orgs</div></div>
          <div style="padding:12px;background:var(--powder-50);border-radius:11px;"><strong style="font-size:13px;">3. RuleTrace &amp; Risks</strong><div class="muted" style="font-size:12px;">Quotes, contradictions &amp; missing items</div></div>
          <div style="padding:12px;background:var(--powder-50);border-radius:11px;"><strong style="font-size:13px;">4. Multilingual &amp; Brief</strong><div class="muted" style="font-size:12px;">Explanations, checklist &amp; decision brief</div></div>
        </div>
      </div>
    `;

    const dz = $('#dropzone');
    const fi = $('#file-input');

    const handleFiles = async (fileList) => {
      const files = Array.from(fileList || []);
      if (!files.length) return;
      const queue = $('#upload-queue');
      const resultsEl = $('#upload-results');
      queue.innerHTML = `
        <div class="alert alert-info">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <strong><span class="spinner spinner-sm"></span> Uploading &amp; analyzing ${files.length} file(s)…</strong>
            <span id="upload-pct">25%</span>
          </div>
          <div class="progress-track"><div class="progress-fill" id="upload-bar" style="width:25%;"></div></div>
          <small>Extracting text, building RuleTrace citations, inspecting risks &amp; generating checklists…</small>
        </div>`;
      const timer = setInterval(() => {
        const bar = $('#upload-bar');
        const pct = $('#upload-pct');
        if (!bar || !pct) return;
        const next = Math.min(90, parseInt(bar.style.width || '25', 10) + 12);
        bar.style.width = `${next}%`;
        pct.textContent = `${next}%`;
      }, 300);

      const form = new FormData();
      form.append('language', $('#upload-language').value);
      form.append('allow_duplicate', String($('#upload-allow-dup').checked));
      files.forEach((f) => form.append('files', f));

      try {
        const res = await api('/api/documents/upload', { method: 'POST', body: form });
        clearInterval(timer);
        queue.innerHTML = '';
        await refreshDocumentsList();

        let html = '';
        (res.results || []).forEach((r) => {
          if (r.status === 'duplicate') {
            html += `<div class="alert alert-warn"><strong>Duplicate detected:</strong> ${esc(r.message)} <button class="link-btn" data-open-doc="${esc(r.duplicate_of.id)}">Open existing →</button></div>`;
          } else if (r.status === 'processed') {
            const d = r.document;
            html += `
              <div class="alert alert-success" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
                <div>
                  <strong>✓ ${esc(d.file_name)}</strong> processed (${esc(d.category)}, ${d.page_count}p, ${d.word_count}w)
                  ${r.risk_high_count ? `<span class="badge badge-rose" style="margin-left:8px;">${r.risk_high_count} High Flags</span>` : ''}
                  ${(r.warnings || []).length ? `<div style="font-size:12px;margin-top:4px;color:var(--navy-600);">Note: ${esc(r.warnings.join(' '))}</div>` : ''}
                </div>
                <button class="btn btn-primary btn-sm" data-open-doc="${esc(d.id)}">Open Intelligence →</button>
              </div>`;
            state.selectedDocId = d.id;
            state.selectedDocDetail = null;
          }
        });
        (res.errors || []).forEach((e) => {
          html += `<div class="alert alert-error"><strong>${esc(e.file_name)}:</strong> ${esc(e.error)}</div>`;
        });
        resultsEl.innerHTML = html;
        $$('[data-open-doc]', resultsEl).forEach((b) => b.addEventListener('click', () => navigate('intelligence', { docId: b.dataset.openDoc })));
        if ((res.results || []).some((r) => r.status === 'processed')) {
          toast('Document(s) uploaded and analyzed!', 'success');
        }
      } catch (err) {
        clearInterval(timer);
        queue.innerHTML = '';
        resultsEl.innerHTML = `<div class="alert alert-error"><strong>Upload error:</strong> ${esc(err.message)}</div>`;
        toast(err.message, 'error');
      }
    };

    dz.addEventListener('click', () => fi.click());
    dz.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') fi.click(); });
    fi.addEventListener('change', (e) => { handleFiles(e.target.files); fi.value = ''; });
    dz.addEventListener('dragover', (e) => { e.preventDefault(); dz.classList.add('dragover'); });
    dz.addEventListener('dragleave', () => dz.classList.remove('dragover'));
    dz.addEventListener('drop', (e) => { e.preventDefault(); dz.classList.remove('dragover'); handleFiles(e.dataTransfer.files); });

    $('#upload-seed-btn')?.addEventListener('click', async () => {
      try {
        const res = await api('/api/documents/seed-samples', { method: 'POST' });
        toast(res.message, 'success');
        await refreshDocumentsList();
        navigate('library');
      } catch (err) {
        toast(err.message, 'error');
      }
    });
  }

  // =========================================================
  // VIEW: DOCUMENT LIBRARY
  // =========================================================
  async function renderLibrary(root) {
    await refreshDocumentsList();
    const cats = ['All', ...(state.capabilities?.categories || ['General'])];
    const f = state.libFilters;

    const rows = state.documents.map((d) => `
      <tr>
        <td>
          <strong style="color:var(--sky-700);cursor:pointer;" data-open-doc="${esc(d.id)}">${esc(d.file_name)}</strong>
          <div style="font-size:12px;color:var(--navy-500);">${esc(formatBytes(d.file_size))} · ${d.page_count}p · ${d.word_count} words · ${esc(formatDate(d.created_at))}</div>
        </td>
        <td><span class="badge badge-navy">${esc(d.category)}</span></td>
        <td>
          ${d.risk_high_count > 0 ? `<span class="badge badge-rose">${d.risk_high_count} High</span>` : ''}
          ${d.risk_medium_count > 0 ? `<span class="badge badge-amber">${d.risk_medium_count} Med</span>` : ''}
          ${!d.risk_high_count && !d.risk_medium_count ? `<span class="badge badge-emerald">Low / Clear</span>` : ''}
        </td>
        <td><span class="badge badge-sky">${esc(d.status)}</span></td>
        <td style="white-space:nowrap;">
          <button class="btn btn-secondary btn-sm" data-open-doc="${esc(d.id)}">Open</button>
          <a class="btn btn-ghost btn-sm" href="/api/documents/${encodeURIComponent(d.id)}/download" title="Download original">⬇</a>
          <button class="btn btn-ghost btn-sm" data-rename-doc="${esc(d.id)}" data-rename-val="${esc(d.file_name)}" title="Rename">✎</button>
          <button class="btn btn-danger btn-sm" data-del-doc="${esc(d.id)}" data-del-name="${esc(d.file_name)}" title="Delete">🗑</button>
        </td>
      </tr>`).join('');

    root.innerHTML = `
      <div class="card">
        <div class="toolbar">
          <div class="toolbar-left">
            <input type="search" id="lib-search" class="input-inline" placeholder="Search name, category, or text…" value="${esc(f.q)}">
            <select id="lib-cat" class="input-inline">${cats.map((c) => `<option value="${esc(c)}" ${c === f.category ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select>
            <select id="lib-sort" class="input-inline">
              <option value="created_desc" ${f.sort === 'created_desc' ? 'selected' : ''}>Newest first</option>
              <option value="created_asc" ${f.sort === 'created_asc' ? 'selected' : ''}>Oldest first</option>
              <option value="name_asc" ${f.sort === 'name_asc' ? 'selected' : ''}>Name A–Z</option>
              <option value="size_desc" ${f.sort === 'size_desc' ? 'selected' : ''}>Largest first</option>
              <option value="risk_desc" ${f.sort === 'risk_desc' ? 'selected' : ''}>Highest risk first</option>
            </select>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <button class="btn btn-secondary btn-sm" id="lib-seed-btn">Load Samples</button>
            <button class="btn btn-primary btn-sm" data-goto="upload">＋ Upload</button>
          </div>
        </div>

        ${state.documents.length
          ? `<div class="table-wrap"><table><thead><tr><th>Document</th><th>Category</th><th>Flags</th><th>Status</th><th>Actions</th></tr></thead><tbody>${rows}</tbody></table></div>`
          : renderEmptyDocsCard('No matching documents', 'Try adjusting your search or filter, upload a new document, or load the 3 built-in sample documents.')}
      </div>
    `;

    $('#lib-search')?.addEventListener('change', (e) => { state.libFilters.q = e.target.value; renderLibrary(root); });
    $('#lib-search')?.addEventListener('keydown', (e) => { if (e.key === 'Enter') { state.libFilters.q = e.target.value; renderLibrary(root); } });
    $('#lib-cat')?.addEventListener('change', (e) => { state.libFilters.category = e.target.value; renderLibrary(root); });
    $('#lib-sort')?.addEventListener('change', (e) => { state.libFilters.sort = e.target.value; renderLibrary(root); });
    $('#lib-seed-btn')?.addEventListener('click', async () => {
      const res = await api('/api/documents/seed-samples', { method: 'POST' });
      toast(res.message, 'success');
      renderLibrary(root);
    });
    $$('[data-goto]', root).forEach((b) => b.addEventListener('click', () => navigate(b.dataset.goto)));
    $$('[data-open-doc]', root).forEach((b) => b.addEventListener('click', () => navigate('intelligence', { docId: b.dataset.openDoc })));

    $$('[data-rename-doc]', root).forEach((b) => b.addEventListener('click', () => {
      const id = b.dataset.renameDoc;
      const oldName = b.dataset.renameVal;
      openModal({
        title: 'Rename Document',
        bodyHtml: `<label class="field"><span>New document name</span><input id="rename-input" type="text" value="${esc(oldName)}"></label>`,
        footerHtml: `<button class="btn btn-secondary" id="m-cancel">Cancel</button><button class="btn btn-primary" id="m-save">Save Name</button>`,
      });
      $('#m-cancel').onclick = closeModal;
      $('#m-save').onclick = async () => {
        try {
          await api(`/api/documents/${encodeURIComponent(id)}`, { method: 'PATCH', body: { file_name: $('#rename-input').value } });
          closeModal();
          toast('Document renamed.', 'success');
          renderLibrary(root);
        } catch (err) { toast(err.message, 'error'); }
      };
    }));

    $$('[data-del-doc]', root).forEach((b) => b.addEventListener('click', () => {
      const id = b.dataset.delDoc;
      const name = b.dataset.delName;
      openModal({
        title: 'Delete Document',
        bodyHtml: `<p>Are you sure you want to permanently delete <strong>${esc(name)}</strong> along with its analyses, RuleTrace citations, chat history, and checklist items?</p>`,
        footerHtml: `<button class="btn btn-secondary" id="m-cancel">Cancel</button><button class="btn btn-danger" id="m-confirm">Delete Permanently</button>`,
      });
      $('#m-cancel').onclick = closeModal;
      $('#m-confirm').onclick = async () => {
        try {
          await api(`/api/documents/${encodeURIComponent(id)}`, { method: 'DELETE' });
          closeModal();
          toast('Document deleted.', 'success');
          renderLibrary(root);
        } catch (err) { toast(err.message, 'error'); }
      };
    }));
    bindEmptyDocActions();
  }

  // =========================================================
  // VIEW: DOCUMENT INTELLIGENCE
  // =========================================================
  async function renderIntelligence(root) {
    const detail = await ensureSelectedDocDetail();
    if (!detail) {
      root.innerHTML = renderEmptyDocsCard('No documents to analyze', 'Upload a PDF, DOCX, TXT, or image file to unlock summaries, plain-language explanations, translations, and checklists.');
      bindEmptyDocActions();
      return;
    }
    const doc = detail.document;
    const analysis = detail.analysis || {};
    const summary = analysis.summary || {};
    const entities = analysis.entities || {};
    const explanations = analysis.simple_explanations || [];
    const clauses = analysis.clauses || [];
    const checklists = detail.checklists || [];
    const langs = state.capabilities?.supported_languages || [{ name: 'English', native: 'English' }];
    const currentLang = analysis.target_language || 'English';

    const pickerExtras = `
      <select id="intel-lang-select" class="input-inline" style="width:auto;">
        ${langs.map((l) => `<option value="${esc(l.name)}" ${l.name === currentLang ? 'selected' : ''}>${esc(l.name)} (${esc(l.native)})</option>`).join('')}
      </select>
      <button class="btn btn-primary btn-sm" id="intel-reanalyze-btn">Apply Language</button>
      <div style="display:flex;gap:4px;">
        <a class="btn btn-secondary btn-sm" href="/api/documents/${encodeURIComponent(doc.id)}/report?format=html&language=${encodeURIComponent(currentLang)}" target="_blank">Report HTML</a>
        <a class="btn btn-secondary btn-sm" href="/api/documents/${encodeURIComponent(doc.id)}/report?format=ics">.ics</a>
      </div>`;

    let tabHtml = '';
    if (state.intelTab === 'summary') {
      tabHtml = `
        <div class="card" style="margin-bottom:16px;">
          <div class="card-title-row">
            <div>
              <h3>${esc(summary.title || doc.file_name)}</h3>
              <p class="muted">${esc(doc.category)} · ${doc.page_count} page(s) · ${doc.word_count} words · Engine: <strong>${esc(analysis.engine_used || 'local_evidence_engine')}</strong></p>
            </div>
            <span class="badge badge-sky">${esc(currentLang)}</span>
          </div>
          ${summary.ai_overview ? `<div class="alert alert-info"><strong>AI Overview:</strong> ${esc(summary.ai_overview)}</div>` : ''}
          <p style="font-size:15px;line-height:1.7;color:var(--navy-900);margin-bottom:14px;">${esc(summary.overview || '')}</p>
          <h4 style="margin-bottom:8px;">Key Takeaways</h4>
          <ul style="padding-left:20px;margin:0 0 14px;color:var(--navy-800);">${(summary.key_points || []).map((k) => `<li style="margin-bottom:6px;">${esc(k)}</li>`).join('') || '<li>No key points extracted.</li>'}</ul>
          ${(summary.warnings || []).length ? `<div class="alert alert-warn"><strong>Important Warnings:</strong><ul style="margin:6px 0 0;padding-left:18px;">${summary.warnings.map((w) => `<li>${esc(w)}</li>`).join('')}</ul></div>` : ''}
        </div>
        <div class="card">
          <div class="card-title-row"><h3>Quick Export &amp; Next Actions</h3></div>
          <div style="display:flex;flex-wrap:wrap;gap:10px;">
            <a class="btn btn-secondary btn-sm" href="/api/documents/${encodeURIComponent(doc.id)}/report?format=html&language=${encodeURIComponent(currentLang)}">⬇ Printable HTML Report</a>
            <a class="btn btn-secondary btn-sm" href="/api/documents/${encodeURIComponent(doc.id)}/report?format=txt&language=${encodeURIComponent(currentLang)}">⬇ TXT Summary</a>
            <a class="btn btn-secondary btn-sm" href="/api/documents/${encodeURIComponent(doc.id)}/report?format=json&language=${encodeURIComponent(currentLang)}">⬇ Structured JSON</a>
            <a class="btn btn-secondary btn-sm" href="/api/documents/${encodeURIComponent(doc.id)}/report?format=ics">⬇ Deadlines (.ics Calendar)</a>
            <button class="btn btn-primary btn-sm" id="jump-chat-btn">Ask AI Chat →</button>
          </div>
        </div>`;
    } else if (state.intelTab === 'plain') {
      tabHtml = explanations.length
        ? explanations.map((e) => `
            <div class="card" style="margin-bottom:14px;">
              <div class="card-title-row">
                <strong>${esc(e.category)}</strong>
                <button class="cite-btn" data-inspect-page="${esc(e.page_number)}" data-inspect-quote="${esc(e.original_statement)}">${esc(e.source_reference)} · Verify</button>
              </div>
              <div class="quote-box"><strong>Original:</strong> ${esc(e.original_statement)}</div>
              <p style="margin:10px 0;"><strong>Simple explanation:</strong> ${esc(e.simple_explanation)}</p>
              <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;background:var(--sky-50);padding:12px;border-radius:10px;font-size:13px;">
                <div><strong>Why it matters:</strong><br>${esc(e.why_it_matters)}</div>
                <div><strong>Required action:</strong><br>${esc(e.required_action)}</div>
                <div><strong>Important date:</strong><br>${esc(e.important_date)}</div>
              </div>
              ${e.uncertainty ? `<div class="alert alert-warn" style="margin-top:10px;margin-bottom:0;">${esc(e.uncertainty)}</div>` : ''}
            </div>`).join('')
        : `<div class="card"><p class="muted">No complex clauses detected for plain-language breakdown.</p></div>`;
    } else if (state.intelTab === 'entities') {
      tabHtml = `
        <div class="decision-grid">
          <div class="card">
            <h3 style="margin-bottom:10px;">Dates &amp; Deadlines (${(entities.deadlines || []).length})</h3>
            ${(entities.deadlines || []).map((d) => `<div style="padding:8px 0;border-bottom:1px solid var(--border-soft);"><strong>${esc(d.date_text)}</strong> <span class="badge badge-sky">${esc(d.label)}</span><div class="muted" style="font-size:12.5px;">${esc(d.context)} (Page ${d.page_number})</div></div>`).join('') || '<p class="muted">None found.</p>'}
          </div>
          <div class="card">
            <h3 style="margin-bottom:10px;">Financial Amounts (${(entities.amounts || []).length})</h3>
            ${(entities.amounts || []).map((a) => `<div style="padding:8px 0;border-bottom:1px solid var(--border-soft);"><strong>${esc(a.value)}</strong><div class="muted" style="font-size:12.5px;">${esc(a.context)} (Page ${a.page_number})</div></div>`).join('') || '<p class="muted">None found.</p>'}
          </div>
          <div class="card">
            <h3 style="margin-bottom:10px;">Parties &amp; Organizations</h3>
            ${(entities.names || []).map((p) => `<div style="padding:5px 0;"><strong>${esc(p.role)}:</strong> ${esc(p.name)}</div>`).join('')}
            ${(entities.organizations || []).map((o) => `<div style="padding:5px 0;"><strong>${esc(o.role)}:</strong> ${esc(o.name)}</div>`).join('')}
            ${(entities.emails || []).map((em) => `<div style="padding:5px 0;"><strong>Email:</strong> ${esc(em)}</div>`).join('')}
            ${(entities.references || []).map((r) => `<div style="padding:5px 0;"><strong>Ref:</strong> ${esc(r)}</div>`).join('')}
            ${!((entities.names || []).length || (entities.organizations || []).length || (entities.emails || []).length) ? '<p class="muted">No explicit named parties or contacts detected.</p>' : ''}
          </div>
          <div class="card">
            <h3 style="margin-bottom:10px;">Obligations &amp; Consequences</h3>
            ${(entities.obligations || []).slice(0, 5).map((o) => `<div style="padding:6px 0;font-size:13px;">• ${esc(o.text)} <span class="badge badge-navy">P${o.page_number}</span></div>`).join('')}
            ${(entities.consequences || []).slice(0, 4).map((c) => `<div style="padding:6px 0;font-size:13px;color:var(--rose-tx);">⚠ ${esc(c.text)} <span class="badge badge-rose">P${c.page_number}</span></div>`).join('')}
            ${!((entities.obligations || []).length || (entities.consequences || []).length) ? '<p class="muted">None explicitly flagged.</p>' : ''}
          </div>
        </div>
        <div class="card" style="margin-top:16px;">
          <h3 style="margin-bottom:10px;">Extracted Clauses (${clauses.length})</h3>
          ${clauses.map((c) => `<div style="padding:10px 0;border-bottom:1px solid var(--border-soft);"><strong>${esc(c.category)}</strong> <span class="badge badge-navy">Page ${c.page_number}</span><div class="quote-box">${esc(c.exact_wording)}</div></div>`).join('') || '<p class="muted">No clauses detected.</p>'}
        </div>`;
    } else if (state.intelTab === 'multilingual') {
      const modeLabel = analysis.translation_mode === 'gemini_live'
        ? 'Gemini Live Full Translation'
        : analysis.translation_mode === 'original'
          ? 'Original Document Language'
          : 'Offline Localized Summary & Key-Term Glossary';
      tabHtml = `
        <div class="card">
          <div class="card-title-row">
            <div>
              <h3>Multilingual Explanation — ${esc(currentLang)}</h3>
              <p class="muted">Mode: ${esc(modeLabel)}</p>
            </div>
            <span class="badge ${analysis.translation_mode === 'gemini_live' ? 'badge-emerald' : 'badge-lavender'}">${esc(analysis.translation_mode || 'original')}</span>
          </div>
          <div class="page-viewer-text">${esc(analysis.translation || doc.full_text || '')}</div>
        </div>`;
    } else if (state.intelTab === 'checklist') {
      const doneCount = checklists.filter((c) => c.is_done).length;
      tabHtml = `
        <div class="card">
          <div class="card-title-row">
            <div><h3>Action Checklist (${doneCount}/${checklists.length} done)</h3><p class="muted">Auto-generated from risks, deadlines, and clauses — add custom items anytime.</p></div>
          </div>
          <form id="add-checklist-form" style="display:flex;gap:10px;margin-bottom:16px;flex-wrap:wrap;">
            <input type="text" id="new-cl-title" class="input-inline" style="flex:1;min-width:220px;" placeholder="Add a custom verification or action item…" required>
            <select id="new-cl-priority" class="input-inline" style="width:120px;"><option value="high">High</option><option value="medium" selected>Medium</option><option value="low">Low</option></select>
            <button type="submit" class="btn btn-primary btn-sm">＋ Add Item</button>
          </form>
          ${checklists.map((item) => `
            <label class="checklist-item ${item.is_done ? 'done' : ''}">
              <input type="checkbox" data-toggle-cl="${esc(item.id)}" ${item.is_done ? 'checked' : ''}>
              <div style="flex:1;">
                <div class="cl-title" style="font-size:14px;color:var(--navy-900);">${esc(item.title)}</div>
                <div style="font-size:12px;color:var(--navy-500);margin-top:2px;">
                  <span class="badge ${item.priority === 'high' ? 'badge-rose' : item.priority === 'medium' ? 'badge-amber' : 'badge-sky'}">${esc(item.priority)}</span>
                  ${item.page_number ? ` · Page ${item.page_number}` : ''}
                  ${item.due_date ? ` · Due ${esc(item.due_date)}` : ''}
                </div>
              </div>
            </label>`).join('') || '<p class="muted">No checklist items yet.</p>'}
        </div>`;
    } else if (state.intelTab === 'preview') {
      tabHtml = (detail.pages || []).map((p) => `
        <div class="card" style="margin-bottom:14px;">
          <div class="card-title-row"><h3>Page ${esc(p.page_number)}</h3><span class="badge badge-navy">${esc(p.source_type)}</span></div>
          <div class="page-viewer-text">${esc(p.text)}</div>
        </div>`).join('');
    }

    root.innerHTML = `
      ${renderDocPickerBar(doc.id, pickerExtras)}
      <div class="subtabs">
        ${[
          ['summary', 'Summary'],
          ['plain', `Plain Explanations (${explanations.length})`],
          ['entities', 'Key Entities & Clauses'],
          ['multilingual', `Multilingual (${currentLang})`],
          ['checklist', `Checklist (${checklists.length})`],
          ['preview', `Source Pages (${(detail.pages || []).length})`],
        ].map(([id, lbl]) => `<button class="subtab ${state.intelTab === id ? 'active' : ''}" data-intel-tab="${id}">${esc(lbl)}</button>`).join('')}
      </div>
      ${tabHtml}
    `;

    bindGlobalDocPicker(() => renderIntelligence(root));
    $$('[data-intel-tab]', root).forEach((b) => b.addEventListener('click', () => { state.intelTab = b.dataset.intelTab; renderIntelligence(root); }));
    $('#jump-chat-btn')?.addEventListener('click', () => navigate('chat'));
    $$('[data-inspect-page]', root).forEach((b) => b.addEventListener('click', () => showSourceHighlightModal(detail, b.dataset.inspectPage, b.dataset.inspectQuote)));

    $('#intel-reanalyze-btn')?.addEventListener('click', async () => {
      const lang = $('#intel-lang-select').value;
      const btn = $('#intel-reanalyze-btn');
      btn.disabled = true;
      btn.innerHTML = `<span class="spinner spinner-sm"></span> Processing…`;
      try {
        await api(`/api/documents/${encodeURIComponent(doc.id)}/analyze`, { method: 'POST', body: { language: lang } });
        state.selectedDocDetail = null;
        state.intelTab = 'multilingual';
        toast(`Analysis updated in ${lang}.`, 'success');
        await renderIntelligence(root);
      } catch (err) {
        toast(err.message, 'error');
        btn.disabled = false;
        btn.textContent = 'Apply Language';
      }
    });

    $$('[data-toggle-cl]', root).forEach((chk) => chk.addEventListener('change', async (e) => {
      try {
        await api(`/api/checklists/${encodeURIComponent(e.target.dataset.toggleCl)}`, { method: 'PATCH', body: { is_done: e.target.checked } });
        state.selectedDocDetail = null;
        await renderIntelligence(root);
      } catch (err) { toast(err.message, 'error'); }
    }));

    $('#add-checklist-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        await api(`/api/documents/${encodeURIComponent(doc.id)}/checklists`, {
          method: 'POST',
          body: { title: $('#new-cl-title').value, priority: $('#new-cl-priority').value },
        });
        state.selectedDocDetail = null;
        toast('Checklist item added.', 'success');
        await renderIntelligence(root);
      } catch (err) { toast(err.message, 'error'); }
    });
  }

  // =========================================================
  // VIEW: RULETRACE
  // =========================================================
  async function renderRuleTrace(root) {
    const detail = await ensureSelectedDocDetail();
    if (!detail) {
      root.innerHTML = renderEmptyDocsCard('No documents for RuleTrace', 'Upload a document to trace every extracted date, amount, clause, and risk back to its exact verbatim source quote.');
      bindEmptyDocActions();
      return;
    }
    const items = detail.ruletrace || [];
    const cats = ['ALL', ...new Set(items.map((i) => i.category))];
    const filtered = state.ruleFilter === 'ALL' ? items : items.filter((i) => i.category === state.ruleFilter);

    root.innerHTML = `
      ${renderDocPickerBar(detail.document.id)}
      <div class="flow-strip">
        <div class="flow-node"><strong>📄 ${esc(detail.document.file_name)}</strong><small>${detail.document.page_count} page(s) parsed</small></div>
        <div class="flow-arrow">→</div>
        <div class="flow-node"><strong>🔗 ${items.length} Evidence Links</strong><small>Zero fabricated page numbers</small></div>
        <div class="flow-arrow">→</div>
        <div class="flow-node"><strong>✅ Verifiable Outcomes</strong><small>Click any item to inspect verbatim text</small></div>
      </div>

      <div class="card">
        <div class="toolbar">
          <div class="chip-row" style="margin-bottom:0;">
            ${cats.map((c) => `<button class="chip-btn" style="${c === state.ruleFilter ? 'background:var(--sky-100);border-color:var(--sky-400);color:var(--sky-700);font-weight:700;' : ''}" data-rf="${esc(c)}">${esc(c)}</button>`).join('')}
          </div>
          <span class="muted">${filtered.length} item(s)</span>
        </div>

        ${filtered.length ? filtered.map((ev) => `
          <div style="border:1px solid var(--border);border-radius:14px;padding:15px 17px;margin-bottom:12px;background:var(--white);">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:6px;">
              <div>
                <span class="badge badge-lavender">${esc(ev.category)}</span>
                <strong style="margin-left:8px;color:var(--navy-950);">${esc(ev.label)}</strong>
              </div>
              <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
                <span style="font-size:12px;font-weight:600;color:var(--navy-600);">
                  <span class="conf-bar"><span style="width:${Math.round(Number(ev.confidence) * 100)}%;"></span></span>
                  ${Math.round(Number(ev.confidence) * 100)}% (${esc(ev.confidence_label)})
                </span>
                <button class="cite-btn" data-inspect-page="${esc(ev.page_number)}" data-inspect-quote="${esc(ev.source_quote)}">Page ${esc(ev.page_number)} · Inspect</button>
              </div>
            </div>
            <div style="font-size:14.5px;font-weight:600;color:var(--navy-900);margin-bottom:6px;">${esc(ev.extracted_value)}</div>
            <div class="quote-box">${esc(ev.source_quote)}</div>
            <p class="muted" style="font-size:13px;"><strong>Why:</strong> ${esc(ev.explanation)}</p>
          </div>`).join('') : `<p class="muted">No evidence items match this filter.</p>`}
      </div>
    `;

    bindGlobalDocPicker(() => { state.ruleFilter = 'ALL'; return renderRuleTrace(root); });
    $$('[data-rf]', root).forEach((b) => b.addEventListener('click', () => { state.ruleFilter = b.dataset.rf; renderRuleTrace(root); }));
    $$('[data-inspect-page]', root).forEach((b) => b.addEventListener('click', () => showSourceHighlightModal(detail, b.dataset.inspectPage, b.dataset.inspectQuote)));
  }

  // =========================================================
  // VIEW: AI DOCUMENT CHAT
  // =========================================================
  async function renderChat(root) {
    const detail = await ensureSelectedDocDetail();
    if (!detail) {
      root.innerHTML = renderEmptyDocsCard('Upload a document to chat', 'Ask natural-language questions and receive source-cited answers strictly grounded in your document.');
      bindEmptyDocActions();
      return;
    }
    const messages = detail.chat_messages || [];
    const suggested = detail.suggested_questions || [];

    const renderMsg = (m) => {
      const cites = (m.citations || []).map((c) =>
        `<button class="cite-btn" data-inspect-page="${esc(c.page_number)}" data-inspect-quote="${esc(c.quote)}">Page ${esc(c.page_number)} citation</button>`
      ).join('');
      const badge = m.role === 'assistant' && m.grounded === false
        ? `<div style="margin-bottom:6px;"><span class="badge badge-amber">Not Found in Document</span></div>`
        : '';
      return `
        <div class="chat-msg ${esc(m.role)} ${m.role === 'assistant' && m.grounded === false ? 'ungrounded' : ''}">
          ${badge}
          <div>${m.role === 'user' ? esc(m.content) : renderSimpleMarkdown(m.content)}</div>
          ${cites ? `<div class="chat-cites">${cites}</div>` : ''}
        </div>`;
    };

    const lastFollowUps = [...messages].reverse().find((m) => m.role === 'assistant' && (m.follow_ups || []).length)?.follow_ups || suggested;

    root.innerHTML = `
      ${renderDocPickerBar(detail.document.id, `<button class="btn btn-danger btn-sm" id="clear-chat-btn">Clear Chat</button>`)}
      <div class="card chat-shell">
        <div class="chat-messages" id="chat-messages">
          ${messages.length ? messages.map(renderMsg).join('') : `
            <div style="text-align:center;margin:auto;max-width:460px;color:var(--navy-500);">
              <div style="font-size:36px;margin-bottom:8px;">💬</div>
              <h3 style="margin-bottom:6px;">Ask anything about ${esc(detail.document.file_name)}</h3>
              <p style="font-size:13.5px;">Answers cite exact page numbers. If a fact is not in the file, DOCUVISTA AI says so explicitly instead of guessing.</p>
            </div>`}
        </div>
        ${lastFollowUps.length ? `<div class="chip-row">${lastFollowUps.map((q) => `<button class="chip-btn" data-ask-chip="${esc(q)}">${esc(q)}</button>`).join('')}</div>` : ''}
        <form id="chat-form" class="chat-composer">
          <input type="text" id="chat-input" class="input-inline" placeholder="Ask about deadlines, rent, refunds, penalties, obligations…" required autocomplete="off">
          <button type="submit" class="btn btn-primary" id="chat-send-btn">Send</button>
        </form>
      </div>
    `;

    const msgBox = $('#chat-messages');
    msgBox.scrollTop = msgBox.scrollHeight;

    bindGlobalDocPicker(() => renderChat(root));
    $$('[data-inspect-page]', root).forEach((b) => b.addEventListener('click', () => showSourceHighlightModal(detail, b.dataset.inspectPage, b.dataset.inspectQuote)));

    const sendQuestion = async (q) => {
      const clean = String(q || '').trim();
      if (!clean) return;
      $('#chat-input').value = '';
      $('#chat-send-btn').disabled = true;
      $('#chat-send-btn').innerHTML = `<span class="spinner spinner-sm"></span>`;
      try {
        await api(`/api/documents/${encodeURIComponent(detail.document.id)}/chat`, {
          method: 'POST',
          body: { question: clean, language: state.user?.preferred_language || 'English' },
        });
        state.selectedDocDetail = null;
        await renderChat(root);
      } catch (err) {
        toast(err.message, 'error');
        $('#chat-send-btn').disabled = false;
        $('#chat-send-btn').textContent = 'Send';
      }
    };

    $('#chat-form')?.addEventListener('submit', (e) => { e.preventDefault(); sendQuestion($('#chat-input').value); });
    $$('[data-ask-chip]', root).forEach((b) => b.addEventListener('click', () => sendQuestion(b.dataset.askChip)));
    $('#clear-chat-btn')?.addEventListener('click', () => {
      openModal({
        title: 'Clear Chat History',
        bodyHtml: `<p>Clear all saved messages for <strong>${esc(detail.document.file_name)}</strong>?</p>`,
        footerHtml: `<button class="btn btn-secondary" id="m-cancel">Cancel</button><button class="btn btn-danger" id="m-confirm">Clear Chat</button>`,
      });
      $('#m-cancel').onclick = closeModal;
      $('#m-confirm').onclick = async () => {
        await api(`/api/documents/${encodeURIComponent(detail.document.id)}/chat`, { method: 'DELETE' });
        closeModal();
        state.selectedDocDetail = null;
        toast('Chat history cleared.', 'success');
        await renderChat(root);
      };
    });
  }

  // =========================================================
  // VIEW: RISK INSPECTOR
  // =========================================================
  async function renderRisks(root) {
    const detail = await ensureSelectedDocDetail();
    if (!detail) {
      root.innerHTML = renderEmptyDocsCard('No documents to inspect', 'Upload a document to run automated checks for contradictions, penalties, auto-renewals, and missing clauses.');
      bindEmptyDocActions();
      return;
    }
    const risks = (detail.analysis && detail.analysis.risks) || [];
    const counts = {
      ALL: risks.length,
      HIGH: risks.filter((r) => r.severity === 'HIGH').length,
      MEDIUM: risks.filter((r) => r.severity === 'MEDIUM').length,
      LOW: risks.filter((r) => r.severity === 'LOW').length,
    };
    const filtered = state.riskFilter === 'ALL' ? risks : risks.filter((r) => r.severity === state.riskFilter);

    root.innerHTML = `
      ${renderDocPickerBar(detail.document.id)}
      <div class="alert alert-info">
        <strong>Informational Analysis Only:</strong> Automated risk flags highlight clauses, missing details, and potential contradictions worth reading closely. They are not legal advice or definitive legal conclusions.
      </div>
      <div class="chip-row" style="margin-bottom:16px;">
        ${['ALL', 'HIGH', 'MEDIUM', 'LOW'].map((sev) => `<button class="chip-btn" style="${state.riskFilter === sev ? 'background:var(--sky-100);border-color:var(--sky-400);color:var(--sky-700);font-weight:700;' : ''}" data-sev="${sev}">${sev} (${counts[sev]})</button>`).join('')}
      </div>
      ${filtered.length ? filtered.map((r) => `
        <div class="card risk-card sev-${esc(r.severity)}">
          <div class="card-title-row">
            <div style="display:flex;align-items:center;gap:9px;flex-wrap:wrap;">
              <span class="badge ${r.severity === 'HIGH' ? 'badge-rose' : r.severity === 'MEDIUM' ? 'badge-amber' : 'badge-sky'}">${esc(r.severity)}</span>
              <h3>${esc(r.category)}</h3>
            </div>
            <button class="cite-btn" data-inspect-page="${esc(r.page_number)}" data-inspect-quote="${esc(r.source_quote)}">Page ${esc(r.page_number)} · Source</button>
          </div>
          <div class="quote-box">${esc(r.source_quote)}</div>
          <p style="margin:10px 0 6px;"><strong>Why flagged:</strong> ${esc(r.why_flagged)}</p>
          <p style="margin-bottom:6px;font-size:13.5px;color:var(--navy-700);"><strong>Explicit facts:</strong> ${esc(r.explicit_facts)}</p>
          <p style="margin-bottom:8px;font-size:13.5px;color:var(--navy-700);"><strong>Potential concern:</strong> ${esc(r.concern)}</p>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;background:var(--powder-50);padding:11px 13px;border-radius:10px;font-size:13px;">
            <div><strong>Missing information:</strong><br>${esc(r.missing_info)}</div>
            <div><strong>Suggested question to ask:</strong><br>${esc(r.suggested_question)}</div>
          </div>
        </div>`).join('') : `<div class="card"><p class="muted">No ${state.riskFilter === 'ALL' ? '' : state.riskFilter + ' '}flags detected for this document.</p></div>`}
    `;

    bindGlobalDocPicker(() => { state.riskFilter = 'ALL'; return renderRisks(root); });
    $$('[data-sev]', root).forEach((b) => b.addEventListener('click', () => { state.riskFilter = b.dataset.sev; renderRisks(root); }));
    $$('[data-inspect-page]', root).forEach((b) => b.addEventListener('click', () => showSourceHighlightModal(detail, b.dataset.inspectPage, b.dataset.inspectQuote)));
  }

  // =========================================================
  // VIEW: COMPARE DOCUMENTS
  // =========================================================
  async function renderCompare(root) {
    await refreshDocumentsList();
    if (state.documents.length < 2) {
      root.innerHTML = renderEmptyDocsCard('Upload at least 2 documents to compare', 'Compare two versions of a contract, policy, or notice side-by-side to spot changed amounts, dates, clauses, and conflicts.');
      bindEmptyDocActions();
      return;
    }
    const opts = (selectedId) => state.documents.map((d) => `<option value="${esc(d.id)}" ${d.id === selectedId ? 'selected' : ''}>${esc(d.file_name)}</option>`).join('');
    const aDef = state.documents[0].id;
    const bDef = state.documents[1].id;
    const res = state.compareResult;

    let resultHtml = '';
    if (res) {
      const sm = res.summary || {};
      resultHtml = `
        <div class="kpi-grid" style="margin-top:18px;">
          <div class="kpi-card"><span class="kpi-label">Similarity</span><div class="kpi-value">${sm.similarity_percent}%</div></div>
          <div class="kpi-card"><span class="kpi-label">Modified Clauses</span><div class="kpi-value" style="color:var(--amber-tx);">${sm.modified_count}</div></div>
          <div class="kpi-card"><span class="kpi-label">Added / Removed</span><div class="kpi-value">+${sm.added_count} / −${sm.removed_count}</div></div>
          <div class="kpi-card"><span class="kpi-label">Potential Conflicts</span><div class="kpi-value" style="color:var(--rose-tx);">${sm.conflict_count}</div></div>
        </div>

        ${(res.potential_conflicts || []).length ? `
          <div class="card" style="margin-bottom:16px;">
            <h3 style="margin-bottom:12px;">Potential Conflicts &amp; Major Shifts</h3>
            ${res.potential_conflicts.map((c) => `
              <div class="alert ${c.severity === 'HIGH' ? 'alert-error' : 'alert-warn'}" style="margin-bottom:8px;">
                <strong>[${esc(c.severity)}] ${esc(c.title)}</strong>
                <div style="font-size:13px;margin-top:3px;">${esc(c.detail)}</div>
              </div>`).join('')}
          </div>` : ''}

        <div class="decision-grid" style="margin-bottom:16px;">
          <div class="card">
            <h3 style="margin-bottom:10px;">Changed Dates</h3>
            <p style="font-size:13px;"><strong>Only in ${esc(res.doc_a_name)}:</strong> ${esc((res.changed_dates?.only_in_a || []).join(', ') || 'None')}</p>
            <p style="font-size:13px;margin-top:6px;"><strong>Only in ${esc(res.doc_b_name)}:</strong> ${esc((res.changed_dates?.only_in_b || []).join(', ') || 'None')}</p>
          </div>
          <div class="card">
            <h3 style="margin-bottom:10px;">Changed Amounts</h3>
            <p style="font-size:13px;"><strong>Only in ${esc(res.doc_a_name)}:</strong> ${esc((res.changed_amounts?.only_in_a || []).join(', ') || 'None')}</p>
            <p style="font-size:13px;margin-top:6px;"><strong>Only in ${esc(res.doc_b_name)}:</strong> ${esc((res.changed_amounts?.only_in_b || []).join(', ') || 'None')}</p>
          </div>
        </div>

        <div class="card" style="margin-bottom:16px;">
          <h3 style="margin-bottom:12px;">Modified Clauses — Side-by-Side (${(res.modified || []).length})</h3>
          ${(res.modified || []).map((m) => `
            <div style="margin-bottom:14px;">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
                <strong>${esc(m.heading)}</strong>
                <span class="badge ${m.change_type === 'amount' ? 'badge-rose' : m.change_type === 'date' ? 'badge-amber' : 'badge-lavender'}">${esc(m.change_type)} changed</span>
              </div>
              <div class="diff-pair">
                <div class="diff-box diff-before"><strong>${esc(res.doc_a_name)} (P${m.page_a})</strong><div style="margin-top:4px;">${esc(m.before)}</div></div>
                <div class="diff-box diff-after"><strong>${esc(res.doc_b_name)} (P${m.page_b})</strong><div style="margin-top:4px;">${esc(m.after)}</div></div>
              </div>
            </div>`).join('') || '<p class="muted">No modified clauses detected.</p>'}
        </div>

        <div class="decision-grid">
          <div class="card"><h3 style="margin-bottom:10px;">Added in ${esc(res.doc_b_name)} (${(res.added || []).length})</h3>${(res.added || []).map((a) => `<div class="diff-added"><strong>${esc(a.heading)}</strong> (P${a.page_b}): ${esc(a.text)}</div>`).join('') || '<p class="muted">Nothing added.</p>'}</div>
          <div class="card"><h3 style="margin-bottom:10px;">Removed from ${esc(res.doc_a_name)} (${(res.removed || []).length})</h3>${(res.removed || []).map((r) => `<div class="diff-removed"><strong>${esc(r.heading)}</strong> (P${r.page_a}): ${esc(r.text)}</div>`).join('') || '<p class="muted">Nothing removed.</p>'}</div>
        </div>`;
    }

    root.innerHTML = `
      <div class="card">
        <div class="card-title-row"><h3>Select Two Documents to Compare</h3></div>
        <div class="field-row">
          <label class="field"><span>Document A (Original / Draft 1)</span><select id="cmp-a">${opts(aDef)}</select></label>
          <label class="field"><span>Document B (Revised / Draft 2)</span><select id="cmp-b">${opts(bDef)}</select></label>
        </div>
        <button class="btn btn-primary" id="run-compare-btn">Compare Side-by-Side →</button>
      </div>
      ${resultHtml}
    `;

    $('#run-compare-btn')?.addEventListener('click', async () => {
      const a = $('#cmp-a').value;
      const b = $('#cmp-b').value;
      if (a === b) {
        toast('Please choose two different documents.', 'warn');
        return;
      }
      try {
        const data = await api('/api/compare', { method: 'POST', body: { doc_a_id: a, doc_b_id: b } });
        state.compareResult = data.result;
        toast('Comparison complete!', 'success');
        await renderCompare(root);
      } catch (err) { toast(err.message, 'error'); }
    });
  }

  // =========================================================
  // VIEW: DECISION ASSISTANT
  // =========================================================
  async function renderDecision(root) {
    const detail = await ensureSelectedDocDetail();
    if (!detail) {
      root.innerHTML = renderEmptyDocsCard('No documents for decision analysis', 'Upload a document to organize verified facts, required actions, deadlines, missing information, and questions to verify.');
      bindEmptyDocActions();
      return;
    }
    const brief = state.decisionBrief || (detail.analysis && detail.analysis.decision) || {};

    root.innerHTML = `
      ${renderDocPickerBar(detail.document.id)}
      <div class="card" style="margin-bottom:16px;">
        <form id="decision-form" style="display:flex;gap:12px;align-items:flex-end;flex-wrap:wrap;">
          <label class="field" style="flex:1;min-width:240px;margin-bottom:0;">
            <span>What matters most to you? (Optional priority filter)</span>
            <input type="text" id="decision-priority" placeholder="e.g. refund deposit, late penalty, cancellation notice, deadlines…" value="${esc(brief.user_priority || '')}">
          </label>
          <button type="submit" class="btn btn-primary">Personalize Brief</button>
        </form>
        <p class="muted" style="font-size:12px;margin-top:10px;">${esc(brief.guidance_note || 'Organizes facts without making decisions on your behalf.')}</p>
      </div>

      ${(brief.priority_focus || []).length ? `
        <div class="card" style="margin-bottom:16px;background:linear-gradient(120deg,#eff8ff,#f5f2ff);">
          <h3 style="margin-bottom:10px;">Focused on Your Priority: “${esc(brief.user_priority)}”</h3>
          ${brief.priority_focus.map((pf) => `<div style="padding:8px 0;border-bottom:1px solid var(--border-soft);"><span class="badge ${pf.kind === 'Risk' ? 'badge-rose' : 'badge-sky'}">${esc(pf.kind)}</span> <strong>${esc(pf.category)}</strong> (Page ${pf.page_number})<div style="font-size:13.5px;margin-top:3px;">${esc(pf.summary)}</div></div>`).join('')}
        </div>` : ''}

      <div class="decision-grid">
        <div class="card"><h3 style="margin-bottom:8px;">1. What Is This Document?</h3><p style="font-size:14px;color:var(--navy-800);">${esc(brief.what_is_it || '')}</p></div>
        <div class="card"><h3 style="margin-bottom:8px;">2. What You Need to Understand</h3><ul style="padding-left:18px;margin:0;font-size:13.5px;">${(brief.need_to_understand || []).map((x) => `<li style="margin-bottom:6px;">${esc(x)}</li>`).join('') || '<li>No items extracted.</li>'}</ul></div>
        <div class="card"><h3 style="margin-bottom:8px;">3. Required Actions</h3>${(brief.required_actions || []).map((a) => `<div style="padding:7px 0;border-bottom:1px solid var(--border-soft);font-size:13.5px;"><strong>${esc(a.related_to)}</strong> (P${a.page_number})<br>${esc(a.action)}</div>`).join('') || '<p class="muted">No specific actions extracted.</p>'}</div>
        <div class="card"><h3 style="margin-bottom:8px;">4. Deadlines That Matter</h3>${(brief.deadlines_that_matter || []).map((d) => `<div style="padding:7px 0;border-bottom:1px solid var(--border-soft);display:flex;justify-content:space-between;gap:8px;font-size:13.5px;"><span><strong>${esc(d.date)}</strong> — ${esc(d.label)} (P${d.page_number})</span><span class="badge badge-sky">${esc(d.urgency)}</span></div>`).join('') || '<p class="muted">No dates detected.</p>'}</div>
        <div class="card"><h3 style="margin-bottom:8px;">5. Missing Information</h3><ul style="padding-left:18px;margin:0;font-size:13.5px;color:var(--amber-tx);">${(brief.missing_information || []).map((m) => `<li style="margin-bottom:6px;">${esc(m)}</li>`).join('')}</ul></div>
        <div class="card"><h3 style="margin-bottom:8px;">6. What to Verify Before Deciding</h3><ul style="padding-left:18px;margin:0;font-size:13.5px;color:var(--navy-800);">${(brief.what_to_verify || []).map((q) => `<li style="margin-bottom:6px;">${esc(q)}</li>`).join('')}</ul></div>
      </div>
    `;

    bindGlobalDocPicker(() => { state.decisionBrief = null; return renderDecision(root); });
    $('#decision-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        const res = await api('/api/decision', { method: 'POST', body: { doc_id: detail.document.id, priority: $('#decision-priority').value } });
        state.decisionBrief = res.decision;
        toast('Decision brief updated for your priority.', 'success');
        await renderDecision(root);
      } catch (err) { toast(err.message, 'error'); }
    });
  }

  // =========================================================
  // VIEW: ACTIVITY, PROFILE & SETTINGS
  // =========================================================
  async function renderActivity(root) {
    const res = await api(`/api/activity?q=${encodeURIComponent(state.activityQuery)}`);
    const items = res.activity || [];
    root.innerHTML = `
      <div class="card">
        <div class="toolbar">
          <h3>Activity Timeline</h3>
          <input type="search" id="act-search" class="input-inline" placeholder="Search activity or document…" value="${esc(state.activityQuery)}">
        </div>
        ${items.length ? items.map((a) => `
          <div class="timeline-item">
            <div class="timeline-dot"></div>
            <div style="flex:1;">
              <div style="display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;">
                <strong>${esc(a.action)}</strong>
                <span class="muted" style="font-size:12px;">${esc(formatDate(a.created_at))}</span>
              </div>
              <div class="muted" style="font-size:13px;">${esc(a.detail)} ${a.file_name ? `· <span class="badge badge-navy">${esc(a.file_name)}</span>` : ''}</div>
            </div>
          </div>`).join('') : '<p class="muted">No matching activity recorded yet.</p>'}
      </div>`;
    $('#act-search')?.addEventListener('change', (e) => { state.activityQuery = e.target.value; renderActivity(root); });
  }

  function renderProfile(root) {
    const u = state.user || {};
    const roles = ['Student', 'College Administrator', 'Government User', 'Employee', 'Small Business', 'General Public'];
    const langs = (state.capabilities?.supported_languages || [{ name: 'English' }]).map((l) => l.name);
    root.innerHTML = `
      <div class="decision-grid">
        <div class="card">
          <h3 style="margin-bottom:14px;">Profile &amp; Preferences</h3>
          <form id="profile-form">
            <label class="field"><span>Full name</span><input type="text" id="prof-name" required value="${esc(u.full_name || '')}"></label>
            <label class="field"><span>Email</span><input type="email" value="${esc(u.email || '')}" disabled></label>
            <div class="field-row">
              <label class="field"><span>Role</span><select id="prof-role">${roles.map((r) => `<option ${r === u.role_type ? 'selected' : ''}>${esc(r)}</option>`).join('')}</select></label>
              <label class="field"><span>Preferred language</span><select id="prof-lang">${langs.map((l) => `<option ${l === u.preferred_language ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select></label>
            </div>
            <label class="field"><span>Organization / College (optional)</span><input type="text" id="prof-org" value="${esc(u.organization || '')}"></label>
            <button type="submit" class="btn btn-primary">Save Profile</button>
          </form>
        </div>
        <div class="card">
          <h3 style="margin-bottom:14px;">Change Password</h3>
          <form id="pw-form">
            <label class="field"><span>Current password</span><input type="password" id="pw-current" required></label>
            <label class="field"><span>New password (min 8 chars, letter + number)</span><input type="password" id="pw-new" required minlength="8"></label>
            <button type="submit" class="btn btn-secondary">Update Password</button>
          </form>
        </div>
      </div>`;

    $('#profile-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        const res = await api('/api/profile', {
          method: 'PATCH',
          body: {
            full_name: $('#prof-name').value,
            role_type: $('#prof-role').value,
            preferred_language: $('#prof-lang').value,
            organization: $('#prof-org').value,
          },
        });
        state.user = res.user;
        updateUserChrome();
        toast('Profile saved!', 'success');
      } catch (err) { toast(err.message, 'error'); }
    });

    $('#pw-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        await api('/api/profile/password', { method: 'POST', body: { current_password: $('#pw-current').value, new_password: $('#pw-new').value } });
        $('#pw-current').value = '';
        $('#pw-new').value = '';
        toast('Password updated successfully.', 'success');
      } catch (err) { toast(err.message, 'error'); }
    });
  }

  async function renderSettings(root) {
    const data = await api('/api/settings');
    const c = data.capabilities || {};
    const sb = data.supabase || {};
    root.innerHTML = `
      <div class="decision-grid">
        <div class="card">
          <h3 style="margin-bottom:12px;">AI &amp; Extraction Engine</h3>
          <p style="margin-bottom:8px;"><strong>Active Engine:</strong> <span class="badge ${c.gemini_configured ? 'badge-emerald' : 'badge-sky'}">${esc(c.ai_label)}</span></p>
          <p style="margin-bottom:8px;font-size:13.5px;"><strong>Image OCR:</strong> ${esc(c.ocr_mode)}</p>
          <p style="margin-bottom:8px;font-size:13.5px;"><strong>Max Upload Size:</strong> ${esc(c.max_upload_mb)} MB</p>
          <p style="font-size:13.5px;"><strong>Supported Formats:</strong> ${esc((c.supported_extensions || []).join(', '))}</p>
          ${!c.gemini_configured ? `<div class="alert alert-info" style="margin-top:14px;margin-bottom:0;">To enable live Gemini translations, generative RAG chat, and Vision OCR, set <code>GEMINI_API_KEY</code> in your server <code>.env</code> file. Keys are never sent to the browser.</div>` : ''}
        </div>
        <div class="card">
          <h3 style="margin-bottom:12px;">Database &amp; Privacy Status</h3>
          <p style="margin-bottom:8px;"><strong>Active Persistence:</strong> <span class="badge badge-sky">${esc(sb.active_mode || c.db_mode)}</span></p>
          <p style="margin-bottom:8px;font-size:13.5px;"><strong>Supabase Configured:</strong> ${sb.configured ? 'Yes' : 'No (using local SQLite)'}</p>
          <p style="font-size:13.5px;color:var(--navy-600);margin-bottom:14px;">${esc(sb.note || '')}</p>
          <a class="btn btn-secondary btn-sm" href="/api/account/export">⬇ Export My Account Data (JSON)</a>
        </div>
      </div>`;
  }

  // =========================================================
  // EVENT WIRING & BOOTSTRAP
  // =========================================================
  function bindStaticEvents() {
    $('#modal-close').addEventListener('click', closeModal);
    $('#modal-backdrop').addEventListener('click', (e) => { if (e.target === $('#modal-backdrop')) closeModal(); });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeModal(); });

    $$('[data-auth-open]').forEach((b) => b.addEventListener('click', () => {
      showScreen('auth');
      openAuthTab(b.dataset.authOpen);
    }));
    $('#auth-back-home').addEventListener('click', () => showScreen('landing'));
    $$('.auth-tab').forEach((b) => b.addEventListener('click', () => openAuthTab(b.dataset.authTab)));
    $$('[data-auth-tab-switch]').forEach((b) => b.addEventListener('click', () => openAuthTab(b.dataset.authTabSwitch)));

    $('#login-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const btn = $('#login-submit');
      btn.disabled = true;
      try {
        const res = await api('/api/auth/login', { method: 'POST', body: { email: $('#login-email').value, password: $('#login-password').value } });
        state.user = res.user;
        state.capabilities = res.capabilities;
        updateUserChrome();
        showScreen('app');
        await refreshDocumentsList();
        await navigate('dashboard');
        toast(`Welcome back, ${res.user.full_name}!`, 'success');
      } catch (err) {
        showAuthAlert(err.message);
      } finally {
        btn.disabled = false;
      }
    });

    $('#signup-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const btn = $('#signup-submit');
      btn.disabled = true;
      try {
        const res = await api('/api/auth/signup', {
          method: 'POST',
          body: {
            full_name: $('#signup-name').value,
            email: $('#signup-email').value,
            password: $('#signup-password').value,
            role_type: $('#signup-role').value,
            preferred_language: $('#signup-lang').value,
            seed_samples: $('#signup-seed').checked,
          },
        });
        state.user = res.user;
        state.capabilities = res.capabilities;
        updateUserChrome();
        showScreen('app');
        await refreshDocumentsList();
        await navigate('dashboard');
        toast('Account created! Welcome to DOCUVISTA AI.', 'success');
      } catch (err) {
        showAuthAlert(err.message);
      } finally {
        btn.disabled = false;
      }
    });

    $('#forgot-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        const res = await api('/api/auth/forgot-password', { method: 'POST', body: { email: $('#forgot-email').value } });
        showAuthAlert(res.message, 'info');
        const box = $('#dev-token-box');
        if (res.dev_reset_token) {
          box.innerHTML = `<strong>Local Mode Reset Token:</strong><br><code style="word-break:break-all;">${esc(res.dev_reset_token)}</code>`;
          box.classList.remove('hidden');
          $('#reset-token').value = res.dev_reset_token;
        } else {
          box.classList.add('hidden');
        }
      } catch (err) { showAuthAlert(err.message); }
    });

    $('#reset-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        const res = await api('/api/auth/reset-password', { method: 'POST', body: { token: $('#reset-token').value, new_password: $('#reset-new-password').value } });
        openAuthTab('login');
        showAuthAlert(res.message, 'success');
      } catch (err) { showAuthAlert(err.message); }
    });

    $$('.nav-item').forEach((b) => b.addEventListener('click', () => navigate(b.dataset.nav)));
    $$('[data-nav-trigger]').forEach((b) => b.addEventListener('click', () => navigate(b.dataset.navTrigger)));

    $('#mobile-menu-btn').addEventListener('click', () => {
      $('#sidebar').classList.add('open');
      $('#sidebar-overlay').classList.remove('hidden');
    });
    $('#sidebar-overlay').addEventListener('click', closeMobileSidebar);

    $('#logout-btn').addEventListener('click', async () => {
      try { await api('/api/auth/logout', { method: 'POST' }); } catch {}
      state.user = null;
      state.documents = [];
      state.selectedDocId = null;
      state.selectedDocDetail = null;
      state.compareResult = null;
      state.decisionBrief = null;
      showScreen('landing');
      toast('Signed out safely.', 'info');
    });
  }

  async function boot() {
    bindStaticEvents();
    try {
      const me = await api('/api/auth/me');
      if (me.authenticated && me.user) {
        state.user = me.user;
        state.capabilities = me.capabilities;
        updateUserChrome();
        showScreen('app');
        await refreshDocumentsList();
        await navigate('dashboard');
      } else {
        showScreen('landing');
      }
    } catch {
      showScreen('landing');
    }
  }

  boot();
})();
