import csv
import json
import os
import hashlib
import re
import ast
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VIZ_DIR = os.path.join(BASE_DIR, 'viz')
NORM_DIR = os.path.join(VIZ_DIR, 'normalized')
REGISTRY_PATH = os.path.join(VIZ_DIR, 'data_registry.json')
MANIFEST_PATH = os.path.join(BASE_DIR, 'evidence_manifest.json')

os.makedirs(NORM_DIR, exist_ok=True)

DB_URL = os.environ.get('DATABASE_URL', '')

FORMAT_SIGNATURES = {
    'shodan_enriched': {
        'required': ['ip', 'org', 'isp'],
        'optional': ['shodan_last_seen', 'fraud_score', 'proxy', 'vpn', 'tor'],
        'label': 'Shodan Enriched IP Scan',
        'description': 'Shodan scan results enriched with IPQS fraud scoring and WHOIS data'
    },
    'shodan_pivot': {
        'required': ['ip_str', 'hostnames', 'org'],
        'optional': ['asn', 'cloud_provider', 'domains', 'ports'],
        'label': 'Shodan Pivot Export',
        'description': 'Shodan search export with certificate, TLS, and host details'
    },
    'censys_rdp': {
        'required': ['isp', 'ip', 'port', 'transport'],
        'optional': ['cloud/region', 'cloud/service', 'location/city', 'rdp_encryption/protocols/0'],
        'label': 'Censys/Shodan RDP Scan',
        'description': 'RDP port scan results with TLS certificate and NTLM info'
    },
    'prometheus_metric': {
        'required': ['metric', 'value'],
        'optional': [],
        'label': 'Prometheus Metric Export',
        'description': 'Prometheus node-exporter metric snapshot (counter or gauge)'
    },
    'ripestat_bgp': {
        'required': ['announcements', 'starttime', 'resource'],
        'optional': ['withdrawals', 'query_starttime', 'query_endtime', 'resource_type'],
        'label': 'RIPEstat BGP Activity',
        'description': 'BGP announcement/withdrawal activity from RIPEstat API'
    },
    'timeline': {
        'required': ['date', 'agency', 'event'],
        'optional': ['evidence_ids', 'source'],
        'label': 'Timeline Events',
        'description': 'Curated investigation timeline events'
    },
    'sector_summary': {
        'required': ['sector', 'severity', 'evidence_count'],
        'optional': ['likelihood', 'confidence'],
        'label': 'Sector Summary',
        'description': 'Sector-level risk summary statistics'
    },
    'traffic_summary': {
        'required': ['date', 'evidence_count'],
        'optional': ['estimated_traffic_gb'],
        'label': 'Traffic Summary',
        'description': 'Daily evidence collection and traffic estimates'
    }
}

DEFAULT_COLUMNS = {
    'shodan_enriched': ['ip', 'org', 'isp', 'ports', 'hostnames', 'last_seen', 'cert_create_date', 'cert_expiry_date', 'registrant_country'],
    'shodan_pivot': ['ip', 'hostnames', 'ports', 'asn', 'org', 'isp', 'last_seen', 'cert_subject', 'cert_issued', 'cert_expires', 'jarm'],
    'censys_rdp': ['ip', 'port', 'isp', 'cloud_region', 'cloud_provider', 'country_code', 'last_seen', 'cert_cn', 'cert_issued', 'cert_expires', 'os_name', 'netbios_name'],
    'prometheus_metric': ['metric_name', 'device', 'instance', 'job', 'timestamp_iso', 'value_bytes', 'value_human'],
    'ripestat_bgp': ['announcements', 'withdrawals', 'starttime', 'endtime', 'resource', 'resource_type'],
}

