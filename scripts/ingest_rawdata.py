import json
import os
import shutil
import re
import hashlib
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAWDATA_DIR = os.path.join(BASE_DIR, 'rawdata')
META_DIR = os.path.join(BASE_DIR, 'evidence-meta')
ARCHIVES_DIR = os.path.join(BASE_DIR, 'archives')
MANIFEST_PATH = os.path.join(BASE_DIR, 'evidence_manifest.json')

os.makedirs(META_DIR, exist_ok=True)
os.makedirs(ARCHIVES_DIR, exist_ok=True)

COLLECTION_HYPOTHESIS_MAP = {
    'august 2025 example large dataset example-target prometheus infra': ['H2'],
    'big balls example-target february 2025': ['H2'],
    'example-source': ['H4', 'H5'],
    'edward big balls github and associates': ['H2', 'H4'],
    'feb 2025 dhs': ['H1', 'H3'],
    'feb 2025 grok': ['H5'],
    'feb-march 2025 china ip treasury certs': ['H3', 'H4'],
    'feb-march 2025 russian hosts w us gov tls certs': ['H1', 'H4'],
    'jan - march 2025 investigative leads, evidence of privacy risks violations': ['H1', 'H3'],
    'jan 2025 start of investigation opm emails article': ['H1'],
    'march 2025 example-network russia': ['H2', 'H4'],
    'march 2025 massive vulns treasury, dod': ['H3'],
    'sept 2025 example-region': ['H4'],
    'short list for bloomberg': ['H1', 'H3'],
}

COLLECTION_SECTOR_MAP = {
    'august 2025 example large dataset example-target prometheus infra': 'example-target',
    'big balls example-target february 2025': 'example-target',
    'example-source': 'example',
    'edward big balls github and associates': 'example-target',
    'feb 2025 dhs': 'dhs_fema_cbp',
    'feb 2025 grok': 'grok_ai',
    'feb-march 2025 china ip treasury certs': 'treasury',
    'feb-march 2025 russian hosts w us gov tls certs': 'russia',
    'jan - march 2025 investigative leads, evidence of privacy risks violations': 'multiple',
    'jan 2025 start of investigation opm emails article': 'opm',
    'march 2025 example-network russia': 'russia',
    'march 2025 massive vulns treasury, dod': 'dod',
    'sept 2025 example-region': 'china',
    'short list for bloomberg': 'multiple',
}

DOMAIN_HYPOTHESIS_MAP = {
    'shodan.io': ['H2', 'H4'],
    'bgp.he.net': ['H2'],
    'bgp.tools': ['H2'],
    'whois.ipinsight.io': ['H2'],
    'opencorporates.com': ['H4'],
    'github.com': ['H2'],
    'archive.org': [],
    'censys.io': ['H3'],
}

TAG_HYPOTHESIS_MAP = {
    'nuclear': ['H3'],
    'russia': ['H4'],
    'cert': ['H3'],
    'example-network': ['H2', 'H4'],
    'important': [],
    'globalinternetsolutions': ['H2'],
    'china': ['H4'],
    'example': ['H1'],
    'treasury': ['H3'],
    'sus': ['H4'],
    'tor': ['H2', 'H4'],
}

TAG_SECTOR_MAP = {
    'nuclear': 'nnsa',
    'treasury': 'treasury',
    'dhs': 'dhs_fema_cbp',
    'fema': 'dhs_fema_cbp',
    'cbp': 'dhs_fema_cbp',
    'dod': 'dod',
    'nlrb': 'nlrb',
    'china': 'china',
    'russia': 'russia',
    'grok': 'grok_ai',
    'example': 'example',
    'example-target': 'example-target',
}

GOV_DOMAIN_PATTERNS = {
    'llnl.gov': ('nnsa', ['H3']),
    'lanl.gov': ('nnsa', ['H3']),
    'ornl.gov': ('nnsa', ['H3']),
    'sandia.gov': ('nnsa', ['H3']),
    'nrc.gov': ('nnsa', ['H3']),
    'nnsa.energy.gov': ('nnsa', ['H3']),
    'energy.gov': ('nnsa', ['H3']),
    'nasa.gov': ('doe', ['H3']),
    'dhs.gov': ('dhs_fema_cbp', ['H1', 'H3']),
    'ice.dhs.gov': ('dhs_fema_cbp', ['H1', 'H3']),
    'sevp.ice.dhs.gov': ('dhs_fema_cbp', ['H1', 'H3']),
    'cmie.dhs.gov': ('dhs_fema_cbp', ['H1', 'H3']),
    'uscourts.gov': ('dod', ['H3']),
    'ed.gov': ('doe', ['H3']),
    'treasury.gov': ('treasury', ['H3']),
    'treas.gov': ('treasury', ['H3']),
    'fincen.gov': ('treasury', ['H3']),
}

