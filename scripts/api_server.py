import http.server
import json
import os
import hashlib
import shutil
import subprocess
import urllib.parse
from datetime import datetime

PORT = 8765
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
META_DIR = os.path.join(BASE_DIR, 'evidence-meta')
ARCHIVES_DIR = os.path.join(BASE_DIR, 'archives')
MANIFEST_PATH = os.path.join(BASE_DIR, 'evidence_manifest.json')
CONFIG_PATH = os.path.join(BASE_DIR, 'project_config.json')
REGISTRY_PATH = os.path.join(BASE_DIR, 'viz', 'data_registry.json')
TIERS_DIR = os.path.join(BASE_DIR, 'scripts', 'audit_results', 'evidence_tiers')

TIER_FILES = {
    1: 'tier1_smoking_gun.json',
    2: 'tier2_strong_support.json',
    3: 'tier3_contextual.json',
    4: 'tier4_raw_catalog.json',
}

os.makedirs(META_DIR, exist_ok=True)
os.makedirs(ARCHIVES_DIR, exist_ok=True)


def _read_body(handler):
    length = int(handler.headers.get('Content-Length', 0))
    return handler.rfile.read(length)


def _read_json_body(handler):
    return json.loads(_read_body(handler).decode('utf-8'))


class AdminHandler(http.server.BaseHTTPRequestHandler):

    def _cors(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, OPTIONS, DELETE')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')

    def _json_response(self, data, status=200):
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self._cors()
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        route = parsed.path
        if route == '/api/status':
            self._handle_status()
        elif route == '/api/evidence':
            self._handle_list_evidence()
        elif route == '/api/config':
            self._handle_get_config()
        elif route == '/api/curated-lists':
            self._handle_get_curated_lists()
        elif route == '/api/provenance':
            self._handle_get_provenance()
        elif route == '/api/normalize/scan':
            self._handle_normalize_scan()
        elif route == '/api/normalize/formats':
            self._handle_normalize_formats()
        elif route == '/api/timeline-events':
            self._handle_get_timeline_events()
        elif route == '/api/pipeline/status':
            self._handle_pipeline_status()
        elif route == '/api/dashboards':
            self._handle_get_dashboards()
        elif route == '/api/extractions':
            self._handle_get_extractions()
        elif route == '/api/scratchpad':
            self._handle_get_scratchpad()
        elif route == '/api/tiers':
            self._handle_get_tiers()
        elif route == '/api/tiers/summary':
            self._handle_get_tiers_summary()
        else:
            self._json_response({'error': 'Not found'}, 404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        route = parsed.path
        if route == '/api/evidence':
            self._handle_upload()
        elif route == '/api/build/manifest':
            self._handle_build_manifest()
        elif route == '/api/build/timelines':
            self._handle_build_timelines()
        elif route == '/api/build/all':
            self._handle_build_all()
        elif route == '/api/ingest/rawdata':
            self._handle_ingest_rawdata()
        elif route == '/api/curated-lists':
            self._handle_save_curated_list()
        elif route == '/api/curated-lists/publish':
            self._handle_publish_curated_lists()
        elif route == '/api/normalize':
            self._handle_normalize()
        elif route == '/api/timeline-events':
            self._handle_post_timeline_event()
        elif route == '/api/viz-upload':
            self._handle_viz_upload()
        elif route == '/api/pipeline/audit':
            self._handle_pipeline_audit()
        elif route == '/api/pipeline/extract':
            self._handle_pipeline_extract()
        elif route == '/api/extractions/run-sprint1':
            self._handle_run_sprint1()
        elif route == '/api/scratchpad/update':
            self._handle_update_scratchpad()
        elif route == '/api/tiers':
            self._handle_post_tiers()
        else:
            self._json_response({'error': 'Not found'}, 404)

    def do_PUT(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == '/api/config':
            self._handle_put_config()
        else:
            self._json_response({'error': 'Not found'}, 404)

    def do_DELETE(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path.startswith('/api/evidence/'):
            eid = parsed.path.split('/')[-1]
            self._handle_delete(eid)
        elif parsed.path.startswith('/api/curated-lists/'):
            lid = parsed.path.split('/')[-1]
            self._handle_delete_curated_list(lid)
        else:
            self._json_response({'error': 'Not found'}, 404)

    def _handle_status(self):
        meta_files = [f for f in os.listdir(META_DIR) if f.endswith('.json')]
        manifest_exists = os.path.exists(MANIFEST_PATH)
        manifest_count = 0
        last_build = None
        curated_count = 0
        if manifest_exists:
            with open(MANIFEST_PATH) as f:
                m = json.load(f)
                manifest_count = m.get('total', len(m.get('items', [])))
                last_build = m.get('generated')
                curated_count = len(m.get('curated_lists', []))
        provenance_count = 0
        if os.path.exists(REGISTRY_PATH):
            with open(REGISTRY_PATH) as f:
                provenance_count = len(json.load(f).get('datasets', []))
        self._json_response({
            'meta_files': len(meta_files),
            'manifest_items': manifest_count,
            'last_build': last_build,
            'manifest_exists': manifest_exists,
            'curated_lists': curated_count,
            'provenance_datasets': provenance_count
        })

    def _handle_list_evidence(self):
        meta_files = sorted([f for f in os.listdir(META_DIR) if f.endswith('.json')])
        items = []
        for mf in meta_files:
            with open(os.path.join(META_DIR, mf)) as f:
                items.append(json.load(f))
        self._json_response({'items': items, 'count': len(items)})

    def _handle_upload(self):
        content_type = self.headers.get('Content-Type', '')
        if 'multipart/form-data' not in content_type:
            self._json_response({'error': 'Expected multipart/form-data'}, 400)
            return

        boundary = content_type.split('boundary=')[-1].encode()
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length)

        parts = body.split(b'--' + boundary)
        metadata = None
        files_saved = []

        for part in parts:
            if b'Content-Disposition' not in part:
                continue
            header_end = part.find(b'\r\n\r\n')
            if header_end == -1:
                continue
            headers = part[:header_end].decode('utf-8', errors='replace')
            data = part[header_end + 4:]
            if data.endswith(b'\r\n'):
                data = data[:-2]

            if 'name="metadata"' in headers:
                metadata = json.loads(data.decode('utf-8'))
            elif 'name="files"' in headers:
                fname_start = headers.find('filename="')
                if fname_start != -1:
                    fname_start += 10
                    fname_end = headers.find('"', fname_start)
                    filename = headers[fname_start:fname_end]
                    safe_name = filename.replace(' ', '_')
                    save_path = os.path.join(ARCHIVES_DIR, safe_name)
                    with open(save_path, 'wb') as f:
                        f.write(data)
                    file_hash = hashlib.sha256(data).hexdigest()
                    files_saved.append({
                        'filename': safe_name,
                        'path': 'archives/' + safe_name,
                        'sha256': file_hash,
                        'size': len(data)
                    })

        if metadata is None:
            self._json_response({'error': 'No metadata provided'}, 400)
            return

        eid = str(int(datetime.now().timestamp() * 1000))
        metadata['id'] = int(eid)
        metadata['created'] = datetime.now().isoformat()
        if files_saved:
            metadata['path'] = files_saved[0]['path']
            if not metadata.get('integrity', {}).get('sha256'):
                metadata['integrity'] = metadata.get('integrity', {})
                metadata['integrity']['sha256'] = files_saved[0]['sha256']
        metadata['files'] = files_saved

        meta_path = os.path.join(META_DIR, eid + '.json')
        with open(meta_path, 'w') as f:
            json.dump(metadata, f, indent=2)

        self._json_response({
            'message': 'Evidence saved: ' + metadata.get('title', eid),
            'id': eid,
            'files': len(files_saved)
        })

    def _handle_delete(self, eid):
        meta_path = os.path.join(META_DIR, eid + '.json')
        if os.path.exists(meta_path):
            os.remove(meta_path)
            self._json_response({'message': 'Deleted ' + eid})
        else:
            self._json_response({'error': 'Not found'}, 404)

    def _handle_ingest_rawdata(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('ingest', os.path.join(BASE_DIR, 'scripts', 'ingest_rawdata.py'))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        items = mod.scan_and_ingest()
        if items:
            manifest = mod.rebuild_manifest(items)
            self._json_response({
                'message': f'Ingested {len(items)} items from rawdata/. Manifest now has {manifest["total"]} total items.',
                'ingested': len(items),
                'total': manifest['total']
            })
        else:
            self._json_response({'message': 'No new items found in rawdata/', 'ingested': 0})

    def _handle_pipeline_status(self):
        audit_path = os.path.join(BASE_DIR, 'scripts', 'audit_results', 'spreadsheet_audit.json')
        extract_dir = os.path.join(BASE_DIR, 'scripts', 'audit_results', 'extracted')
        status = {'audit': None, 'extract': None, 'transform': None}

        if os.path.exists(audit_path):
            try:
                with open(audit_path, 'r', encoding='utf-8') as f:
                    audit = json.load(f)
                summary = audit.get('summary', {})
                files = audit.get('files', [])
                top_files = sorted(
                    [fi for fi in files if not fi.get('audit', {}).get('error')],
                    key=lambda x: (
                        x.get('audit', {}).get('rows', 0) or
                        x.get('audit', {}).get('records', 0) or
                        sum(s.get('rows', 0) for s in x.get('audit', {}).get('sheets', []))
                    ),
                    reverse=True
                )[:20]
                top_summary = []
                for fi in top_files:
                    a = fi.get('audit', {})
                    rows = a.get('rows', 0) or a.get('records', 0) or sum(s.get('rows', 0) for s in a.get('sheets', []))
                    top_summary.append({'path': fi['path'], 'rows': rows, 'type': fi['type']})
                status['audit'] = {
                    'date': audit.get('audit_date'),
                    'file_count': len(files),
                    'total_rows': summary.get('total_rows', 0),
                    'xlsx': summary.get('xlsx', 0),
                    'csv': summary.get('csv', 0),
                    'json': summary.get('json', 0),
                    'errors': summary.get('errors', 0),
                    'top_files': top_summary,
                }
            except Exception as e:
                status['audit'] = {'error': str(e)}

        if os.path.exists(extract_dir):
            extracted = [f for f in os.listdir(extract_dir) if f.endswith('.json')]
            status['extract'] = {'count': len(extracted), 'files': extracted[:20]}

        self._json_response(status)

    def _handle_pipeline_audit(self):
        import subprocess
        py = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Programs', 'Python', 'Python313', 'python.exe')
        script = os.path.join(BASE_DIR, 'scripts', 'audit_spreadsheets.py')
        if not os.path.exists(script):
            self._json_response({'error': 'audit_spreadsheets.py not found'}, 404)
            return
        try:
            result = subprocess.run(
                [py, script], capture_output=True, text=True, timeout=300,
                encoding='utf-8', errors='replace'
            )
            self._json_response({
                'message': 'Audit complete',
                'stdout': result.stdout[-2000:] if result.stdout else '',
                'stderr': result.stderr[-1000:] if result.stderr else '',
                'returncode': result.returncode
            })
        except subprocess.TimeoutExpired:
            self._json_response({'error': 'Audit timed out after 5 minutes'}, 500)
        except Exception as e:
            self._json_response({'error': str(e)}, 500)

    def _handle_pipeline_extract(self):
        import subprocess
        py = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Programs', 'Python', 'Python313', 'python.exe')
        script = os.path.join(BASE_DIR, 'scripts', 'extract_spreadsheets.py')
        if not os.path.exists(script):
            self._json_response({'error': 'extract_spreadsheets.py not found — run FSL-021 first'}, 404)
            return
        try:
            result = subprocess.run(
                [py, script], capture_output=True, text=True, timeout=300,
                encoding='utf-8', errors='replace'
            )
            self._json_response({
                'message': 'Extract complete',
                'stdout': result.stdout[-2000:] if result.stdout else '',
                'stderr': result.stderr[-1000:] if result.stderr else '',
                'returncode': result.returncode
            })
        except subprocess.TimeoutExpired:
            self._json_response({'error': 'Extract timed out after 5 minutes'}, 500)
        except Exception as e:
            self._json_response({'error': str(e)}, 500)

    def _handle_build_manifest(self):
        result = build_manifest()
        self._json_response(result)

    def _handle_build_timelines(self):
        self._json_response({'message': 'Timeline rebuild not yet implemented. Use existing viz/timeline.csv.'})

    def _handle_build_all(self):
        result = build_manifest()
        self._json_response({
            'message': 'Full rebuild complete. ' + result.get('message', ''),
            'manifest': result
        })

    def _handle_get_config(self):
        if os.path.exists(CONFIG_PATH):
            with open(CONFIG_PATH) as f:
                self._json_response(json.load(f))
        else:
            self._json_response({'error': 'No config found'}, 404)

    def _handle_put_config(self):
        data = _read_json_body(self)
        with open(CONFIG_PATH, 'w') as f:
            json.dump(data, f, indent=2)
        self._json_response({'message': 'Config saved'})

    def _handle_get_curated_lists(self):
        if os.path.exists(MANIFEST_PATH):
            with open(MANIFEST_PATH) as f:
                manifest = json.load(f)
            self._json_response({
                'lists': manifest.get('curated_lists', []),
                'count': len(manifest.get('curated_lists', []))
            })
        else:
            self._json_response({'lists': [], 'count': 0})

    def _handle_save_curated_list(self):
        data = _read_json_body(self)
        if not data.get('name'):
            self._json_response({'error': 'List name is required'}, 400)
            return

        with open(MANIFEST_PATH) as f:
            manifest = json.load(f)

        lists = manifest.get('curated_lists', [])
        list_id = data.get('id', f'CL-{int(datetime.now().timestamp() * 1000)}')

        new_list = {
            'id': list_id,
            'name': data['name'],
            'description': data.get('description', ''),
            'hypothesis': data.get('hypothesis', ''),
            'sector': data.get('sector', ''),
            'chapter_position': data.get('chapter_position', 'sidebar'),
            'display_mode': data.get('display_mode', 'callout'),
            'evidence_ids': data.get('evidence_ids', []),
            'created': data.get('created', datetime.now().isoformat()),
            'updated': datetime.now().isoformat(),
            'featured': data.get('featured', False),
            'sort_order': data.get('sort_order', len(lists))
        }

        existing_idx = next((i for i, l in enumerate(lists) if l['id'] == list_id), None)
        if existing_idx is not None:
            lists[existing_idx] = new_list
        else:
            lists.append(new_list)

        manifest['curated_lists'] = lists
        with open(MANIFEST_PATH, 'w') as f:
            json.dump(manifest, f, indent=2)

        config = {}
        if os.path.exists(CONFIG_PATH):
            with open(CONFIG_PATH) as f:
                config = json.load(f)
        config_lists = config.get('curated_lists', [])
        config_entry = {
            'id': list_id,
            'name': new_list['name'],
            'hypothesis': new_list['hypothesis'],
            'sector': new_list['sector'],
            'featured': new_list['featured'],
            'item_count': len(new_list['evidence_ids'])
        }
        existing_config_idx = next((i for i, l in enumerate(config_lists) if l['id'] == list_id), None)
        if existing_config_idx is not None:
            config_lists[existing_config_idx] = config_entry
        else:
            config_lists.append(config_entry)
        config['curated_lists'] = config_lists
        with open(CONFIG_PATH, 'w') as f:
            json.dump(config, f, indent=2)

        self._json_response({
            'message': f'Curated list saved: {new_list["name"]} ({len(new_list["evidence_ids"])} items)',
            'list': new_list
        })

    def _handle_delete_curated_list(self, lid):
        with open(MANIFEST_PATH) as f:
            manifest = json.load(f)
        lists = manifest.get('curated_lists', [])
        manifest['curated_lists'] = [l for l in lists if l['id'] != lid]
        with open(MANIFEST_PATH, 'w') as f:
            json.dump(manifest, f, indent=2)
        self._json_response({'message': f'Deleted curated list {lid}'})

    def _handle_publish_curated_lists(self):
        with open(MANIFEST_PATH) as f:
            manifest = json.load(f)

        lists = manifest.get('curated_lists', [])
        items = manifest.get('items', [])
        items_by_id = {}
        for idx, item in enumerate(items):
            eid = item.get('id', idx)
            items_by_id[str(eid)] = item
            items_by_id[f'E-{str(idx+1).zfill(3)}'] = item

        published = 0
        for cl in lists:
            if not cl.get('evidence_ids'):
                continue
            hyp = cl.get('hypothesis', '')
            for eid in cl['evidence_ids']:
                item = items_by_id.get(str(eid))
                if not item:
                    continue
                if 'curated_in' not in item:
                    item['curated_in'] = []
                if cl['id'] not in item['curated_in']:
                    item['curated_in'].append(cl['id'])
                if cl.get('featured'):
                    item['featured'] = True
                    item['featured_position'] = cl.get('chapter_position', 'sidebar')
                if hyp and hyp not in (item.get('hypothesis_badges') or []):
                    badges = item.get('hypothesis_badges') or []
                    badges.append(hyp)
                    item['hypothesis_badges'] = badges
            published += 1

        manifest['curated_lists_published'] = datetime.now().isoformat()
        with open(MANIFEST_PATH, 'w') as f:
            json.dump(manifest, f, indent=2)

        self._json_response({
            'message': f'Published {published} curated lists. Items tagged with featured status and hypothesis bindings.',
            'published': published
        })

    def _handle_get_provenance(self):
        if os.path.exists(REGISTRY_PATH):
            with open(REGISTRY_PATH) as f:
                registry = json.load(f)
            self._json_response(registry)
        else:
            self._json_response({'datasets': [], 'generated': None})

    def _handle_normalize_scan(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('norm', os.path.join(BASE_DIR, 'scripts', 'normalize_csv.py'))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        results = mod.scan_all_csvs()
        self._json_response({'files': results, 'count': len(results)})

    def _handle_normalize_formats(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('norm', os.path.join(BASE_DIR, 'scripts', 'normalize_csv.py'))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self._json_response({
            'formats': mod.FORMAT_SIGNATURES,
            'default_columns': mod.DEFAULT_COLUMNS,
            'all_available_columns': mod.ALL_AVAILABLE_COLUMNS
        })

    def _handle_normalize(self):
        data = _read_json_body(self)
        filepath = data.get('filepath', '')
        selected_columns = data.get('selected_columns')

        if not filepath:
            self._json_response({'error': 'filepath is required'}, 400)
            return

        ALLOWED_DIRS = [
            os.path.join(BASE_DIR, 'viz'),
            os.path.join(BASE_DIR, 'attached_assets'),
            os.path.join(BASE_DIR, 'sample-data'),
            os.path.join(BASE_DIR, 'rawdata'),
        ]

        if os.path.isabs(filepath):
            self._json_response({'error': 'Absolute paths not allowed'}, 400)
            return

        abs_path = os.path.normpath(os.path.join(BASE_DIR, filepath))
        if not any(abs_path.startswith(d) for d in ALLOWED_DIRS):
            self._json_response({'error': 'Path outside allowed directories'}, 403)
            return

        if not os.path.exists(abs_path):
            self._json_response({'error': f'File not found: {filepath}'}, 404)
            return

        import importlib.util
        spec = importlib.util.spec_from_file_location('norm', os.path.join(BASE_DIR, 'scripts', 'normalize_csv.py'))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        result = mod.normalize_file(abs_path, selected_columns=selected_columns)
        self._json_response(result)

    def _handle_get_timeline_events(self):
        timeline_path = os.path.join(BASE_DIR, 'viz', 'timeline.json')
        if os.path.exists(timeline_path):
            with open(timeline_path) as f:
                data = json.load(f)
            self._json_response(data)
        else:
            self._json_response({'agencies': [], 'events': [], 'generated': None})

    def _handle_post_timeline_event(self):
        data = _read_json_body(self)
        timeline_path = os.path.join(BASE_DIR, 'viz', 'timeline.json')

        if os.path.exists(timeline_path):
            with open(timeline_path) as f:
                timeline = json.load(f)
        else:
            timeline = {'agencies': [], 'events': [], 'generated': None}

        evidence_ids = data.get('evidence_ids', [])
        if isinstance(evidence_ids, str):
            evidence_ids = [e.strip() for e in evidence_ids.split(',') if e.strip()] if evidence_ids else []

        event = {
            'date': data.get('date', ''),
            'agency': data.get('agency', ''),
            'event': data.get('event', ''),
            'evidence_ids': evidence_ids,
            'significance': data.get('significance', 'normal'),
            'details': data.get('details', ''),
            'source': data.get('source', 'Manual entry')
        }

        if not event['date'] or not event['event']:
            self._json_response({'error': 'date and event fields are required'}, 400)
            return

        if event['agency'] and event['agency'] not in timeline.get('agencies', []):
            timeline.setdefault('agencies', []).append(event['agency'])
            timeline['agencies'].sort()

        timeline.setdefault('events', []).append(event)
        timeline['events'].sort(key=lambda e: e.get('date', ''))
        timeline['generated'] = datetime.now().isoformat()

        with open(timeline_path, 'w') as f:
            json.dump(timeline, f, indent=2)

        self._json_response({
            'message': f'Timeline event added: {event["event"][:80]}',
            'total_events': len(timeline['events'])
        })

    def _handle_viz_upload(self):
        content_type = self.headers.get('Content-Type', '')
        if 'multipart/form-data' not in content_type:
            self._json_response({'error': 'Expected multipart/form-data'}, 400)
            return

        boundary = content_type.split('boundary=')[-1].encode()
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length)

        parts = body.split(b'--' + boundary)
        files_saved = []
        viz_dir = os.path.join(BASE_DIR, 'viz')
        os.makedirs(viz_dir, exist_ok=True)

        for part in parts:
            if b'Content-Disposition' not in part:
                continue
            header_end = part.find(b'\r\n\r\n')
            if header_end == -1:
                continue
            headers = part[:header_end].decode('utf-8', errors='replace')
            file_data = part[header_end + 4:]
            if file_data.endswith(b'\r\n'):
                file_data = file_data[:-2]

            if 'name="file"' in headers or 'name="files"' in headers:
                fname_start = headers.find('filename="')
                if fname_start != -1:
                    fname_start += 10
                    fname_end = headers.find('"', fname_start)
                    filename = headers[fname_start:fname_end]
                    safe_name = filename.replace(' ', '_')
                    if not safe_name.lower().endswith('.csv'):
                        self._json_response({'error': 'Only CSV files are allowed'}, 400)
                        return
                    save_path = os.path.join(viz_dir, safe_name)
                    with open(save_path, 'wb') as f:
                        f.write(file_data)
                    file_hash = hashlib.sha256(file_data).hexdigest()
                    files_saved.append({
                        'filename': safe_name,
                        'path': 'viz/' + safe_name,
                        'sha256': file_hash,
                        'size': len(file_data)
                    })

        if not files_saved:
            self._json_response({'error': 'No files uploaded'}, 400)
            return

        self._json_response({
            'message': f'Uploaded {len(files_saved)} file(s) to viz/',
            'files': files_saved
        })

    def _handle_get_dashboards(self):
        """Return list of dashboard HTML pages with metadata."""
        dashboard_pages = [
            {
                'id': 'sector-analysis',
                'filename': 'sector-dashboard.html',
                'title': 'Treasury & China Evidence Dashboard',
                'description': '5-tab dashboard: Multi-sector analysis dashboard',
                'sectors': ['treasury', 'china'],
                'hypotheses': ['H1', 'H3', 'H4'],
                'tabs': 5,
            },
            {
                'id': 'example-target',
                'filename': 'example-target-dashboard.html',
                'title': 'Example-Target Infrastructure Dashboard',
                'description': 'Example-Target network infrastructure analysis and customer mapping',
                'sectors': ['example-target'],
                'hypotheses': ['H2'],
                'tabs': 0,
            },
            {
                'id': 'example-network-russia',
                'filename': 'example-network-russia.html',
                'title': 'Example-Foreign Evidence Dashboard',
                'description': 'Russian Example-Host hosting infrastructure and connections',
                'sectors': ['russia'],
                'hypotheses': ['H4'],
                'tabs': 0,
            },
            {
                'id': 'example-timeline',
                'filename': 'example-timeline.html',
                'title': 'Example-Agency Access Timeline',
                'description': 'Timeline of Example-Agency personnel access events across federal systems',
                'sectors': ['example'],
                'hypotheses': ['H1'],
                'tabs': 0,
            },
            {
                'id': 'example-target-customers',
                'filename': 'example-target-customers.html',
                'title': 'Example-Target Customer Analysis',
                'description': 'Customer network and relationship mapping for Example-Target infrastructure',
                'sectors': ['example-target'],
                'hypotheses': ['H2'],
                'tabs': 0,
            },
            {
                'id': 'database-reconstruction',
                'filename': 'database-reconstruction.html',
                'title': 'Database Reconstruction',
                'description': 'Reconstructed database schemas and data relationships from exposed systems',
                'sectors': ['multiple'],
                'hypotheses': ['H3'],
                'tabs': 0,
            },
        ]

        for page in dashboard_pages:
            filepath = os.path.join(BASE_DIR, page['filename'])
            page['exists'] = os.path.exists(filepath)
            if page['exists']:
                page['size'] = os.path.getsize(filepath)
                page['modified'] = datetime.fromtimestamp(
                    os.path.getmtime(filepath)
                ).isoformat()
            else:
                page['size'] = 0
                page['modified'] = None

        self._json_response({
            'dashboards': dashboard_pages,
            'count': len(dashboard_pages),
            'existing': sum(1 for p in dashboard_pages if p['exists']),
        })

    def _handle_get_extractions(self):
        """Return status of extraction scripts and their output files."""
        scripts_dir = os.path.join(BASE_DIR, 'scripts')
        results_dir = os.path.join(BASE_DIR, 'scripts', 'audit_results')

        extraction_scripts = [
            {
                'id': 'sprint1',
                'filename': 'extract_sprint1.py',
                'title': 'Sprint 1: Treasury/FEMA/China Core',
                'description': 'Extract T1, T2, T10-T13 source files into structured JSON',
                'sources': ['treasuryLDAP.xlsx', '1-Treasury-cert-South-Korea-China.xlsx',
                            'Jan-Feb-SuddenlyAppearedFEMAmachines.csv', 'sectoranalysis.csv',
                            'ukraine-same-certs.csv', 'ukr-history_158.178.157.169.json'],
                'output_file': 'sprint1_raw_extraction.json',
            },
            {
                'id': 'extract_spreadsheets',
                'filename': 'extract_spreadsheets.py',
                'title': 'General Spreadsheet Extraction',
                'description': 'Parse high-value spreadsheets into normalized JSON',
                'sources': [],
                'output_file': None,
            },
            {
                'id': 'audit_spreadsheets',
                'filename': 'audit_spreadsheets.py',
                'title': 'Spreadsheet Audit',
                'description': 'Inventory all files, compute SHA-256 hashes, extract schemas',
                'sources': [],
                'output_file': 'spreadsheet_audit.json',
            },
        ]

        for script in extraction_scripts:
            spath = os.path.join(scripts_dir, script['filename'])
            script['exists'] = os.path.exists(spath)
            if script['exists']:
                script['modified'] = datetime.fromtimestamp(
                    os.path.getmtime(spath)
                ).isoformat()

        result_files = []
        extraction_result_names = [
            'sprint1_raw_extraction.json',
            'threatassessment_extraction.json',
            'spreadsheet_audit.json',
            'prisma_full_extraction.json',
            'gemini_merged_extraction.json',
            'cleaned_tabular.json',
            'transformed_evidence.json',
            'dedup_report.json',
            'pipeline_log.json',
        ]

        for rname in extraction_result_names:
            rpath = os.path.join(results_dir, rname)
            if os.path.exists(rpath):
                stat = os.stat(rpath)
                record_count = 0
                try:
                    with open(rpath, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    if isinstance(data, dict):
                        record_count = (
                            data.get('total_records', 0) or
                            data.get('total', 0) or
                            len(data.get('records', data.get('items', data.get('files', data.get('rows', [])))))
                        )
                    elif isinstance(data, list):
                        record_count = len(data)
                except Exception:
                    record_count = 0
                result_files.append({
                    'filename': rname,
                    'path': f'scripts/audit_results/{rname}',
                    'size': stat.st_size,
                    'modified': datetime.fromtimestamp(stat.st_mtime).isoformat(),
                    'records': record_count,
                })

        self._json_response({
            'scripts': extraction_scripts,
            'results': result_files,
            'script_count': len(extraction_scripts),
            'result_count': len(result_files),
        })

    def _handle_run_sprint1(self):
        """Run the Sprint 1 extraction script."""
        py = os.path.join(
            os.environ.get('LOCALAPPDATA', ''),
            'Programs', 'Python', 'Python313', 'python.exe'
        )
        script = os.path.join(BASE_DIR, 'scripts', 'extract_sprint1.py')
        if not os.path.exists(script):
            self._json_response({'error': 'extract_sprint1.py not found'}, 404)
            return
        try:
            result = subprocess.run(
                [py, script], capture_output=True, text=True, timeout=300,
                encoding='utf-8', errors='replace'
            )
            self._json_response({
                'message': 'Sprint 1 extraction complete',
                'stdout': result.stdout[-3000:] if result.stdout else '',
                'stderr': result.stderr[-1000:] if result.stderr else '',
                'returncode': result.returncode,
            })
        except subprocess.TimeoutExpired:
            self._json_response({'error': 'Sprint 1 extraction timed out after 5 minutes'}, 500)
        except Exception as e:
            self._json_response({'error': str(e)}, 500)

    def _handle_get_scratchpad(self):
        """Return agent scratchpad entries with summary stats."""
        scratchpad_path = os.path.join(BASE_DIR, 'scripts', 'audit_results', 'agent_scratchpad.json')
        if not os.path.exists(scratchpad_path):
            self._json_response({'entries': [], 'summary': {'total': 0}})
            return
        try:
            with open(scratchpad_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            entries = data.get('entries', [])
            # Compute summary stats
            open_count = sum(1 for e in entries if e.get('status') == 'open')
            closed_count = sum(1 for e in entries if e.get('status') == 'closed')
            by_priority = {}
            by_type = {}
            for e in entries:
                p = e.get('priority', 'unknown')
                t = e.get('type', 'unknown')
                by_priority[p] = by_priority.get(p, 0) + 1
                by_type[t] = by_type.get(t, 0) + 1
            self._json_response({
                'entries': entries,
                'summary': {
                    'total': len(entries),
                    'open': open_count,
                    'closed': closed_count,
                    'by_priority': by_priority,
                    'by_type': by_type,
                }
            })
        except Exception as e:
            self._json_response({'error': str(e)}, 500)

    def _handle_update_scratchpad(self):
        """Update a scratchpad entry's status or add notes."""
        scratchpad_path = os.path.join(BASE_DIR, 'scripts', 'audit_results', 'agent_scratchpad.json')
        if not os.path.exists(scratchpad_path):
            self._json_response({'error': 'Scratchpad not found'}, 404)
            return
        try:
            data = _read_json_body(self)
            entry_id = data.get('id')
            if not entry_id:
                self._json_response({'error': 'Entry id is required'}, 400)
                return
            with open(scratchpad_path, 'r', encoding='utf-8') as f:
                scratchpad = json.load(f)
            entries = scratchpad.get('entries', [])
            found = False
            for entry in entries:
                if entry.get('id') == entry_id:
                    if 'status' in data:
                        entry['status'] = data['status']
                    if 'notes' in data:
                        entry['notes'] = data['notes']
                    if 'priority' in data:
                        entry['priority'] = data['priority']
                    entry['updated'] = datetime.now().isoformat()
                    found = True
                    break
            if not found:
                self._json_response({'error': f'Entry {entry_id} not found'}, 404)
                return
            with open(scratchpad_path, 'w', encoding='utf-8') as f:
                json.dump(scratchpad, f, indent=2)
            self._json_response({'message': f'Updated {entry_id}', 'entry': entry})
        except Exception as e:
            self._json_response({'error': str(e)}, 500)

    def _read_tier_file(self, tier_num):
        """Read a single tier file, return parsed JSON or empty default."""
        filename = TIER_FILES.get(tier_num)
        if not filename:
            return None
        filepath = os.path.join(TIERS_DIR, filename)
        if os.path.exists(filepath):
            with open(filepath, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {'tier': tier_num, 'name': filename, 'count': 0, 'items': []}

    def _write_tier_file(self, tier_num, data):
        """Write a tier file back to disk."""
        filename = TIER_FILES.get(tier_num)
        if not filename:
            return False
        filepath = os.path.join(TIERS_DIR, filename)
        os.makedirs(TIERS_DIR, exist_ok=True)
        data['count'] = len(data.get('items', []))
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
        return True

    def _handle_get_tiers(self):
        """GET /api/tiers — Read all 4 tier files, return combined response with lookup map."""
        tiers = []
        lookup = {}
        for tier_num in sorted(TIER_FILES.keys()):
            tier_data = self._read_tier_file(tier_num)
            if tier_data is None:
                continue
            tiers.append({
                'tier': tier_data.get('tier', tier_num),
                'name': tier_data.get('name', ''),
                'description': tier_data.get('description', ''),
                'count': len(tier_data.get('items', [])),
                'curated_date': tier_data.get('curated_date'),
                'items': tier_data.get('items', []),
            })
            for item in tier_data.get('items', []):
                title = item.get('title', '')
                if title:
                    lookup[title] = tier_num
        self._json_response({'tiers': tiers, 'lookup': lookup})

    def _handle_get_tiers_summary(self):
        """GET /api/tiers/summary — Quick counts for dashboard."""
        summary = {}
        total = 0
        for tier_num in sorted(TIER_FILES.keys()):
            tier_data = self._read_tier_file(tier_num)
            count = len(tier_data.get('items', [])) if tier_data else 0
            summary[f'tier{tier_num}'] = count
            total += count
        summary['total'] = total
        self._json_response(summary)

    def _handle_post_tiers(self):
        """POST /api/tiers — Move items between tiers.

        Body: { items: [{title: "...", from_tier: N, to_tier: N}, ...] }
        """
        try:
            data = _read_json_body(self)
        except Exception as e:
            self._json_response({'error': f'Invalid JSON body: {e}'}, 400)
            return

        moves = data.get('items', [])
        if not moves:
            self._json_response({'error': 'No items specified'}, 400)
            return

        # Load all tier files into memory
        tier_data = {}
        for tier_num in TIER_FILES:
            tier_data[tier_num] = self._read_tier_file(tier_num)

        changes = []
        errors = []

        for move in moves:
            title = move.get('title', '')
            from_tier = move.get('from_tier')
            to_tier = move.get('to_tier')

            if not title or from_tier is None or to_tier is None:
                errors.append({'title': title, 'error': 'Missing title, from_tier, or to_tier'})
                continue

            from_tier = int(from_tier)
            to_tier = int(to_tier)

            if from_tier not in TIER_FILES or to_tier not in TIER_FILES:
                errors.append({'title': title, 'error': f'Invalid tier number (must be 1-4)'})
                continue

            if from_tier == to_tier:
                errors.append({'title': title, 'error': 'from_tier and to_tier are the same'})
                continue

            # Find and remove item from source tier
            source_items = tier_data[from_tier].get('items', [])
            item_found = None
            item_idx = None
            for idx, item in enumerate(source_items):
                if item.get('title') == title:
                    item_found = item
                    item_idx = idx
                    break

            if item_found is None:
                errors.append({'title': title, 'error': f'Item not found in tier {from_tier}'})
                continue

            # Remove from source
            source_items.pop(item_idx)

            # Update tier field on the item
            item_found['tier'] = to_tier
            item_found['reassigned_from'] = from_tier
            item_found['reassigned_at'] = datetime.now().isoformat()
            item_found['reassigned_by'] = 'researcher'

            # Add to destination
            tier_data[to_tier].setdefault('items', []).append(item_found)

            changes.append({
                'title': title,
                'from_tier': from_tier,
                'to_tier': to_tier,
            })

        # Write all modified tier files back
        for tier_num in TIER_FILES:
            self._write_tier_file(tier_num, tier_data[tier_num])

        response = {
            'message': f'Moved {len(changes)} item(s)',
            'changes': changes,
            'moved': len(changes),
        }
        if errors:
            response['errors'] = errors
        self._json_response(response)

    def log_message(self, format, *args):
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {format % args}")


def build_manifest():
    meta_files = sorted([f for f in os.listdir(META_DIR) if f.endswith('.json')])
    new_items = []
    for mf in meta_files:
        with open(os.path.join(META_DIR, mf)) as f:
            new_items.append(json.load(f))

    if os.path.exists(MANIFEST_PATH):
        with open(MANIFEST_PATH) as f:
            manifest = json.load(f)
    else:
        manifest = {
            'hypotheses': [
                {'id': 'H1', 'name': 'Hypothesis One', 'description': 'Example-Agency insider threat'},
                {'id': 'H2', 'name': 'Hypothesis Two', 'description': 'Example-Target infrastructure'},
                {'id': 'H3', 'name': 'Hypothesis Three', 'description': 'Example-Vendor/Treasury/NNSA compromise'},
                {'id': 'H4', 'name': 'Hypothesis Four', 'description': 'Russian/Chinese connections'},
                {'id': 'H5', 'name': 'Hypothesis Five', 'description': 'Musk contracts and Starlink'}
            ],
            'sectors': [],
            'items': []
        }

    existing_ids = {item.get('id') for item in manifest.get('items', [])}
    added = 0
    for item in new_items:
        if item.get('id') not in existing_ids:
            manifest['items'].append(item)
            added += 1

    manifest['total'] = len(manifest['items'])
    manifest['generated'] = datetime.now().isoformat()

    with open(MANIFEST_PATH, 'w') as f:
        json.dump(manifest, f, indent=2)

    return {
        'message': f'Manifest rebuilt: {manifest["total"]} total items ({added} new)',
        'total': manifest['total'],
        'added': added
    }


if __name__ == '__main__':
    print(f'Admin API server starting on http://localhost:{PORT}')
    print(f'Base directory: {BASE_DIR}')
    print(f'Metadata directory: {META_DIR}')
    server = http.server.HTTPServer(('localhost', PORT), AdminHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nShutting down.')
        server.server_close()