ALL_AVAILABLE_COLUMNS = {
    'shodan_enriched': [
        'ip', 'org', 'isp', 'os', 'hostnames', 'ports', 'tags',
        'last_seen', 'region', 'city', 'country', 'domain_name',
        'fraud_score', 'is_proxy', 'is_vpn', 'is_tor',
        'cert_create_date', 'cert_expiry_date', 'registrar', 'registrant_country',
        'source_error'
    ],
    'shodan_pivot': [
        'ip', 'hostnames', 'domains', 'ports', 'tags', 'asn',
        'cloud_provider', 'cloud_region', 'cloud_service',
        'isp', 'org', 'os', 'location', 'last_seen',
        'cert_subject', 'cert_issuer', 'cert_issued', 'cert_expires',
        'chain_sha256', 'jarm', 'ja3s', 'cpe'
    ],
    'censys_rdp': [
        'ip', 'port', 'transport', 'isp',
        'cloud_region', 'cloud_service', 'cloud_provider',
        'city', 'region_code', 'country_code', 'country_name',
        'longitude', 'latitude',
        'product', 'last_seen', 'hash',
        'rdp_protocol', 'tls_version',
        'cert_cn', 'cert_issued', 'cert_expires',
        'os_name', 'os_build', 'netbios_name', 'fqdn',
        'public_ip'
    ],
    'prometheus_metric': [
        'metric_name', 'device', 'instance', 'job',
        'kubernetes_name', 'kubernetes_namespace',
        'timestamp_unix', 'timestamp_iso', 'value_bytes', 'value_human'
    ],
    'ripestat_bgp': [
        'announcements', 'withdrawals', 'starttime', 'endtime',
        'resource', 'resource_type'
    ]
}


def compute_file_hash(filepath):
    h = hashlib.sha256()
    with open(filepath, 'rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def compute_bytes_hash(data):
    return hashlib.sha256(data).hexdigest()


def detect_format(headers):
    headers_lower = [h.lower().strip() for h in headers]
    scores = {}
    for fmt, sig in FORMAT_SIGNATURES.items():
        req_match = sum(1 for r in sig['required'] if r.lower() in headers_lower)
        opt_match = sum(1 for o in sig['optional'] if o.lower() in headers_lower)
        if req_match == len(sig['required']):
            scores[fmt] = req_match * 10 + opt_match
        elif req_match >= len(sig['required']) - 1 and req_match > 0:
            scores[fmt] = req_match * 5 + opt_match

    if not scores:
        return 'unknown'
    return max(scores, key=scores.get)


def human_bytes(n):
    if n is None or n == 0:
        return '0 B'
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if abs(n) < 1024:
            return f'{n:.2f} {unit}'
        n /= 1024
    return f'{n:.2f} PB'


def parse_csv_robust(filepath):
    with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
        first_line = f.readline().strip()
        f.seek(0)
        headers_comma = first_line.split(',')
        if len(headers_comma) == 2 and 'metric' in headers_comma[0].lower():
            reader = csv.DictReader(f, fieldnames=['metric', 'value'])
            next(reader)
            rows = list(reader)
            return ['metric', 'value'], rows
        sample = f.read(8192)
        f.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample)
        except csv.Error:
            dialect = csv.excel
        reader = csv.DictReader(f, dialect=dialect)
        headers = reader.fieldnames or []
        rows = list(reader)
    return headers, rows


COLUMN_MAP_ENRICHED = {
    'ip': 'ip', 'org': 'org', 'isp': 'isp', 'os': 'os',
    'hostnames': 'hostnames', 'ports': 'ports', 'tags': 'tags',
    'last_seen': 'shodan_last_seen', 'region': 'region', 'city': 'city',
    'country': 'registrant_country', 'domain_name': 'domain_name',
    'fraud_score': 'fraud_score', 'is_proxy': 'proxy', 'is_vpn': 'vpn', 'is_tor': 'tor',
    'cert_create_date': 'create_date', 'cert_expiry_date': 'expiry_date',
    'registrar': 'registrar', 'registrant_country': 'registrant_country',
    'source_error': None,
}

COLUMN_MAP_PIVOT = {
    'ip': 'ip_str', 'hostnames': 'hostnames', 'domains': 'domains',
    'ports': 'ports', 'tags': 'tags', 'asn': 'asn',
    'cloud_provider': 'cloud_provider', 'cloud_region': 'cloud_region',
    'cloud_service': 'cloud_service', 'isp': 'isp', 'org': 'org',
    'os': 'os', 'location': 'location', 'last_seen': 'timestamp',
    'cert_subject': None, 'cert_issuer': None,
    'cert_issued': None, 'cert_expires': None,
    'chain_sha256': 'chain_sha256', 'jarm': 'jarm', 'ja3s': 'ja3s', 'cpe': 'cpe',
}


def _extract_cert_field(cert_str, field):
    if not cert_str:
        return ''
    try:
        cert_dict = ast.literal_eval(cert_str) if cert_str.startswith('{') else {}
        if field == 'subject':
            subj = cert_dict.get('subject', {})
            return subj.get('CN', str(subj)) if isinstance(subj, dict) else str(subj)
        elif field == 'issuer':
            iss = cert_dict.get('issuer', {})
            return iss.get('O', str(iss)) if isinstance(iss, dict) else str(iss)
        elif field == 'issued':
            return cert_dict.get('issued', '')
        elif field == 'expires':
            return cert_dict.get('expires', '')
    except (ValueError, SyntaxError):
        pass
    return ''


