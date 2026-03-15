/**
 * provenance.js — Client-side export provenance module
 * Generates provenance metadata for exported data, charts, and embeds.
 * Used by viz-playground, evidence-browser, and export utilities.
 *
 * Tier 3 (Consumer COC): No git interaction — purely client-side.
 */
(function(global) {
  'use strict';

  var Provenance = {};

  /**
   * Get the current site version from meta tag or default
   */
  Provenance.getSiteVersion = function() {
    var meta = document.querySelector('meta[name="site-version"]');
    return meta ? meta.content : 'unknown';
  };

  /**
   * Generate a provenance record for an export
   * @param {Object} opts
   * @param {string} opts.dataset - Dataset filename or identifier
   * @param {string} opts.datasetHash - SHA-256 of source dataset (if known)
   * @param {string} opts.exportType - 'png', 'svg', 'csv', 'embed', 'mermaid'
   * @param {Object} opts.filters - Applied filters (hypothesis, date range, etc.)
   * @param {string} opts.description - User-provided caption
   * @param {string} opts.chartType - Type of visualization
   * @returns {Object} Provenance record
   */
  Provenance.generate = function(opts) {
    opts = opts || {};
    return {
      exported_at: new Date().toISOString(),
      source_dataset: opts.dataset || 'unknown',
      source_sha256: opts.datasetHash || '',
      baseline_state: 'genesis/2026-03-12',
      site_version: Provenance.getSiteVersion(),
      export_type: opts.exportType || 'unknown',
      chart_type: opts.chartType || '',
      filters_applied: opts.filters || {},
      description: opts.description || '',
      project_url: window.location.origin,
      page_url: window.location.href,
      user_agent: navigator.userAgent
    };
  };

  /**
   * Generate a JSON sidecar string for download
   */
  Provenance.toJSON = function(opts) {
    return JSON.stringify(Provenance.generate(opts), null, 2);
  };

  /**
   * Generate a watermark text string for chart footers
   * @param {Object} opts - Same as generate()
   * @returns {string} Single-line watermark
   */
  Provenance.watermark = function(opts) {
    opts = opts || {};
    var parts = ['Source: CyberTemplate'];
    if (opts.dataset) parts.push('Dataset: ' + opts.dataset);
    if (opts.datasetHash) parts.push('Hash: ' + opts.datasetHash.substring(0, 8) + '...');
    parts.push('v: ' + Provenance.getSiteVersion());
    parts.push('Exported: ' + new Date().toISOString().split('T')[0]);
    return parts.join(' | ');
  };

  /**
   * Generate HTML meta tags for embed provenance
   */
  Provenance.metaTags = function(opts) {
    var prov = Provenance.generate(opts);
    return [
      '<meta name="provenance-source" content="' + prov.source_dataset + '">',
      '<meta name="provenance-hash" content="' + prov.source_sha256 + '">',
      '<meta name="provenance-exported" content="' + prov.exported_at + '">',
      '<meta name="provenance-version" content="' + prov.site_version + '">',
    ].join('\n');
  };

  /**
   * Render a provenance badge element
   * @param {HTMLElement} container - Where to append the badge
   * @param {Object} opts - Provenance options
   */
  Provenance.renderBadge = function(container, opts) {
    opts = opts || {};
    var badge = document.createElement('div');
    badge.className = 'provenance-badge';
    badge.style.cssText = 'font-size:0.6875rem;color:var(--color-text-muted,#94a3b8);' +
      'font-family:var(--font-mono,monospace);padding:4px 8px;' +
      'background:var(--color-surface-alt,#f8fafc);border-radius:4px;' +
      'border:1px solid var(--color-border,#e2e8f0);cursor:pointer;' +
      'display:inline-flex;align-items:center;gap:6px;user-select:none;';

    var text = document.createElement('span');
    text.textContent = Provenance.watermark(opts);
    badge.appendChild(text);

    badge.title = 'Click for full provenance details';
    badge.addEventListener('click', function() {
      Provenance.showModal(opts);
    });

    container.appendChild(badge);
    return badge;
  };

  /**
   * Show a modal with full provenance details
   */
  Provenance.showModal = function(opts) {
    var prov = Provenance.generate(opts);
    var existing = document.getElementById('provenance-modal');
    if (existing) existing.remove();

    var overlay = document.createElement('div');
    overlay.id = 'provenance-modal';
    overlay.style.cssText = 'position:fixed;top:0;left:0;width:100%;height:100%;' +
      'background:rgba(0,0,0,0.5);z-index:10000;display:flex;align-items:center;' +
      'justify-content:center;';

    var modal = document.createElement('div');
    modal.style.cssText = 'background:white;border-radius:8px;padding:24px;max-width:500px;' +
      'width:90%;max-height:80vh;overflow-y:auto;font-family:var(--font-sans,system-ui);';

    var html = '<h3 style="margin:0 0 16px;color:var(--color-navy,#1b365d)">Data Provenance</h3>';
    html += '<table style="width:100%;font-size:0.875rem;border-collapse:collapse;">';
    var fields = [
      ['Exported', prov.exported_at],
      ['Dataset', prov.source_dataset],
      ['SHA-256', prov.source_sha256 || 'Not available'],
      ['Baseline', prov.baseline_state],
      ['Site Version', prov.site_version],
      ['Export Type', prov.export_type],
      ['Chart Type', prov.chart_type || 'N/A'],
      ['Filters', JSON.stringify(prov.filters_applied)],
    ];
    fields.forEach(function(f) {
      html += '<tr><td style="padding:4px 8px;font-weight:600;color:#64748b;white-space:nowrap;vertical-align:top;">' +
        f[0] + '</td><td style="padding:4px 8px;word-break:break-all;">' + f[1] + '</td></tr>';
    });
    html += '</table>';
    html += '<div style="margin-top:16px;display:flex;gap:8px;">';
    html += '<button id="prov-copy" style="padding:6px 12px;background:var(--color-navy,#1b365d);' +
      'color:white;border:none;border-radius:4px;cursor:pointer;font-size:0.8125rem;">Copy JSON</button>';
    html += '<button id="prov-close" style="padding:6px 12px;background:#e2e8f0;' +
      'color:#334155;border:none;border-radius:4px;cursor:pointer;font-size:0.8125rem;">Close</button>';
    html += '</div>';

    modal.innerHTML = html;
    overlay.appendChild(modal);
    document.body.appendChild(overlay);

    overlay.addEventListener('click', function(e) {
      if (e.target === overlay) overlay.remove();
    });
    document.getElementById('prov-close').addEventListener('click', function() {
      overlay.remove();
    });
    document.getElementById('prov-copy').addEventListener('click', function() {
      navigator.clipboard.writeText(JSON.stringify(prov, null, 2)).then(function() {
        document.getElementById('prov-copy').textContent = 'Copied!';
      });
    });
  };

  /**
   * Download a _provenance.json sidecar file
   */
  Provenance.downloadSidecar = function(opts) {
    var json = Provenance.toJSON(opts);
    var blob = new Blob([json], { type: 'application/json' });
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a');
    a.href = url;
    a.download = (opts.dataset || 'export') + '_provenance.json';
    a.click();
    URL.revokeObjectURL(url);
  };

  global.Provenance = Provenance;
})(window);
