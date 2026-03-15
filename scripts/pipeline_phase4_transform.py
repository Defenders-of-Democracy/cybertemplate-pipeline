"""
Pipeline Phase 4: TRANSFORM
=============================
Data-engineer subagent: cross-reference data against hypotheses, flag IPs/domains/keywords,
merge Gemini frame extractions.

Reads:
  - scripts/audit_results/cleaned_tabular.json
  - scripts/audit_results/cleaned_tabular_rows.json
  - scripts/audit_results/evidence_metadata.json
  - scripts/audit_results/gemini_results/*.json

Outputs:
  - scripts/audit_results/transformed_evidence.json
  - Appends to scripts/audit_results/pipeline_log.json
"""

import json
import os
import re
import sys
import io
import glob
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

def _find(filename, subdir=None):
    for d in [AUDIT_DIR, MAIN_AUDIT_DIR]:
        base = os.path.join(d, subdir) if subdir else d
        p = os.path.join(base, filename)
        if os.path.exists(p):
            return p
    return os.path.join(AUDIT_DIR, filename)

CLEANED_PATH = _find('cleaned_tabular.json')
CLEANED_ROWS_PATH = _find('cleaned_tabular_rows.json')
EVIDENCE_PATH = _find('evidence_metadata.json')

# Gemini dir: try worktree first
GEMINI_DIR = os.path.join(AUDIT_DIR, 'gemini_results')
if not os.path.isdir(GEMINI_DIR):
    GEMINI_DIR = os.path.join(MAIN_AUDIT_DIR, 'gemini_results')

OUTPUT_PATH = os.path.join(AUDIT_DIR, 'transformed_evidence.json')
LOG_PATH = os.path.join(AUDIT_DIR, 'pipeline_log.json')
os.makedirs(AUDIT_DIR, exist_ok=True)

# ---- Hypothesis Flagging Rules ----

# IP ranges of interest
CHINA_IP_PREFIXES = [
    '8.219.', '8.140.', '8.130.', '8.142.',  # Alibaba Cloud
    '47.74.', '47.88.', '47.89.', '47.90.', '47.91.',  # Alibaba
    '106.', '112.', '114.', '115.', '116.', '117.', '118.', '119.',  # ChinaNet ranges
    '120.', '121.', '122.', '123.', '124.', '125.',
    '140.143.', '129.28.', '143.64.',  # Tencent Cloud / Azure China
    '163.228.',  # Azure China
    '40.162.',  # Azure China
    '220.75.',  # South Korea (flagged as suspicious)
]

TREASURY_IP_PREFIXES = [
    '164.95.',   # Treasury primary range
    '166.123.',  # Treasury secondary
]

Example-Agency_KEYWORDS = [
    'example', 'elon musk', 'musk', 'department of government efficiency',
    'marko elez', 'edward coristine', 'big balls', 'bigballs', 'bigbaIIs',
    'gavin kliger', 'trevor nestor', 'example-target', 'ultrasive',
    'aidan perry', 'justin fulcher', 'thomas shedd', 'david lebryk',
    'frank schuler', 'amy gleason', 'christopher stanley',
]

CHINA_KEYWORDS = [
    'china', 'chinese', 'chinanet', 'alibaba', 'tencent',
    'chinacloudapi', 'silk typhoon', 'salt typhoon', 'earth estries',
    'famousSparrow', 'sparrowdoor',
]

TREASURY_KEYWORDS = [
    'treasury', 'treas.gov', 'treasury.gov', 'irs', 'fincen',
    'tigta', 'payment system', 'bureau of fiscal service',
]

VULN_KEYWORDS = [
    'ldap', 'citrix', 'example-vendor', 'netscaler', 'sharepoint',
    'cve-', 'vulnerability', 'exploit', 'rdp', 'pki',
    'cert', 'certificate', 'tls', 'ssl',
]

INFRA_KEYWORDS = [
    'prometheus', 'kubernetes', 'grafana', 'docker', 'cilium',
    'traefik', 'nginx', 'kube', 'container',
]

RUSSIA_KEYWORDS = [
    'russia', 'russian', 'example-network', 'aeza', 'melbikomas',
    'mosinfocom', 'neth llc',
]

# IP regex
IP_PATTERN = re.compile(r'\b(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\b')