def normalize_shodan_enriched(headers, rows, selected_columns=None):
    schema = selected_columns or DEFAULT_COLUMNS['shodan_enriched']
    out = []
    for row in rows:
        record = {}
        for col in schema:
            src = COLUMN_MAP_ENRICHED.get(col)
            if col == 'source_error':
                record[col] = (row.get('shodan_error', '') or row.get('whois_error', '')).strip()
            elif src:
                record[col] = row.get(src, '').strip()
            else:
                record[col] = ''
        out.append(record)
    return schema, out


def normalize_shodan_pivot(headers, rows, selected_columns=None):
    schema = selected_columns or DEFAULT_COLUMNS['shodan_pivot']
    out = []
    for row in rows:
        cert_str = row.get('cert', '')
        record = {}
        for col in schema:
            if col.startswith('cert_'):
                field = col.replace('cert_', '')
                record[col] = _extract_cert_field(cert_str, field)
            else:
                src = COLUMN_MAP_PIVOT.get(col)
                record[col] = row.get(src, '').strip() if src else ''
        out.append(record)
    return schema, out


COLUMN_MAP_CENSYS = {
    'ip': 'ip', 'port': 'port', 'transport': 'transport', 'isp': 'isp',
    'cloud_region': 'cloud/region', 'cloud_service': 'cloud/service', 'cloud_provider': 'cloud/provider',
    'city': 'location/city', 'region_code': 'location/region_code',
    'country_code': 'location/country_code', 'country_name': 'location/country_name',
    'longitude': 'location/longitude', 'latitude': 'location/latitude',
    'product': 'product', 'last_seen': 'timestamp', 'hash': 'hash',
    'rdp_protocol': 'rdp_encryption/protocols/0',
    'tls_version': None,
    'cert_cn': None, 'cert_issued': 'ssl/cert/issued', 'cert_expires': 'ssl/cert/expires',
    'os_name': None, 'os_build': None, 'netbios_name': None, 'fqdn': None,
    'public_ip': 'public_ip',
}


def normalize_censys_rdp(headers, rows, selected_columns=None):
    schema = selected_columns or DEFAULT_COLUMNS['censys_rdp']
    out = []
    for row in rows:
        ntlm_raw = row.get('data', '') or ''
        parsed_os = ''
        parsed_build = ''
        parsed_netbios = ''
        parsed_fqdn = ''
        for line in ntlm_raw.split('\n'):
            line = line.strip()
            if line.startswith('OS:'):
                parsed_os = line[3:].strip()
            elif line.startswith('OS Build:'):
                parsed_build = line[9:].strip()
            elif line.startswith('NetBIOS Computer Name:'):
                parsed_netbios = line[22:].strip()
            elif line.startswith('FQDN:'):
                parsed_fqdn = line[5:].strip()

        record = {}
        for col in schema:
            if col == 'tls_version':
                record[col] = (row.get('ssl/versions/4', '') or row.get('ssl/versions/2', '')).strip()
            elif col == 'cert_cn':
                record[col] = (row.get('ssl/cert/subject/CN', '') or parsed_netbios).strip()
            elif col == 'os_name':
                record[col] = (row.get('os', '') or row.get('os_name', '') or parsed_os).strip()
            elif col == 'os_build':
                record[col] = (row.get('os_build', '') or parsed_build).strip()
            elif col == 'netbios_name':
                record[col] = (row.get('ntlm/NetBIOS_Computer_Name', '') or parsed_netbios).strip()
            elif col == 'fqdn':
                record[col] = (row.get('ntlm/FQDN', '') or parsed_fqdn).strip()
            else:
                src = COLUMN_MAP_CENSYS.get(col)
                record[col] = row.get(src, '').strip() if src else ''
        out.append(record)
    return schema, out


