/**
 * glossary.js — Interactive glossary for technical terms
 *
 * Adds tooltip definitions when users hover over or click technical terms.
 * Customize the GLOSSARY object below with terms relevant to your investigation.
 */
(function () {
  'use strict';

  // ── Customize: Add your investigation-specific terms here ──────────────
  var GLOSSARY = {
    // Infrastructure & Network Terms
    'BGP': 'Border Gateway Protocol — The routing protocol that determines how internet traffic flows between networks. BGP hijacking can redirect traffic through unauthorized infrastructure.',
    'ASN': 'Autonomous System Number — A unique identifier assigned to a network on the internet. Tracking ASN ownership reveals who controls specific IP ranges.',
    'Bulletproof Hosting': 'Internet hosting that ignores law enforcement takedown requests, commonly used for malicious infrastructure.',
    'DNS': 'Domain Name System — Translates human-readable domain names to IP addresses. DNS analysis reveals where domains actually point and who controls them.',
    'TLS': 'Transport Layer Security — Encryption protocol that secures web traffic. Certificate analysis can reveal unauthorized infrastructure or compromised systems.',

    // Security Terms
    'CVE': 'Common Vulnerabilities and Exposures — A standardized identifier for publicly known security vulnerabilities.',
    'RCE': 'Remote Code Execution — A vulnerability that lets an attacker run arbitrary programs on a target system from anywhere in the world.',
    'MFA': 'Multi-Factor Authentication — A security method requiring two or more verification steps.',
    'Exfiltration': 'The unauthorized export of data from a system. Often detected through anomalous network traffic patterns.',
    'Dwell Time': 'The time between initial compromise and detection. Longer dwell times indicate more sophisticated attacks or weaker monitoring.',

    // Analysis Terms
    'Shodan': 'A search engine for internet-connected devices. Reveals open ports, services, and certificates on any IP address.',
    'OSINT': 'Open Source Intelligence — Intelligence gathered from publicly available sources.',
    'Chain of Custody': 'Documentation tracking evidence from collection through analysis. Essential for maintaining credibility.',
    'Bradford Hill Criteria': 'A framework for evaluating whether an observed association is causal. Used to assess investigation hypotheses.',

    // Data Source Terms
    'Prometheus': 'An open-source monitoring system that collects metrics from configured targets. Exposed Prometheus instances can leak operational data.',
    'Censys': 'A search engine that scans the internet and provides data about hosts, certificates, and services.',
    'Certificate Transparency': 'A system requiring CAs to publicly log all issued certificates. Enables monitoring for unauthorized or suspicious certificate issuance.',

    // Add your investigation-specific terms below:
    // 'Your Term': 'Your definition explaining what it means in context.',
  };

  // ── Tooltip rendering (no changes needed below) ────────────────────────

  var tooltip = document.createElement('div');
  tooltip.className = 'glossary-tooltip';
  tooltip.style.cssText = 'position:fixed;z-index:9999;max-width:360px;padding:12px 16px;' +
    'background:var(--color-navy-deep, #0a0e1a);border:1px solid var(--color-border, rgba(255,255,255,0.15));' +
    'border-radius:6px;font-size:0.8125rem;line-height:1.5;color:var(--color-text-light, #c8d6e5);' +
    'pointer-events:none;opacity:0;transition:opacity 0.15s;box-shadow:0 4px 12px rgba(0,0,0,0.4);';
  document.body.appendChild(tooltip);

  function showTooltip(term, rect) {
    var def = GLOSSARY[term];
    if (!def) return;
    tooltip.innerHTML = '<strong style="color:var(--color-gold, #d4a843)">' + term + '</strong><br>' + def;
    tooltip.style.opacity = '1';
    var x = rect.left + rect.width / 2;
    var y = rect.top - 8;
    tooltip.style.left = Math.max(8, Math.min(x - 180, window.innerWidth - 380)) + 'px';
    tooltip.style.top = (y - tooltip.offsetHeight) + 'px';
  }

  function hideTooltip() {
    tooltip.style.opacity = '0';
  }

  // Auto-annotate elements with data-glossary or class="glossary-term"
  document.addEventListener('mouseover', function (e) {
    var el = e.target.closest('[data-glossary], .glossary-term');
    if (!el) return;
    var term = el.dataset.glossary || el.textContent.trim();
    showTooltip(term, el.getBoundingClientRect());
  });

  document.addEventListener('mouseout', function (e) {
    var el = e.target.closest('[data-glossary], .glossary-term');
    if (el) hideTooltip();
  });

  // Also check abbreviations (<abbr> tags)
  document.querySelectorAll('abbr').forEach(function (abbr) {
    var term = abbr.textContent.trim();
    if (GLOSSARY[term]) {
      abbr.style.cursor = 'help';
      abbr.addEventListener('mouseenter', function () {
        showTooltip(term, abbr.getBoundingClientRect());
      });
      abbr.addEventListener('mouseleave', hideTooltip);
    }
  });

  // Expose for programmatic use
  window.Glossary = {
    terms: GLOSSARY,
    lookup: function (term) { return GLOSSARY[term] || null; }
  };
})();