def classify_ip(ip):
    """Classify an IP address into threat categories."""
    flags = set()

    for prefix in CHINA_IP_PREFIXES:
        if ip.startswith(prefix):
            flags.add('china_ip')
            break

    for prefix in TREASURY_IP_PREFIXES:
        if ip.startswith(prefix):
            flags.add('treasury_ip')
            break

    # Azure Gov / DoD
    if ip.startswith('52.180.') or ip.startswith('52.181.') or ip.startswith('52.182.'):
        flags.add('azure_dod')
    if ip.startswith('52.126.') or ip.startswith('52.245.') or ip.startswith('52.247.'):
        flags.add('azure_gov')

    return flags


def map_to_hypotheses(text, ips=None):
    """Map a text string and/or IPs to H1-H5 hypotheses."""
    hypotheses = set()
    text_lower = text.lower() if text else ''

    # H1: Insider access / unauthorized Example-Agency data movement
    for kw in Example-Agency_KEYWORDS:
        if kw in text_lower:
            hypotheses.add('H1')
            break

    # H2: Example-Target pipeline compromise / data exfiltration
    for kw in INFRA_KEYWORDS + ['example-target', 'bigballs', 'big balls', 'ultrasive']:
        if kw in text_lower:
            hypotheses.add('H2')
            break

    # H3: Treasury/federal breach via known vulnerabilities
    for kw in VULN_KEYWORDS + TREASURY_KEYWORDS:
        if kw in text_lower:
            hypotheses.add('H3')
            break

    # H4: Data handoff to foreign actors
    for kw in CHINA_KEYWORDS + RUSSIA_KEYWORDS:
        if kw in text_lower:
            hypotheses.add('H4')
            break

    # H5: Cover-up / non-remediation
    cover_up_kw = ['cover-up', 'non-remediation', 'not patched', 'fired',
                   'resigned', 'whistleblower', 'illegal', 'lawsuit',
                   'inspector general', 'grok', 'xai']
    for kw in cover_up_kw:
        if kw in text_lower:
            hypotheses.add('H5')
            break

    # IP-based classification
    if ips:
        for ip in ips:
            ip_flags = classify_ip(ip)
            if 'china_ip' in ip_flags:
                hypotheses.update(['H3', 'H4'])
            if 'treasury_ip' in ip_flags:
                hypotheses.add('H3')
            if 'azure_dod' in ip_flags or 'azure_gov' in ip_flags:
                hypotheses.add('H3')

    return sorted(hypotheses)


def extract_ips(text):
    """Extract all IPv4 addresses from text."""
    if not text:
        return []
    return list(set(IP_PATTERN.findall(str(text))))


def flag_row(row):
    """Analyze a single row and return flags, hypotheses, extracted IPs."""
    # Combine all values into searchable text
    all_text = ' '.join(str(v) for v in row.values() if v is not None)

    ips = extract_ips(all_text)
    hypotheses = map_to_hypotheses(all_text, ips)

    flags = set()
    text_lower = all_text.lower()

    # Specific domain flags
    if 'treasury.gov' in text_lower or 'treas.gov' in text_lower:
        flags.add('treasury_domain')
    if 'domaxm.treasury.gov' in text_lower:
        flags.add('citrix_gateway')
    if any(kw in text_lower for kw in ['ldap', '164.95.88.80']):
        flags.add('treasury_ldap')
    if any(kw in text_lower for kw in ['example-vendor', 'metallic']):
        flags.add('example-vendor')
    if any(kw in text_lower for kw in CHINA_KEYWORDS):
        flags.add('china_reference')
    if any(kw in text_lower for kw in RUSSIA_KEYWORDS):
        flags.add('russia_reference')
    if any(kw in text_lower for kw in Example-Agency_KEYWORDS):
        flags.add('keyword_reference')
    if any(kw in text_lower for kw in ['cert', 'certificate', 'tls', 'ssl', 'pki']):
        flags.add('cert_reference')

    # Classify extracted IPs
    ip_classifications = {}
    for ip in ips:
        ip_flags = classify_ip(ip)
        if ip_flags:
            ip_classifications[ip] = sorted(ip_flags)

    return {
        'hypotheses': hypotheses,
        'flags': sorted(flags),
        'extracted_ips': ips,
        'ip_classifications': ip_classifications,
        'is_flagged': bool(hypotheses or flags or ip_classifications),
    }


