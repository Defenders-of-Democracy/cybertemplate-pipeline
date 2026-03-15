(function (global) {
  'use strict';

  var defaultOptions = {
    persistenceKey: 'investigation-filters',
    theme: 'light',
    hypotheses: [
      { id: 'H1', name: 'The Insider' },
      { id: 'H2', name: 'The Pipeline' },
      { id: 'H3', name: 'The Breach' },
      { id: 'H4', name: 'The Handoff' },
      { id: 'H5', name: 'The Payoff' }
    ],
    sectors: [],
    confidenceLevels: [
      { id: 'high', name: 'High' },
      { id: 'medium', name: 'Medium' },
      { id: 'low', name: 'Low' }
    ],
    showSearch: true,
    showHypothesis: true,
    showSector: false,
    showConfidence: true,
    onFilterChange: null
  };

  function FilterBar(containerId, options) {
    this.containerId = containerId;
    this.options = Object.assign({}, defaultOptions, options);
    this.state = this.loadState();
    this.render();
  }

  FilterBar.prototype.loadState = function () {
    try {
      var key = this.options.persistenceKey;
      if (key && typeof sessionStorage !== 'undefined') {
        var stored = sessionStorage.getItem(key);
        if (stored) {
          return JSON.parse(stored);
        }
      }
    } catch (e) {}
    return {
      search: '',
      hypotheses: {},
      sectors: {},
      confidence: {}
    };
  };

  FilterBar.prototype.saveState = function () {
    try {
      var key = this.options.persistenceKey;
      if (key && typeof sessionStorage !== 'undefined') {
        sessionStorage.setItem(key, JSON.stringify(this.state));
      }
    } catch (e) {}
  };

  FilterBar.prototype.getState = function () {
    var activeHyps = Object.keys(this.state.hypotheses || {}).filter(function (k) {
      return this.state.hypotheses[k];
    }.bind(this));

    var activeConf = Object.keys(this.state.confidence || {}).filter(function (k) {
      return this.state.confidence[k];
    }.bind(this));

    var activeSectors = Object.keys(this.state.sectors || {}).filter(function (k) {
      return this.state.sectors[k];
    }.bind(this));

    return {
      search: (this.state.search || '').trim().toLowerCase(),
      hypotheses: activeHyps,
      sectors: activeSectors,
      confidence: activeConf
    };
  };

  FilterBar.prototype.notifyChange = function () {
    this.saveState();
    if (this.options.onFilterChange && typeof this.options.onFilterChange === 'function') {
      this.options.onFilterChange(this.getState());
    }
  };

  FilterBar.prototype.render = function () {
    var self = this;
    var opts = this.options;
    var themeClass = opts.theme === 'light' ? 'filter-bar--light' : 'filter-bar--dark';

    var html = '<div class="filter-bar ' + themeClass + '" role="search" aria-label="Filter evidence">';
    html += '<div class="filter-bar__body" id="filter-bar-body-' + this.containerId + '">';

    if (opts.showSearch) {
      html += '<input type="search" class="filter-bar__search" placeholder="Search evidence..." aria-label="Search" value="' + (self.state.search || '').replace(/"/g, '&quot;') + '">';
    }

    if (opts.showHypothesis && opts.hypotheses.length) {
      html += self._buildSelect('Chapter', 'hypotheses', opts.hypotheses);
    }

    if (opts.showConfidence && opts.confidenceLevels.length) {
      html += self._buildSelect('Confidence', 'confidence', opts.confidenceLevels);
    }

    if (opts.showSector && opts.sectors.length) {
      html += self._buildSelect('Sector', 'sectors', opts.sectors);
    }

    html += '</div></div>';

    var container = document.getElementById(this.containerId);
    if (!container) return;
    container.innerHTML = html;

    this.bindEvents();
  };

  FilterBar.prototype._buildSelect = function (label, stateKey, options) {
    var self = this;
    var html = '<div class="filter-bar__pill-group">';
    html += '<label class="filter-bar__pill-label">' + label + '</label>';
    html += '<select class="filter-bar__select" data-statekey="' + stateKey + '" aria-label="Filter by ' + label + '">';
    html += '<option value="">All ' + label + 's</option>';
    options.forEach(function (opt) {
      var id = opt.id || opt;
      var name = opt.name || opt;
      var selected = (self.state[stateKey] && self.state[stateKey][id]) ? ' selected' : '';
      html += '<option value="' + id + '"' + selected + '>' + name + '</option>';
    });
    html += '</select>';
    html += '</div>';
    return html;
  };

  FilterBar.prototype.bindEvents = function () {
    var self = this;
    var container = document.getElementById(this.containerId);
    if (!container) return;

    var search = container.querySelector('.filter-bar__search');
    if (search) {
      var debounce;
      search.addEventListener('input', function () {
        clearTimeout(debounce);
        var val = this.value;
        debounce = setTimeout(function () {
          self.state.search = val;
          self.notifyChange();
        }, 200);
      });
    }

    container.querySelectorAll('.filter-bar__select').forEach(function (select) {
      select.addEventListener('change', function () {
        var stateKey = this.dataset.statekey;
        var value = this.value;
        if (!self.state[stateKey]) self.state[stateKey] = {};
        self.state[stateKey] = {};
        if (value) self.state[stateKey][value] = true;
        self.notifyChange();
      });
    });
  };

  FilterBar.prototype.setState = function (newState) {
    this.state = Object.assign({ search: '', hypotheses: {}, sectors: {}, confidence: {} }, newState);
    this.saveState();
    this.render();
  };

  FilterBar.prototype.applyToItems = function (items, config) {
    config = config || {};
    var state = this.getState();
    var searchFields = config.searchFields || ['title', 'excerpt', 'commentary', 'hypothesis', 'sector'];
    var hypothesisField = config.hypothesisField || 'hypothesis';
    var confidenceField = config.confidenceField || 'confidence';
    var sectorField = config.sectorField || 'sector';

    return items.filter(function (item) {
      if (state.search) {
        var text = searchFields.map(function (f) {
          var v = item[f];
          return Array.isArray(v) ? v.join(' ') : (v || '');
        }).join(' ').toLowerCase();
        if (text.indexOf(state.search) === -1) return false;
      }
      if (state.hypotheses.length) {
        var itemHyps = item[hypothesisField];
        var arr = Array.isArray(itemHyps) ? itemHyps : (itemHyps ? [itemHyps] : []);
        var hasMatch = state.hypotheses.some(function (h) {
          return arr.some(function (ih) {
            return String(ih).toUpperCase().indexOf(h) !== -1 || String(ih).indexOf(h) !== -1;
          });
        });
        if (!hasMatch) return false;
      }
      if (state.confidence.length) {
        var conf = (item[confidenceField] || '').toLowerCase();
        if (!state.confidence.some(function (c) {
          return conf.indexOf(c) !== -1;
        })) return false;
      }
      if (state.sectors.length) {
        var sec = (item[sectorField] || '').toLowerCase();
        if (!state.sectors.some(function (s) {
          return sec.indexOf(s) !== -1;
        })) return false;
      }
      return true;
    });
  };

  global.FilterBar = FilterBar;
  global.FilterBar.init = function (containerId, options) {
    return new FilterBar(containerId, options);
  };
})(typeof window !== 'undefined' ? window : this);
