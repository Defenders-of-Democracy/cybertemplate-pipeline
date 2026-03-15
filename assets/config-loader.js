(function(global) {
  var _config = null;
  var _callbacks = [];

  function loadConfig(cb) {
    if (_config) { cb(null, _config); return; }
    fetch('project_config.json')
      .then(function(r) { return r.json(); })
      .then(function(data) {
        _config = data;
        _callbacks.forEach(function(fn) { fn(null, data); });
        _callbacks = [];
        if (cb) cb(null, data);
      })
      .catch(function(err) {
        if (cb) cb(err, null);
      });
  }

  function getConfig() { return _config; }

  function applyToPage(config) {
    if (!config) return;
    var site = config.site || {};
    var banners = document.querySelectorAll('.classification-banner');
    banners.forEach(function(b) {
      if (site.classification_banner && !b.dataset.noConfig) {
        b.textContent = site.classification_banner;
      }
    });
    var titleEl = document.querySelector('.site-nav__brand');
    if (titleEl && site.title) {
      titleEl.textContent = site.title;
    }
  }

  global.SiteConfig = {
    load: loadConfig,
    get: getConfig,
    apply: applyToPage
  };
})(typeof window !== 'undefined' ? window : this);