TITLE_SECTOR_KEYWORDS = {
    'nuclear': 'nnsa',
    'nnsa': 'nnsa',
    'tritium': 'nnsa',
    'pantex': 'nnsa',
    'y-12': 'nnsa',
    'savannah river': 'nnsa',
    'treasury': 'treasury',
    'irs': 'treasury',
    'fincen': 'treasury',
    'example-target': 'example-target',
    'big balls': 'example-target',
    'prometheus': 'example-target',
    'kubernetes': 'example-target',
    'example-network': 'russia',
    'globalinternet': 'russia',
}


def infer_hypothesis_badges(metadata, collection_name=''):
    badges = set()
    tags = [t.lower() for t in metadata.get('tags', [])]
    domain = metadata.get('domain', '').lower()
    title = metadata.get('title', '').lower()
    url = metadata.get('url', '').lower()
    excerpt = metadata.get('excerpt', '').lower()
    note = metadata.get('note', '').lower()

    coll_key = collection_name.lower().strip()
    if coll_key in COLLECTION_HYPOTHESIS_MAP:
        badges.update(COLLECTION_HYPOTHESIS_MAP[coll_key])

    if domain in DOMAIN_HYPOTHESIS_MAP:
        badges.update(DOMAIN_HYPOTHESIS_MAP[domain])

    for tag in tags:
        if tag in TAG_HYPOTHESIS_MAP:
            badges.update(TAG_HYPOTHESIS_MAP[tag])

    combined = title + ' ' + url + ' ' + excerpt + ' ' + note
    for gov_domain, (sector, hyps) in GOV_DOMAIN_PATTERNS.items():
        if gov_domain in combined:
            badges.update(hyps)

    if 'bgp' in title or 'asn' in title or 'as-set' in title or 'bgp' in domain:
        badges.add('H2')

    if 'tor' in title or 'relay' in title:
        badges.update(['H2', 'H4'])

    if 'china' in title or 'chinese' in title or 'alibaba' in title:
        badges.add('H4')

    if 'russia' in title or 'russian' in title or 'example-network' in title:
        badges.add('H4')

    if 'example' in title:
        badges.add('H1')

    if 'grok' in title or 'xai' in title or 'starlink' in title:
        badges.add('H5')

    if not badges:
        badges.add('H4')

    return sorted(badges)


def infer_sector(metadata, collection_name=''):
    tags = [t.lower() for t in metadata.get('tags', [])]
    title = metadata.get('title', '').lower()
    url = metadata.get('url', '').lower()
    excerpt = metadata.get('excerpt', '').lower()

    for tag in tags:
        if tag in TAG_SECTOR_MAP:
            return TAG_SECTOR_MAP[tag]

    combined = title + ' ' + url + ' ' + excerpt
    for gov_domain, (sector, _) in GOV_DOMAIN_PATTERNS.items():
        if gov_domain in combined:
            return sector

    for keyword, sector in TITLE_SECTOR_KEYWORDS.items():
        if keyword in title:
            return sector

    coll_key = collection_name.lower().strip()
    if coll_key in COLLECTION_SECTOR_MAP:
        return COLLECTION_SECTOR_MAP[coll_key]

    return 'multiple'


def infer_confidence(metadata):
    tags = [t.lower() for t in metadata.get('tags', [])]
    note = metadata.get('note', '').strip()
    if 'important' in tags:
        return 'high'
    if note and len(note) > 50:
        return 'high'
    if metadata.get('cache', {}).get('status') == 'ready':
        return 'high'
    return 'medium'


