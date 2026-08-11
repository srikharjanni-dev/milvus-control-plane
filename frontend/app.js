// ── state ─────────────────────────────────────────────────────────────────────
let clusters = [];
let selectedId = null;
let countdown = 30;
let timerInterval = null;
let refreshInterval = null;

// ── boot ──────────────────────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  loadClusters();
  startAutoRefresh();
});

function startAutoRefresh() {
  clearInterval(timerInterval);
  clearInterval(refreshInterval);
  countdown = 30;

  timerInterval = setInterval(() => {
    countdown--;
    const el = document.getElementById('refresh-timer');
    if (el) el.textContent = `Auto-refresh: ${countdown}s`;
    if (countdown <= 0) countdown = 30;
  }, 1000);

  refreshInterval = setInterval(refreshAll, 30_000);
}

async function refreshAll() {
  countdown = 30;
  await loadClusters();
  if (selectedId) loadAllTabs(selectedId);
}

// ── API helpers ───────────────────────────────────────────────────────────────
async function api(path, opts = {}) {
  const res = await fetch(`/api${path}`, opts);
  if (!res.ok) {
    const body = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(body.detail || res.statusText);
  }
  return res.status === 204 ? null : res.json();
}

// ── cluster list ──────────────────────────────────────────────────────────────
async function loadClusters() {
  try {
    clusters = await api('/clusters/');
    renderSidebar();
    renderCards();
  } catch (e) {
    console.error('loadClusters:', e);
  }
}

function renderSidebar() {
  const el = document.getElementById('cluster-list');
  if (!clusters.length) {
    el.innerHTML = '<p style="padding:.9rem;color:var(--muted);font-size:.8rem">No clusters yet.</p>';
    return;
  }
  el.innerHTML = clusters.map(c => `
    <div class="cluster-item ${c.id === selectedId ? 'active' : ''}" onclick="selectCluster(${c.id})">
      <span class="dot dot-${c.status}"></span>
      <div>
        <div class="cluster-name">${esc(c.name)}</div>
        <div class="cluster-sub">${c.deployment_type}</div>
      </div>
    </div>
  `).join('');
}

function renderCards() {
  const running     = clusters.filter(c => c.status === 'running').length;
  const unreachable = clusters.filter(c => ['unreachable','error'].includes(c.status)).length;
  const unknown     = clusters.filter(c => c.status === 'unknown').length;

  document.getElementById('overview-cards').innerHTML = `
    <div class="card"><div class="card-title">Total</div><div class="card-value">${clusters.length}</div></div>
    <div class="card"><div class="card-title">Healthy</div><div class="card-value green">${running}</div></div>
    <div class="card"><div class="card-title">Unreachable</div><div class="card-value ${unreachable ? 'red' : ''}">${unreachable}</div></div>
    <div class="card"><div class="card-title">Unknown</div><div class="card-value ${unknown ? 'yellow' : ''}">${unknown}</div></div>
  `;
}

// ── detail pane ───────────────────────────────────────────────────────────────
function selectCluster(id) {
  selectedId = id;
  renderSidebar();
  document.getElementById('cluster-detail').classList.remove('hidden');
  document.getElementById('empty-state').classList.add('hidden');

  const c = clusters.find(x => x.id === id);
  if (c) {
    document.getElementById('detail-title').textContent = c.name;
    renderMetadata(c);
  }
  loadAllTabs(id);
}

function loadAllTabs(id) {
  loadHealth(id);
  loadCollections(id);
  loadComponents(id);
  loadMetrics(id);
  loadLogs(id);
}

function renderMetadata(c) {
  const rows = [
    ['ID',                c.id],
    ['Name',              esc(c.name)],
    ['Deployment Type',   c.deployment_type],
    ['Status',            badge(c.status)],
    ['Milvus Host',       c.milvus_host],
    ['Milvus Port',       c.milvus_port],
    ['Milvus Version',    c.milvus_version || '<span style="color:var(--muted)">Unknown</span>'],
    ['Created At',        fmtDate(c.created_at)],
    ['Last Health Check', c.last_health_check ? fmtDate(c.last_health_check) : '<span style="color:var(--muted)">Never</span>'],
  ];
  document.getElementById('meta-table').innerHTML =
    rows.map(([k, v]) => `<tr><td>${k}</td><td>${v}</td></tr>`).join('');
}

