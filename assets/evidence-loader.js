(function(global) {
  var HYP_NAMES = {
    'H1': 'The Insider',
    'H2': 'The Pipeline',
    'H3': 'The Breach',
    'H4': 'The Handoff',
    'H5': 'The Payoff'
  };

  function transformManifest(manifest) {
    var items = manifest.items || [];
    var hypotheses = (manifest.hypotheses || []).reduce(function(acc, h) {
      acc[h.id] = h.name || h.id;
      return acc;
    }, {});
    Object.assign(HYP_NAMES, hypotheses);

    return items.map(function(item, idx) {
      var evidenceId = item.id ? String(item.id) : ('E-' + String(idx + 1).padStart(3, '0'));
      var badges = item.hypothesis_badges || [];
      var hypName = badges.length ? (HYP_NAMES[badges[0]] || badges[0]) : (item.sector || item.collection || 'General Evidence');
      var conf = (item.confidence || 'medium').toLowerCase();
      if (!conf || !['high','medium','low'].includes(conf)) conf = 'medium';

      var integrity = item.integrity || {};
      var coc = item.chain_of_custody || {};

      return {
        evidence_id: evidenceId,
        id: item.id,
        title: item.title || '(Untitled)',
        url: item.url || '',
        excerpt: item.summary || '',
        researcher_note: item.researcher_note || '',
        file: item.archive_file || '',
        archive_file: item.archive_file || '',
        sector: item.sector || item.collection || '',
        confidence: conf,
        hypothesis: hypName,
        hypothesis_badges: badges,
        tags: item.tags || [],
        claim: '',
        commentary: (item.summary || '').substring(0, 200) + (item.summary && item.summary.length > 200 ? '...' : ''),
        created: item.created || '',
        domain: item.domain || '',
        collection: item.collection || '',
        sha256: integrity.sha256 || item.sha256 || '',
        metadata_sha256: integrity.metadata_sha256 || '',
        signed: integrity.signed || false,
        signature: item.signature || '',
        signature_verified: item.signature_verified || false,
        author: coc.author || item.author || '',
        collection_date: coc.collection_date || item.collection_date || '',
        original_source: coc.original_source || '',
        chain_of_custody: coc
      };
    });
  }

  function loadEvidence(cb) {
    fetch('evidence_manifest.json?v=' + Date.now())
      .then(function(r) {
        if (!r.ok) throw new Error('Manifest not found');
        return r.json();
      })
      .then(function(manifest) {
        var data = transformManifest(manifest);
        cb(null, data);
      })
      .catch(function(err) {
        cb(err, []);
      });
  }

  global.EvidenceLoader = {
    load: loadEvidence,
    transform: transformManifest
  };
})(typeof window !== 'undefined' ? window : this);