def process_evidence_dir(dirpath, collection_name):
    meta_path = os.path.join(dirpath, 'metadata.json')
    hashes_path = os.path.join(dirpath, 'hashes.json')
    index_path = os.path.join(dirpath, 'index.html')

    if not os.path.exists(meta_path):
        return None

    with open(meta_path) as f:
        raw_meta = json.load(f)

    hashes = {}
    if os.path.exists(hashes_path):
        with open(hashes_path) as f:
            hashes = json.load(f)

    bookmark_id = raw_meta.get('bookmark_id', os.path.basename(dirpath).split('_')[0])
    evidence_id = f'RD-{bookmark_id}'
    dir_name = os.path.basename(dirpath)
    safe_name = re.sub(r'[^\w\-.]', '_', dir_name)

    meta_out_path = os.path.join(META_DIR, f'{evidence_id}.json')
    if os.path.exists(meta_out_path):
        return None

    archive_path = None
    if os.path.exists(index_path):
        archive_dest = os.path.join(ARCHIVES_DIR, safe_name + '.html')
        shutil.copy2(index_path, archive_dest)
        archive_path = f'archives/{safe_name}.html'

    hypothesis_badges = infer_hypothesis_badges(raw_meta, collection_name)
    sector = infer_sector(raw_meta, collection_name)
    confidence = infer_confidence(raw_meta)

    raw_note = raw_meta.get('note', '').strip()
    raw_excerpt = raw_meta.get('excerpt', raw_meta.get('description', '')).strip()
    researcher_note = raw_note if raw_note and raw_note != raw_excerpt else ''
    summary = raw_excerpt or raw_note

    all_tags = list(set(
        [t.lower() for t in raw_meta.get('tags', [])] +
        [raw_meta.get('domain', '')] +
        [re.sub(r'[^a-z0-9-]', '-', collection_name.lower().strip())]
    ))
    all_tags = [t for t in all_tags if t and t != '-']

    integrity_data = {}
    if hashes:
        for fname, fhash in hashes.items():
            if isinstance(fhash, dict):
                integrity_data[fname] = fhash
    primary_hash = ''
    if 'index.html' in integrity_data:
        primary_hash = integrity_data['index.html'].get('sha256', '')
    elif integrity_data:
        first_key = list(integrity_data.keys())[0]
        primary_hash = integrity_data[first_key].get('sha256', '')

    evidence_meta = {
        'id': evidence_id,
        'bookmark_id': bookmark_id,
        'title': raw_meta.get('title', dir_name),
        'url': raw_meta.get('url', ''),
        'summary': summary,
        'researcher_note': researcher_note,
        'hypothesis_badges': hypothesis_badges,
        'sector': sector,
        'confidence': confidence,
        'tags': all_tags,
        'path': archive_path or '',
        'collection': collection_name,
        'domain': raw_meta.get('domain', ''),
        'created': raw_meta.get('created', ''),
        'last_update': raw_meta.get('lastUpdate', ''),
        'chain_of_custody': {
            'original_source': raw_meta.get('url', ''),
            'collection_date': raw_meta.get('created', '')[:10] if raw_meta.get('created') else '',
            'collection_path': f'rawdata/InvestigationData/{collection_name}/{dir_name}',
            'author': 'Bookmark.io Archive',
            'backup_timestamp': raw_meta.get('backup_timestamp', ''),
            'cache_status': raw_meta.get('cache', {}).get('status', 'unknown')
        },
        'integrity': {
            'sha256': primary_hash,
            'metadata_sha256': integrity_data.get('metadata.json', {}).get('sha256', ''),
            'html_size': integrity_data.get('index.html', {}).get('size', 0),
            'all_hashes': integrity_data,
            'signed': raw_meta.get('signed', False),
            'signature_file': raw_meta.get('signature_file'),
            'computed_at': integrity_data.get('index.html', {}).get('modified', '')
        },
        'media': raw_meta.get('media', []),
        'ingested_at': datetime.now().isoformat()
    }

    with open(meta_out_path, 'w') as f:
        json.dump(evidence_meta, f, indent=2)

    return evidence_meta