// ── health tab ────────────────────────────────────────────────────────────────
async function loadHealth(id) {
  const el = document.getElementById('health-body');
  el.innerHTML = '<p class="info">Loading…</p>';
  try {
    const d = await api(`/clusters/${id}/health`);
    const ok = d.milvus_connected && d.status === 'healthy';
    el.innerHTML = `
      <div class="health-card">
        <div class="health-status-row">
          <span class="dot ${ok ? 'dot-running' : 'dot-unreachable'}" style="width:11px;height:11px"></span>
          <span class="health-label">${ok ? 'Healthy' : 'Unreachable'}</span>
          ${badge(d.status)}
        </div>
        <table class="kv-table">
          <tr><td>Connected</td><td>${d.milvus_connected ? '✓ Yes' : '✗ No'}</td></tr>
          <tr><td>Milvus Version</td><td>${d.milvus_version || 'N/A'}</td></tr>
          <tr><td>Checked At</td><td>${fmtDate(d.checked_at)}</td></tr>
          ${d.error ? `<tr><td>Error</td><td style="color:var(--red)">${esc(d.error)}</td></tr>` : ''}
        </table>
      </div>`;
    // sync sidebar dot
    const c = clusters.find(x => x.id === id);
    if (c) { c.status = ok ? 'running' : 'unreachable'; c.last_health_check = d.checked_at; renderSidebar(); renderCards(); renderMetadata(c); }
  } catch (e) {
    el.innerHTML = `<p style="color:var(--red)">Error: ${esc(e.message)}</p>`;
  }
}

function checkHealth() {
  if (!selectedId) return;
  loadHealth(selectedId);
  switchTab('health', document.querySelector('.tab:nth-child(2)'));
}

// ── collections tab ───────────────────────────────────────────────────────────
async function loadCollections(id) {
  const el = document.getElementById('collections-body');
  el.innerHTML = '<p class="info">Loading…</p>';
  try {
    const d = await api(`/clusters/${id}/collections`);
    if (d.error) { el.innerHTML = `<p style="color:var(--red)">Error: ${esc(d.error)}</p>`; return; }
    if (!d.collections.length) { el.innerHTML = '<p class="info">No collections found.</p>'; return; }
    el.innerHTML = `
      <p class="info">${d.total} collection(s)</p>
      <table>
        <thead><tr><th>Name</th><th>Row Count</th><th>Load State</th></tr></thead>
        <tbody>
          ${d.collections.map(c => `
            <tr>
              <td>${esc(c.name)}</td>
              <td>${c.row_count >= 0 ? c.row_count.toLocaleString() : 'N/A'}</td>
              <td>${loadStateBadge(c.load_state)}</td>
            </tr>`).join('')}
        </tbody>
      </table>`;
  } catch (e) { el.innerHTML = `<p style="color:var(--red)">Error: ${esc(e.message)}</p>`; }
}

// ── components tab ────────────────────────────────────────────────────────────
async function loadComponents(id) {
  const el = document.getElementById('components-body');
  el.innerHTML = '<p class="info">Loading…</p>';
  try {
    const d = await api(`/clusters/${id}/components`);
    if (d.error) { el.innerHTML = `<p style="color:var(--red)">Error: ${esc(d.error)}</p>`; return; }
    el.innerHTML = `
      <table>
        <thead><tr><th>Container</th><th>Status</th><th>Health</th><th>Image</th><th>Started</th></tr></thead>
        <tbody>
          ${d.components.map(c => `
            <tr>
              <td>${esc(c.name)}</td>
              <td>${containerBadge(c.status)}</td>
              <td>${healthBadge(c.health)}</td>
              <td style="font-family:monospace;font-size:.78rem">${esc(c.image || '')}</td>
              <td style="color:var(--muted);font-size:.78rem">${c.started_at ? fmtDate(c.started_at) : ''}</td>
            </tr>`).join('')}
        </tbody>
      </table>`;
  } catch (e) { el.innerHTML = `<p style="color:var(--red)">Error: ${esc(e.message)}</p>`; }
}

// ── metrics tab ───────────────────────────────────────────────────────────────
async function loadMetrics(id) {
  const el = document.getElementById('metrics-body');
  el.innerHTML = '<p class="info">Loading…</p>';
  try {
    const d = await api(`/clusters/${id}/metrics`);
    if (d.error) { el.innerHTML = `<p style="color:var(--red)">Error: ${esc(d.error)}</p>`; return; }
    if (!d.containers.length) { el.innerHTML = '<p class="info">No metrics available.</p>'; return; }

    const cards = d.containers.map(c => {
      if (c.error) return `<div class="metric-card"><h4>${esc(c.name)}</h4><p style="color:var(--red);font-size:.82rem">${esc(c.error)}</p></div>`;
      const cpuCls = c.cpu_percent > 80 ? 'hi' : c.cpu_percent > 50 ? 'md' : '';
      const memCls = c.memory_percent > 80 ? 'hi' : c.memory_percent > 50 ? 'md' : '';
      return `
        <div class="metric-card">
          <h4>${esc(c.name)}</h4>
          <div class="metric-row"><span class="lbl">CPU</span><span>${c.cpu_percent}%</span></div>
          <div class="progress-bar"><div class="progress-fill ${cpuCls}" style="width:${Math.min(c.cpu_percent,100)}%"></div></div>
          <div class="metric-row" style="margin-top:.55rem">
            <span class="lbl">Memory</span>
            <span>${c.memory_usage_mb} / ${c.memory_limit_mb} MB (${c.memory_percent}%)</span>
          </div>
          <div class="progress-bar"><div class="progress-fill ${memCls}" style="width:${Math.min(c.memory_percent,100)}%"></div></div>
        </div>`;
    }).join('');
    el.innerHTML = `<div class="metric-grid">${cards}</div>`;
  } catch (e) { el.innerHTML = `<p style="color:var(--red)">Error: ${esc(e.message)}</p>`; }
}

