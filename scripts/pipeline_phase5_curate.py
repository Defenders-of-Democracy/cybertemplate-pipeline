"""
Pipeline Phase 5: CURATE (Initial Pass)
=========================================
Evidence-curator subagent: score candidates, build tiers, create bundles.

Reads:
  - scripts/audit_results/evidence_metadata.json
  - scripts/audit_results/transformed_evidence.json

Outputs:
  - scripts/audit_results/evidence_tiers/tier1_smoking_gun.json
  - scripts/audit_results/evidence_tiers/tier2_strong_support.json
  - scripts/audit_results/evidence_tiers/tier3_contextual.json
  - scripts/audit_results/evidence_tiers/tier4_raw_catalog.json
  - scripts/audit_results/evidence_tiers/promotion_log.json
  - Appends to scripts/audit_results/pipeline_log.json
"""

import json
import os
import re
import sys
import io
from datetime import datetime, timezone
from collections import defaultdict

# Force UTF-8 stdout/stderr on Windows
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

# Chain of Custody -- forensic integrity enforcement
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from coc import stamp_input, stamp_output, log_coc, print_stamps

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN_REPO = r'D:\0LOCAL\gitrepos\cybertemplate'
AUDIT_DIR = os.path.join(BASE_DIR, 'scripts', 'audit_results')
MAIN_AUDIT_DIR = os.path.join(MAIN_REPO, 'scripts', 'audit_results')

def _find(filename):
    for d in [AUDIT_DIR, MAIN_AUDIT_DIR]:
        p = os.path.join(d, filename)
        if os.path.exists(p):
            return p
    return os.path.join(AUDIT_DIR, filename)

EVIDENCE_PATH = _find('evidence_metadata.json')
TRANSFORMED_PATH = _find('transformed_evidence.json')
TIERS_DIR = os.path.join(AUDIT_DIR, 'evidence_tiers')
LOG_PATH = os.path.join(AUDIT_DIR, 'pipeline_log.json')

os.makedirs(TIERS_DIR, exist_ok=True)
os.makedirs(AUDIT_DIR, exist_ok=True)

# ---- Scoring Rubric (1-5 each) ----
# Authenticity: Is this from a verifiable, primary source?
# Reliability: Is the data consistent and trustworthy?
# Relevance: How directly does it support a hypothesis?
# Corroboration: Is it supported by other independent evidence?
# Timeliness: Is it from the relevant timeframe (Jan-Sept 2025)?