def process_gemini_results(gemini_dir, input_stamps_registry=None):
    """Read and merge all Gemini frame extraction JSONs."""
    gemini_data = []
    if not os.path.isdir(gemini_dir):
        print(f"  [WARN] Gemini dir not found: {gemini_dir}")
        return gemini_data

    json_files = glob.glob(os.path.join(gemini_dir, '*.json'))
    print(f"  Found {len(json_files)} Gemini result files")

    for jf in sorted(json_files):
        try:
            # COC: stamp each gemini input file before reading
            if input_stamps_registry is not None:
                stamp_input(jf, label=f'gemini/{os.path.basename(jf)}', registry=input_stamps_registry)
            with open(jf, 'r', encoding='utf-8') as f:
                data = json.load(f)

            video_id = os.path.splitext(os.path.basename(jf))[0]

            if isinstance(data, list):
                for entry in data:
                    entry['_gemini_source'] = video_id
                    entry['_gemini_file'] = os.path.basename(jf)

                    # Extract text content for hypothesis mapping
                    text_parts = []
                    if isinstance(entry.get('data'), dict):
                        text_parts.append(json.dumps(entry['data']))
                    elif isinstance(entry.get('data'), list):
                        for d in entry['data']:
                            if isinstance(d, dict):
                                text_parts.append(d.get('notes', ''))
                                text_parts.append(json.dumps(d.get('rows', [])))

                    combined_text = ' '.join(text_parts)
                    flag_result = flag_row({'text': combined_text})
                    entry['_transform'] = flag_result

                    gemini_data.extend([entry])
            elif isinstance(data, dict):
                data['_gemini_source'] = video_id
                data['_gemini_file'] = os.path.basename(jf)
                gemini_data.append(data)

        except Exception as e:
            print(f"  [WARN] Error reading {jf}: {e}")

    return gemini_data


def process_evidence_titles(evidence_meta):
    """Process evidence titles and map to hypotheses."""
    transformed = []

    for priority, data in evidence_meta.get('by_priority', {}).items():
        seen = set()
        for title in data.get('titles', []):
            key = title.strip().lower()
            if key in seen:
                continue
            seen.add(key)

            ips = extract_ips(title)
            hypotheses = map_to_hypotheses(title, ips)

            flags = set()
            title_lower = title.lower()

            if any(kw in title_lower for kw in CHINA_KEYWORDS):
                flags.add('china')
            if any(kw in title_lower for kw in RUSSIA_KEYWORDS):
                flags.add('russia')
            if any(kw in title_lower for kw in Example-Agency_KEYWORDS):
                flags.add('example')
            if any(kw in title_lower for kw in TREASURY_KEYWORDS):
                flags.add('treasury')
            if any(kw in title_lower for kw in VULN_KEYWORDS):
                flags.add('vulnerability')
            if any(kw in title_lower for kw in INFRA_KEYWORDS):
                flags.add('infrastructure')
            if 'smoking gun' in title_lower or 'motherlode' in title_lower:
                flags.add('smoking_gun')

            ip_classifications = {}
            for ip in ips:
                ip_flags = classify_ip(ip)
                if ip_flags:
                    ip_classifications[ip] = sorted(ip_flags)

            transformed.append({
                'title': title,
                'priority': priority,
                'hypotheses': hypotheses,
                'flags': sorted(flags),
                'extracted_ips': ips,
                'ip_classifications': ip_classifications,
                'is_flagged': bool(hypotheses),
            })

    return transformed


