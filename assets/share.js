/**
 * share.js — Social share + embed snippet generator
 * Generates share links, embed codes, and copy-to-clipboard functionality.
 */
(function(global) {
  'use strict';

  var Share = {};

  /**
   * Build the current page URL with dataset + filter state as query params
   * @param {Object} state
   * @param {string} state.dataset - Dataset filename
   * @param {string} state.chart - Chart type
   * @param {Object} state.filters - Filter state
   * @returns {string} Full URL with params
   */
  Share.buildURL = function(state) {
    state = state || {};
    var url = new URL(window.location.href);
    url.search = '';
    if (state.dataset) url.searchParams.set('dataset', state.dataset);
    if (state.chart) url.searchParams.set('chart', state.chart);
    if (state.filters) {
      if (state.filters.hypothesis && state.filters.hypothesis.length) {
        url.searchParams.set('hypothesis', state.filters.hypothesis.join(','));
      }
      if (state.filters.dateFrom) url.searchParams.set('from', state.filters.dateFrom);
      if (state.filters.dateTo) url.searchParams.set('to', state.filters.dateTo);
    }
    return url.toString();
  };

  /**
   * Generate an embed iframe snippet
   * @param {Object} opts
   * @param {string} opts.dataset - Dataset name
   * @param {string} opts.chart - Chart type
   * @param {string} opts.title - Chart title
   * @param {string} opts.datasetHash - SHA-256 of dataset
   * @param {number} opts.width - Width (default 800)
   * @param {number} opts.height - Height (default 500)
   * @returns {string} HTML iframe code
   */
  Share.embedSnippet = function(opts) {
    opts = opts || {};
    var url = new URL(window.location.href);
    url.search = '';
    if (opts.dataset) url.searchParams.set('dataset', opts.dataset);
    if (opts.chart) url.searchParams.set('chart', opts.chart);
    url.searchParams.set('embed', 'true');

    var width = opts.width || 800;
    var height = opts.height || 500;
    var title = opts.title || 'CyberTemplate Visualization';

    return '<iframe src="' + url.toString() + '"\n' +
      '  width="' + width + '" height="' + height + '"\n' +
      '  title="' + title.replace(/"/g, '&quot;') + '"\n' +
      '  data-source="CyberTemplate Investigation"\n' +
      (opts.datasetHash ? '  data-dataset-hash="' + opts.datasetHash + '"\n' : '') +
      '  style="border:1px solid #e2e8f0;border-radius:8px;"\n' +
      '  loading="lazy"></iframe>';
  };

  /**
   * Share to Twitter/X
   * @param {Object} opts
   * @param {string} opts.text - Tweet text
   * @param {string} opts.url - URL to share
   */
  Share.toTwitter = function(opts) {
    opts = opts || {};
    var text = opts.text || 'CyberTemplate Investigation Data';
    var url = opts.url || window.location.href;
    var shareUrl = 'https://twitter.com/intent/tweet?text=' +
      encodeURIComponent(text) + '&url=' + encodeURIComponent(url);
    window.open(shareUrl, '_blank', 'width=600,height=400');
  };

  /**
   * Copy text to clipboard with visual feedback
   * @param {string} text - Text to copy
   * @param {HTMLElement} button - Button element to show feedback on
   */
  Share.copyToClipboard = function(text, button) {
    navigator.clipboard.writeText(text).then(function() {
      if (button) {
        var original = button.textContent;
        button.textContent = 'Copied!';
        button.style.background = 'var(--color-success, #16a34a)';
        setTimeout(function() {
          button.textContent = original;
          button.style.background = '';
        }, 2000);
      }
    }).catch(function() {
      // Fallback for older browsers
      var ta = document.createElement('textarea');
      ta.value = text;
      ta.style.cssText = 'position:fixed;left:-9999px';
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
      if (button) {
        var original = button.textContent;
        button.textContent = 'Copied!';
        setTimeout(function() { button.textContent = original; }, 2000);
      }
    });
  };

  /**
   * Use Web Share API (mobile/supported browsers)
   * @param {Object} opts
   * @param {string} opts.title
   * @param {string} opts.text
   * @param {string} opts.url
   */
  Share.native = function(opts) {
    opts = opts || {};
    if (navigator.share) {
      navigator.share({
        title: opts.title || 'CyberTemplate Investigation',
        text: opts.text || '',
        url: opts.url || window.location.href
      }).catch(function() {});
    } else {
      Share.copyToClipboard(opts.url || window.location.href);
    }
  };

  /**
   * Render a share toolbar
   * @param {HTMLElement} container
   * @param {Object} opts - Options for share/embed generation
   */
  Share.renderToolbar = function(container, opts) {
    opts = opts || {};
    var toolbar = document.createElement('div');
    toolbar.className = 'share-toolbar';
    toolbar.style.cssText = 'display:flex;gap:6px;flex-wrap:wrap;align-items:center;';

    // Copy link button
    var copyBtn = document.createElement('button');
    copyBtn.textContent = 'Copy Link';
    copyBtn.className = 'share-btn';
    copyBtn.style.cssText = 'padding:6px 12px;background:var(--color-navy,#1b365d);color:white;' +
      'border:none;border-radius:4px;cursor:pointer;font-size:0.8125rem;font-weight:500;';
    copyBtn.addEventListener('click', function() {
      var url = Share.buildURL(opts);
      Share.copyToClipboard(url, copyBtn);
    });
    toolbar.appendChild(copyBtn);

    // Twitter/X button
    var twitterBtn = document.createElement('button');
    twitterBtn.textContent = 'Share on X';
    twitterBtn.className = 'share-btn';
    twitterBtn.style.cssText = copyBtn.style.cssText;
    twitterBtn.style.background = '#0f1419';
    twitterBtn.addEventListener('click', function() {
      Share.toTwitter({
        text: opts.title || 'CyberTemplate Investigation Data',
        url: Share.buildURL(opts)
      });
    });
    toolbar.appendChild(twitterBtn);

    // Embed button
    var embedBtn = document.createElement('button');
    embedBtn.textContent = 'Embed';
    embedBtn.className = 'share-btn';
    embedBtn.style.cssText = copyBtn.style.cssText;
    embedBtn.style.background = 'var(--color-text-secondary, #475569)';
    embedBtn.addEventListener('click', function() {
      var snippet = Share.embedSnippet(opts);
      Share.copyToClipboard(snippet, embedBtn);
    });
    toolbar.appendChild(embedBtn);

    // Native share (if available)
    if (navigator.share) {
      var nativeBtn = document.createElement('button');
      nativeBtn.textContent = 'Share...';
      nativeBtn.className = 'share-btn';
      nativeBtn.style.cssText = copyBtn.style.cssText;
      nativeBtn.style.background = 'var(--color-accent, #2563eb)';
      nativeBtn.addEventListener('click', function() {
        Share.native({ title: opts.title, url: Share.buildURL(opts) });
      });
      toolbar.appendChild(nativeBtn);
    }

    container.appendChild(toolbar);
    return toolbar;
  };

  global.Share = Share;
})(window);
