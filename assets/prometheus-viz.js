(function () {
  'use strict';

  var TX_BYTES = 221819400950;
  var RX_BYTES = 8491729769;
  var TX_GB = +(TX_BYTES / 1e9).toFixed(2);
  var RX_GB = +(RX_BYTES / 1e9).toFixed(2);
  var RATIO = +(TX_GB / RX_GB).toFixed(1);

  function renderPrometheusBar(container) {
    container.innerHTML = '';

    var chartDiv = document.createElement('div');
    chartDiv.style.cssText = 'width:100%;height:280px;';
    container.appendChild(chartDiv);

    var chart = echarts.init(chartDiv);
    chart.setOption({
      backgroundColor: 'transparent',
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      grid: { left: 160, right: 100, top: 20, bottom: 40 },
      xAxis: {
        type: 'value',
        name: 'Gigabytes',
        nameLocation: 'middle',
        nameGap: 28,
        axisLabel: { formatter: '{value} GB' },
        splitLine: { lineStyle: { color: '#e0e0e0' } }
      },
      yAxis: {
        type: 'category',
        data: ['Received (RX)', 'Transmitted (TX)'],
        axisLabel: { fontSize: 13 }
      },
      series: [{
        type: 'bar',
        data: [
          { value: RX_GB, itemStyle: { color: '#2c5282' } },
          { value: TX_GB, itemStyle: { color: '#8b1a1a' } }
        ],
        label: {
          show: true,
          position: 'right',
          formatter: function (p) { return p.value.toFixed(1) + ' GB'; },
          fontWeight: 600,
          fontSize: 13,
          color: '#1a202c'
        },
        barMaxWidth: 60
      }]
    });

    window.addEventListener('resize', function () { chart.resize(); });

    var ratioBox = document.createElement('div');
    ratioBox.style.cssText = 'margin-top:16px;padding:12px 16px;background:rgba(139,26,26,0.06);border-left:3px solid #8b1a1a;border-radius:0 8px 8px 0;';
    ratioBox.innerHTML = '<strong style="color:#8b1a1a;font-size:1.125rem;">' + RATIO + ':1 TX/RX Ratio</strong>'
      + '<p style="margin:6px 0 0;font-size:0.8125rem;color:#4a5568;line-height:1.6;">'
      + 'Normal server traffic shows roughly 1:1 to 2:1 TX/RX. A ' + RATIO + ':1 ratio on a Kubernetes node is a strong indicator of large-scale data exfiltration. '
      + 'Source: Open Prometheus instance at <code style="background:rgba(27,54,93,0.06);padding:2px 6px;border-radius:3px;font-family:monospace;font-size:0.85em;">51.222.40.149:30000</code>, '
      + 'node <code style="background:rgba(27,54,93,0.06);padding:2px 6px;border-radius:3px;font-family:monospace;font-size:0.85em;">10.0.8.190</code> (eth0). Snapshot: Sept 4, 2025.</p>';
    container.appendChild(ratioBox);
  }

  function renderTreasuryScatter(container) {
    fetch('viz/normalized/treasury-cert-ips_normalized.csv')
      .then(function (r) { return r.ok ? r.text() : Promise.reject('not found'); })
      .then(function (text) {
        var lines = text.trim().split('\n');
        var categoryMap = {
          'US Treasury': { color: '#2c5282', data: [] },
          'Alibaba (China)': { color: '#8b1a1a', data: [] },
          'Oracle Cloud': { color: '#b8860b', data: [] },
          'DigitalOcean': { color: '#276749', data: [] },
          'Other': { color: '#805ad5', data: [] },
          'Unknown': { color: '#a0aec0', data: [] }
        };

        for (var i = 1; i < lines.length; i++) {
          var cols = parseCSVLine(lines[i]);
          if (cols.length < 2) continue;
          var ip = cols[0];
          if (!ip || ip.indexOf(':') >= 0) continue;
          var org = cols[1] || 'Unknown';
          var ports = cols[3] || '';
          var hostnames = cols[4] || '';

          var category;
          if (org.indexOf('Treasury') >= 0) category = 'US Treasury';
          else if (org.indexOf('Alibaba') >= 0) category = 'Alibaba (China)';
          else if (org.indexOf('Oracle') >= 0) category = 'Oracle Cloud';
          else if (org.indexOf('DigitalOcean') >= 0) category = 'DigitalOcean';
          else if (org === 'Unknown' || org === '') category = 'Unknown';
          else category = 'Other';

          var octets = ip.split('.');
          if (octets.length !== 4) continue;
          var x = parseInt(octets[0], 10);
          var y = parseInt(octets[1], 10);
          var portCount = ports ? ports.split(',').length : 0;

          categoryMap[category].data.push({
            value: [x, y, portCount],
            name: ip + (hostnames ? '\n' + hostnames : '')
          });
        }

        container.innerHTML = '';
        var chartDiv = document.createElement('div');
        chartDiv.style.cssText = 'width:100%;height:420px;';
        container.appendChild(chartDiv);

        var chart = echarts.init(chartDiv);
        var series = Object.keys(categoryMap).map(function (cat) {
          return {
            name: cat,
            type: 'scatter',
            data: categoryMap[cat].data,
            symbolSize: function (d) { return Math.max(6, d[2] * 2 + 6); },
            itemStyle: { color: categoryMap[cat].color, opacity: 0.75 },
            tooltip: {
              formatter: function (p) {
                return '<strong>' + p.name + '</strong><br/>'
                  + p.seriesName + '<br/>Octets: ' + p.value[0] + '.' + p.value[1] + '.x.x';
              }
            }
          };
        });

        chart.setOption({
          backgroundColor: 'transparent',
          legend: {
            data: Object.keys(categoryMap),
            bottom: 0,
            textStyle: { fontSize: 12 }
          },
          tooltip: { trigger: 'item' },
          grid: { left: 50, right: 20, top: 20, bottom: 60 },
          xAxis: {
            type: 'value',
            name: 'First IP Octet',
            nameLocation: 'middle',
            nameGap: 28,
            splitLine: { lineStyle: { color: '#f0f0f0' } }
          },
          yAxis: {
            type: 'value',
            name: 'Second IP Octet',
            nameLocation: 'middle',
            nameGap: 40,
            splitLine: { lineStyle: { color: '#f0f0f0' } }
          },
          series: series
        });

        window.addEventListener('resize', function () { chart.resize(); });
      })
      .catch(function () {
        container.innerHTML = '<p style="color:var(--color-text-muted);">Treasury cert IP data not available.</p>';
      });
  }

  function parseCSVLine(line) {
    var result = [];
    var current = '';
    var inQuotes = false;
    for (var i = 0; i < line.length; i++) {
      var ch = line[i];
      if (inQuotes) {
        if (ch === '"') {
          if (i + 1 < line.length && line[i + 1] === '"') { current += '"'; i++; }
          else { inQuotes = false; }
        } else { current += ch; }
      } else {
        if (ch === '"') { inQuotes = true; }
        else if (ch === ',') { result.push(current.trim()); current = ''; }
        else { current += ch; }
      }
    }
    result.push(current.trim());
    return result;
  }

  window.PrometheusViz = {
    renderBar: renderPrometheusBar,
    renderTreasuryScatter: renderTreasuryScatter,
    TX_GB: TX_GB,
    RX_GB: RX_GB,
    RATIO: RATIO
  };
})();