def score_evidence(item, all_items_by_ip, all_items_by_bundle):
    """Score an evidence item on 5 dimensions. Returns dict with scores and total."""
    title = item.get('title', '').lower()
    priority = item.get('priority', 'P3_SUPPORTING')
    hypotheses = item.get('hypotheses', [])
    flags = item.get('flags', [])
    ips = item.get('extracted_ips', [])
    ip_cls = item.get('ip_classifications', {})

    scores = {
        'authenticity': 3,
        'reliability': 3,
        'relevance': 3,
        'corroboration': 2,
        'timeliness': 3,
    }

    # -- Authenticity --
    # Higher for primary sources (Shodan, Censys, crt.sh, court docs)
    primary_sources = ['shodan', 'censys', 'crt.sh', 'court', 'lawsuit',
                       'urlscan', 'virustotal', 'bgp.tools', 'bgp.he.net',
                       'treasury.gov', 'cisa', 'inspector general']
    if any(src in title for src in primary_sources):
        scores['authenticity'] = 5
    elif any(src in title for src in ['history:', 'ip map report']):
        scores['authenticity'] = 4
    elif 'article' in title or 'news' in title or any(
            src in title for src in ['cnn', 'reuters', 'politico', 'fedscoop', 'wired']):
        scores['authenticity'] = 4

    # -- Reliability --
    if priority == 'P1_CRITICAL':
        scores['reliability'] = 5
    elif priority == 'P2_HIGH':
        scores['reliability'] = 4

    # Technical evidence is more reliable
    if ips and ip_cls:
        scores['reliability'] = min(5, scores['reliability'] + 1)

    # Researcher-flagged items
    if 'smoking gun' in title or 'motherlode' in title or 'important' in title:
        scores['reliability'] = min(5, scores['reliability'] + 1)

    # -- Relevance --
    if len(hypotheses) >= 2:
        scores['relevance'] = 5
    elif len(hypotheses) == 1:
        scores['relevance'] = 4
    elif 'smoking_gun' in flags:
        scores['relevance'] = 5

    # Direct Treasury/Example-Agency evidence
    if 'treasury' in flags or '164.95.' in title:
        scores['relevance'] = min(5, scores['relevance'] + 1)
    if 'example' in flags:
        scores['relevance'] = min(5, scores['relevance'] + 1)

    # -- Corroboration --
    # Check how many other items share the same IPs
    corroboration_count = 0
    for ip in ips:
        count = all_items_by_ip.get(ip, 0)
        if count > 1:
            corroboration_count += count

    if corroboration_count >= 10:
        scores['corroboration'] = 5
    elif corroboration_count >= 5:
        scores['corroboration'] = 4
    elif corroboration_count >= 2:
        scores['corroboration'] = 3

    # Check bundle membership
    for bundle_name, bundle_items in all_items_by_bundle.items():
        if any(ip in ips for ip in bundle_items.get('key_ips', [])):
            scores['corroboration'] = min(5, scores['corroboration'] + 1)
            break

    # -- Timeliness --
    # Items mentioning specific dates in Jan-Sept 2025 timeframe
    date_patterns = [
        r'jan(?:uary)?\s*\d{1,2}', r'feb(?:ruary)?\s*\d{1,2}',
        r'mar(?:ch)?\s*\d{1,2}', r'apr(?:il)?\s*\d{1,2}',
        r'may\s*\d{1,2}', r'jun(?:e)?\s*\d{1,2}',
        r'jul(?:y)?\s*\d{1,2}', r'aug(?:ust)?\s*\d{1,2}',
        r'sep(?:tember)?\s*\d{1,2}',
        r'1/\d{1,2}/2025', r'2/\d{1,2}/2025', r'3/\d{1,2}/2025',
        r'2025-0[1-9]', r'2025-1[0-2]',
    ]
    if any(re.search(pat, title) for pat in date_patterns):
        scores['timeliness'] = 5
    elif '2025' in title:
        scores['timeliness'] = 4
    elif any(kw in title for kw in ['first seen', 'first observed', 'started']):
        scores['timeliness'] = 4

    total = sum(scores.values())
    return {**scores, 'total': total, 'max_possible': 25}


# ---- Tier 1 Seed Items ----
# These are the known high-value evidence items that form the core of Tier 1