def scan_and_ingest():
    if not os.path.exists(RAWDATA_DIR):
        print(f'No rawdata directory found at {RAWDATA_DIR}')
        return []

    all_items = []

    for top_dir in sorted(os.listdir(RAWDATA_DIR)):
        top_path = os.path.join(RAWDATA_DIR, top_dir)
        if not os.path.isdir(top_path):
            continue

        first_sub = os.listdir(top_path)
        has_metadata_direct = any(
            os.path.exists(os.path.join(top_path, d, 'metadata.json'))
            for d in first_sub if os.path.isdir(os.path.join(top_path, d))
        )

        if has_metadata_direct:
            print(f'\nProcessing collection: {top_dir}')
            for evidence_dir in sorted(os.listdir(top_path)):
                evidence_path = os.path.join(top_path, evidence_dir)
                if not os.path.isdir(evidence_path):
                    continue
                item = process_evidence_dir(evidence_path, top_dir)
                if item:
                    all_items.append(item)
                    print(f'  + {item["id"]}: {item["title"][:60]}')
        else:
            print(f'\nProcessing top-level: {top_dir}')
            for collection_name in sorted(os.listdir(top_path)):
                collection_path = os.path.join(top_path, collection_name)
                if not os.path.isdir(collection_path):
                    continue

                print(f'  Collection: {collection_name}')
                for evidence_dir in sorted(os.listdir(collection_path)):
                    evidence_path = os.path.join(collection_path, evidence_dir)
                    if not os.path.isdir(evidence_path):
                        continue
                    item = process_evidence_dir(evidence_path, collection_name)
                    if item:
                        all_items.append(item)
                        print(f'    + {item["id"]}: {item["title"][:60]}')

    return all_items


def rebuild_manifest(new_items):
    if os.path.exists(MANIFEST_PATH):
        with open(MANIFEST_PATH) as f:
            manifest = json.load(f)
    else:
        manifest = {
            'hypotheses': [
                {'id': 'H1', 'name': 'Hypothesis One', 'description': 'Example-Agency insider threat: god-level access demands, log disabling, Russian handoffs'},
                {'id': 'H2', 'name': 'Hypothesis Two', 'description': 'Example-Target/Big Balls infrastructure: Prometheus, BGP, traffic routing'},
                {'id': 'H3', 'name': 'Hypothesis Three', 'description': 'Example-Vendor/Treasury/NNSA compromise: RCE, Chinese APT, nuclear systems'},
                {'id': 'H4', 'name': 'Hypothesis Four', 'description': 'Russian/Chinese hosts, impersonation, Example-Agency-China connections'},
                {'id': 'H5', 'name': 'Hypothesis Five', 'description': 'Musk/Starlink contracts, xAI Grok, SpaceX FAA'}
            ],
            'sectors': [],
            'items': []
        }

    manifest['sectors'] = [
        {'id': 'dhs_fema_cbp', 'name': 'DHS/FEMA/CBP'},
        {'id': 'nnsa', 'name': 'NNSA/Nuclear'},
        {'id': 'treasury', 'name': 'Treasury'},
        {'id': 'dod', 'name': 'DoD/Military'},
        {'id': 'example-target', 'name': 'Example-Target/Infra'},
        {'id': 'china', 'name': 'China'},
        {'id': 'russia', 'name': 'Russia'},
        {'id': 'example', 'name': 'Example-Agency'},
        {'id': 'grok_ai', 'name': 'Grok/AI'},
        {'id': 'opm', 'name': 'OPM'},
        {'id': 'nlrb', 'name': 'NLRB'},
        {'id': 'doe', 'name': 'DOE'},
        {'id': 'multiple', 'name': 'Multiple/General'}
    ]

    existing_ids = {item.get('id') for item in manifest.get('items', [])}
    added = 0
    for item in new_items:
        if item['id'] not in existing_ids:
            manifest['items'].append(item)
            added += 1

    manifest['total'] = len(manifest['items'])
    manifest['generated'] = datetime.now().isoformat()

    with open(MANIFEST_PATH, 'w') as f:
        json.dump(manifest, f, indent=2)

    sector_counts = {}
    hyp_counts = {}
    for item in manifest['items']:
        s = item.get('sector', 'multiple')
        sector_counts[s] = sector_counts.get(s, 0) + 1
        for h in item.get('hypothesis_badges', []):
            hyp_counts[h] = hyp_counts.get(h, 0) + 1

    print(f'\nManifest rebuilt: {manifest["total"]} total items ({added} newly ingested)')
    print(f'Sector distribution: {json.dumps(sector_counts, indent=2)}')
    print(f'Hypothesis distribution: {json.dumps(hyp_counts, indent=2)}')
    return manifest


if __name__ == '__main__':
    print('=' * 60)
    print('Your Investigation — Raw Data Ingest Pipeline')
    print('=' * 60)
    items = scan_and_ingest()
    if items:
        rebuild_manifest(items)
    else:
        print('No new items to ingest (all may already exist).')
    print('\nDone.')
