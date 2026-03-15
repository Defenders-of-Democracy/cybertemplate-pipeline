/**
 * export.js — PNG/SVG/CSV/Mermaid export utilities
 * Works with Observable Plot charts and raw data tables.
 * Integrates with provenance.js for COC metadata on every export.
 */
(function(global) {
  'use strict';

  var Export = {};

  /**
   * Export a chart container as PNG with provenance watermark
   * @param {HTMLElement} chartEl - Element containing the SVG/chart
   * @param {Object} opts
   * @param {string} opts.title - Chart title
   * @param {Object} opts.provenance - Provenance options (passed to Provenance.generate)
   * @param {number} opts.scale - DPI scale factor (default 2)
   */
  Export.toPNG = function(chartEl, opts) {
    opts = opts || {};
    var scale = opts.scale || 2;
    var svg = chartEl.querySelector('svg');
    if (!svg) {
      alert('No chart found to export.');
      return;
    }

    var svgData = new XMLSerializer().serializeToString(svg);
    var svgWidth = svg.getAttribute('width') || svg.getBoundingClientRect().width;
    var svgHeight = svg.getAttribute('height') || svg.getBoundingClientRect().height;
    var width = parseInt(svgWidth) * scale;
    var height = (parseInt(svgHeight) + 40) * scale; // Extra space for watermark

    var canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;
    var ctx = canvas.getContext('2d');

    // White background
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, width, height);

    var img = new Image();
    img.onload = function() {
      ctx.drawImage(img, 0, 0, parseInt(svgWidth) * scale, parseInt(svgHeight) * scale);

      // Watermark footer
      if (typeof Provenance !== 'undefined') {
        var watermark = Provenance.watermark(opts.provenance || {});
        ctx.fillStyle = '#94a3b8';
        ctx.font = (10 * scale) + 'px monospace';
        ctx.fillText(watermark, 8 * scale, height - 12 * scale);
      }

      canvas.toBlob(function(blob) {
        var url = URL.createObjectURL(blob);
        var a = document.createElement('a');
        a.href = url;
        a.download = (opts.title || 'chart').replace(/[^a-z0-9]/gi, '_') + '.png';
        a.click();
        URL.revokeObjectURL(url);

        // Also download provenance sidecar
        if (typeof Provenance !== 'undefined' && opts.provenance) {
          var p = Object.assign({}, opts.provenance, { exportType: 'png' });
          Provenance.downloadSidecar(p);
        }
      }, 'image/png');
    };

    img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svgData);
  };

  /**
   * Export SVG with provenance metadata as XML comment
   */
  Export.toSVG = function(chartEl, opts) {
    opts = opts || {};
    var svg = chartEl.querySelector('svg');
    if (!svg) {
      alert('No chart found to export.');
      return;
    }

    var svgClone = svg.cloneNode(true);

    // Add provenance as XML comment
    if (typeof Provenance !== 'undefined') {
      var prov = Provenance.generate(Object.assign({}, opts.provenance || {}, { exportType: 'svg' }));
      var comment = document.createComment(' Provenance: ' + JSON.stringify(prov) + ' ');
      svgClone.insertBefore(comment, svgClone.firstChild);
    }

    var svgData = new XMLSerializer().serializeToString(svgClone);
    var blob = new Blob([svgData], { type: 'image/svg+xml' });
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a');
    a.href = url;
    a.download = (opts.title || 'chart').replace(/[^a-z0-9]/gi, '_') + '.svg';
    a.click();
    URL.revokeObjectURL(url);
  };

  /**
   * Export data as CSV with provenance sidecar
   * @param {Array} data - Array of objects
   * @param {Object} opts
   * @param {string} opts.filename - CSV filename
   * @param {Object} opts.provenance - Provenance options
   */
  Export.toCSV = function(data, opts) {
    opts = opts || {};
    if (!data || !data.length) {
      alert('No data to export.');
      return;
    }

    var columns = Object.keys(data[0]);
    var rows = [columns.join(',')];
    data.forEach(function(row) {
      var values = columns.map(function(col) {
        var val = row[col];
        if (val === null || val === undefined) return '';
        var str = String(val);
        if (str.indexOf(',') !== -1 || str.indexOf('"') !== -1 || str.indexOf('\n') !== -1) {
          return '"' + str.replace(/"/g, '""') + '"';
        }
        return str;
      });
      rows.push(values.join(','));
    });

    var csvContent = rows.join('\n');
    var blob = new Blob([csvContent], { type: 'text/csv' });
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a');
    a.href = url;
    a.download = (opts.filename || 'export') + '.csv';
    a.click();
    URL.revokeObjectURL(url);

    // Provenance sidecar
    if (typeof Provenance !== 'undefined' && opts.provenance) {
      var p = Object.assign({}, opts.provenance, { exportType: 'csv' });
      Provenance.downloadSidecar(p);
    }
  };

  /**
   * Generate Mermaid diagram syntax from relationship data
   * @param {Array} data - Array of {from, to, value} objects
   * @param {Object} opts
   * @param {string} opts.title - Diagram title
   * @param {string} opts.type - 'flowchart' or 'sankey' (default: flowchart)
   * @returns {string} Mermaid syntax
   */
  Export.toMermaid = function(data, opts) {
    opts = opts || {};
    var type = opts.type || 'flowchart';

    if (type === 'sankey' && data.length > 0) {
      // Mermaid sankey-beta
      var lines = ['sankey-beta', ''];
      data.forEach(function(d) {
        lines.push(d.from + ',' + d.to + ',' + (d.value || 1));
      });
      return lines.join('\n');
    }

    // Default: flowchart
    var lines = ['flowchart LR'];
    data.forEach(function(d, i) {
      var weight = d.value ? '|' + d.value + '|' : '';
      var fromId = d.from.replace(/[^a-zA-Z0-9]/g, '_');
      var toId = d.to.replace(/[^a-zA-Z0-9]/g, '_');
      lines.push('  ' + fromId + '["' + d.from + '"] -->' + weight + ' ' + toId + '["' + d.to + '"]');
    });
    return lines.join('\n');
  };

  /**
   * Download Mermaid diagram as a text file
   */
  Export.downloadMermaid = function(data, opts) {
    var mermaid = Export.toMermaid(data, opts);
    var blob = new Blob([mermaid], { type: 'text/plain' });
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a');
    a.href = url;
    a.download = (opts.title || 'diagram').replace(/[^a-z0-9]/gi, '_') + '.mmd';
    a.click();
    URL.revokeObjectURL(url);
  };

  global.Export = Export;
})(window);
