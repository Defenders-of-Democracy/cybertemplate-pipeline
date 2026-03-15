(function () {
  'use strict';

  var API_BASE = window.location.origin;
  
  // Helper to make API calls to the local server
  async function apiFetch(path, options = {}) {
    const url = path.startsWith('/') ? path : `/${path}`;
    return fetch(url, options);
  }
  var uploadedFiles = [];
  var currentHash = '';
  var manifestData = null;
  var clSelectedIds = new Set();
  var clEditingId = null;

  var sidebarLinks = document.querySelectorAll('.admin-sidebar__link');
  sidebarLinks.forEach(function (link) {
    link.addEventListener('click', function (e) {
      e.preventDefault();
      sidebarLinks.forEach(function (l) { l.classList.remove('active'); });
      link.classList.add('active');
      document.querySelectorAll('.admin-panel').forEach(function (p) { p.classList.remove('active'); });
      var panel = document.getElementById('panel-' + link.dataset.panel);
      if (panel) panel.classList.add('active');
      if (link.dataset.panel === 'dashboard') loadDashboard();
      if (link.dataset.panel === 'manage') loadManagePanel();
      if (link.dataset.panel === 'health') loadHealthPanel();
      if (link.dataset.panel === 'build') loadBuildStatus();
      if (link.dataset.panel === 'curated') loadCuratedPanel();
      if (link.dataset.panel === 'normalizer') loadNormalizerPanel();
      if (link.dataset.panel === 'provenance') loadProvenancePanel();
      if (link.dataset.panel === 'timeline') loadTimelinePanel();
      if (link.dataset.panel === 'pipeline') loadPipelinePanel();
      if (link.dataset.panel === 'settings') loadSettingsPanel();
      if (link.dataset.panel === 'dashboards') loadDashboardsPanel();
      if (link.dataset.panel === 'extractions') loadExtractionsPanel();
      if (link.dataset.panel === 'scratchpad') loadScratchpadPanel();
      if (link.dataset.panel === 'bookmark') loadBookmarkPanel();
    });
  });

  var navToggle = document.getElementById('nav-toggle');
  var navLinks = document.getElementById('nav-links');
  if (navToggle && navLinks) {
    navToggle.addEventListener('click', function () { navLinks.classList.toggle('open'); });
  }

  var uploadZone = document.getElementById('upload-zone');
  var fileInput = document.getElementById('file-input');
  var fileList = document.getElementById('file-list');

  uploadZone.addEventListener('click', function () { fileInput.click(); });
  uploadZone.addEventListener('dragover', function (e) { e.preventDefault(); uploadZone.classList.add('dragover'); });
  uploadZone.addEventListener('dragleave', function () { uploadZone.classList.remove('dragover'); });
  uploadZone.addEventListener('drop', function (e) {
    e.preventDefault();
    uploadZone.classList.remove('dragover');
    handleFiles(e.dataTransfer.files);
  });
  fileInput.addEventListener('change', function () { handleFiles(fileInput.files); });

  function handleFiles(files) {
    uploadedFiles = Array.from(files);
    renderFileList();
    if (uploadedFiles.length === 1) computeHash(uploadedFiles[0]);
  }

  function renderFileList() {
    fileList.innerHTML = '';
    uploadedFiles.forEach(function (f, i) {
      var li = document.createElement('li');
      li.className = 'file-list__item';
      li.innerHTML = '<div class="file-list__name">' + esc(f.name) + '</div>' +
        '<div class="file-list__size">' + fmtSize(f.size) + '</div>' +
        '<button class="btn btn--sm btn--secondary" data-idx="' + i + '">Remove</button>';
      fileList.appendChild(li);
    });
    fileList.querySelectorAll('button').forEach(function (btn) {
      btn.addEventListener('click', function () {
        uploadedFiles.splice(parseInt(btn.dataset.idx, 10), 1);
        renderFileList();
      });
    });
  }

  async function computeHash(file) {
    var hashEl = document.getElementById('ev-hash');
    hashEl.textContent = 'Computing SHA-256...';
    try {
      var buffer = await file.arrayBuffer();
      var hashBuffer = await crypto.subtle.digest('SHA-256', buffer);
      var hashArray = Array.from(new Uint8Array(hashBuffer));
      currentHash = hashArray.map(function (b) { return b.toString(16).padStart(2, '0'); }).join('');
      hashEl.textContent = 'SHA-256: ' + currentHash;
    } catch (e) {
      hashEl.textContent = 'Hash computation failed: ' + e.message;
    }
  }

  document.getElementById('evidence-form').addEventListener('submit', async function (e) {
    e.preventDefault();
    var status = document.getElementById('save-status');
    var hyps = Array.from(document.querySelectorAll('input[name="hyp"]:checked')).map(function (c) { return c.value; });
    var tags = document.getElementById('ev-tags').value.split(',').map(function (t) { return t.trim(); }).filter(Boolean);

    var metadata = {
      title: document.getElementById('ev-title').value,
      url: document.getElementById('ev-url').value,
      summary: document.getElementById('ev-summary').value,
      hypothesis_badges: hyps,
      sector: document.getElementById('ev-sector').value,
      confidence: document.getElementById('ev-confidence').value,
      tags: tags,
      chain_of_custody: {
        author: document.getElementById('ev-author').value,
        collection_date: document.getElementById('ev-date').value,
        original_source: document.getElementById('ev-source').value
      },
      integrity: { sha256: currentHash, computed_at: new Date().toISOString() }
    };

    if (!metadata.title) {
      status.innerHTML = '<div class="badge badge--crimson">Title is required</div>';
      return;
    }

    var formData = new FormData();
    formData.append('metadata', JSON.stringify(metadata));
    uploadedFiles.forEach(function (f) { formData.append('files', f); });

    status.innerHTML = '<div class="badge badge--navy">Saving...</div>';

    try {
      var res = await apiFetch('/api/evidence', { method: 'POST', body: formData });
      if (!res.ok) throw new Error('Server returned ' + res.status);
      var result = await res.json();
      status.innerHTML = '<div class="badge badge--success">' + esc(result.message || 'Saved') + '</div>';
      clearForm();
    } catch (err) {
      saveLocally(metadata);
      status.innerHTML = '<div class="badge badge--gold">Saved locally (API not running). Run api_server.py to sync.</div>';
    }
  });

  function saveLocally(metadata) {
    var local = JSON.parse(localStorage.getItem('pending_evidence') || '[]');
    metadata.id = Date.now();
    metadata.created = new Date().toISOString();
    local.push(metadata);
    localStorage.setItem('pending_evidence', JSON.stringify(local));
  }

  function clearForm() {
    document.getElementById('evidence-form').reset();
    uploadedFiles = [];
    currentHash = '';
    document.getElementById('file-list').innerHTML = '';
    document.getElementById('ev-hash').textContent = 'Upload a file to compute hash...';
  }

  document.getElementById('btn-clear-form').addEventListener('click', clearForm);

  var tierLookup = {};
  var manageSelectedIds = new Set();

  function loadManagePanel() {
    // Fetch tier data and manifest in parallel
    var tierPromise = apiFetch('/api/tiers').then(function (r) { return r.json(); }).catch(function () { return { tiers: {} }; });
    var manifestPromise = fetch('evidence_manifest.json').then(function (r) { return r.json(); });

    Promise.all([tierPromise, manifestPromise])
      .then(function (results) {
        var tierData = results[0];
        manifestData = results[1];
        tierLookup = tierData.tiers || {};
        manageSelectedIds.clear();
        updateBatchBar();
        renderManageTable(manifestData.items || []);
      })
      .catch(function () {
        document.getElementById('manage-tbody').innerHTML = '<tr><td colspan="9" style="text-align:center;padding:40px;color:var(--color-text-muted)">Could not load manifest</td></tr>';
      });
  }

  function getTierClass(tier) {
    if (tier === 'T1') return 'tier-select--T1';
    if (tier === 'T2') return 'tier-select--T2';
    if (tier === 'T3') return 'tier-select--T3';
    return 'tier-select--T4';
  }

  function updateBatchBar() {
    var bar = document.getElementById('manage-batch-bar');
    var countEl = document.getElementById('manage-batch-count');
    if (!bar) return;
    if (manageSelectedIds.size > 0) {
      bar.style.display = 'flex';
      countEl.textContent = manageSelectedIds.size + ' selected';
    } else {
      bar.style.display = 'none';
    }
  }

  function onTierChange(eid, newTier) {
    tierLookup[eid] = newTier;
    // Update the select styling
    var sel = document.querySelector('[data-tier-eid="' + eid + '"]');
    if (sel) { sel.className = 'tier-select ' + getTierClass(newTier); }
    // POST to API
    apiFetch('/api/tiers', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id: eid, tier: newTier })
    }).catch(function (err) { console.error('Tier update failed:', err); });
  }

  function renderManageTable(items) {
    var tbody = document.getElementById('manage-tbody');
    var html = '';
    var shown = items.slice(0, 200);
    shown.forEach(function (item, idx) {
      var eid = item.id || ('E-' + String(idx + 1).padStart(3, '0'));
      var hyps = (item.hypothesis_badges || []).join(', ');
      var conf = item.confidence || 'medium';
      var hasHash = item.integrity && item.integrity.sha256;
      var isFeatured = item.featured ? ' <span class="badge badge--crimson">Featured</span>' : '';
      var tier = tierLookup[eid] || item.tier || '';
      var tierCls = getTierClass(tier);
      var checked = manageSelectedIds.has(eid) ? ' checked' : '';
      html += '<tr>';
      html += '<td><input type="checkbox" class="manage-row-check" data-eid="' + esc(String(eid)) + '"' + checked + '></td>';
      html += '<td><code style="font-size:0.75rem">' + esc(String(eid)) + '</code></td>';
      html += '<td style="max-width:280px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="' + esc(item.title || '') + '">' + esc(item.title || '(Untitled)') + isFeatured + '</td>';
      html += '<td>' + esc(hyps) + '</td>';
      html += '<td>' + esc(item.sector || '') + '</td>';
      html += '<td><span class="badge badge--' + (conf === 'high' ? 'crimson' : conf === 'low' ? 'gold' : 'navy') + '">' + conf + '</span></td>';
      html += '<td><select class="tier-select ' + tierCls + '" data-tier-eid="' + esc(String(eid)) + '">';
      html += '<option value=""' + (!tier ? ' selected' : '') + '>--</option>';
      html += '<option value="T1"' + (tier === 'T1' ? ' selected' : '') + '>T1 Smoking Gun</option>';
      html += '<option value="T2"' + (tier === 'T2' ? ' selected' : '') + '>T2 Strong</option>';
      html += '<option value="T3"' + (tier === 'T3' ? ' selected' : '') + '>T3 Contextual</option>';
      html += '<option value="T4"' + (tier === 'T4' ? ' selected' : '') + '>T4 Raw</option>';
      html += '</select></td>';
      html += '<td>' + (hasHash ? '<span class="badge badge--success">Verified</span>' : '<span class="badge badge--gold">No hash</span>') + '</td>';
      html += '<td><a href="evidence-browser.html?id=' + esc(String(eid)) + '" class="btn btn--sm btn--secondary">View</a></td>';
      html += '</tr>';
    });
    tbody.innerHTML = html;
    document.getElementById('manage-count').textContent = items.length + ' total items' + (items.length > 200 ? ' (showing first 200)' : '');

    // Wire tier dropdowns
    tbody.querySelectorAll('.tier-select').forEach(function (sel) {
      sel.addEventListener('change', function () {
        onTierChange(sel.dataset.tierEid, sel.value);
      });
    });

    // Wire row checkboxes
    tbody.querySelectorAll('.manage-row-check').forEach(function (cb) {
      cb.addEventListener('change', function () {
        if (cb.checked) { manageSelectedIds.add(cb.dataset.eid); }
        else { manageSelectedIds.delete(cb.dataset.eid); }
        updateBatchBar();
      });
    });
  }

  // Select-all checkbox
  var selectAllCb = document.getElementById('manage-select-all');
  if (selectAllCb) {
    selectAllCb.addEventListener('change', function () {
      var checks = document.querySelectorAll('.manage-row-check');
      checks.forEach(function (cb) {
        cb.checked = selectAllCb.checked;
        if (selectAllCb.checked) { manageSelectedIds.add(cb.dataset.eid); }
        else { manageSelectedIds.delete(cb.dataset.eid); }
      });
      updateBatchBar();
    });
  }

  // Batch apply tier
  var batchApplyBtn = document.getElementById('manage-batch-apply');
  if (batchApplyBtn) {
    batchApplyBtn.addEventListener('click', function () {
      var tierVal = document.getElementById('manage-batch-tier').value;
      if (!tierVal) return;
      var ids = Array.from(manageSelectedIds);
      if (!ids.length) return;
      // Update each locally + send batch POST
      ids.forEach(function (eid) {
        tierLookup[eid] = tierVal;
        var sel = document.querySelector('[data-tier-eid="' + eid + '"]');
        if (sel) { sel.value = tierVal; sel.className = 'tier-select ' + getTierClass(tierVal); }
      });
      apiFetch('/api/tiers', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ids: ids, tier: tierVal })
      }).catch(function (err) { console.error('Batch tier update failed:', err); });
    });
  }

  // Batch clear selection
  var batchClearBtn = document.getElementById('manage-batch-clear');
  if (batchClearBtn) {
    batchClearBtn.addEventListener('click', function () {
      manageSelectedIds.clear();
      document.querySelectorAll('.manage-row-check').forEach(function (cb) { cb.checked = false; });
      if (selectAllCb) selectAllCb.checked = false;
      updateBatchBar();
    });
  }

  var searchInput = document.getElementById('manage-search');
  if (searchInput) {
    searchInput.addEventListener('input', function () {
      if (!manifestData) return;
      var q = searchInput.value.toLowerCase();
      if (!q) { renderManageTable(manifestData.items); return; }
      var filtered = manifestData.items.filter(function (item) {
        return (item.title || '').toLowerCase().includes(q) ||
          (item.summary || '').toLowerCase().includes(q) ||
          (item.tags || []).join(' ').toLowerCase().includes(q);
      });
      renderManageTable(filtered);
    });
  }

  function loadHealthPanel() {
    fetch('evidence_manifest.json')
      .then(function (r) { return r.json(); })
      .then(function (data) {
        manifestData = data;
        renderHealthSummary(data.items || []);
        renderHealthTable(data.items || [], 'all');
      }).catch(function () {});
  }

  function getItemIssues(item) {
    var issues = [];
    if (!(item.path || '').startsWith('archives/')) issues.push('no-archive');
    if (!(item.integrity || {}).sha256 && !item.sha256) issues.push('no-hash');
    if (!(item.chain_of_custody || {}).author && !item.author) issues.push('no-author');
    if (!(item.chain_of_custody || {}).collection_date && !item.created) issues.push('no-date');
    if (!item.summary && !item.excerpt) issues.push('no-summary');
    if (!item.hypothesis_badges || !item.hypothesis_badges.length) issues.push('no-hypothesis');
    return issues;
  }

  var ISSUE_LABELS = { 'no-archive': 'No archive', 'no-hash': 'No hash', 'no-author': 'No author', 'no-date': 'No date', 'no-summary': 'No summary', 'no-hypothesis': 'No hypothesis' };
  var ISSUE_COLORS = { 'no-archive': 'crimson', 'no-hash': 'gold', 'no-author': 'gold', 'no-date': 'gold', 'no-summary': 'gold', 'no-hypothesis': 'crimson' };

  function renderHealthSummary(items) {
    var counts = { healthy: 0, 'no-archive': 0, 'no-hash': 0 };
    items.forEach(function (item) {
      var issues = getItemIssues(item);
      if (!issues.length) { counts.healthy++; return; }
      issues.forEach(function (i) { counts[i] = (counts[i] || 0) + 1; });
    });
    var el = document.getElementById('health-summary');
    el.innerHTML = '<div class="card" style="text-align:center"><div style="font-size:2rem;font-weight:800;color:var(--color-success)">' + counts.healthy + '</div><div style="font-size:0.8125rem;color:var(--color-text-muted)">Fully Verified</div></div>' +
      '<div class="card" style="text-align:center"><div style="font-size:2rem;font-weight:800;color:var(--color-crimson)">' + counts['no-archive'] + '</div><div style="font-size:0.8125rem;color:var(--color-text-muted)">Missing Archive</div></div>' +
      '<div class="card" style="text-align:center"><div style="font-size:2rem;font-weight:800;color:var(--color-gold)">' + counts['no-hash'] + '</div><div style="font-size:0.8125rem;color:var(--color-text-muted)">Missing Hash</div></div>';
  }

  function renderHealthTable(items, filter) {
    var tbody = document.getElementById('health-tbody');
    var filtered = [];
    items.forEach(function (item, idx) {
      var issues = getItemIssues(item);
      if (!issues.length) return;
      if (filter !== 'all' && issues.indexOf(filter) === -1) return;
      filtered.push({ item: item, idx: idx, issues: issues });
    });
    document.getElementById('health-count').textContent = filtered.length + ' items with issues';
    var html = '';
    filtered.slice(0, 300).forEach(function (entry) {
      var item = entry.item;
      var eid = item.id || ('E-' + String(entry.idx + 1).padStart(3, '0'));
      html += '<tr><td><code style="font-size:0.75rem">' + esc(String(eid)) + '</code></td>';
      html += '<td style="max-width:280px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' + esc(item.title || '(Untitled)') + '</td>';
      html += '<td>';
      entry.issues.forEach(function (iss) {
        html += '<span class="badge badge--' + ISSUE_COLORS[iss] + '" style="margin-right:4px">' + ISSUE_LABELS[iss] + '</span>';
      });
      html += '</td><td><a href="evidence-browser.html?id=' + esc(String(eid)) + '" class="btn btn--sm btn--secondary">View</a></td></tr>';
    });
    tbody.innerHTML = html;
  }

  var healthFilter = document.getElementById('health-filter');
  if (healthFilter) {
    healthFilter.addEventListener('change', function () {
      if (manifestData) renderHealthTable(manifestData.items || [], healthFilter.value);
    });
  }

  function loadCuratedPanel() {
    if (!manifestData) {
      fetch('evidence_manifest.json').then(function (r) { return r.json(); }).then(function (d) {
        manifestData = d;
        renderCuratedEvidence(d.items || []);
        renderExistingLists(d.curated_lists || []);
      });
    } else {
      renderCuratedEvidence(manifestData.items || []);
      renderExistingLists(manifestData.curated_lists || []);
    }
  }

  function renderCuratedEvidence(items, searchQ, filterHyp) {
    var container = document.getElementById('cl-items-list');
    var html = '';
    var shown = 0;
    items.forEach(function (item, idx) {
      var eid = String(item.id || ('E-' + String(idx + 1).padStart(3, '0')));
      var title = item.title || '(Untitled)';
      var hyps = item.hypothesis_badges || [];

      if (searchQ && !title.toLowerCase().includes(searchQ) && !eid.toLowerCase().includes(searchQ)) return;
      if (filterHyp && hyps.indexOf(filterHyp) === -1) return;

      var isSelected = clSelectedIds.has(eid);
      shown++;
      if (shown > 500) return;

      html += '<div class="cl-item' + (isSelected ? ' selected' : '') + '" data-eid="' + esc(eid) + '">';
      html += '<input type="checkbox" class="cl-item__check"' + (isSelected ? ' checked' : '') + '>';
      html += '<div class="cl-item__title">';
      html += '<strong style="font-size:0.75rem;color:var(--color-text-muted);margin-right:6px">' + esc(eid) + '</strong>';
      html += esc(title.substring(0, 80));
      html += '</div>';
      html += '<div class="cl-item__badges">';
      hyps.forEach(function (h) {
        html += '<span class="badge badge--navy" style="font-size:0.625rem">' + h + '</span>';
      });
      if (item.featured) html += '<span class="badge badge--crimson" style="font-size:0.625rem">Featured</span>';
      html += '</div></div>';
    });
    container.innerHTML = html || '<div style="padding:40px;text-align:center;color:var(--color-text-muted)">No items match filters</div>';
    updateSelectedCount();

    container.querySelectorAll('.cl-item').forEach(function (el) {
      el.addEventListener('click', function () {
        var eid = el.dataset.eid;
        if (clSelectedIds.has(eid)) {
          clSelectedIds.delete(eid);
          el.classList.remove('selected');
          el.querySelector('.cl-item__check').checked = false;
        } else {
          clSelectedIds.add(eid);
          el.classList.add('selected');
          el.querySelector('.cl-item__check').checked = true;
        }
        updateSelectedCount();
      });
    });
  }

  function updateSelectedCount() {
    var el = document.getElementById('cl-selected-count');
    if (el) el.textContent = clSelectedIds.size + ' selected';
  }

  var clSearch = document.getElementById('cl-search');
  var clFilterHyp = document.getElementById('cl-filter-hyp');
  if (clSearch) clSearch.addEventListener('input', function () { if (manifestData) renderCuratedEvidence(manifestData.items || [], clSearch.value.toLowerCase(), clFilterHyp.value); });
  if (clFilterHyp) clFilterHyp.addEventListener('change', function () { if (manifestData) renderCuratedEvidence(manifestData.items || [], (clSearch ? clSearch.value.toLowerCase() : ''), clFilterHyp.value); });

  function renderExistingLists(lists) {
    var container = document.getElementById('cl-existing-lists');
    if (!lists.length) {
      container.innerHTML = '<p style="color:var(--color-text-muted)">No curated lists yet. Create one above.</p>';
      return;
    }
    var html = '';
    lists.forEach(function (cl) {
      var hypLabel = cl.hypothesis ? ' &rarr; ' + cl.hypothesis : '';
      html += '<div class="cl-list-card' + (cl.featured ? ' featured' : '') + '">';
      html += '<div style="display:flex;justify-content:space-between;align-items:start">';
      html += '<div><strong>' + esc(cl.name) + '</strong>' + hypLabel;
      if (cl.featured) html += ' <span class="badge badge--crimson">Featured</span>';
      html += '<div style="font-size:0.8125rem;color:var(--color-text-muted);margin-top:4px">' + (cl.evidence_ids || []).length + ' items';
      if (cl.sector) html += ' &bull; ' + esc(cl.sector);
      html += ' &bull; Position: ' + esc(cl.chapter_position || 'sidebar');
      html += '</div>';
      if (cl.description) html += '<div style="font-size:0.8125rem;color:var(--color-text-secondary);margin-top:4px">' + esc(cl.description) + '</div>';
      html += '</div>';
      html += '<div class="cl-actions">';
      html += '<button class="btn btn--sm btn--secondary" data-edit-list="' + esc(cl.id) + '">Edit</button>';
      html += '<button class="btn btn--sm btn--secondary" data-delete-list="' + esc(cl.id) + '" style="color:var(--color-crimson)">Delete</button>';
      html += '</div></div></div>';
    });
    container.innerHTML = html;

    container.querySelectorAll('[data-edit-list]').forEach(function (btn) {
      btn.addEventListener('click', function () { editCuratedList(btn.dataset.editList); });
    });
    container.querySelectorAll('[data-delete-list]').forEach(function (btn) {
      btn.addEventListener('click', function () { deleteCuratedList(btn.dataset.deleteList); });
    });
  }

  function editCuratedList(listId) {
    var lists = (manifestData || {}).curated_lists || [];
    var cl = lists.find(function (l) { return l.id === listId; });
    if (!cl) return;

    clEditingId = cl.id;
    document.getElementById('cl-name').value = cl.name;
    document.getElementById('cl-hypothesis').value = cl.hypothesis || '';
    document.getElementById('cl-sector').value = cl.sector || '';
    document.getElementById('cl-position').value = cl.chapter_position || 'sidebar';
    document.getElementById('cl-description').value = cl.description || '';
    document.getElementById('cl-featured').checked = !!cl.featured;

    clSelectedIds = new Set((cl.evidence_ids || []).map(String));
    renderCuratedEvidence(manifestData.items || []);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  async function deleteCuratedList(listId) {
    if (!confirm('Delete this curated list?')) return;
    try {
      await apiFetch('/api/curated-lists/' + listId, { method: 'DELETE' });
    } catch (e) {}
    if (manifestData) {
      manifestData.curated_lists = (manifestData.curated_lists || []).filter(function (l) { return l.id !== listId; });
    }
    renderExistingLists(manifestData ? manifestData.curated_lists || [] : []);
  }

  document.getElementById('btn-save-list').addEventListener('click', async function () {
    var name = document.getElementById('cl-name').value.trim();
    if (!name) {
      document.getElementById('cl-save-status').innerHTML = '<div class="badge badge--crimson">List name is required</div>';
      return;
    }

    var payload = {
      id: clEditingId || undefined,
      name: name,
      hypothesis: document.getElementById('cl-hypothesis').value,
      sector: document.getElementById('cl-sector').value,
      chapter_position: document.getElementById('cl-position').value,
      description: document.getElementById('cl-description').value,
      featured: document.getElementById('cl-featured').checked,
      evidence_ids: Array.from(clSelectedIds),
      display_mode: document.getElementById('cl-position').value
    };

    try {
      var res = await apiFetch('/api/curated-lists', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      var result = await res.json();
      document.getElementById('cl-save-status').innerHTML = '<div class="badge badge--success">' + esc(result.message || 'Saved') + '</div>';

      clEditingId = null;
      document.getElementById('cl-name').value = '';
      clSelectedIds.clear();
      updateSelectedCount();

      fetch('evidence_manifest.json').then(function (r) { return r.json(); }).then(function (d) {
        manifestData = d;
        renderExistingLists(d.curated_lists || []);
        renderCuratedEvidence(d.items || []);
      });
    } catch (e) {
      document.getElementById('cl-save-status').innerHTML = '<div class="badge badge--gold">API not running. Start api_server.py to save lists.</div>';
    }
  });

  document.getElementById('btn-clear-list').addEventListener('click', function () {
    clEditingId = null;
    document.getElementById('cl-name').value = '';
    document.getElementById('cl-description').value = '';
    document.getElementById('cl-hypothesis').value = '';
    document.getElementById('cl-sector').value = '';
    document.getElementById('cl-featured').checked = false;
    clSelectedIds.clear();
    updateSelectedCount();
    if (manifestData) renderCuratedEvidence(manifestData.items || []);
  });

  document.getElementById('btn-publish-lists').addEventListener('click', async function () {
    try {
      var res = await apiFetch('/api/curated-lists/publish', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
      var result = await res.json();
      alert(result.message || 'Published');
    } catch (e) {
      alert('API not running. Start api_server.py first.');
    }
  });

  var normFormatData = null;

  async function loadNormalizerPanel() {
    try {
      var fmtRes = await apiFetch('/api/normalize/formats');
      normFormatData = await fmtRes.json();
    } catch (e) {
      normFormatData = null;
    }
  }

  document.getElementById('btn-norm-scan').addEventListener('click', async function () {
    var container = document.getElementById('norm-scan-results');
    container.innerHTML = '<div class="badge badge--navy">Scanning...</div>';

    try {
      if (!normFormatData) {
        var fmtRes = await apiFetch('/api/normalize/formats');
        normFormatData = await fmtRes.json();
      }

      var res = await apiFetch('/api/normalize/scan');
      var data = await res.json();
      renderNormScanResults(data.files || [], container);
    } catch (e) {
      container.innerHTML = '<div class="badge badge--gold">API not running. Start api_server.py first.</div>';
    }
  });

  function renderNormScanResults(files, container) {
    if (!files.length) {
      container.innerHTML = '<p style="color:var(--color-text-muted)">No CSV files found to normalize.</p>';
      return;
    }

    var html = '';
    files.forEach(function (f) {
      if (f.error) {
        html += '<div class="prov-card"><strong>' + esc(f.filename) + '</strong> &mdash; Error: ' + esc(f.error) + '</div>';
        return;
      }

      var canNorm = f.can_normalize;
      var fmt = f.detected_format || 'unknown';
      var fmtLabel = f.format_label || fmt;
      var defaultCols = (f.default_columns || []);
      var allCols = (f.all_available_columns || []);
      var fileId = f.filename.replace(/[^a-zA-Z0-9]/g, '_');

      html += '<div class="prov-card" id="norm-file-' + fileId + '">';
      html += '<div class="prov-card__header">';
      html += '<div class="prov-card__title">' + esc(f.filename) + '</div>';
      html += '<span class="badge badge--' + (canNorm ? 'navy' : 'gold') + '">' + esc(fmtLabel) + '</span>';
      html += '</div>';
      html += '<div class="prov-grid">';
      html += '<div><span class="prov-label">Size</span><br>' + esc(f.file_size_human) + '</div>';
      html += '<div><span class="prov-label">Rows</span><br>' + f.total_rows + '</div>';
      html += '<div><span class="prov-label">Source columns</span><br>' + f.total_columns + '</div>';
      html += '<div><span class="prov-label">Populated</span><br>' + f.populated_columns + ' / ' + f.total_columns + '</div>';
      html += '</div>';
      html += '<div class="prov-card__hash" style="margin-top:8px">SHA-256: ' + esc(f.source_sha256) + '</div>';

      if (canNorm && allCols.length) {
        html += '<div style="margin-top:12px"><span class="prov-label">Choose columns to keep</span>';
        html += '<div style="font-size:0.75rem;color:var(--color-text-muted);margin-bottom:6px">Click to toggle. Blue-bordered = default selection. Source file stays untouched in rawdata.</div>';
        html += '<div class="col-picker" data-fileid="' + fileId + '">';
        allCols.forEach(function (col) {
          var isDefault = defaultCols.indexOf(col) !== -1;
          html += '<span class="col-chip' + (isDefault ? ' selected default' : '') + '" data-col="' + esc(col) + '">' + esc(col) + '</span>';
        });
        html += '</div>';
        html += '<button class="btn btn--primary" data-normalize="' + esc(f.filepath) + '" data-fileid="' + fileId + '" data-format="' + esc(fmt) + '">Normalize &amp; Hash</button>';
        html += ' <button class="btn btn--sm btn--secondary" data-select-defaults="' + fileId + '">Reset to Defaults</button>';
      } else if (!canNorm) {
        html += '<div style="margin-top:8px;font-size:0.8125rem;color:var(--color-text-muted)">No normalizer for this format. File will be preserved as-is.</div>';
      }

      html += '</div>';
    });

    container.innerHTML = html;

    container.querySelectorAll('.col-chip').forEach(function (chip) {
      chip.addEventListener('click', function () {
        chip.classList.toggle('selected');
      });
    });

    container.querySelectorAll('[data-select-defaults]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var fid = btn.dataset.selectDefaults;
        var picker = container.querySelector('.col-picker[data-fileid="' + fid + '"]');
        if (!picker) return;
        picker.querySelectorAll('.col-chip').forEach(function (c) {
          if (c.classList.contains('default')) {
            c.classList.add('selected');
          } else {
            c.classList.remove('selected');
          }
        });
      });
    });

    container.querySelectorAll('[data-normalize]').forEach(function (btn) {
      btn.addEventListener('click', async function () {
        var filepath = btn.dataset.normalize;
        var fid = btn.dataset.fileid;
        var picker = container.querySelector('.col-picker[data-fileid="' + fid + '"]');
        var selectedCols = [];
        if (picker) {
          picker.querySelectorAll('.col-chip.selected').forEach(function (c) {
            selectedCols.push(c.dataset.col);
          });
        }
        if (!selectedCols.length) {
          alert('Select at least one column to keep.');
          return;
        }

        btn.disabled = true;
        btn.textContent = 'Normalizing...';
        var log = document.getElementById('norm-log');
        log.style.display = 'block';
        log.textContent = 'Normalizing ' + filepath + ' with ' + selectedCols.length + ' columns...\n';

    try {
      var res = await apiFetch('/api/normalize', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ filepath: filepath, selected_columns: selectedCols })
      });
          var result = await res.json();
          if (result.success) {
            var p = result.provenance;
            log.textContent += 'Format: ' + p.normalization.format_label + '\n';
            log.textContent += 'Source: ' + p.source.sha256.substring(0, 20) + '...\n';
            log.textContent += 'Output: ' + p.output.sha256.substring(0, 20) + '...\n';
            log.textContent += 'Columns: ' + p.source.total_columns + ' -> ' + p.normalization.columns_mapped + '\n';
            log.textContent += 'Rows: ' + p.normalization.rows_output + '\n';
            log.textContent += 'Output file: ' + p.output.filepath + '\n';
            log.textContent += 'DB saved: ' + (result.db_saved ? 'Yes' : 'No') + '\n';
            log.textContent += 'Manifest updated: ' + (result.manifest_updated ? 'Yes' : 'No') + '\n';
            log.textContent += '\nChain of custody:\n';
            (p.chain_of_custody.transformations || []).forEach(function (t) {
              log.textContent += '  - ' + t + '\n';
            });
            btn.textContent = 'Done';
            btn.classList.remove('btn--primary');
            btn.classList.add('btn--secondary');
          } else {
            log.textContent += 'Error: ' + (result.error || 'Unknown error') + '\n';
            btn.textContent = 'Retry';
            btn.disabled = false;
          }
        } catch (e) {
          log.textContent += 'Failed: ' + e.message + '\n';
          btn.textContent = 'Retry';
          btn.disabled = false;
        }
      });
    });
  }

  async function loadProvenancePanel() {
    var summaryEl = document.getElementById('prov-summary');
    var listEl = document.getElementById('prov-list');

    try {
      var res = await apiFetch('/api/provenance');
      var registry = await res.json();
      var datasets = registry.datasets || [];

      var totalSource = 0;
      var totalOutput = 0;
      datasets.forEach(function (d) {
        totalSource += (d.source || {}).size || 0;
        totalOutput += (d.output || {}).size || 0;
      });

      summaryEl.innerHTML =
        '<div class="card" style="text-align:center"><div style="font-size:2rem;font-weight:800;color:var(--color-navy)">' + datasets.length + '</div><div style="font-size:0.8125rem;color:var(--color-text-muted)">Tracked Datasets</div></div>' +
        '<div class="card" style="text-align:center"><div style="font-size:2rem;font-weight:800;color:var(--color-success)">' + datasets.filter(function (d) { return d.chain_of_custody && d.chain_of_custody.source_verified; }).length + '</div><div style="font-size:0.8125rem;color:var(--color-text-muted)">Hash-Verified</div></div>' +
        '<div class="card" style="text-align:center"><div style="font-size:2rem;font-weight:800;color:var(--color-text-secondary)">' + fmtSize(totalSource) + ' &rarr; ' + fmtSize(totalOutput) + '</div><div style="font-size:0.8125rem;color:var(--color-text-muted)">Data Reduction</div></div>';

      var html = '';
      datasets.forEach(function (d) {
        var src = d.source || {};
        var out = d.output || {};
        var norm = d.normalization || {};
        var coc = d.chain_of_custody || {};

        html += '<div class="prov-card">';
        html += '<div class="prov-card__header">';
        html += '<div class="prov-card__title">' + esc(src.filename || d.dataset_id) + '</div>';
        html += '<span class="badge badge--navy">' + esc(norm.format_label || '') + '</span>';
        html += '</div>';

        html += '<div class="prov-grid">';
        html += '<div>';
        html += '<span class="prov-label">Source</span><br>';
        html += esc(src.filename || '') + '<br>';
        html += '<span style="font-size:0.75rem;color:var(--color-text-muted)">' + (src.total_rows || 0) + ' rows, ' + (src.total_columns || 0) + ' cols, ' + (src.size_human || '') + '</span>';
        html += '</div>';
        html += '<div>';
        html += '<span class="prov-label">Normalized Output</span><br>';
        html += esc(out.filename || '') + '<br>';
        html += '<span style="font-size:0.75rem;color:var(--color-text-muted)">' + (norm.rows_output || 0) + ' rows, ' + (norm.columns_mapped || 0) + ' cols, ' + (out.size_human || '') + '</span>';
        html += '</div>';
        html += '</div>';

        html += '<div style="margin-top:8px">';
        html += '<div class="prov-card__hash">Source SHA-256: ' + esc(src.sha256 || 'N/A') + '</div>';
        html += '<div class="prov-card__hash">Output SHA-256: ' + esc(out.sha256 || 'N/A') + '</div>';
        html += '</div>';

        html += '<div style="margin-top:8px;font-size:0.8125rem">';
        html += '<span class="prov-label">Chain of Custody</span><br>';
        html += 'Ingested: ' + esc(coc.ingested_at || '') + '<br>';
        html += 'By: ' + esc(coc.ingested_by || '') + '<br>';
        html += 'Hash algorithm: ' + esc(coc.source_hash_algorithm || 'SHA-256') + '<br>';
        html += 'Verified: ' + (coc.source_verified ? '<span style="color:var(--color-success)">Yes</span>' : '<span style="color:var(--color-crimson)">No</span>');
        html += '</div>';

        if (coc.transformations && coc.transformations.length) {
          html += '<div style="margin-top:8px;font-size:0.8125rem">';
          html += '<span class="prov-label">Transformations</span>';
          html += '<ul style="margin:4px 0 0 16px;padding:0">';
          coc.transformations.forEach(function (t) {
            html += '<li style="font-size:0.75rem;color:var(--color-text-secondary)">' + esc(t) + '</li>';
          });
          html += '</ul></div>';
        }

        html += '</div>';
      });

      listEl.innerHTML = html || '<p style="color:var(--color-text-muted)">No datasets normalized yet. Use the Data Normalizer to process CSV files.</p>';
    } catch (e) {
      summaryEl.innerHTML = '';
      listEl.innerHTML = '<div class="badge badge--gold">API not running or no provenance data yet.</div>';
    }
  }

  var ingestZone = document.getElementById('ingest-zone');
  var ingestInput = document.getElementById('ingest-input');
  var ingestPreview = document.getElementById('ingest-preview');
  var ingestData = null;

  ingestZone.addEventListener('click', function () { ingestInput.click(); });
  ingestZone.addEventListener('dragover', function (e) { e.preventDefault(); ingestZone.classList.add('dragover'); });
  ingestZone.addEventListener('dragleave', function () { ingestZone.classList.remove('dragover'); });
  ingestZone.addEventListener('drop', function (e) {
    e.preventDefault();
    ingestZone.classList.remove('dragover');
    if (e.dataTransfer.files.length) previewIngestFile(e.dataTransfer.files[0]);
  });
  ingestInput.addEventListener('change', function () {
    if (ingestInput.files.length) previewIngestFile(ingestInput.files[0]);
  });

  function previewIngestFile(file) {
    var reader = new FileReader();
    reader.onload = function () {
      var text = reader.result;
      var rows = [];
      var format = 'unknown';

      if (file.name.endsWith('.json')) {
        try {
          var json = JSON.parse(text);
          rows = Array.isArray(json) ? json : (json.items || json.data || json.results || [json]);
          format = 'JSON';
        } catch (e) { rows = []; }
      } else {
        var lines = text.split('\n').filter(function (l) { return l.trim(); });
        if (lines.length > 1) {
          var headers = parseCSVLine(lines[0]);
          format = detectCSVFormat(headers);
          for (var i = 1; i < Math.min(lines.length, 6); i++) {
            var vals = parseCSVLine(lines[i]);
            var row = {};
            headers.forEach(function (h, idx) { row[h] = vals[idx] || ''; });
            rows.push(row);
          }
          ingestData = { headers: headers, format: format, totalRows: lines.length - 1, text: text };
        }
      }

      var html = '<div class="card">';
      html += '<h4 style="margin-bottom:8px">' + esc(file.name) + '</h4>';
      html += '<p style="font-size:0.875rem;color:var(--color-text-muted)">Detected format: <strong>' + format + '</strong>';
      if (ingestData) html += ' &mdash; ' + ingestData.totalRows + ' rows';
      html += '</p>';
      if (rows.length) {
        html += '<div class="table-wrapper" style="margin-top:12px;max-height:240px;overflow:auto"><table><thead><tr>';
        var keys = Object.keys(rows[0]).slice(0, 8);
        keys.forEach(function (k) { html += '<th>' + esc(k) + '</th>'; });
        html += '</tr></thead><tbody>';
        rows.slice(0, 5).forEach(function (r) {
          html += '<tr>';
          keys.forEach(function (k) { html += '<td style="font-size:0.75rem">' + esc(String(r[k] || '').substring(0, 60)) + '</td>'; });
          html += '</tr>';
        });
        html += '</tbody></table></div>';
      }
      html += '</div>';
      ingestPreview.innerHTML = html;
      document.getElementById('btn-ingest').disabled = false;
    };
    reader.readAsText(file);
  }

  function detectCSVFormat(headers) {
    var h = headers.join(',').toLowerCase();
    if (h.includes('ip_str') && h.includes('hostnames')) return 'Shodan CSV';
    if (h.includes('announcements') && h.includes('starttime')) return 'RIPEstat BGP';
    if (h.includes('ip') && h.includes('protocols')) return 'Censys CSV';
    return 'Generic CSV';
  }

  function parseCSVLine(line) {
    var result = []; var current = ''; var inQuotes = false;
    for (var i = 0; i < line.length; i++) {
      var ch = line[i];
      if (ch === '"') { inQuotes = !inQuotes; }
      else if (ch === ',' && !inQuotes) { result.push(current.trim()); current = ''; }
      else { current += ch; }
    }
    result.push(current.trim());
    return result;
  }

  document.getElementById('btn-ingest').addEventListener('click', async function () {
    if (!ingestData) return;
    var log = document.getElementById('ingest-log');
    log.style.display = 'block';
    log.textContent = 'Starting import...\n';

    var hyps = Array.from(document.querySelectorAll('input[name="ingest-hyp"]:checked')).map(function (c) { return c.value; });
    var sector = document.getElementById('ingest-sector').value;
    var source = document.getElementById('ingest-source').value;

    var lines = ingestData.text.split('\n').filter(function (l) { return l.trim(); });
    var headers = ingestData.headers;
    var imported = 0;
    var pending = JSON.parse(localStorage.getItem('pending_evidence') || '[]');

    for (var i = 1; i < lines.length; i++) {
      var vals = parseCSVLine(lines[i]);
      var row = {};
      headers.forEach(function (h, idx) { row[h] = vals[idx] || ''; });

      var title = row.ip_str || row.ip || row.title || row.resource || ('Row ' + i);
      var summary = '';
      if (ingestData.format === 'Shodan CSV') {
        summary = 'IP: ' + (row.ip_str || '') + ' | Ports: ' + (row.ports || '') + ' | Org: ' + (row.org || '');
        title = (row.ip_str || '') + ' — ' + (row.org || row.isp || 'Unknown');
      } else if (ingestData.format === 'RIPEstat BGP') {
        summary = 'Announcements: ' + (row.announcements || '') + ' at ' + (row.starttime || '');
        title = 'BGP AS' + (row.resource || '') + ' @ ' + (row.starttime || '').substring(0, 10);
      }

      pending.push({
        id: Date.now() + i, title: title, summary: summary,
        hypothesis_badges: hyps, sector: sector,
        tags: [ingestData.format.toLowerCase().replace(/\s+/g, '-'), source].filter(Boolean),
        confidence: 'medium', created: new Date().toISOString(),
        chain_of_custody: { original_source: source || ingestData.format, collection_date: new Date().toISOString().split('T')[0] }
      });
      imported++;
      if (i % 100 === 0) { log.textContent += 'Imported ' + imported + ' / ' + (lines.length - 1) + '...\n'; }
    }

    localStorage.setItem('pending_evidence', JSON.stringify(pending));
    log.textContent += '\nDone! Imported ' + imported + ' records.\n';
  });

  function loadBuildStatus() {
    fetch('evidence_manifest.json')
      .then(function (r) { return r.json(); })
      .then(function (data) {
        document.getElementById('status-count').textContent = (data.total || (data.items || []).length);
        document.getElementById('status-last-build').textContent = data.generated || 'Unknown';
        document.getElementById('status-curated').textContent = (data.curated_lists || []).length;
      }).catch(function () {});

    var pending = JSON.parse(localStorage.getItem('pending_evidence') || '[]');
    document.getElementById('status-meta').textContent = pending.length + ' pending';

    apiFetch('/api/provenance')
      .then(function (r) { return r.json(); })
      .then(function (d) { document.getElementById('status-provenance').textContent = (d.datasets || []).length; })
      .catch(function () { document.getElementById('status-provenance').textContent = '0'; });
  }

  document.getElementById('btn-build').addEventListener('click', async function () {
    var log = document.getElementById('build-log');
    log.style.display = 'block';
    log.textContent = 'Rebuilding manifest...\n';
    try {
      var res = await fetch('/api/build/manifest', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        }
      });
      var result = await res.json();
      log.textContent += result.message || 'Build complete.\n';
    } catch (e) {
      log.textContent += 'API not running.\n';
    }
  });

  document.getElementById('btn-ingest-rawdata').addEventListener('click', async function () {
    var log = document.getElementById('build-log');
    log.style.display = 'block';
    log.textContent = 'Scanning rawdata/ folder...\n';
    try {
      var res = await apiFetch('/api/ingest/rawdata', { method: 'POST' });
      var result = await res.json();
      log.textContent += result.message || 'Ingest complete.\n';
    } catch (e) {
      log.textContent += 'API not running.\n';
    }
  });

  document.getElementById('btn-build-timelines').addEventListener('click', async function () {
    var log = document.getElementById('build-log');
    log.style.display = 'block';
    log.textContent = 'Rebuilding timelines...\n';
    try {
      var res = await apiFetch('/api/build/timelines', { method: 'POST' });
      var result = await res.json();
      log.textContent += result.message || 'Timeline build complete.\n';
    } catch (e) {
      log.textContent += 'API not running.\n';
    }
  });

  document.getElementById('btn-build-all').addEventListener('click', async function () {
    var log = document.getElementById('build-log');
    log.style.display = 'block';
    log.textContent = 'Rebuilding everything...\n';
    try {
      var res = await apiFetch('/api/build/all', { method: 'POST' });
      var result = await res.json();
      log.textContent += result.message || 'Full rebuild complete.\n';
    } catch (e) {
      log.textContent += 'API not running.\n';
    }
  });

  // --- Data Pipeline panel ---
  function loadPipelinePanel() {
    apiFetch('/api/pipeline/status')
      .then(function (r) { return r.json(); })
      .then(function (data) {
        var audit = data.audit;
        if (audit && !audit.error) {
          document.getElementById('pipe-file-count').textContent = audit.file_count;
          document.getElementById('pipe-row-count').textContent = (audit.total_rows || 0).toLocaleString();
          document.getElementById('pipe-step-audit').className = 'status-dot status-dot--ok';
          document.getElementById('pipe-audit-badge').textContent = audit.xlsx + ' xlsx, ' + audit.csv + ' csv, ' + audit.json + ' json';
          document.getElementById('btn-pipe-extract').disabled = false;

          // Render top files table
          var topEl = document.getElementById('pipeline-top-files');
          if (audit.top_files && audit.top_files.length) {
            var html = '<h4 style="margin-bottom:var(--space-sm)">Top Files by Row Count</h4>';
            html += '<div style="max-height:300px;overflow-y:auto;border:1px solid var(--color-border);border-radius:var(--radius-md)">';
            html += '<table class="evidence-table" style="font-size:0.8125rem"><thead><tr><th style="padding:8px">File</th><th style="padding:8px;text-align:right">Rows</th><th style="padding:8px">Type</th></tr></thead><tbody>';
            audit.top_files.forEach(function (f) {
              html += '<tr><td style="padding:6px 8px;font-family:var(--font-mono);font-size:0.75rem">' + esc(f.path) + '</td>';
              html += '<td style="padding:6px 8px;text-align:right;font-weight:600">' + (f.rows || 0).toLocaleString() + '</td>';
              html += '<td style="padding:6px 8px"><span class="badge badge--navy">' + f.type + '</span></td></tr>';
            });
            html += '</tbody></table></div>';
            topEl.innerHTML = html;
          }
        } else {
          document.getElementById('pipe-step-audit').className = 'status-dot status-dot--warn';
          document.getElementById('pipe-audit-badge').textContent = 'not run';
        }

        var extract = data.extract;
        if (extract) {
          document.getElementById('pipe-extract-count').textContent = extract.count;
          document.getElementById('pipe-step-extract').className = 'status-dot status-dot--ok';
          document.getElementById('pipe-extract-badge').textContent = extract.count + ' files';
          document.getElementById('btn-pipe-transform').disabled = false;
        } else {
          document.getElementById('pipe-step-extract').className = 'status-dot status-dot--warn';
          document.getElementById('pipe-extract-badge').textContent = 'pending';
        }

        document.getElementById('pipe-step-transform').className = 'status-dot status-dot--warn';
        document.getElementById('pipe-transform-badge').textContent = 'pending';
        document.getElementById('pipe-step-dashboard').className = 'status-dot status-dot--warn';
        document.getElementById('pipe-dashboard-badge').textContent = 'pending';
      })
      .catch(function () {
        document.getElementById('pipe-file-count').textContent = '?';
        document.getElementById('pipe-row-count').textContent = 'API offline';
      });
  }

  document.getElementById('btn-pipe-audit').addEventListener('click', async function () {
    var log = document.getElementById('pipeline-log');
    log.style.display = 'block';
    log.textContent = 'Running spreadsheet audit (FSL-020)...\n';
    try {
      var res = await apiFetch('/api/pipeline/audit', { method: 'POST' });
      var result = await res.json();
      log.textContent += (result.stdout || '') + '\n';
      if (result.stderr) log.textContent += 'STDERR: ' + result.stderr + '\n';
      log.textContent += result.message || 'Done.\n';
      loadPipelinePanel();
    } catch (e) {
      log.textContent += 'API not running.\n';
    }
  });

  document.getElementById('btn-pipe-extract').addEventListener('click', async function () {
    var log = document.getElementById('pipeline-log');
    log.style.display = 'block';
    log.textContent = 'Running spreadsheet extract (FSL-021)...\n';
    try {
      var res = await apiFetch('/api/pipeline/extract', { method: 'POST' });
      var result = await res.json();
      log.textContent += (result.stdout || '') + '\n';
      if (result.stderr) log.textContent += 'STDERR: ' + result.stderr + '\n';
      log.textContent += result.message || 'Done.\n';
      loadPipelinePanel();
    } catch (e) {
      log.textContent += 'API not running.\n';
    }
  });

  document.getElementById('btn-pipe-transform').addEventListener('click', async function () {
    var log = document.getElementById('pipeline-log');
    log.style.display = 'block';
    log.textContent = 'Transform step not yet implemented.\n';
  });

  var SECTOR_NAMES = {
    dhs_fema_cbp: 'DHS/FEMA/CBP', nnsa: 'NNSA/Nuclear', treasury: 'Treasury', dod: 'DoD/Military',
    infra: 'Infrastructure', sector1: 'Sector 1', sector2: 'Sector 2', agency: 'Agency',
    grok_ai: 'Grok/AI', opm: 'OPM', nlrb: 'NLRB', doe: 'DOE', multiple: 'Multiple/General'
  };

  function loadDashboard() {
    fetch('evidence_manifest.json')
      .then(function (r) { return r.json(); })
      .then(function (data) {
        manifestData = data;
        var items = data.items || [];
        var archived = items.filter(function (i) { return (i.path || '').startsWith('archives/'); }).length;
        var hashed = items.filter(function (i) { return (i.integrity || {}).sha256; }).length;
        var sectors = {};
        var hypCounts = {};
        items.forEach(function (i) {
          var s = i.sector || 'multiple';
          sectors[s] = (sectors[s] || 0) + 1;
          (i.hypothesis_badges || []).forEach(function (h) {
            hypCounts[h] = (hypCounts[h] || 0) + 1;
          });
        });

        var statsEl = document.getElementById('dash-stats');
        var archPct = items.length ? Math.round(archived / items.length * 100) : 0;
        statsEl.innerHTML =
          '<div class="card" style="text-align:center"><div style="font-size:2rem;font-weight:800;color:var(--color-navy)">' + items.length + '</div><div style="font-size:0.8125rem;color:var(--color-text-muted)">Evidence Items</div></div>' +
          '<div class="card" style="text-align:center"><div style="font-size:2rem;font-weight:800;color:var(--color-success)">' + archived + '</div><div style="font-size:0.8125rem;color:var(--color-text-muted)">Archived (' + archPct + '%)</div></div>' +
          '<div class="card" style="text-align:center"><div style="font-size:2rem;font-weight:800;color:var(--color-crimson)">' + hashed + '</div><div style="font-size:0.8125rem;color:var(--color-text-muted)">SHA-256 Verified</div></div>';

        var sectorHtml = '';
        Object.keys(sectors).sort(function (a, b) { return sectors[b] - sectors[a]; }).forEach(function (s) {
          var pct = items.length ? Math.round(sectors[s] / items.length * 100) : 0;
          sectorHtml += '<div style="display:flex;align-items:center;gap:8px;margin-bottom:6px">';
          sectorHtml += '<div style="flex:0 0 120px;font-size:0.8125rem;font-weight:500">' + esc(SECTOR_NAMES[s] || s) + '</div>';
          sectorHtml += '<div style="flex:1;height:18px;background:var(--color-surface-alt);border-radius:9px;overflow:hidden">';
          sectorHtml += '<div style="height:100%;width:' + pct + '%;background:var(--color-navy);border-radius:9px;min-width:2px"></div>';
          sectorHtml += '</div>';
          sectorHtml += '<div style="flex:0 0 50px;text-align:right;font-size:0.8125rem;font-weight:600">' + sectors[s] + '</div>';
          sectorHtml += '</div>';
        });
        document.getElementById('dash-sectors').innerHTML = sectorHtml;

        var hypHtml = '';
        var HYP_NAMES = { H1: 'The Insider', H2: 'The Pipeline', H3: 'The Breach', H4: 'The Handoff', H5: 'The Payoff' };
        ['H1', 'H2', 'H3', 'H4', 'H5'].forEach(function (h) {
          var count = hypCounts[h] || 0;
          var pct = Math.round(count / items.length * 100);
          hypHtml += '<div style="display:flex;align-items:center;gap:8px;margin-bottom:6px">';
          hypHtml += '<div style="flex:0 0 120px;font-size:0.8125rem;font-weight:500">' + h + ': ' + HYP_NAMES[h] + '</div>';
          hypHtml += '<div style="flex:1;height:18px;background:var(--color-surface-alt);border-radius:9px;overflow:hidden">';
          hypHtml += '<div style="height:100%;width:' + pct + '%;background:var(--color-crimson);border-radius:9px;min-width:2px"></div>';
          hypHtml += '</div>';
          hypHtml += '<div style="flex:0 0 50px;text-align:right;font-size:0.8125rem;font-weight:600">' + count + '</div>';
          hypHtml += '</div>';
        });
        document.getElementById('dash-hypotheses').innerHTML = hypHtml;
      }).catch(function () {});

    document.querySelectorAll('#dash-workflow [data-goto]').forEach(function (card) {
      card.addEventListener('click', function () {
        var target = card.dataset.goto;
        var link = document.querySelector('.admin-sidebar__link[data-panel="' + target + '"]');
        if (link) link.click();
      });
    });
  }

  loadDashboard();

  var timelineEvents = [];

  function loadTimelinePanel() {
    fetch('project_config.json')
      .then(function (r) { return r.json(); })
      .then(function (cfg) {
        var trackSelect = document.getElementById('tl-track');
        trackSelect.innerHTML = '<option value="">Select track...</option>';
        (cfg.timeline_tracks || []).forEach(function (t) {
          trackSelect.innerHTML += '<option value="' + esc(t) + '">' + esc(t) + '</option>';
        });
      }).catch(function () {});

    apiFetch('/api/timeline-events')
      .then(function (r) { return r.json(); })
      .then(function (data) {
        timelineEvents = data.events || [];
        renderTimelineTable();
      }).catch(function () {
        timelineEvents = [];
        renderTimelineTable();
      });
  }

  function renderTimelineTable() {
    var tbody = document.getElementById('tl-tbody');
    timelineEvents.sort(function (a, b) { return (a.date || '').localeCompare(b.date || ''); });
    var html = '';
    timelineEvents.forEach(function (ev, idx) {
      var sigClass = ev.significance === 'critical' ? 'crimson' : ev.significance === 'major' ? 'gold' : 'navy';
      var eids = Array.isArray(ev.evidence_ids) ? ev.evidence_ids : [];
      html += '<tr>';
      html += '<td style="white-space:nowrap">' + esc(ev.date || '') + '</td>';
      html += '<td><span class="badge badge--' + sigClass + '">' + esc(ev.agency || ev.track || '') + '</span></td>';
      html += '<td style="max-width:280px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' + esc(ev.event || ev.title || '') + '</td>';
      html += '<td><code style="font-size:0.75rem">' + esc(eids.join(', ')) + '</code></td>';
      html += '<td><button class="btn btn--sm btn--secondary" data-tl-delete="' + idx + '" style="color:var(--color-crimson)">Delete</button></td>';
      html += '</tr>';
    });
    tbody.innerHTML = html || '<tr><td colspan="5" style="text-align:center;padding:20px;color:var(--color-text-muted)">No timeline events yet</td></tr>';
    document.getElementById('tl-count').textContent = timelineEvents.length + ' events';

    tbody.querySelectorAll('[data-tl-delete]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        if (!confirm('Delete this event?')) return;
        timelineEvents.splice(parseInt(btn.dataset.tlDelete), 1);
        renderTimelineTable();
      });
    });
  }

  document.getElementById('btn-tl-add').addEventListener('click', async function () {
    var date = document.getElementById('tl-date').value;
    var track = document.getElementById('tl-track').value;
    var title = document.getElementById('tl-title').value.trim();
    var statusEl = document.getElementById('tl-save-status');

    if (!date || !title) {
      statusEl.innerHTML = '<div class="badge badge--crimson">Date and title are required</div>';
      return;
    }

    var ev = {
      date: date,
      agency: track,
      event: title,
      details: document.getElementById('tl-details').value.trim(),
      evidence_ids: document.getElementById('tl-evidence-id').value.trim().split(',').map(function (s) { return s.trim(); }).filter(Boolean),
      significance: document.getElementById('tl-significance').value,
      source: 'admin'
    };

    try {
      var res = await apiFetch('/api/timeline-events', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(ev)
      });
      var result = await res.json();
      statusEl.innerHTML = '<div class="badge badge--success">' + esc(result.message || 'Added') + '</div>';
      timelineEvents.push(ev);
      renderTimelineTable();
      document.getElementById('tl-title').value = '';
      document.getElementById('tl-details').value = '';
      document.getElementById('tl-evidence-id').value = '';
    } catch (e) {
      statusEl.innerHTML = '<div class="badge badge--gold">API not running.</div>';
    }
  });

  document.getElementById('btn-tl-clear').addEventListener('click', function () {
    document.getElementById('tl-date').value = '';
    document.getElementById('tl-track').value = '';
    document.getElementById('tl-title').value = '';
    document.getElementById('tl-details').value = '';
    document.getElementById('tl-evidence-id').value = '';
    document.getElementById('tl-significance').value = 'normal';
  });

  function loadSettingsPanel() {
    fetch('project_config.json')
      .then(function (r) { return r.json(); })
      .then(function (cfg) {
        document.getElementById('cfg-title').value = (cfg.site || {}).title || '';
        document.getElementById('cfg-subtitle').value = (cfg.site || {}).subtitle || '';
        document.getElementById('cfg-classification').value = (cfg.site || {}).classification_banner || '';
        document.getElementById('cfg-date').value = (cfg.site || {}).report_date || '';
        document.getElementById('cfg-description').value = (cfg.site || {}).description || '';
        document.getElementById('cfg-author-name').value = (cfg.author || {}).name || '';
        document.getElementById('cfg-author-org').value = (cfg.author || {}).organization || '';
        document.getElementById('cfg-author-contact').value = (cfg.author || {}).contact || '';
        document.getElementById('cfg-author-pgp').value = (cfg.author || {}).pgp_key || '';
        document.getElementById('cfg-metric-agencies').value = (cfg.key_metrics || {}).agencies_affected || '';
        document.getElementById('cfg-metric-cves').value = (cfg.key_metrics || {}).cves_identified || '';
        document.getElementById('cfg-metric-countries').value = (cfg.key_metrics || {}).countries_involved || '';
        document.getElementById('cfg-metric-exposure').value = (cfg.key_metrics || {}).days_of_exposure || '';
      }).catch(function () {});
  }

  document.getElementById('btn-save-config').addEventListener('click', async function () {
    var statusEl = document.getElementById('cfg-save-status');
    statusEl.innerHTML = '<div class="badge badge--navy">Saving...</div>';

    try {
      var getRes = await apiFetch('/api/config');
      var cfg = await getRes.json();

      cfg.site = cfg.site || {};
      cfg.site.title = document.getElementById('cfg-title').value;
      cfg.site.subtitle = document.getElementById('cfg-subtitle').value;
      cfg.site.classification_banner = document.getElementById('cfg-classification').value;
      cfg.site.report_date = document.getElementById('cfg-date').value;
      cfg.site.description = document.getElementById('cfg-description').value;

      cfg.author = cfg.author || {};
      cfg.author.name = document.getElementById('cfg-author-name').value;
      cfg.author.organization = document.getElementById('cfg-author-org').value;
      cfg.author.contact = document.getElementById('cfg-author-contact').value;
      cfg.author.pgp_key = document.getElementById('cfg-author-pgp').value;

      cfg.key_metrics = cfg.key_metrics || {};
      cfg.key_metrics.agencies_affected = parseInt(document.getElementById('cfg-metric-agencies').value) || 0;
      cfg.key_metrics.cves_identified = parseInt(document.getElementById('cfg-metric-cves').value) || 0;
      cfg.key_metrics.countries_involved = parseInt(document.getElementById('cfg-metric-countries').value) || 0;
      cfg.key_metrics.days_of_exposure = parseInt(document.getElementById('cfg-metric-exposure').value) || 0;

      var saveRes = await apiFetch('/api/config', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(cfg)
      });
      var result = await saveRes.json();
      statusEl.innerHTML = '<div class="badge badge--success">' + esc(result.message || 'Saved') + '</div>';
    } catch (e) {
      statusEl.innerHTML = '<div class="badge badge--gold">API not running.</div>';
    }
  });

  document.getElementById('btn-reload-config').addEventListener('click', function () {
    loadSettingsPanel();
    document.getElementById('cfg-save-status').innerHTML = '<div class="badge badge--navy">Reloaded</div>';
  });

  function esc(s) {
    if (!s) return '';
    var d = document.createElement('div');
    d.textContent = s;
    return d.innerHTML;
  }

  function fmtSize(bytes) {
    if (!bytes || bytes === 0) return '0 B';
    var units = ['B', 'KB', 'MB', 'GB'];
    var i = 0;
    var b = bytes;
    while (b >= 1024 && i < units.length - 1) { b /= 1024; i++; }
    return b.toFixed(1) + ' ' + units[i];
  }

  // ── Dashboard Pages panel ──────────────────────────────────
  async function loadDashboardsPanel() {
    try {
      var res = await apiFetch('/api/dashboards');
      var data = await res.json();
      var dashboards = data.dashboards || [];

      var summaryEl = document.getElementById('dash-pages-summary');
      if (summaryEl) {
        summaryEl.innerHTML =
          '<div class="card" style="text-align:center;padding:var(--space-lg);">' +
            '<div style="font-size:2rem;font-weight:700;">' + data.count + '</div>' +
            '<div style="font-size:0.8125rem;color:var(--color-text-muted);">Total Dashboard Pages</div>' +
          '</div>' +
          '<div class="card" style="text-align:center;padding:var(--space-lg);">' +
            '<div style="font-size:2rem;font-weight:700;color:var(--color-success);">' + data.existing + '</div>' +
            '<div style="font-size:0.8125rem;color:var(--color-text-muted);">Deployed</div>' +
          '</div>' +
          '<div class="card" style="text-align:center;padding:var(--space-lg);">' +
            '<div style="font-size:2rem;font-weight:700;color:var(--color-warning);">' + (data.count - data.existing) + '</div>' +
            '<div style="font-size:0.8125rem;color:var(--color-text-muted);">Missing</div>' +
          '</div>';
      }

      var listEl = document.getElementById('dash-pages-list');
      if (listEl) {
        var html = '';
        dashboards.forEach(function (d) {
          var statusDot = d.exists ? 'status-dot--ok' : 'status-dot--warn';
          var statusText = d.exists ? 'Deployed' : 'Not Found';
          var sectorBadges = (d.sectors || []).map(function (s) {
            return '<span class="badge badge--navy">' + s + '</span>';
          }).join(' ');
          var hypBadges = (d.hypotheses || []).map(function (h) {
            return '<span class="badge badge--crimson">' + h + '</span>';
          }).join(' ');
          var sizeStr = d.exists ? fmtSize(d.size) : '--';
          var modStr = d.modified ? new Date(d.modified).toLocaleDateString() : '--';
          var tabInfo = d.tabs > 0 ? ' (' + d.tabs + ' tabs)' : '';

          html += '<div class="card" style="margin-bottom:var(--space-md);">' +
            '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">' +
              '<div>' +
                '<span class="status-dot ' + statusDot + '"></span>' +
                '<strong style="font-size:0.9375rem;">' + d.title + tabInfo + '</strong>' +
              '</div>' +
              '<span class="badge ' + (d.exists ? 'badge--success' : 'badge--gold') + '">' + statusText + '</span>' +
            '</div>' +
            '<p style="font-size:0.8125rem;color:var(--color-text-secondary);margin-bottom:8px;">' + d.description + '</p>' +
            '<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:8px;">' +
              sectorBadges + ' ' + hypBadges +
              '<span style="margin-left:auto;font-size:0.75rem;color:var(--color-text-muted);">' + sizeStr + ' | Modified: ' + modStr + '</span>' +
            '</div>' +
            '<div style="display:flex;gap:var(--space-sm);">' +
              (d.exists
                ? '<a href="' + d.filename + '" target="_blank" class="btn btn--secondary" style="font-size:0.8125rem;">Open Dashboard</a>'
                : '<span style="font-size:0.8125rem;color:var(--color-text-muted);">File not deployed</span>') +
              '<span style="font-size:0.75rem;font-family:var(--font-mono);color:var(--color-text-muted);margin-left:auto;">' + d.filename + '</span>' +
            '</div>' +
          '</div>';
        });
        listEl.innerHTML = html;
      }
    } catch (err) {
      console.error('Failed to load dashboards panel:', err);
    }
  }

  // ── Sprint Extractions panel ──────────────────────────────
  async function loadExtractionsPanel() {
    try {
      var res = await apiFetch('/api/extractions');
      var data = await res.json();
      var scripts = data.scripts || [];
      var results = data.results || [];

      var summaryEl = document.getElementById('extract-summary');
      if (summaryEl) {
        summaryEl.innerHTML =
          '<div class="card" style="text-align:center;padding:var(--space-lg);">' +
            '<div style="font-size:2rem;font-weight:700;">' + data.script_count + '</div>' +
            '<div style="font-size:0.8125rem;color:var(--color-text-muted);">Extraction Scripts</div>' +
          '</div>' +
          '<div class="card" style="text-align:center;padding:var(--space-lg);">' +
            '<div style="font-size:2rem;font-weight:700;color:var(--color-success);">' + data.result_count + '</div>' +
            '<div style="font-size:0.8125rem;color:var(--color-text-muted);">Result Files</div>' +
          '</div>' +
          '<div class="card" style="text-align:center;padding:var(--space-lg);">' +
            '<div style="font-size:2rem;font-weight:700;color:var(--color-navy);">' +
              results.reduce(function (sum, r) { return sum + (r.records || 0); }, 0) +
            '</div>' +
            '<div style="font-size:0.8125rem;color:var(--color-text-muted);">Total Records Extracted</div>' +
          '</div>';
      }

      var scriptsEl = document.getElementById('extract-scripts-list');
      if (scriptsEl) {
        var html = '';
        scripts.forEach(function (s) {
          var statusDot = s.exists ? 'status-dot--ok' : 'status-dot--warn';
          var modStr = s.modified ? new Date(s.modified).toLocaleDateString() : '--';
          var sources = (s.sources || []).length > 0
            ? '<div style="font-size:0.75rem;color:var(--color-text-muted);margin-top:4px;">Sources: ' + s.sources.join(', ') + '</div>'
            : '';
          var outFile = s.output_file
            ? '<span class="badge badge--navy" style="margin-left:8px;">' + s.output_file + '</span>'
            : '';
          html += '<div style="display:flex;align-items:center;gap:8px;padding:8px 12px;border:1px solid var(--color-border);border-radius:var(--radius-sm);margin-bottom:4px;background:var(--color-surface);">' +
            '<span class="status-dot ' + statusDot + '"></span>' +
            '<div style="flex:1;">' +
              '<strong style="font-size:0.875rem;">' + s.title + '</strong>' + outFile +
              '<div style="font-size:0.8125rem;color:var(--color-text-secondary);">' + s.description + '</div>' +
              sources +
            '</div>' +
            '<span style="font-size:0.75rem;color:var(--color-text-muted);">' + s.filename + ' | ' + modStr + '</span>' +
          '</div>';
        });
        scriptsEl.innerHTML = html;
      }

      var tbody = document.getElementById('extract-results-tbody');
      if (tbody) {
        tbody.innerHTML = results.map(function (r) {
          return '<tr>' +
            '<td style="font-family:var(--font-mono);font-size:0.8125rem;">' + r.filename + '</td>' +
            '<td><strong>' + r.records + '</strong></td>' +
            '<td>' + fmtSize(r.size) + '</td>' +
            '<td>' + new Date(r.modified).toLocaleString() + '</td>' +
            '<td><a href="/' + r.path + '" target="_blank" class="btn btn--secondary" style="font-size:0.75rem;padding:4px 8px;">View JSON</a></td>' +
          '</tr>';
        }).join('');
      }
    } catch (err) {
      console.error('Failed to load extractions panel:', err);
    }
  }

  var btnRunSprint1 = document.getElementById('btn-run-sprint1');
  if (btnRunSprint1) {
    btnRunSprint1.addEventListener('click', async function () {
      var logEl = document.getElementById('extract-log');
      logEl.style.display = 'block';
      logEl.textContent = 'Running Sprint 1 extraction...';
      btnRunSprint1.disabled = true;
      try {
        var res = await apiFetch('/api/extractions/run-sprint1', { method: 'POST' });
        var data = await res.json();
        if (data.error) {
          logEl.textContent = 'ERROR: ' + data.error;
        } else {
          logEl.textContent = data.message + '\n\n' + (data.stdout || '') + (data.stderr ? '\nSTDERR:\n' + data.stderr : '');
          loadExtractionsPanel();
        }
      } catch (err) {
        logEl.textContent = 'Request failed: ' + err.message;
      }
      btnRunSprint1.disabled = false;
    });
  }

  var btnRefreshExtractions = document.getElementById('btn-refresh-extractions');
  if (btnRefreshExtractions) {
    btnRefreshExtractions.addEventListener('click', function () {
      loadExtractionsPanel();
    });
  }

  // ── Agent Scratchpad Panel ──────────────────────────────────────
  var scratchpadData = null;
  var scratchpadFilter = 'all';

  async function loadScratchpadPanel() {
    try {
      var res = await apiFetch('/api/scratchpad');
      var data = await res.json();
      scratchpadData = data;
      renderScratchpadSummary(data.summary);
      renderScratchpadEntries(data.entries);
    } catch (err) {
      var el = document.getElementById('scratchpad-entries');
      if (el) el.innerHTML = '<p style="color:var(--color-crimson)">Failed to load scratchpad: ' + err.message + '</p>';
    }
  }

  function renderScratchpadSummary(summary) {
    var el = document.getElementById('scratchpad-summary');
    if (!el || !summary) return;
    el.innerHTML =
      '<div class="card" style="padding:16px;text-align:center;">' +
        '<div style="font-size:2rem;font-weight:700;color:var(--color-navy);">' + (summary.total || 0) + '</div>' +
        '<div style="font-size:0.8125rem;color:var(--color-text-muted);">Total Flags</div>' +
      '</div>' +
      '<div class="card" style="padding:16px;text-align:center;">' +
        '<div style="font-size:2rem;font-weight:700;color:var(--color-crimson);">' + (summary.open || 0) + '</div>' +
        '<div style="font-size:0.8125rem;color:var(--color-text-muted);">Open</div>' +
      '</div>' +
      '<div class="card" style="padding:16px;text-align:center;">' +
        '<div style="font-size:2rem;font-weight:700;color:var(--color-success);">' + (summary.closed || 0) + '</div>' +
        '<div style="font-size:0.8125rem;color:var(--color-text-muted);">Closed</div>' +
      '</div>';
  }

  function renderScratchpadEntries(entries) {
    var el = document.getElementById('scratchpad-entries');
    if (!el) return;
    var filtered = entries;
    if (scratchpadFilter === 'open') filtered = entries.filter(function (e) { return e.status === 'open'; });
    else if (scratchpadFilter === 'closed') filtered = entries.filter(function (e) { return e.status === 'closed'; });
    else if (scratchpadFilter === 'high') filtered = entries.filter(function (e) { return e.priority === 'high'; });

    if (!filtered.length) {
      el.innerHTML = '<p style="color:var(--color-text-muted);">No entries match this filter.</p>';
      return;
    }

    var html = '';
    filtered.forEach(function (entry) {
      var priorityBadge = entry.priority === 'high'
        ? '<span class="badge badge--crimson">' + entry.priority + '</span>'
        : entry.priority === 'medium'
        ? '<span class="badge badge--gold">' + entry.priority + '</span>'
        : '<span class="badge badge--navy">' + entry.priority + '</span>';
      var typeBadge = '<span class="badge badge--navy">' + (entry.type || '').replace(/_/g, ' ') + '</span>';
      var statusColor = entry.status === 'open' ? 'var(--color-crimson)' : 'var(--color-success)';
      var statusDot = '<span class="status-dot" style="background:' + statusColor + '"></span>';

      html += '<div class="card" style="margin-bottom:var(--space-md);padding:16px;">' +
        '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">' +
          '<div style="display:flex;align-items:center;gap:8px;">' +
            statusDot +
            '<strong style="font-size:0.9375rem;">' + entry.id + '</strong>' +
            priorityBadge + typeBadge +
          '</div>' +
          '<div style="display:flex;gap:6px;">' +
            (entry.status === 'open'
              ? '<button class="btn btn--sm" onclick="window._scratchpadClose(\'' + entry.id + '\')">Close</button>'
              : '<button class="btn btn--sm" onclick="window._scratchpadReopen(\'' + entry.id + '\')">Reopen</button>') +
          '</div>' +
        '</div>' +
        '<div style="font-size:0.875rem;margin-bottom:8px;">' + (entry.impression || '') + '</div>' +
        '<div style="font-size:0.8125rem;color:var(--color-text-muted);margin-bottom:6px;">' +
          '<strong>Follow-up:</strong> ' + (entry.follow_up || '') +
        '</div>' +
        '<div style="font-size:0.75rem;color:var(--color-text-muted);">' +
          '<strong>Sources:</strong> ' + (entry.source_files || []).join(', ') +
        '</div>' +
        (entry.notes ? '<div style="font-size:0.8125rem;margin-top:8px;padding:8px;background:var(--color-surface-alt);border-radius:var(--radius-sm);"><strong>Notes:</strong> ' + entry.notes + '</div>' : '') +
      '</div>';
    });
    el.innerHTML = html;
  }

  // Expose close/reopen handlers to onclick
  window._scratchpadClose = async function (id) {
    try {
      await apiFetch('/api/scratchpad/update', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: id, status: 'closed' })
      });
      loadScratchpadPanel();
    } catch (err) { alert('Error: ' + err.message); }
  };

  window._scratchpadReopen = async function (id) {
    try {
      await apiFetch('/api/scratchpad/update', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: id, status: 'open' })
      });
      loadScratchpadPanel();
    } catch (err) { alert('Error: ' + err.message); }
  };

  // Filter buttons
  document.querySelectorAll('.scratchpad-filter').forEach(function (btn) {
    btn.addEventListener('click', function () {
      document.querySelectorAll('.scratchpad-filter').forEach(function (b) { b.classList.remove('active'); });
      btn.classList.add('active');
      scratchpadFilter = btn.dataset.filter;
      if (scratchpadData) renderScratchpadEntries(scratchpadData.entries);
    });
  });

  var btnRefreshScratchpad = document.getElementById('btn-refresh-scratchpad');
  if (btnRefreshScratchpad) {
    btnRefreshScratchpad.addEventListener('click', function () {
      loadScratchpadPanel();
    });
  }

  // ─── Bookmark Archives Panel ─────────────────────────────────────
  var bookmarkData = [];
  var bookmarkTab = 'bookmark';
  var bookmarkSearchQ = '';

  async function loadBookmarkPanel() {
    try {
      var res = await fetch('evidence_manifest.json');
      var data = await res.json();
      manifestData = data;
      bookmarkData = data.items || [];
      // Also load tiers if not already loaded
      try {
        var tierRes = await apiFetch('/api/tiers');
        var tierJson = await tierRes.json();
        tierLookup = tierJson.tiers || {};
      } catch (e) { /* tiers optional */ }
      renderBookmarkCards();
    } catch (err) {
      var el = document.getElementById('rd-card-list');
      if (el) el.innerHTML = '<p style="color:var(--color-crimson)">Failed to load evidence manifest: ' + err.message + '</p>';
    }
  }

  function classifyBookmarkSource(item) {
    var src = (item.source || item.original_source || '').toLowerCase();
    var path = (item.path || '').toLowerCase();
    var title = (item.title || '').toLowerCase();
    if (src.includes('bookmark') || title.includes('bookmark') || path.includes('bookmark')) return 'bookmark';
    if (path.endsWith('.csv') || path.endsWith('.xlsx') || path.endsWith('.xls') || src.includes('spreadsheet') || title.includes('spreadsheet')) return 'spreadsheets';
    // Default heuristic: if it has a URL source it's likely bookmark-style bookmark
    if (item.url && (item.url.includes('bookmark') || src.includes('bookmark'))) return 'bookmark';
    return 'other';
  }

  function getFilteredBookmarkItems() {
    var items = bookmarkData;
    // Tab filter
    if (bookmarkTab !== 'all') {
      items = items.filter(function (item) {
        var cls = classifyBookmarkSource(item);
        if (bookmarkTab === 'bookmark') return cls === 'bookmark';
        if (bookmarkTab === 'spreadsheets') return cls === 'spreadsheets';
        return true;
      });
    }
    // Search filter
    if (bookmarkSearchQ) {
      var q = bookmarkSearchQ.toLowerCase();
      items = items.filter(function (item) {
        return (item.title || '').toLowerCase().includes(q) ||
          (item.summary || '').toLowerCase().includes(q) ||
          (item.tags || []).join(' ').toLowerCase().includes(q) ||
          (item.id || '').toLowerCase().includes(q);
      });
    }
    return items;
  }

  function renderBookmarkCards() {
    var items = getFilteredBookmarkItems();
    var el = document.getElementById('rd-card-list');
    var countEl = document.getElementById('rd-count');
    if (!el) return;

    if (countEl) countEl.textContent = items.length + ' items';
    if (!items.length) {
      el.innerHTML = '<p style="color:var(--color-text-muted);padding:40px;text-align:center;">No items match the current filter.</p>';
      return;
    }

    var shown = items.slice(0, 100);
    var html = '';
    shown.forEach(function (item) {
      var eid = item.id || '';
      var tier = tierLookup[eid] || item.tier || '';
      var tierCls = getTierClass(tier);
      var hyps = item.hypothesis_badges || [];
      var srcType = classifyBookmarkSource(item);
      var srcBadge = srcType === 'bookmark' ? '<span class="badge badge--navy">Bookmark</span>'
        : srcType === 'spreadsheets' ? '<span class="badge badge--gold">Spreadsheet</span>'
        : '<span class="badge" style="background:var(--color-surface-alt);color:var(--color-text-muted);">Other</span>';

      html += '<div class="rd-card" data-rd-eid="' + esc(eid) + '">';
      html += '<div class="rd-card__body">';
      html += '<div class="rd-card__title">' + esc(item.title || '(Untitled)') + ' ' + srcBadge + '</div>';
      html += '<div class="rd-card__meta">' + esc(eid) + (item.sector ? ' &middot; ' + esc(item.sector) : '') + (item.created ? ' &middot; ' + esc(item.created) : '') + '</div>';

      // H1-H5 toggle buttons
      html += '<div style="display:flex;gap:4px;margin-bottom:6px;">';
      ['H1','H2','H3','H4','H5'].forEach(function (h) {
        var isActive = hyps.indexOf(h) >= 0;
        html += '<button class="rd-hyp-btn' + (isActive ? ' active' : '') + '" data-rd-hyp="' + h + '" data-rd-eid="' + esc(eid) + '">' + h + '</button>';
      });
      html += '</div>';

      // Tier dropdown
      html += '<div style="display:flex;gap:var(--space-sm);align-items:center;margin-bottom:6px;">';
      html += '<label style="font-size:0.75rem;font-weight:600;color:var(--color-text-muted);">Tier:</label>';
      html += '<select class="tier-select ' + tierCls + '" data-rd-tier-eid="' + esc(eid) + '">';
      html += '<option value=""' + (!tier ? ' selected' : '') + '>--</option>';
      html += '<option value="T1"' + (tier === 'T1' ? ' selected' : '') + '>T1 Smoking Gun</option>';
      html += '<option value="T2"' + (tier === 'T2' ? ' selected' : '') + '>T2 Strong</option>';
      html += '<option value="T3"' + (tier === 'T3' ? ' selected' : '') + '>T3 Contextual</option>';
      html += '<option value="T4"' + (tier === 'T4' ? ' selected' : '') + '>T4 Raw</option>';
      html += '</select>';
      html += '</div>';

      // Quick notes
      html += '<textarea class="rd-notes" data-rd-notes-eid="' + esc(eid) + '" placeholder="Quick notes...">' + esc(item.notes || '') + '</textarea>';
      html += '</div>';

      // Actions column
      html += '<div class="rd-card__actions" style="flex-direction:column;">';
      html += '<a href="evidence-browser.html?id=' + esc(eid) + '" class="btn btn--sm btn--secondary">View</a>';
      html += '<button class="btn btn--sm rd-xref-btn" data-rd-eid="' + esc(eid) + '">Cross-ref</button>';
      html += '<button class="btn btn--sm btn--crimson rd-archive-btn" data-rd-eid="' + esc(eid) + '">Archive</button>';
      html += '</div>';
      html += '</div>';
    });

    if (items.length > 100) {
      html += '<p style="color:var(--color-text-muted);text-align:center;padding:var(--space-md);">Showing first 100 of ' + items.length + ' items</p>';
    }

    el.innerHTML = html;

    // Wire hypothesis toggle buttons
    el.querySelectorAll('.rd-hyp-btn').forEach(function (btn) {
      btn.addEventListener('click', function () {
        btn.classList.toggle('active');
        var eid = btn.dataset.rdEid;
        var hyp = btn.dataset.rdHyp;
        var active = btn.classList.contains('active');
        // Find the item and update locally
        var item = bookmarkData.find(function (it) { return it.id === eid; });
        if (item) {
          if (!item.hypothesis_badges) item.hypothesis_badges = [];
          if (active && item.hypothesis_badges.indexOf(hyp) < 0) item.hypothesis_badges.push(hyp);
          if (!active) item.hypothesis_badges = item.hypothesis_badges.filter(function (h) { return h !== hyp; });
        }
        // POST update
        apiFetch('/api/evidence/update', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ id: eid, hypothesis_badges: item ? item.hypothesis_badges : [] })
        }).catch(function (err) { console.error('Hypothesis update failed:', err); });
      });
    });

    // Wire tier dropdowns
    el.querySelectorAll('[data-rd-tier-eid]').forEach(function (sel) {
      sel.addEventListener('change', function () {
        onTierChange(sel.dataset.rdTierEid, sel.value);
        sel.className = 'tier-select ' + getTierClass(sel.value);
      });
    });

    // Wire notes fields (save on blur)
    el.querySelectorAll('.rd-notes').forEach(function (ta) {
      ta.addEventListener('blur', function () {
        var eid = ta.dataset.rdNotesEid;
        apiFetch('/api/evidence/update', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ id: eid, notes: ta.value })
        }).catch(function (err) { console.error('Notes save failed:', err); });
      });
    });

    // Wire archive buttons
    el.querySelectorAll('.rd-archive-btn').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var eid = btn.dataset.rdEid;
        // Set T4 and remove from hypothesis buckets
        onTierChange(eid, 'T4');
        var item = bookmarkData.find(function (it) { return it.id === eid; });
        if (item) {
          item.hypothesis_badges = [];
          item.tier = 'T4';
        }
        apiFetch('/api/evidence/update', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ id: eid, hypothesis_badges: [], tier: 'T4' })
        }).then(function () {
          renderBookmarkCards();
        }).catch(function (err) { console.error('Archive failed:', err); });
      });
    });

    // Wire cross-reference buttons
    el.querySelectorAll('.rd-xref-btn').forEach(function (btn) {
      btn.addEventListener('click', function () {
        loadBookmarkXref(btn.dataset.rdEid);
      });
    });
  }

  function loadBookmarkXref(eid) {
    var sidebar = document.getElementById('rd-xref-sidebar');
    var content = document.getElementById('rd-xref-content');
    if (!sidebar || !content) return;
    sidebar.style.display = 'block';

    var item = bookmarkData.find(function (it) { return it.id === eid; });
    if (!item) { content.innerHTML = '<p style="color:var(--color-text-muted);">Item not found.</p>'; return; }

    content.innerHTML = '<p style="color:var(--color-text-muted);">Searching for related rows...</p>';

    // Find related spreadsheet items by matching tags, title keywords, or sector
    var keywords = [];
    if (item.title) keywords = item.title.toLowerCase().split(/[\s,\-_]+/).filter(function (w) { return w.length > 3; });
    if (item.tags) keywords = keywords.concat(item.tags.map(function (t) { return t.toLowerCase(); }));

    var related = bookmarkData.filter(function (other) {
      if (other.id === eid) return false;
      var otherType = classifyBookmarkSource(other);
      // Cross-reference: bookmark items show related spreadsheets, spreadsheets show related bookmarks
      var itemType = classifyBookmarkSource(item);
      if (itemType === otherType && itemType !== 'other') return false;

      // Match by sector
      if (item.sector && other.sector && item.sector === other.sector) return true;
      // Match by shared hypothesis badges
      var sharedHyps = (item.hypothesis_badges || []).filter(function (h) {
        return (other.hypothesis_badges || []).indexOf(h) >= 0;
      });
      if (sharedHyps.length > 0) return true;
      // Match by keyword overlap
      var otherText = ((other.title || '') + ' ' + (other.tags || []).join(' ')).toLowerCase();
      var matches = keywords.filter(function (kw) { return otherText.includes(kw); });
      return matches.length >= 2;
    }).slice(0, 20);

    if (!related.length) {
      content.innerHTML = '<p style="color:var(--color-text-muted);">No related items found for <strong>' + esc(item.title || eid) + '</strong>.</p>';
      return;
    }

    var html = '<p style="margin-bottom:8px;"><strong>' + esc(item.title || eid) + '</strong></p>';
    related.forEach(function (r) {
      var rType = classifyBookmarkSource(r);
      var typeLbl = rType === 'spreadsheets' ? 'Spreadsheet' : rType === 'bookmark' ? 'Bookmark' : 'Other';
      html += '<div class="rd-xref__item">';
      html += '<div style="font-weight:600;">' + esc(r.title || '(Untitled)') + '</div>';
      html += '<div style="color:var(--color-text-muted);">' + esc(r.id || '') + ' &middot; ' + typeLbl;
      if (r.sector) html += ' &middot; ' + esc(r.sector);
      html += '</div></div>';
    });
    content.innerHTML = html;
  }

  // Bookmark tab switching
  document.querySelectorAll('.rd-tab').forEach(function (tab) {
    tab.addEventListener('click', function () {
      document.querySelectorAll('.rd-tab').forEach(function (t) { t.classList.remove('active'); });
      tab.classList.add('active');
      bookmarkTab = tab.dataset.rdTab;
      renderBookmarkCards();
    });
  });

  // Bookmark search
  var rdSearchInput = document.getElementById('rd-search');
  if (rdSearchInput) {
    rdSearchInput.addEventListener('input', function () {
      bookmarkSearchQ = rdSearchInput.value;
      renderBookmarkCards();
    });
  }

  loadBuildStatus();
})();