def normalize_prometheus(headers, rows, selected_columns=None):
    schema = selected_columns or DEFAULT_COLUMNS['prometheus_metric']
    out = []
    for row in rows:
        metric_str = row.get('metric', '')
        value_str = row.get('value', '')

        try:
            metric_dict = ast.literal_eval(metric_str)
        except (ValueError, SyntaxError):
            metric_dict = {}

        try:
            value_list = ast.literal_eval(value_str)
            ts = float(value_list[0])
            val = int(value_list[1])
        except (ValueError, SyntaxError, IndexError, TypeError):
            ts = 0
            val = 0

        ts_iso = ''
        if ts > 0:
            ts_iso = datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()

        full_row = {
            'metric_name': metric_dict.get('__name__', ''),
            'device': metric_dict.get('device', ''),
            'instance': metric_dict.get('instance', ''),
            'job': metric_dict.get('job', ''),
            'kubernetes_name': metric_dict.get('kubernetes_name', ''),
            'kubernetes_namespace': metric_dict.get('kubernetes_namespace', ''),
            'timestamp_unix': str(ts),
            'timestamp_iso': ts_iso,
            'value_bytes': str(val),
            'value_human': human_bytes(val)
        }
        out.append({col: full_row.get(col, '') for col in schema})
    return schema, out


def normalize_ripestat_bgp(headers, rows, selected_columns=None):
    schema = selected_columns or DEFAULT_COLUMNS['ripestat_bgp']
    full_map = {
        'announcements': 'announcements', 'withdrawals': 'withdrawals',
        'starttime': 'starttime', 'endtime': 'query_endtime',
        'resource': 'resource', 'resource_type': 'resource_type'
    }
    out = []
    for row in rows:
        out.append({col: row.get(full_map.get(col, col), '').strip() for col in schema})
    return schema, out


NORMALIZERS = {
    'shodan_enriched': normalize_shodan_enriched,
    'shodan_pivot': normalize_shodan_pivot,
    'censys_rdp': normalize_censys_rdp,
    'prometheus_metric': normalize_prometheus,
    'ripestat_bgp': normalize_ripestat_bgp,
}


def write_normalized_csv(schema, rows, output_path):
    with open(output_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=schema, extrasaction='ignore')
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def load_registry():
    if os.path.exists(REGISTRY_PATH):
        with open(REGISTRY_PATH) as f:
            return json.load(f)
    return {'datasets': [], 'generated': None}


def save_registry(registry):
    registry['generated'] = datetime.now(tz=timezone.utc).isoformat()
    with open(REGISTRY_PATH, 'w') as f:
        json.dump(registry, f, indent=2)


def save_provenance_to_db(provenance):
    if not DB_URL:
        return False
    try:
        import psycopg2
        conn = psycopg2.connect(DB_URL)
        cur = conn.cursor()
        src = provenance['source']
        norm = provenance['normalization']
        out = provenance['output']
        coc = provenance['chain_of_custody']

        cur.execute("""
            INSERT INTO data_provenance (
                dataset_id, source_filename, source_filepath, source_sha256,
                source_size, source_rows, source_columns,
                detected_format, format_label,
                normalized_filename, normalized_filepath, normalized_sha256,
                normalized_size, normalized_rows, normalized_columns,
                columns_mapped, columns_dropped, transformations,
                normalizer_version, ingested_at, ingested_by, verified, hash_algorithm, notes
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (dataset_id) DO UPDATE SET
                source_sha256 = EXCLUDED.source_sha256,
                normalized_sha256 = EXCLUDED.normalized_sha256,
                normalized_size = EXCLUDED.normalized_size,
                normalized_rows = EXCLUDED.normalized_rows,
                transformations = EXCLUDED.transformations,
                ingested_at = EXCLUDED.ingested_at,
                verified = EXCLUDED.verified
        """, (
            provenance['dataset_id'],
            src['filename'], src['filepath'], src['sha256'],
            src['size'], src['total_rows'], src['total_columns'],
            norm['detected_format'], norm['format_label'],
            out['filename'], out['filepath'], out['sha256'],
            out['size'], norm['rows_output'], norm['columns_mapped'],
            norm['columns_output'], norm['columns_dropped'],
            coc['transformations'],
            norm['normalizer_version'],
            coc['ingested_at'], coc['ingested_by'],
            coc['source_verified'], coc['source_hash_algorithm'],
            norm.get('format_description', '')
        ))
        conn.commit()
        cur.close()
        conn.close()
        return True
    except Exception as e:
        print(f'  DB provenance write failed: {e}')
        return False


