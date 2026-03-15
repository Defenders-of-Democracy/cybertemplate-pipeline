/**
 * mirrors-footer.js — Censorship-resilience mirror footer
 *
 * Drop <div id="mirrors-footer"></div> and <script src="assets/mirrors-footer.js"></script>
 * at the bottom of any page. Auto-populates from forensic/publication_manifest.json.
 *
 * Falls back to static domain list if manifest isn't available yet.
 */
(function () {
  const MANIFEST_PATH = 'forensic/publication_manifest.json';
  const DOMAINS = {
    report: 'https://your-domain.example',
    net: 'https://your-domain-alt1.example',
    info: 'https://your-domain-alt2.example',
  };

  function truncate(s, n) {
    return s && s.length > n ? s.slice(0, n) + '\u2026' : s;
  }

  function renderFooter(manifest) {
    const container = document.getElementById('mirrors-footer');
    if (!container) return;

    const protocols = manifest?.protocols || {};
    const ipfs = protocols.ipfs || {};
    const bt = protocols.bittorrent || {};
    const arweave = protocols.arweave || {};
    const ia = protocols.internet_archive || {};
    const archiveToday = protocols.archive_today || {};

    const ipfsCid = ipfs.root_cid;
    const ipfsGateway = ipfsCid ? `https://ipfs.io/ipfs/${ipfsCid}` : null;
    const dweb = ipfsCid ? `https://dweb.link/ipfs/${ipfsCid}` : null;
    const magnetLink = bt.magnet_link;
    const arweaveUrl = arweave.url;
    const iaUrl = ia.item_url || (ia.wayback_urls && ia.wayback_urls[0]);

    // Build mirror list
    const mirrors = [];

    // Clearweb mirrors
    mirrors.push({ label: '.report', url: DOMAINS.report, type: 'clearweb', icon: '\u{1F310}' });
    mirrors.push({ label: '.net', url: DOMAINS.net, type: 'clearweb', icon: '\u{1F310}' });
    mirrors.push({ label: '.info', url: DOMAINS.info, type: 'clearweb', icon: '\u{1F310}' });

    // Decentralized mirrors
    if (ipfsGateway) {
      mirrors.push({ label: 'IPFS', url: ipfsGateway, type: 'p2p', icon: '\u{1F4E1}', detail: truncate(ipfsCid, 16) });
    }
    if (dweb && ipfsCid) {
      mirrors.push({ label: 'dweb.link', url: dweb, type: 'p2p', icon: '\u{1F517}' });
    }
    if (arweaveUrl) {
      mirrors.push({ label: 'Arweave', url: arweaveUrl, type: 'permanent', icon: '\u{1F48E}', detail: 'permanent' });
    }
    if (iaUrl) {
      mirrors.push({ label: 'Internet Archive', url: iaUrl, type: 'archive', icon: '\u{1F3DB}' });
    }
    if (magnetLink) {
      mirrors.push({ label: 'BitTorrent', url: magnetLink, type: 'p2p', icon: '\u{1F9F2}', detail: truncate(bt.info_hash, 12) });
    }

    // Archive.today snapshots
    const atUrls = archiveToday.snapshot_urls || [];
    if (atUrls.length > 0) {
      mirrors.push({ label: 'archive.today', url: atUrls[0], type: 'archive', icon: '\u{1F4F8}' });
    }

    const publishedAt = manifest?.published_at_utc;
    const dateStr = publishedAt ? new Date(publishedAt).toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric' }) : null;

    // Ping clearweb mirrors for status
    const statusChecks = {};
    mirrors.forEach(m => {
      if (m.type === 'clearweb' || m.type === 'archive') {
        statusChecks[m.label] = 'checking';
        fetch(m.url, { method: 'HEAD', mode: 'no-cors', signal: AbortSignal.timeout(5000) })
          .then(() => {
            statusChecks[m.label] = 'up';
            updateStatusDots();
          })
          .catch(() => {
            statusChecks[m.label] = 'unknown';
            updateStatusDots();
          });
      } else {
        statusChecks[m.label] = 'decentralized';
      }
    });

    function updateStatusDots() {
      document.querySelectorAll('.mf-status').forEach(dot => {
        const label = dot.dataset.mirror;
        const status = statusChecks[label];
        dot.className = 'mf-status mf-status--' + (status || 'unknown');
        dot.title = status === 'up' ? 'Online' : status === 'decentralized' ? 'Decentralized (always available)' : status === 'checking' ? 'Checking...' : 'Status unknown (CORS)';
      });
    }

    container.innerHTML = `
      <div class="mf-footer">
        <div class="mf-inner">
          <div class="mf-header">
            <span class="mf-lock">\u{1F512}</span>
            <span class="mf-title">Censorship-Resilient Distribution</span>
          </div>
          <p class="mf-desc">
            This report is published across multiple independent platforms and protocols.
            No single entity can remove it. If one mirror goes down, the others remain.
            ${ipfsCid ? 'IPFS and Arweave copies are cryptographically verified and permanent.' : ''}
          </p>
          <div class="mf-mirrors">
            ${mirrors.map(m => `
              <a href="${m.url}" class="mf-mirror mf-mirror--${m.type}" target="_blank" rel="noopener noreferrer" title="${m.label}${m.detail ? ' (' + m.detail + ')' : ''}">
                <span class="mf-status mf-status--checking" data-mirror="${m.label}"></span>
                <span class="mf-mirror-icon">${m.icon}</span>
                <span class="mf-mirror-label">${m.label}</span>
                ${m.detail ? `<span class="mf-mirror-detail">${m.detail}</span>` : ''}
              </a>
            `).join('')}
          </div>
          ${ipfsCid ? `<div class="mf-cid">
            <span class="mf-cid-label">IPFS CID:</span>
            <code class="mf-cid-value" title="Click to copy" onclick="navigator.clipboard.writeText('${ipfsCid}').then(()=>{this.classList.add('mf-copied');setTimeout(()=>this.classList.remove('mf-copied'),1500)})">${ipfsCid}</code>
          </div>` : ''}
          ${magnetLink ? `<div class="mf-cid">
            <span class="mf-cid-label">Magnet:</span>
            <code class="mf-cid-value mf-cid-value--truncate" title="Click to copy magnet link" onclick="navigator.clipboard.writeText('${magnetLink}').then(()=>{this.classList.add('mf-copied');setTimeout(()=>this.classList.remove('mf-copied'),1500)})">${truncate(magnetLink, 60)}</code>
          </div>` : ''}
          <div class="mf-meta">
            ${dateStr ? `<span>Published ${dateStr}</span>` : ''}
            <span>${mirrors.length} mirrors across ${new Set(mirrors.map(m => m.type)).size} independent platforms</span>
          </div>
        </div>
      </div>
    `;
  }

  // Inject styles
  const style = document.createElement('style');
  style.textContent = `
    .mf-footer {
      border-top: 1px solid var(--color-border, rgba(255,255,255,0.1));
      background: var(--color-navy-deep, #0a0e1a);
      padding: 2rem 1rem;
      margin-top: 3rem;
      font-family: var(--font-body, system-ui, -apple-system, sans-serif);
    }
    .mf-inner {
      max-width: 900px;
      margin: 0 auto;
    }
    .mf-header {
      display: flex;
      align-items: center;
      gap: 0.5rem;
      margin-bottom: 0.75rem;
    }
    .mf-lock { font-size: 1.1rem; }
    .mf-title {
      font-size: 0.95rem;
      font-weight: 600;
      color: var(--color-gold, #d4a843);
      text-transform: uppercase;
      letter-spacing: 0.05em;
    }
    .mf-desc {
      font-size: 0.82rem;
      color: var(--color-text-muted, #8896a7);
      line-height: 1.5;
      margin: 0 0 1.25rem 0;
      max-width: 700px;
    }
    .mf-mirrors {
      display: flex;
      flex-wrap: wrap;
      gap: 0.5rem;
      margin-bottom: 1rem;
    }
    .mf-mirror {
      display: inline-flex;
      align-items: center;
      gap: 0.35rem;
      padding: 0.35rem 0.7rem;
      border-radius: 4px;
      font-size: 0.78rem;
      text-decoration: none;
      transition: background 0.15s, border-color 0.15s;
      border: 1px solid rgba(255,255,255,0.08);
      background: rgba(255,255,255,0.03);
    }
    .mf-mirror:hover {
      background: rgba(255,255,255,0.08);
      border-color: rgba(255,255,255,0.15);
    }
    .mf-mirror--clearweb { color: var(--color-text-light, #c8d6e5); }
    .mf-mirror--p2p { color: #7dd3fc; }
    .mf-mirror--permanent { color: #a78bfa; }
    .mf-mirror--archive { color: #86efac; }
    .mf-status {
      width: 7px;
      height: 7px;
      border-radius: 50%;
      flex-shrink: 0;
    }
    .mf-status--checking { background: #6b7280; }
    .mf-status--up { background: #22c55e; box-shadow: 0 0 4px rgba(34,197,94,0.5); }
    .mf-status--unknown { background: #eab308; }
    .mf-status--decentralized { background: #22c55e; box-shadow: 0 0 4px rgba(34,197,94,0.4); }
    .mf-mirror-icon { font-size: 0.9rem; }
    .mf-mirror-label { font-weight: 500; }
    .mf-mirror-detail {
      font-size: 0.7rem;
      opacity: 0.6;
      font-family: var(--font-mono, 'Courier New', monospace);
    }
    .mf-cid {
      display: flex;
      align-items: center;
      gap: 0.5rem;
      margin-bottom: 0.4rem;
      font-size: 0.75rem;
    }
    .mf-cid-label {
      color: var(--color-text-muted, #8896a7);
      font-weight: 500;
      min-width: 70px;
    }
    .mf-cid-value {
      font-family: var(--font-mono, 'Courier New', monospace);
      color: var(--color-text-light, #c8d6e5);
      background: rgba(255,255,255,0.05);
      padding: 0.2rem 0.5rem;
      border-radius: 3px;
      cursor: pointer;
      font-size: 0.72rem;
      word-break: break-all;
      transition: background 0.15s;
    }
    .mf-cid-value:hover { background: rgba(255,255,255,0.1); }
    .mf-cid-value.mf-copied {
      background: rgba(34,197,94,0.2);
      color: #86efac;
    }
    .mf-cid-value.mf-copied::after { content: ' copied!'; font-family: var(--font-body, sans-serif); }
    .mf-cid-value--truncate {
      max-width: 500px;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .mf-meta {
      display: flex;
      gap: 1.5rem;
      font-size: 0.72rem;
      color: var(--color-text-muted, #8896a7);
      margin-top: 0.75rem;
      padding-top: 0.75rem;
      border-top: 1px solid rgba(255,255,255,0.05);
    }
    @media (max-width: 600px) {
      .mf-mirrors { gap: 0.4rem; }
      .mf-mirror { padding: 0.3rem 0.5rem; font-size: 0.72rem; }
      .mf-meta { flex-direction: column; gap: 0.3rem; }
      .mf-cid { flex-direction: column; align-items: flex-start; }
      .mf-cid-value--truncate { max-width: 280px; }
    }
  `;
  document.head.appendChild(style);

  // Load manifest, render, and kick off status checks
  fetch(MANIFEST_PATH)
    .then(r => r.ok ? r.json() : null)
    .catch(() => null)
    .then(manifest => {
      renderFooter(manifest || {});
      // Initialize dots for decentralized mirrors immediately
      setTimeout(() => {
        document.querySelectorAll('.mf-status').forEach(dot => {
          const label = dot.dataset.mirror;
          if (!label) return;
          // Mark decentralized protocols as always-green immediately
          const mirror = document.querySelector(`.mf-mirror [data-mirror="${label}"]`)?.closest('.mf-mirror');
          if (mirror && (mirror.classList.contains('mf-mirror--p2p') || mirror.classList.contains('mf-mirror--permanent'))) {
            dot.className = 'mf-status mf-status--decentralized';
            dot.title = 'Decentralized (always available)';
          }
        });
      }, 0);
    });
})();