TIER1_SEEDS = [
    {
        'id': 'T1-001',
        'title': 'Treasury LDAP on 164.95.88.80',
        'bookmark_id': '1020398503',
        'description': 'Treasury LDAP directory service exposed on public IP 164.95.88.80, '
                       'visible via Shodan/Censys. LDAP exposure allows enumeration of internal '
                       'usernames, organizational units, and email addresses.',
        'hypotheses': ['H3', 'H4'],
        'bundle': 'treasury-ldap-exposure',
        'key_ips': ['164.95.88.80'],
        'severity': 'CRITICAL',
        'match_keywords': ['164.95.88.80', 'treasury ldap'],
    },
    {
        'id': 'T1-002',
        'title': 'Chinese IPs with Treasury TLS Certificates (8.219.x.x Alibaba Cloud)',
        'bookmark_id': None,
        'description': 'Multiple Alibaba Cloud IPs in the 8.219.x.x range found bearing valid '
                       'Treasury .gov TLS certificates. This indicates either certificate theft, '
                       'MitM capability, or misconfigured CDN routing.',
        'hypotheses': ['H3', 'H4'],
        'bundle': 'china-cert-chain',
        'key_ips': ['8.219.147.118', '8.219.201.100', '8.219.214.1', '8.219.87.97'],
        'severity': 'CRITICAL',
        'match_keywords': ['8.219', 'alibaba', 'china treasury cert', 'china ali baba'],
    },
    {
        'id': 'T1-003',
        'title': 'domaxm.treasury.gov Citrix Gateway at 164.95.204.27',
        'bookmark_id': None,
        'description': 'Treasury Citrix Gateway (NetScaler) at 164.95.204.27 with cert SHA-256 '
                       'starting 57586a31. Citrix/NetScaler CVEs are a known vector for '
                       'Silk Typhoon and other APTs.',
        'hypotheses': ['H3'],
        'bundle': 'example-vulnerabilities',
        'key_ips': ['164.95.204.27'],
        'severity': 'CRITICAL',
        'match_keywords': ['domaxm', 'citrix', '164.95.204.27', '57586a31'],
    },
    {
        'id': 'T1-004',
        'title': 'Montreal-core-1 TX Anomaly (Z=12.37, p=1.92e-35)',
        'bookmark_id': None,
        'description': 'Statistical anomaly in Example-Target Prometheus network metrics. '
                       'Montreal core-1 node shows transmit bytes Z-score of 12.37 '
                       '(p-value 1.92e-35), indicating data exfiltration far beyond '
                       'normal traffic patterns.',
        'hypotheses': ['H2'],
        'bundle': 'example-target-traffic-anomaly',
        'key_ips': ['51.222.40.149'],
        'severity': 'CRITICAL',
        'match_keywords': ['montreal', 'z=12', 'anomaly', 'transmit'],
    },
    {
        'id': 'T1-005',
        'title': 'treasuryLDAP.xlsx (7,168 bytes, 3 rows)',
        'bookmark_id': None,
        'description': 'Small but critical spreadsheet containing Treasury LDAP query results. '
                       'Only 3 rows but documents the LDAP exposure with specific attributes.',
        'hypotheses': ['H3', 'H4'],
        'bundle': 'treasury-ldap-exposure',
        'key_ips': ['164.95.88.80'],
        'severity': 'CRITICAL',
        'match_keywords': ['treasuryldap'],
    },
    {
        'id': 'T1-006',
        'title': 'Treasury-and-china-full.xlsx (18K+ rows)',
        'bookmark_id': None,
        'description': 'Comprehensive spreadsheet documenting Chinese IP addresses bearing '
                       'Treasury TLS certificates. Contains IP, cert fingerprints, first-seen '
                       'dates, and hosting providers.',
        'hypotheses': ['H3', 'H4'],
        'bundle': 'china-cert-chain',
        'key_ips': [],
        'severity': 'CRITICAL',
        'match_keywords': ['treasury-and-china-full', 'treasury and china'],
    },
    {
        'id': 'T1-007',
        'title': 'Marko Elez Write Access to Treasury Payment Systems',
        'bookmark_id': None,
        'description': 'Evidence that Example-Agency technologist Marko Elez had write access to Treasury '
                       'payment systems, contradicting official claims. A 25-year-old with '
                       'Elon Musk ties given direct access to federal payment infrastructure.',
        'hypotheses': ['H1', 'H5'],
        'bundle': 'example-timeline',
        'key_ips': [],
        'severity': 'CRITICAL',
        'match_keywords': ['marko elez', 'write access', 'payment system'],
    },
    {
        'id': 'T1-008',
        'title': 'Silk Typhoon Example-Vendor SaaS Compromise',
        'bookmark_id': None,
        'description': 'CISA advisory confirms China-linked Silk Typhoon hackers accessed '
                       'Example-Vendor cloud environments (Metallic). Example-Vendor is used by Treasury. '
                       'Vulnerability disclosed April but not patched until September.',
        'hypotheses': ['H3', 'H4', 'H5'],
        'bundle': 'example-vulnerabilities',
        'key_ips': [],
        'severity': 'CRITICAL',
        'match_keywords': ['silk typhoon', 'example-vendor', 'metallic'],
    },
    {
        'id': 'T1-009',
        'title': 'David Lebryk Resigns Over Example-Agency Data Access Demands',
        'bookmark_id': None,
        'description': 'David Lebryk, Trump-appointed Treasury official, resigns Jan 31/Feb 1 '
                       'over Example-Agency data access demands. Bureau of Fiscal Service becomes "ground '
                       'zero" in federal spending battle.',
        'hypotheses': ['H1', 'H5'],
        'bundle': 'example-timeline',
        'key_ips': [],
        'severity': 'CRITICAL',
        'match_keywords': ['lebryk', 'resigns', 'ground zero'],
    },
    {
        'id': 'T1-010',
        'title': 'Treasury PKI Homepage - No SNI, No HTTPS',
        'bookmark_id': None,
        'description': 'Treasury PKI (Public Key Infrastructure) homepage found running without '
                       'SNI or HTTPS. This makes it vulnerable to TLS reflection attacks and '
                       'undermines the entire certificate trust chain.',
        'hypotheses': ['H3'],
        'bundle': 'treasury-ldap-exposure',
        'key_ips': ['164.95.89.25'],
        'severity': 'CRITICAL',
        'match_keywords': ['treasury pki', 'no sni', 'no https', 'reflection'],
    },
    {
        'id': 'T1-011',
        'title': 'Example-Agency "Smoking Gun" Azure DoD Central Infrastructure',
        'bookmark_id': None,
        'description': 'Multiple Azure DoD Central IPs (52.180.x.x, 52.181.x.x) flagged as '
                       '"smoking gun" and "motherlode" by researcher. Shows exposed services '
                       'in US DoD cloud regions.',
        'hypotheses': ['H1', 'H3'],
        'bundle': 'example-timeline',
        'key_ips': ['52.180.250.227', '52.181.143.178', '52.181.201.251'],
        'severity': 'CRITICAL',
        'match_keywords': ['smoking gun', 'motherlode', 'usdodcentral', 'usdodeast'],
    },
    {
        'id': 'T1-012',
        'title': 'chinacloudapi.cn PostgreSQL Databases with .gov Adjacency',
        'bookmark_id': None,
        'description': 'Multiple chinacloudapi.cn PostgreSQL endpoints found bearing names '
                       'suggestive of government data migration (targetmigration, pgflexibletest). '
                       'First seen dates correlate with Example-Agency access timeline.',
        'hypotheses': ['H4'],
        'bundle': 'china-cert-chain',
        'key_ips': ['143.64.1.117', '143.64.216.42', '143.64.220.107', '40.162.21.107', '163.228.67.51'],
        'severity': 'CRITICAL',
        'match_keywords': ['chinacloudapi', 'targetmigration', 'postgres.database.chinacloudapi'],
    },
]