def update_manifest_with_provenance(provenance):
    if not os.path.exists(MANIFEST_PATH):
        return False
    with open(MANIFEST_PATH) as f:
        manifest = json.load(f)

    ds_list = manifest.get('normalized_datasets', [])
    existing_ids = {d['dataset_id'] for d in ds_list}

    entry = {
        'dataset_id': provenance['dataset_id'],
        'source_file': provenance['source']['filename'],
        'source_sha256': provenance['source']['sha256'],
        'normalized_file': provenance['output']['filename'],
        'normalized_sha256': provenance['output']['sha256'],
        'format': provenance['normalization']['format_label'],
        'rows': provenance['normalization']['rows_output'],
        'columns': provenance['normalization']['columns_mapped'],
        'ingested_at': provenance['chain_of_custody']['ingested_at']
    }

    if provenance['dataset_id'] in existing_ids:
        ds_list = [d for d in ds_list if d['dataset_id'] != provenance['dataset_id']]
    ds_list.append(entry)

    manifest['normalized_datasets'] = ds_list
    manifest['last_normalization'] = datetime.now(tz=timezone.utc).isoformat()

    with open(MANIFEST_PATH, 'w') as f:
        json.dump(manifest, f, indent=2)
    return True


def analyze_file(filepath):
    filename = os.path.basename(filepath)
    file_size = os.path.getsize(filepath)
    source_hash = compute_file_hash(filepath)

    headers, rows = parse_csv_robust(filepath)
    detected_format = detect_format(headers)

    sig = FORMAT_SIGNATURES.get(detected_format, {})

    non_empty_cols = set()
    empty_cols = set()
    for h in headers:
        has_data = any(row.get(h, '').strip() for row in rows[:100])
        if has_data:
            non_empty_cols.add(h)
        else:
            empty_cols.add(h)

    return {
        'filename': filename,
        'filepath': filepath,
        'file_size': file_size,
        'file_size_human': human_bytes(file_size),
        'source_sha256': source_hash,
        'detected_format': detected_format,
        'format_label': sig.get('label', 'Unknown Format'),
        'format_description': sig.get('description', ''),
        'total_columns': len(headers),
        'columns': headers,
        'populated_columns': len(non_empty_cols),
        'empty_columns': sorted(empty_cols),
        'total_rows': len(rows),
        'can_normalize': detected_format in NORMALIZERS,
        'default_columns': DEFAULT_COLUMNS.get(detected_format, []),
        'all_available_columns': ALL_AVAILABLE_COLUMNS.get(detected_format, []),
    }


def normalize_file(filepath, output_name=None, selected_columns=None):
    filename = os.path.basename(filepath)
    source_hash = compute_file_hash(filepath)
    headers, rows = parse_csv_robust(filepath)
    detected_format = detect_format(headers)

    if detected_format not in NORMALIZERS:
        return {
            'success': False,
            'error': f'No normalizer for format: {detected_format}',
            'detected_format': detected_format
        }

    norm_schema, norm_rows = NORMALIZERS[detected_format](headers, rows, selected_columns=selected_columns)

    if not output_name:
        base = os.path.splitext(filename)[0]
        output_name = re.sub(r'[^\w\-.]', '_', base) + '_normalized.csv'

    output_path = os.path.join(NORM_DIR, output_name)
    write_normalized_csv(norm_schema, norm_rows, output_path)

    output_hash = compute_file_hash(output_path)
    output_size = os.path.getsize(output_path)

    now = datetime.now(tz=timezone.utc).isoformat()
    sig = FORMAT_SIGNATURES.get(detected_format, {})

    provenance = {
        'dataset_id': f'DS-{hashlib.sha256(filename.encode()).hexdigest()[:12]}',
        'source': {
            'filename': filename,
            'filepath': os.path.relpath(filepath, BASE_DIR),
            'sha256': source_hash,
            'size': os.path.getsize(filepath),
            'size_human': human_bytes(os.path.getsize(filepath)),
            'total_columns': len(headers),
            'total_rows': len(rows),
            'columns': headers[:50],
        },
        'normalization': {
            'detected_format': detected_format,
            'format_label': sig.get('label', 'Unknown'),
            'format_description': sig.get('description', ''),
            'normalizer_version': '1.0',
            'timestamp': now,
            'columns_mapped': len(norm_schema),
            'columns_output': norm_schema,
            'rows_output': len(norm_rows),
            'columns_dropped': len(headers) - len(norm_schema),
        },
        'output': {
            'filename': output_name,
            'filepath': os.path.relpath(output_path, BASE_DIR),
            'sha256': output_hash,
            'size': output_size,
            'size_human': human_bytes(output_size),
        },
        'chain_of_custody': {
            'ingested_at': now,
            'ingested_by': 'normalize_csv.py v1.0',
            'source_verified': True,
            'source_hash_algorithm': 'SHA-256',
            'output_hash_algorithm': 'SHA-256',
            'transformations': [
                f'Format detected: {sig.get("label", detected_format)}',
                f'Columns reduced: {len(headers)} → {len(norm_schema)}',
                f'Rows preserved: {len(rows)} → {len(norm_rows)}',
                'Column names standardized',
                'Empty/whitespace trimmed',
            ]
        }
    }

    meta_path = os.path.join(NORM_DIR, output_name.replace('.csv', '_meta.json'))
    with open(meta_path, 'w') as f:
        json.dump(provenance, f, indent=2)

    registry = load_registry()
    existing_ids = {d.get('dataset_id') for d in registry['datasets']}
    if provenance['dataset_id'] in existing_ids:
        registry['datasets'] = [
            d for d in registry['datasets']
            if d.get('dataset_id') != provenance['dataset_id']
        ]
    registry['datasets'].append(provenance)
    save_registry(registry)

    db_ok = save_provenance_to_db(provenance)
    manifest_ok = update_manifest_with_provenance(provenance)

    return {
        'success': True,
        'provenance': provenance,
        'db_saved': db_ok,
        'manifest_updated': manifest_ok
    }


