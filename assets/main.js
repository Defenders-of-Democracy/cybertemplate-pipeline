(function () {
  'use strict';

  var modeToggle = document.querySelector('.toggle-bar');
  if (modeToggle) {
    modeToggle.addEventListener('click', function (e) {
      var btn = e.target.closest('.toggle-bar__option');
      if (!btn) return;
      modeToggle.querySelectorAll('.toggle-bar__option').forEach(function (b) {
        b.classList.remove('active');
        b.setAttribute('aria-selected', 'false');
      });
      btn.classList.add('active');
      btn.setAttribute('aria-selected', 'true');
      if (btn.dataset.mode === 'technical') {
        document.body.classList.add('mode-technical');
      } else {
        document.body.classList.remove('mode-technical');
      }
    });
  }

  var chapters = document.querySelectorAll('.chapter');
  var progressNav = document.getElementById('progress-nav');
  var progressItems = progressNav ? progressNav.querySelectorAll('.progress-nav__item') : [];
  var lastActive = null;

  function updateProgress() {
    var scrollY = window.scrollY + 160;
    var found = null;
    chapters.forEach(function (ch, i) {
      if (ch.offsetTop <= scrollY) found = i;
    });
    if (found !== lastActive) {
      lastActive = found;
      progressItems.forEach(function (item, i) {
        item.classList.toggle('active', i === found);
      });
    }
    if (progressNav) {
      progressNav.classList.toggle('visible', window.scrollY > 400);
    }
  }

  if (chapters.length) {
    window.addEventListener('scroll', updateProgress, { passive: true });
    updateProgress();
  }

  var navToggle = document.getElementById('nav-toggle');
  var navLinks = document.getElementById('nav-links');
  if (navToggle && navLinks) {
    navToggle.addEventListener('click', function () {
      navLinks.classList.toggle('open');
    });
  }

  // ── Footnote Data ──────────────────────────────────────────────────────
  // Customize these with your investigation's key findings and visualizations.
  var footnoteData = {
    1: {
      title: 'Example: Breach Timeline',
      annotation: 'Replace this with a timeline of key events from your investigation.',
      render: function (container) {
        var data = [
          { time: '14:00', event: 'Initial access detected', type: 'threat' },
          { time: '14:15', event: 'Privilege escalation', type: 'threat' },
          { time: '14:30', event: 'Lateral movement observed', type: 'threat' },
          { time: '15:00', event: 'Data staging begins', type: 'threat' },
          { time: '16:00', event: 'Exfiltration detected', type: 'threat' }
        ];
        var html = '<div style="padding: 8px 0;">';
        data.forEach(function (d) {
          var color = 'var(--color-crimson)';
          html += '<div style="display:flex;align-items:center;gap:16px;padding:12px 0;border-bottom:1px solid var(--color-border)">';
          html += '<div style="font-family:var(--font-mono);font-size:1.25rem;font-weight:700;color:' + color + ';min-width:60px">' + d.time + '</div>';
          html += '<div style="width:12px;height:12px;border-radius:50%;background:' + color + ';flex-shrink:0"></div>';
          html += '<div style="font-size:0.9375rem;color:var(--color-text)">' + d.event + '</div>';
          html += '</div>';
        });
        html += '</div>';
        container.innerHTML = html;
      }
    },
    2: {
      title: 'Example: Network Traffic Analysis',
      annotation: 'Replace with your Prometheus, NetFlow, or packet capture analysis.',
      render: function (container) {
        if (window.PrometheusViz) {
          window.PrometheusViz.renderBar(container);
        } else {
          container.innerHTML = '<p>Visualization module not loaded. Add your data source.</p>';
        }
      }
    },
    3: {
      title: 'Example: BGP Announcement Analysis',
      annotation: 'Replace with your BGP, DNS, or routing analysis data.',
      render: function (container) {
        fetch('viz/example-bgp.csv')
          .then(function (r) { return r.ok ? r.text() : Promise.reject('not found'); })
          .then(function (text) { renderBGP(container, text); })
          .catch(function () {
            container.innerHTML = '<p>Add your BGP or routing data to viz/ to populate this chart.</p>';
          });
      }
    },
    4: {
      title: 'Example: Certificate Analysis',
      annotation: 'Replace with your TLS certificate or infrastructure analysis.',
      render: function (container) {
        container.innerHTML = '<p>Add certificate analysis data to populate this visualization.</p>';
      }
    },
    5: {
      title: 'Example: Host Analysis',
      annotation: 'Replace with your Shodan, Censys, or infrastructure scan results.',
      render: function (container) {
        var hosts = [
          { ip: '192.0.2.1', location: 'Example Location', ports: 5, certs: 'Example Cert', risk: 'High' },
          { ip: '198.51.100.1', location: 'Example Location', ports: 3, certs: 'Expired', risk: 'Medium' }
        ];
        var html = '<div class="table-wrapper"><table>';
        html += '<thead><tr><th>IP Address</th><th>Location</th><th>Open Ports</th><th>Certificates</th><th>Risk</th></tr></thead><tbody>';
        hosts.forEach(function (h) {
          var riskColor = h.risk === 'Critical' ? 'var(--color-crimson)' : h.risk === 'High' ? 'var(--color-gold)' : 'var(--color-text-muted)';
          html += '<tr>';
          html += '<td><code style="font-size:0.8125rem">' + h.ip + '</code></td>';
          html += '<td>' + h.location + '</td>';
          html += '<td style="text-align:center">' + h.ports + '</td>';
          html += '<td style="font-size:0.8125rem">' + h.certs + '</td>';
          html += '<td><span style="font-weight:600;color:' + riskColor + '">' + h.risk + '</span></td>';
          html += '</tr>';
        });
        html += '</tbody></table></div>';
        container.innerHTML = html;
      }
    }
  };

  function renderBGP(container, csvText) {
    var lines = csvText.trim().split('\n');
    var data = [];
    for (var i = 1; i < lines.length; i++) {
      var cols = lines[i].split(',');
      if (cols.length >= 3) {
        var count = parseInt(cols[0], 10);
        var dt = cols[2];
        if (!isNaN(count) && dt) {
          data.push({ date: new Date(dt), count: count });
        }
      }
    }
    if (!data.length) { container.innerHTML = '<p>No data available.</p>'; return; }
    var mean = data.reduce(function (s, d) { return s + d.count; }, 0) / data.length;
    try {
      var plot = Plot.plot({
        width: 640, height: 320,
        marginLeft: 60, marginBottom: 50,
        style: { fontFamily: 'Inter, sans-serif', fontSize: '12px' },
        x: { label: null, type: 'time' },
        y: { label: 'BGP Announcements', grid: true },
        marks: [
          Plot.ruleY([mean], { stroke: '#276749', strokeDasharray: '6,4', strokeWidth: 1.5 }),
          Plot.dot(data, { x: 'date', y: 'count', fill: function (d) { return d.count > mean * 5 ? '#8b1a1a' : '#2c5282'; }, r: function (d) { return d.count > mean * 5 ? 5 : 3; }, tip: true }),
          Plot.line(data, { x: 'date', y: 'count', stroke: '#cbd5e0', strokeWidth: 1 }),
          Plot.ruleY([0])
        ]
      });
      container.innerHTML = '';
      container.appendChild(plot);
    } catch (e) {
      container.innerHTML = '<p>Visualization requires a modern browser.</p>';
    }
  }

  var modal = document.getElementById('footnote-modal');
  var modalTitle = document.getElementById('fn-modal-title');
  var modalViz = document.getElementById('fn-modal-viz');
  var modalAnnotation = document.getElementById('fn-modal-annotation');
  var modalClose = document.getElementById('fn-modal-close');

  function openFootnote(n) {
    var fn = footnoteData[n];
    if (!fn || !modal) return;
    modalTitle.textContent = fn.title;
    modalAnnotation.textContent = fn.annotation;
    modalViz.innerHTML = '<div style="text-align:center;padding:40px;color:var(--color-text-muted)">Loading...</div>';
    modal.classList.add('active');
    document.body.style.overflow = 'hidden';
    setTimeout(function () { fn.render(modalViz); }, 100);
  }

  function closeModal() {
    if (modal) {
      modal.classList.remove('active');
      document.body.style.overflow = '';
    }
  }

  document.addEventListener('click', function (e) {
    var ref = e.target.closest('.footnote-ref');
    if (ref) {
      e.preventDefault();
      openFootnote(parseInt(ref.dataset.fn, 10));
      return;
    }
    if (e.target === modal) {
      closeModal();
    }
  });

  if (modalClose) {
    modalClose.addEventListener('click', closeModal);
  }

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') closeModal();
  });
})();