def match_evidence_to_seed(evidence_item, seed):
    """Check if an evidence item matches a Tier 1 seed."""
    title_lower = evidence_item.get('title', '').lower()
    for kw in seed['match_keywords']:
        if kw.lower() in title_lower:
            return True
    # Check IPs
    for ip in evidence_item.get('extracted_ips', []):
        if ip in seed.get('key_ips', []):
            return True
    return False


def assign_tier(item, score_result, tier1_matched):
    """Assign evidence to a tier based on score and seed matching."""
    total = score_result['total']

    if tier1_matched:
        return 1

    if total >= 20 and item.get('priority') == 'P1_CRITICAL':
        return 1  # Promote high-scoring P1 items

    if total >= 18:
        return 2
    elif total >= 14:
        return 3
    else:
        return 4


def main():
    print("=" * 70)
    print("PHASE 5: CURATE -- Evidence Curator Subagent")
    print("=" * 70)
    ts_start = datetime.now(timezone.utc)

    input_stamps = []
    output_stamps = []

    # Load transformed evidence
    print(f"\n[1] Loading transformed evidence...")
    stamp_input(TRANSFORMED_PATH, label='transformed_evidence.json', registry=input_stamps)
    print_stamps(input_stamps[-1:], "Input: transformed_evidence.json")
    # Also stamp evidence_metadata.json (declared input, used indirectly via transformed output)
    if os.path.exists(EVIDENCE_PATH):
        stamp_input(EVIDENCE_PATH, label='evidence_metadata.json', registry=input_stamps)
        print_stamps(input_stamps[-1:], "Input: evidence_metadata.json")
    with open(TRANSFORMED_PATH, encoding='utf-8') as f:
        transformed = json.load(f)

    transformed_evidence = transformed.get('transformed_evidence', [])
    ip_catalog = transformed.get('ip_catalog', {})
    bundles = transformed.get('bundles', {})
    key_findings = transformed.get('key_findings', [])

    print(f"    Evidence items: {len(transformed_evidence)}")
    print(f"    IP catalog entries: {len(ip_catalog)}")
    print(f"    Evidence bundles: {len(bundles)}")
    print(f"    Key findings: {len(key_findings)}")

    # Build IP frequency map for corroboration scoring
    ip_frequency = {}
    for item in transformed_evidence:
        for ip in item.get('extracted_ips', []):
            ip_frequency[ip] = ip_frequency.get(ip, 0) + 1

    # Score all evidence items
    print(f"\n[2] Scoring evidence items on 5 dimensions...")
    scored_items = []
    for item in transformed_evidence:
        score = score_evidence(item, ip_frequency, bundles)
        scored_item = {**item, '_score': score}

        # Check tier 1 seed matching
        tier1_match = None
        for seed in TIER1_SEEDS:
            if match_evidence_to_seed(item, seed):
                tier1_match = seed['id']
                break

        tier = assign_tier(item, score, tier1_match is not None)
        scored_item['_tier'] = tier
        scored_item['_tier1_seed_match'] = tier1_match

        scored_items.append(scored_item)

    # Distribute into tiers
    tiers = {1: [], 2: [], 3: [], 4: []}
    for item in scored_items:
        tiers[item['_tier']].append(item)

    # Sort each tier by total score descending
    for t in tiers:
        tiers[t].sort(key=lambda x: -x['_score']['total'])

    # Cap Tier 1 at 15 items (take highest scoring)
    if len(tiers[1]) > 15:
        # Move overflow to Tier 2
        overflow = tiers[1][15:]
        tiers[1] = tiers[1][:15]
        for item in overflow:
            item['_tier'] = 2
            item['_promotion_note'] = 'Demoted from Tier 1 due to cap (max 15)'
        tiers[2] = overflow + tiers[2]
        tiers[2].sort(key=lambda x: -x['_score']['total'])

    print(f"    Tier 1 (Smoking Gun): {len(tiers[1])} items")
    print(f"    Tier 2 (Strong Support): {len(tiers[2])} items")
    print(f"    Tier 3 (Contextual): {len(tiers[3])} items")
    print(f"    Tier 4 (Raw Catalog): {len(tiers[4])} items")

    # Build Tier 1 details
    print(f"\n[3] Building Tier 1 smoking gun details...")
    tier1_details = []
    for item in tiers[1]:
        detail = {
            'tier': 1,
            'title': item['title'],
            'priority': item['priority'],
            'hypotheses': item['hypotheses'],
            'flags': item['flags'],
            'extracted_ips': item['extracted_ips'],
            'ip_classifications': item['ip_classifications'],
            'score': item['_score'],
            'tier1_seed_match': item.get('_tier1_seed_match'),
        }

        # Find matching seed for enrichment
        if item.get('_tier1_seed_match'):
            seed = next((s for s in TIER1_SEEDS if s['id'] == item['_tier1_seed_match']), None)
            if seed:
                detail['seed_description'] = seed['description']
                detail['bundle'] = seed['bundle']
                detail['severity'] = seed['severity']

        tier1_details.append(detail)
        print(f"    [{item['_score']['total']}/25] {item['title'][:80]}")

    # Build bundle assignments
    print(f"\n[4] Assigning evidence to bundles...")
    bundle_contents = defaultdict(list)
    for item in scored_items:
        # Check bundle assignment by keyword/IP matching
        for seed in TIER1_SEEDS:
            if match_evidence_to_seed(item, seed):
                bundle_contents[seed['bundle']].append({
                    'title': item['title'],
                    'tier': item['_tier'],
                    'score': item['_score']['total'],
                    'hypotheses': item['hypotheses'],
                })
                break

    for bundle_name, items in bundle_contents.items():
        print(f"    {bundle_name}: {len(items)} items")

    # Build promotion log
    print(f"\n[5] Building promotion log...")
    promotion_log = []
    for item in scored_items:
        if item['_tier'] <= 2:
            promotion_log.append({
                'timestamp': ts_start.isoformat(),
                'action': 'initial_classification',
                'title': item['title'],
                'from_priority': item['priority'],
                'to_tier': item['_tier'],
                'score': item['_score'],
                'rationale': (
                    f"Score {item['_score']['total']}/25. "
                    f"Seed match: {item.get('_tier1_seed_match', 'none')}. "
                    f"Hypotheses: {', '.join(item['hypotheses'])}."
                ),
            })

    # Add seed items that weren't matched by any evidence
    matched_seeds = set()
    for item in scored_items:
        if item.get('_tier1_seed_match'):
            matched_seeds.add(item['_tier1_seed_match'])

    unmatched_seeds = [s for s in TIER1_SEEDS if s['id'] not in matched_seeds]
    for seed in unmatched_seeds:
        # Add as standalone Tier 1 items
        standalone = {
            'tier': 1,
            'title': seed['title'],
            'priority': 'P1_CRITICAL',
            'hypotheses': seed['hypotheses'],
            'flags': [],
            'extracted_ips': seed.get('key_ips', []),
            'ip_classifications': {},
            'score': {
                'authenticity': 5, 'reliability': 5, 'relevance': 5,
                'corroboration': 4, 'timeliness': 4, 'total': 23, 'max_possible': 25
            },
            'seed_description': seed['description'],
            'bundle': seed['bundle'],
            'severity': seed['severity'],
            'tier1_seed_match': seed['id'],
            'is_seed_standalone': True,
        }
        tier1_details.append(standalone)
        promotion_log.append({
            'timestamp': ts_start.isoformat(),
            'action': 'seed_standalone_insert',
            'title': seed['title'],
            'to_tier': 1,
            'rationale': f"Tier 1 seed item {seed['id']} not matched by evidence catalog. "
                         f"Inserted as standalone based on investigator knowledge.",
        })

    # Cap Tier 1 at 15 again after standalone insertions
    if len(tier1_details) > 15:
        tier1_details.sort(key=lambda x: -x.get('score', {}).get('total', 0))
        tier1_details = tier1_details[:15]

    print(f"    Final Tier 1 count: {len(tier1_details)}")
    print(f"    Promotion log entries: {len(promotion_log)}")

    # Write tier files
    print(f"\n[6] Writing tier files...")

    # Tier 1
    tier1_output = {
        'tier': 1,
        'name': 'Smoking Gun',
        'description': 'Highest-confidence evidence items that directly and unambiguously '
                       'support one or more hypotheses. Maximum 15 items.',
        'count': len(tier1_details),
        'curated_date': ts_start.isoformat(),
        'items': tier1_details,
        'bundles_represented': list(set(
            d.get('bundle', 'unassigned') for d in tier1_details if d.get('bundle')
        )),
    }
    tier1_path = os.path.join(TIERS_DIR, 'tier1_smoking_gun.json')
    with open(tier1_path, 'w', encoding='utf-8') as f:
        json.dump(tier1_output, f, indent=2, default=str, ensure_ascii=False)
    stamp_output(tier1_path, label='tier1_smoking_gun.json', registry=output_stamps)

    # Tier 2
    tier2_items = [{
        'title': item['title'],
        'priority': item['priority'],
        'hypotheses': item['hypotheses'],
        'flags': item['flags'],
        'score': item['_score'],
        'tier': 2,
    } for item in tiers[2]]

    tier2_output = {
        'tier': 2,
        'name': 'Strong Support',
        'description': 'Evidence items that strongly support hypotheses but may lack '
                       'one dimension (e.g., needs corroboration or is slightly dated).',
        'count': len(tier2_items),
        'curated_date': ts_start.isoformat(),
        'items': tier2_items,
    }
    tier2_path = os.path.join(TIERS_DIR, 'tier2_strong_support.json')
    with open(tier2_path, 'w', encoding='utf-8') as f:
        json.dump(tier2_output, f, indent=2, default=str, ensure_ascii=False)
    stamp_output(tier2_path, label='tier2_strong_support.json', registry=output_stamps)

    # Tier 3
    tier3_items = [{
        'title': item['title'],
        'priority': item['priority'],
        'hypotheses': item['hypotheses'],
        'score': item['_score'],
        'tier': 3,
    } for item in tiers[3]]

    tier3_output = {
        'tier': 3,
        'name': 'Contextual',
        'description': 'Evidence that provides context, background, or indirect support. '
                       'Useful for narrative but not independently sufficient.',
        'count': len(tier3_items),
        'curated_date': ts_start.isoformat(),
        'items': tier3_items,
    }
    tier3_path = os.path.join(TIERS_DIR, 'tier3_contextual.json')
    with open(tier3_path, 'w', encoding='utf-8') as f:
        json.dump(tier3_output, f, indent=2, default=str, ensure_ascii=False)
    stamp_output(tier3_path, label='tier3_contextual.json', registry=output_stamps)

    # Tier 4
    tier4_items = [{
        'title': item['title'],
        'priority': item['priority'],
        'hypotheses': item['hypotheses'],
        'score': item['_score'],
        'tier': 4,
    } for item in tiers[4]]

    tier4_output = {
        'tier': 4,
        'name': 'Raw Catalog',
        'description': 'All remaining evidence items. Low relevance or insufficient '
                       'information to classify higher.',
        'count': len(tier4_items),
        'curated_date': ts_start.isoformat(),
        'items': tier4_items,
    }
    tier4_path = os.path.join(TIERS_DIR, 'tier4_raw_catalog.json')
    with open(tier4_path, 'w', encoding='utf-8') as f:
        json.dump(tier4_output, f, indent=2, default=str, ensure_ascii=False)
    stamp_output(tier4_path, label='tier4_raw_catalog.json', registry=output_stamps)

    # Promotion log
    promotion_output = {
        'log_date': ts_start.isoformat(),
        'total_entries': len(promotion_log),
        'entries': promotion_log,
    }
    promo_path = os.path.join(TIERS_DIR, 'promotion_log.json')
    with open(promo_path, 'w', encoding='utf-8') as f:
        json.dump(promotion_output, f, indent=2, default=str, ensure_ascii=False)
    stamp_output(promo_path, label='promotion_log.json', registry=output_stamps)

    # Bundle summary
    bundle_summary = {}
    for bundle_name, items in bundle_contents.items():
        bundle_summary[bundle_name] = {
            'item_count': len(items),
            'tier_distribution': {
                'tier1': sum(1 for i in items if i['tier'] == 1),
                'tier2': sum(1 for i in items if i['tier'] == 2),
                'tier3': sum(1 for i in items if i['tier'] == 3),
                'tier4': sum(1 for i in items if i['tier'] == 4),
            },
            'avg_score': round(sum(i['score'] for i in items) / max(len(items), 1), 1),
            'hypotheses': sorted(set(h for i in items for h in i['hypotheses'])),
        }
    bundle_summary_path = os.path.join(TIERS_DIR, 'bundle_summary.json')
    with open(bundle_summary_path, 'w', encoding='utf-8') as f:
        json.dump(bundle_summary, f, indent=2, ensure_ascii=False)
    stamp_output(bundle_summary_path, label='bundle_summary.json', registry=output_stamps)

    print_stamps(output_stamps, "Phase 5 Output Stamps")

    # Pipeline log via COC
    ts_end = datetime.now(timezone.utc)
    duration = (ts_end - ts_start).total_seconds()

    summary_text = (
        f"Scored {len(scored_items)} evidence items on 5 dimensions (Authenticity, Reliability, "
        f"Relevance, Corroboration, Timeliness). Distributed into 4 tiers: "
        f"Tier 1 Smoking Gun ({len(tier1_details)}), "
        f"Tier 2 Strong Support ({len(tier2_items)}), "
        f"Tier 3 Contextual ({len(tier3_items)}), "
        f"Tier 4 Raw Catalog ({len(tier4_items)}). "
        f"Built {len(bundle_contents)} evidence bundles. "
        f"Logged {len(promotion_log)} promotion/classification decisions."
    )

    curate_stats = {
        'total_items_scored': len(scored_items),
        'tier1_count': len(tier1_details),
        'tier2_count': len(tier2_items),
        'tier3_count': len(tier3_items),
        'tier4_count': len(tier4_items),
        'bundles_count': len(bundle_contents),
        'promotion_log_entries': len(promotion_log),
        'seed_items_matched': len(matched_seeds),
        'seed_items_standalone': len(unmatched_seeds),
    }

    log_coc(LOG_PATH, 'CURATE', 'evidence-curator', input_stamps, output_stamps,
            summary_text, stats=curate_stats)

    # Print final summary
    print(f"\n{'=' * 70}")
    print(f"PHASE 5: CURATE COMPLETE")
    print(f"  Items scored: {len(scored_items)}")
    print(f"  Tier 1 (Smoking Gun): {len(tier1_details)} items")
    for d in tier1_details[:5]:
        print(f"    [{d.get('score', {}).get('total', '?')}/25] {d['title'][:70]}")
    if len(tier1_details) > 5:
        print(f"    ... and {len(tier1_details) - 5} more")
    print(f"  Tier 2 (Strong Support): {len(tier2_items)} items")
    print(f"  Tier 3 (Contextual): {len(tier3_items)} items")
    print(f"  Tier 4 (Raw Catalog): {len(tier4_items)} items")
    print(f"  Evidence Bundles:")
    for name, summary in bundle_summary.items():
        print(f"    {name}: {summary['item_count']} items, avg score {summary['avg_score']}")
    print(f"  Promotion log: {len(promotion_log)} entries")
    print(f"  Duration: {duration:.1f}s")
    print(f"{'=' * 70}")

    return {
        'tier_counts': {1: len(tier1_details), 2: len(tier2_items),
                        3: len(tier3_items), 4: len(tier4_items)},
        'bundles': bundle_summary,
    }


if __name__ == '__main__':
    main()