def scan_all_csvs():
    results = []
    search_dirs = [
        VIZ_DIR,
        os.path.join(BASE_DIR, 'attached_assets'),
        os.path.join(BASE_DIR, 'sample-data'),
    ]
    seen = set()
    for d in search_dirs:
        if not os.path.isdir(d):
            continue
        for fname in sorted(os.listdir(d)):
            if not fname.endswith('.csv'):
                continue
            if '_normalized' in fname:
                continue
            fpath = os.path.join(d, fname)
            norm_abs = os.path.abspath(NORM_DIR)
            if os.path.abspath(os.path.dirname(fpath)).startswith(norm_abs):
                continue
            if fpath in seen:
                continue
            seen.add(fpath)
            try:
                info = analyze_file(fpath)
                results.append(info)
            except Exception as e:
                results.append({
                    'filename': fname,
                    'filepath': fpath,
                    'error': str(e)
                })
    return results


def normalize_all():
    csvs = scan_all_csvs()
    results = []
    for info in csvs:
        if info.get('error') or not info.get('can_normalize'):
            results.append({
                'filename': info.get('filename'),
                'skipped': True,
                'reason': info.get('error', f'No normalizer for {info.get("detected_format", "unknown")}')
            })
            continue

        result = normalize_file(info['filepath'])
        results.append({
            'filename': info['filename'],
            'success': result.get('success', False),
            'format': result.get('provenance', {}).get('normalization', {}).get('format_label', ''),
            'output': result.get('provenance', {}).get('output', {}).get('filename', ''),
            'source_hash': result.get('provenance', {}).get('source', {}).get('sha256', '')[:16] + '...',
            'output_hash': result.get('provenance', {}).get('output', {}).get('sha256', '')[:16] + '...',
        })
    return results


if __name__ == '__main__':
    print('=' * 60)
    print('Your Investigation — CSV Data Normalizer')
    print('=' * 60)

    print('\n--- Scanning all CSV files ---')
    csvs = scan_all_csvs()
    for info in csvs:
        if info.get('error'):
            print(f'  ERROR: {info["filename"]}: {info["error"]}')
            continue
        print(f'\n  {info["filename"]}')
        print(f'    Format: {info["format_label"]} ({info["detected_format"]})')
        print(f'    Size: {info["file_size_human"]} | Rows: {info["total_rows"]} | Cols: {info["total_columns"]}')
        print(f'    SHA-256: {info["source_sha256"][:20]}...')
        print(f'    Populated cols: {info["populated_columns"]} / {info["total_columns"]}')
        if info['empty_columns']:
            print(f'    Empty cols: {len(info["empty_columns"])}')
        print(f'    Can normalize: {"Yes" if info["can_normalize"] else "No"}')

    print('\n--- Normalizing ---')
    results = normalize_all()
    for r in results:
        if r.get('skipped'):
            print(f'  SKIP: {r["filename"]} ({r.get("reason", "")})')
        elif r.get('success'):
            print(f'  OK: {r["filename"]} → {r["output"]}')
            print(f'      Format: {r["format"]}')
            print(f'      Source: {r["source_hash"]} | Output: {r["output_hash"]}')
        else:
            print(f'  FAIL: {r["filename"]}')

    print('\nDone.')
