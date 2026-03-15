import json
import os
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
META_DIR = os.path.join(BASE_DIR, 'evidence-meta')
MANIFEST_PATH = os.path.join(BASE_DIR, 'evidence_manifest.json')


def build():
    os.makedirs(META_DIR, exist_ok=True)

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
            'sectors': [
                {'id': 'dhs_fema_cbp', 'name': 'DHS/FEMA/CBP', 'vector': 'Example-CVE 2.0', 'impact': 'Personnel/border data exfil'},
                {'id': 'nnsa', 'name': 'NNSA', 'vector': 'SharePoint/VPN', 'impact': 'Nuclear systems access'},
                {'id': 'treasury', 'name': 'Treasury', 'vector': 'Example-Vendor RCE', 'impact': 'Financial backups exposed'},
                {'id': 'dod', 'name': 'DoD', 'vector': 'Contract access', 'impact': 'Defense infrastructure'},
                {'id': 'nlrb', 'name': 'NLRB', 'vector': 'Example-Agency admin account', 'impact': 'Labor data exfil'}
            ],
            'items': []
        }

    meta_files = sorted([f for f in os.listdir(META_DIR) if f.endswith('.json')])
    existing_ids = {item.get('id') for item in manifest.get('items', [])}

    added = 0
    for mf in meta_files:
        with open(os.path.join(META_DIR, mf)) as f:
            item = json.load(f)
        if item.get('id') not in existing_ids:
            manifest['items'].append(item)
            added += 1

    manifest['total'] = len(manifest['items'])
    manifest['generated'] = datetime.now().isoformat()

    with open(MANIFEST_PATH, 'w') as f:
        json.dump(manifest, f, indent=2)

    print(f'Manifest rebuilt: {manifest["total"]} total items ({added} new from metadata)')
    return manifest


if __name__ == '__main__':
    build()