// ── logs tab ──────────────────────────────────────────────────────────────────
async function loadLogs(id) {
  const el = document.getElementById('logs-body');
  el.textContent = 'Loading…';
  try {
    const d = await api(`/clusters/${id}/logs`);
    if (d.error) { el.textContent = `Error: ${d.error}`; return; }
    if (!d.logs.length) { el.textContent = 'No logs available.'; return; }
    el.innerHTML = d.logs.map(l =>
      `<span><span class="log-cname">[${esc(l.container)}]</span>${esc(l.log)}\n</span>`
    ).join('');
    el.scrollTop = el.scrollHeight;
  } catch (e) { el.textContent = `Error: ${e.message}`; }
}

// ── tab switching ─────────────────────────────────────────────────────────────
function switchTab(name, btn) {
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
  document.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));
  if (btn) btn.classList.add('active');
  const pane = document.getElementById(`pane-${name}`);
  if (pane) pane.classList.add('active');
}

// ── delete cluster ────────────────────────────────────────────────────────────
async function deleteCluster() {
  if (!selectedId) return;
  const c = clusters.find(x => x.id === selectedId);
  if (!confirm(`Delete cluster "${c?.name}"?`)) return;
  try {
    await api(`/clusters/${selectedId}`, { method: 'DELETE' });
    selectedId = null;
    document.getElementById('cluster-detail').classList.add('hidden');
    document.getElementById('empty-state').classList.remove('hidden');
    await loadClusters();
  } catch (e) { alert(`Delete failed: ${e.message}`); }
}

// ── add cluster modal ─────────────────────────────────────────────────────────
function openAddModal()  { document.getElementById('modal-wrap').classList.remove('hidden'); }
function closeModal()    { document.getElementById('modal-wrap').classList.add('hidden'); }

async function submitAdd(e) {
  e.preventDefault();
  const fd = new FormData(e.target);
  const body = Object.fromEntries(fd);
  body.milvus_port = parseInt(body.milvus_port, 10);
  if (!body.milvus_version) delete body.milvus_version;
  try {
    await api('/clusters/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    closeModal();
    e.target.reset();
    await loadClusters();
  } catch (err) { alert(`Failed to add cluster: ${err.message}`); }
}

// ── helpers ───────────────────────────────────────────────────────────────────
function esc(s) {
  return String(s ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

function fmtDate(iso) {
  return iso ? new Date(iso).toLocaleString() : 'N/A';
}

function badge(status) {
  const map = { running:'badge-green', healthy:'badge-green', unreachable:'badge-red', error:'badge-red', degraded:'badge-yellow', unknown:'badge-gray', stopped:'badge-gray' };
  return `<span class="badge ${map[status] || 'badge-gray'}">${esc(status)}</span>`;
}

function containerBadge(s) {
  if (s === 'running')   return `<span class="badge badge-green">running</span>`;
  if (s === 'not_found') return `<span class="badge badge-gray">not found</span>`;
  if (s === 'error')     return `<span class="badge badge-red">error</span>`;
  return `<span class="badge badge-yellow">${esc(s || '')}</span>`;
}

function healthBadge(h) {
  if (!h || h === 'none')   return '<span style="color:var(--muted)">—</span>';
  if (h === 'healthy')      return `<span class="badge badge-green">healthy</span>`;
  if (h === 'unhealthy')    return `<span class="badge badge-red">unhealthy</span>`;
  if (h === 'starting')     return `<span class="badge badge-yellow">starting</span>`;
  return `<span class="badge badge-gray">${esc(h)}</span>`;
}

function loadStateBadge(s) {
  if (!s) return '<span style="color:var(--muted)">—</span>';
  if (s.includes('Loaded') || s === '3') return `<span class="badge badge-green">Loaded</span>`;
  if (s.includes('Loading'))             return `<span class="badge badge-yellow">Loading</span>`;
  return `<span class="badge badge-gray">${esc(s)}</span>`;
}