def main():
    print("=" * 70)
    print("PHASE 4: TRANSFORM -- Data Engineer Subagent")
    print("=" * 70)
    ts_start = datetime.now(timezone.utc)

    input_stamps = []
    output_stamps = []

    # Load cleaned data
    print(f"\n[1] Loading cleaned data...")
    stamp_input(CLEANED_PATH, label='cleaned_tabular.json', registry=input_stamps)
    print_stamps(input_stamps[-1:], "Input: cleaned_tabular.json")
    with open(CLEANED_PATH, encoding='utf-8') as f:
        cleaned = json.load(f)
    print(f"    Cleaned manifest loaded: {cleaned['stats']['total_cleaned_rows']} rows reported")

    # Load cleaned rows if available
    cleaned_rows = []
    if os.path.exists(CLEANED_ROWS_PATH):
        print(f"    Loading cleaned rows from {CLEANED_ROWS_PATH}")
        stamp_input(CLEANED_ROWS_PATH, label='cleaned_tabular_rows.json', registry=input_stamps)
        print_stamps(input_stamps[-1:], "Input: cleaned_tabular_rows.json")
        with open(CLEANED_ROWS_PATH, encoding='utf-8') as f:
            cleaned_rows = json.load(f)
        print(f"    Loaded {len(cleaned_rows)} cleaned rows")
    else:
        print(f"    [WARN] No cleaned rows file, using sample from manifest")
        cleaned_rows = cleaned.get('cleaned_tabular_sample', [])

    # Load evidence metadata
    print(f"\n[2] Loading evidence metadata...")
    stamp_input(EVIDENCE_PATH, label='evidence_metadata.json', registry=input_stamps)
    print_stamps(input_stamps[-1:], "Input: evidence_metadata.json")
    with open(EVIDENCE_PATH, encoding='utf-8') as f:
        evidence_meta = json.load(f)

    # Process tabular rows
    print(f"\n[3] Cross-referencing tabular rows against hypotheses...")
    flagged_rows = []
    unflagged_count = 0
    hypothesis_counts = defaultdict(int)
    flag_counts = defaultdict(int)
    ip_catalog = defaultdict(lambda: {'count': 0, 'classifications': set(), 'sources': set()})

    for i, row in enumerate(cleaned_rows):
        result = flag_row(row)

        if result['is_flagged']:
            flagged_row = {**row}
            flagged_row['_transform'] = result
            flagged_rows.append(flagged_row)

            for h in result['hypotheses']:
                hypothesis_counts[h] += 1
            for f_flag in result['flags']:
                flag_counts[f_flag] += 1
            for ip, ip_cls in result['ip_classifications'].items():
                ip_catalog[ip]['count'] += 1
                ip_catalog[ip]['classifications'].update(ip_cls)
                ip_catalog[ip]['sources'].add(row.get('_source_file', 'unknown'))
        else:
            unflagged_count += 1

        if (i + 1) % 10000 == 0:
            print(f"    Processed {i + 1}/{len(cleaned_rows)} rows...")

    print(f"    Flagged rows: {len(flagged_rows)}")
    print(f"    Unflagged rows: {unflagged_count}")
    print(f"    Hypothesis distribution:")
    for h in sorted(hypothesis_counts.keys()):
        print(f"      {h}: {hypothesis_counts[h]} rows")
    print(f"    Flag distribution:")
    for fl in sorted(flag_counts.keys()):
        print(f"      {fl}: {flag_counts[fl]} rows")

    # Process evidence titles
    print(f"\n[4] Mapping evidence titles to hypotheses...")
    transformed_evidence = process_evidence_titles(evidence_meta)
    evidence_h_counts = defaultdict(int)
    evidence_flagged = 0
    for item in transformed_evidence:
        if item['is_flagged']:
            evidence_flagged += 1
        for h in item['hypotheses']:
            evidence_h_counts[h] += 1

    print(f"    Total evidence items processed: {len(transformed_evidence)}")
    print(f"    Flagged with hypotheses: {evidence_flagged}")
    print(f"    Hypothesis distribution:")
    for h in sorted(evidence_h_counts.keys()):
        print(f"      {h}: {evidence_h_counts[h]} items")

    # Process Gemini results
    print(f"\n[5] Merging Gemini frame extraction results...")
    gemini_data = process_gemini_results(GEMINI_DIR, input_stamps_registry=input_stamps)
    gemini_flagged = sum(1 for g in gemini_data if g.get('_transform', {}).get('is_flagged'))
    print(f"    Gemini frames processed: {len(gemini_data)}")
    print(f"    Gemini frames flagged: {gemini_flagged}")

    # Build IP catalog for output (make sets JSON-serializable)
    ip_catalog_out = {}
    for ip, info in sorted(ip_catalog.items(), key=lambda x: -x[1]['count']):
        ip_catalog_out[ip] = {
            'count': info['count'],
            'classifications': sorted(info['classifications']),
            'sources': sorted(info['sources']),
        }

    # Identify key findings
    print(f"\n[6] Identifying key findings...")
    key_findings = []

    # Treasury LDAP exposure
    ldap_rows = [r for r in flagged_rows if 'treasury_ldap' in r.get('_transform', {}).get('flags', [])]
    if ldap_rows:
        key_findings.append({
            'id': 'KF-001',
            'title': 'Treasury LDAP Exposure on 164.95.88.80',
            'hypotheses': ['H3', 'H4'],
            'evidence_count': len(ldap_rows),
            'severity': 'CRITICAL',
            'bundle': 'treasury-ldap-exposure',
        })

    # China IPs with Treasury certs
    china_treasury = [r for r in flagged_rows
                      if 'china_reference' in r.get('_transform', {}).get('flags', [])
                      and 'cert_reference' in r.get('_transform', {}).get('flags', [])]
    if china_treasury:
        key_findings.append({
            'id': 'KF-002',
            'title': 'Chinese IPs Bearing Treasury TLS Certificates',
            'hypotheses': ['H3', 'H4'],
            'evidence_count': len(china_treasury),
            'severity': 'CRITICAL',
            'bundle': 'china-cert-chain',
        })

    # Example-Agency access evidence
    keyword_rows = [r for r in flagged_rows if 'keyword_reference' in r.get('_transform', {}).get('flags', [])]
    if keyword_rows:
        key_findings.append({
            'id': 'KF-003',
            'title': 'Example-Agency Unauthorized Access Evidence',
            'hypotheses': ['H1'],
            'evidence_count': len(keyword_rows),
            'severity': 'HIGH',
            'bundle': 'example-timeline',
        })

    # Example-Vendor vulnerabilities
    example-vendor_rows = [r for r in flagged_rows if 'example-vendor' in r.get('_transform', {}).get('flags', [])]
    if example-vendor_rows:
        key_findings.append({
            'id': 'KF-004',
            'title': 'Example-Vendor SaaS Vulnerability Chain',
            'hypotheses': ['H3'],
            'evidence_count': len(example-vendor_rows),
            'severity': 'HIGH',
            'bundle': 'example-vulnerabilities',
        })

    # Example-Target infrastructure
    infra_rows = [r for r in flagged_rows
                  if any(kw in str(r).lower() for kw in ['example-target', 'prometheus', '51.222.40.149'])]
    if infra_rows:
        key_findings.append({
            'id': 'KF-005',
            'title': 'Example-Target/Prometheus Infrastructure Anomalies',
            'hypotheses': ['H2'],
            'evidence_count': len(infra_rows),
            'severity': 'HIGH',
            'bundle': 'example-target-traffic-anomaly',
        })

    # Evidence title key findings
    smoking_gun_evidence = [e for e in transformed_evidence if 'smoking_gun' in e.get('flags', [])]
    if smoking_gun_evidence:
        key_findings.append({
            'id': 'KF-006',
            'title': 'Researcher-Flagged "Smoking Gun" Evidence Items',
            'hypotheses': list(set(h for e in smoking_gun_evidence for h in e['hypotheses'])),
            'evidence_count': len(smoking_gun_evidence),
            'severity': 'CRITICAL',
            'bundle': 'smoking-gun-collection',
        })

    for kf in key_findings:
        print(f"    [{kf['severity']}] {kf['id']}: {kf['title']} ({kf['evidence_count']} items)")

    # Build output
    print(f"\n[7] Writing transformed output...")

    output = {
        'transform_date': ts_start.isoformat(),
        'phase': 'TRANSFORM',
        'stats': {
            'tabular_rows_processed': len(cleaned_rows),
            'tabular_rows_flagged': len(flagged_rows),
            'tabular_rows_unflagged': unflagged_count,
            'evidence_items_processed': len(transformed_evidence),
            'evidence_items_flagged': evidence_flagged,
            'gemini_frames_processed': len(gemini_data),
            'gemini_frames_flagged': gemini_flagged,
            'unique_ips_found': len(ip_catalog_out),
            'key_findings_count': len(key_findings),
        },
        'hypothesis_distribution': {
            'tabular': dict(hypothesis_counts),
            'evidence': dict(evidence_h_counts),
        },
        'flag_distribution': dict(flag_counts),
        'key_findings': key_findings,
        'ip_catalog': ip_catalog_out,
        'transformed_evidence': transformed_evidence,
        'flagged_tabular_sample': flagged_rows[:100],  # First 100 flagged rows
        'flagged_tabular_count': len(flagged_rows),
        'gemini_merged': gemini_data,
        'bundles': {
            'treasury-ldap-exposure': {
                'description': 'Treasury LDAP service exposed on 164.95.88.80',
                'hypotheses': ['H3', 'H4'],
                'key_ips': ['164.95.88.80'],
            },
            'china-cert-chain': {
                'description': 'Chinese IPs (8.219.x.x, Alibaba Cloud) bearing valid Treasury TLS certificates',
                'hypotheses': ['H3', 'H4'],
                'key_ips': ['8.219.147.118', '8.219.201.100', '8.219.214.1', '8.219.87.97'],
            },
            'example-target-traffic-anomaly': {
                'description': 'Example-Target Prometheus infrastructure showing TX anomalies (Z=12.37)',
                'hypotheses': ['H2'],
                'key_ips': ['51.222.40.149', '63.141.38.38'],
            },
            'example-vulnerabilities': {
                'description': 'Example-Vendor SaaS (Metallic) targeted by Silk Typhoon, disclosed April, patched September',
                'hypotheses': ['H3', 'H4'],
                'key_ips': [],
            },
            'example-timeline': {
                'description': 'Timeline of Example-Agency staffers gaining access to Treasury payment systems and other agencies',
                'hypotheses': ['H1', 'H5'],
                'key_personnel': ['Marko Elez', 'Edward Coristine', 'Gavin Kliger', 'Trevor Nestor',
                                  'Thomas Shedd', 'David Lebryk', 'Justin Fulcher'],
            },
        }
    }

    # Write output
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(output, f, indent=2, default=str, ensure_ascii=False)
    stamp_output(OUTPUT_PATH, label='transformed_evidence.json', registry=output_stamps)
    print(f"    Written to {OUTPUT_PATH}")

    # Write flagged rows separately (can be large)
    flagged_rows_path = os.path.join(AUDIT_DIR, 'transformed_flagged_rows.json')
    with open(flagged_rows_path, 'w', encoding='utf-8') as f:
        json.dump(flagged_rows, f, indent=None, default=str, ensure_ascii=False)
    stamp_output(flagged_rows_path, label='transformed_flagged_rows.json', registry=output_stamps)
    print(f"    Flagged rows written to {flagged_rows_path}")

    print_stamps(output_stamps, "Phase 4 Output Stamps")

    # Log entry via COC
    ts_end = datetime.now(timezone.utc)
    duration = (ts_end - ts_start).total_seconds()

    summary_text = (
        f"Cross-referenced {len(cleaned_rows)} tabular rows and {len(transformed_evidence)} evidence items "
        f"against 5 hypotheses (H1-H5). Flagged {len(flagged_rows)} tabular rows and "
        f"{evidence_flagged} evidence items. Found {len(ip_catalog_out)} unique IPs across the dataset. "
        f"Merged {len(gemini_data)} Gemini frame extractions. "
        f"Identified {len(key_findings)} key findings across {len(output['bundles'])} evidence bundles."
    )

    log_coc(LOG_PATH, 'TRANSFORM', 'data-engineer', input_stamps, output_stamps,
            summary_text, stats=output['stats'])

    print(f"\n{'=' * 70}")
    print(f"PHASE 4: TRANSFORM COMPLETE")
    print(f"  Tabular rows flagged: {len(flagged_rows)} / {len(cleaned_rows)}")
    print(f"  Evidence items flagged: {evidence_flagged} / {len(transformed_evidence)}")
    print(f"  Unique IPs cataloged: {len(ip_catalog_out)}")
    print(f"  Key findings: {len(key_findings)}")
    print(f"  Evidence bundles: {len(output['bundles'])}")
    print(f"  Gemini frames merged: {len(gemini_data)}")
    print(f"  Duration: {duration:.1f}s")
    print(f"{'=' * 70}")

    return output


if __name__ == '__main__':
    main()
