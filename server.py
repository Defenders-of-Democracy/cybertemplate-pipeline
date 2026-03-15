import http.server
import socketserver
import os
import socket
import json
import urllib.request
import urllib.parse
import urllib.error
import hashlib
import hmac
import time
import html

PORT = int(os.environ.get('PORT', 5000))
DIRECTORY = os.path.dirname(os.path.abspath(__file__))

GITHUB_CLIENT_ID = os.environ.get('GITHUB_CLIENT_ID', '')
GITHUB_CLIENT_SECRET = os.environ.get('GITHUB_CLIENT_SECRET', '')
SESSION_SECRET = os.environ.get('SESSION_SECRET', os.urandom(32).hex())

EXCLUDED_DIRS = {'rawdata', 'scripts', '.git', '.local', '__pycache__', 'node_modules', '.pythonlibs', '.cache', '.config', '.upm'}
ADMIN_PATHS = {'/admin.html', '/admin'}

# SITE_LOCKED=true  → whole site requires auth (only you can see it)
# SITE_LOCKED=false → site is public, only /admin.html stays protected
SITE_LOCKED = os.environ.get('SITE_LOCKED', 'false').strip().lower() == 'true'

# PREVIEW_TOKEN → share ?token=VALUE links that bypass the site lock (not admin)
PREVIEW_TOKEN = os.environ.get('PREVIEW_TOKEN', '').strip()

# Assets allowed through without auth so the login page renders correctly
AUTH_PASSTHROUGH_PREFIXES = ('/assets/', '/auth/')

# In-memory session store: token -> {login, name, expires, preview_only}
sessions = {}

def make_session_token(user_login):
    raw = f"{user_login}:{time.time()}:{os.urandom(16).hex()}"
    return hmac.new(SESSION_SECRET.encode(), raw.encode(), hashlib.sha256).hexdigest()

def create_session(user_login, user_name, preview_only=False):
    token = make_session_token(user_login)
    sessions[token] = {
        'login': user_login,
        'name': user_name,
        'expires': time.time() + 86400,  # 24 hours
        'preview_only': preview_only
    }
    return token

def get_session(cookie_header):
    if not cookie_header:
        return None
    for part in cookie_header.split(';'):
        part = part.strip()
        if part.startswith('gh_session='):
            token = part[len('gh_session='):]
            session = sessions.get(token)
            if session and session['expires'] > time.time():
                return session
    return None

def build_login_page(redirect_to='/'):
    state = urllib.parse.quote(redirect_to)
    oauth_url = (
        f"https://github.com/login/oauth/authorize"
        f"?client_id={GITHUB_CLIENT_ID}"
        f"&scope=read:user"
        f"&state={state}"
    )
    if SITE_LOCKED:
        title = "Private Preview"
        desc = "This site is currently in private preview. Sign in with your authorized GitHub account to continue."
        note = "Access is restricted to authorized accounts only."
    else:
        title = "Admin Access"
        desc = "This area is restricted to authorized administrators only."
        note = "Only authorized GitHub accounts can access the admin panel."
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Sign In — Your Investigation</title>
  <link rel="stylesheet" href="/assets/theme.css">
  <style>
    body {{ display: flex; align-items: center; justify-content: center; min-height: 100vh; background: var(--color-bg); margin: 0; }}
    .login-card {{
      background: var(--color-surface);
      border: 1px solid var(--color-border);
      border-radius: 12px;
      padding: 48px 40px;
      max-width: 380px;
      width: 100%;
      text-align: center;
      box-shadow: 0 4px 24px rgba(0,0,0,0.08);
    }}
    .login-card__logo {{ font-size: 2.5rem; margin-bottom: 16px; }}
    .login-card__title {{ font-size: 1.5rem; font-weight: 700; color: var(--color-navy); margin-bottom: 8px; }}
    .login-card__desc {{ font-size: 0.9375rem; color: var(--color-text-muted); margin-bottom: 32px; line-height: 1.5; }}
    .btn-github {{
      display: inline-flex; align-items: center; gap: 12px;
      background: #24292e; color: #fff; border: none;
      padding: 14px 28px; border-radius: 8px; font-size: 1rem;
      font-weight: 600; cursor: pointer; text-decoration: none;
      transition: background 0.2s;
    }}
    .btn-github:hover {{ background: #3a3f44; }}
    .btn-github svg {{ width: 20px; height: 20px; fill: #fff; }}
    .login-card__note {{ margin-top: 24px; font-size: 0.8125rem; color: var(--color-text-muted); }}
  </style>
</head>
<body>
  <div class="login-card">
    <div class="login-card__logo">&#128274;</div>
    <div class="login-card__title">{title}</div>
    <div class="login-card__desc">{desc}</div>
    <a href="{oauth_url}" class="btn-github">
      <svg viewBox="0 0 16 16" xmlns="http://www.w3.org/2000/svg">
        <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38
          0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13
          -.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66
          .07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15
          -.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0
          1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82
          1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01
          1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0 0 16 8c0-4.42-3.58-8-8-8z"/>
      </svg>
      Sign in with GitHub
    </a>
    <div class="login-card__note">{note}</div>
  </div>
</body>
</html>"""

def build_unauthorized_page(login):
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Unauthorized — Your Investigation</title>
  <link rel="stylesheet" href="/assets/theme.css">
  <style>
    body {{ display: flex; align-items: center; justify-content: center; min-height: 100vh; background: var(--color-bg); margin: 0; }}
    .card {{ background: var(--color-surface); border: 1px solid var(--color-border); border-radius: 12px; padding: 48px 40px; max-width: 420px; width: 100%; text-align: center; }}
    .card__icon {{ font-size: 3rem; margin-bottom: 16px; }}
    h1 {{ color: var(--color-crimson); font-size: 1.5rem; margin-bottom: 12px; }}
    p {{ color: var(--color-text-muted); margin-bottom: 24px; }}
    a {{ color: var(--color-navy); }}
  </style>
</head>
<body>
  <div class="card">
    <div class="card__icon">&#128683;</div>
    <h1>Access Denied</h1>
    <p>Your GitHub account <strong>{html.escape(login)}</strong> is not authorized to access the admin panel.</p>
    <p>Contact the site administrator to request access.</p>
    <a href="/">Return to site</a>
  </div>
</body>
</html>"""

def github_oauth_callback(code, state):
    """Exchange code for token, get user info. Returns (login, name) or raises."""
    # Exchange code for access token
    data = urllib.parse.urlencode({
        'client_id': GITHUB_CLIENT_ID,
        'client_secret': GITHUB_CLIENT_SECRET,
        'code': code,
    }).encode()
    req = urllib.request.Request(
        'https://github.com/login/oauth/access_token',
        data=data,
        headers={'Accept': 'application/json'}
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        token_data = json.loads(resp.read().decode())

    access_token = token_data.get('access_token', '')
    if not access_token:
        raise ValueError('No access token returned')

    # Get user info
    req2 = urllib.request.Request(
        'https://api.github.com/user',
        headers={
            'Authorization': f'Bearer {access_token}',
            'Accept': 'application/vnd.github+json',
            'User-Agent': 'Example-Agency-Investigation-App'
        }
    )
    with urllib.request.urlopen(req2, timeout=10) as resp2:
        user_data = json.loads(resp2.read().decode())

    login = user_data.get('login', '')
    name = user_data.get('name') or login
    return login, name


# ADMIN_GITHUB_LOGINS — full access including admin panel (comma-separated)
def get_allowed_logins():
    raw = os.environ.get('ADMIN_GITHUB_LOGINS', '')
    if raw.strip():
        return {l.strip().lower() for l in raw.split(',') if l.strip()}
    return None  # None means allow any authenticated user as admin

# PREVIEW_GITHUB_LOGINS — can browse the site via GitHub login but cannot access admin
def get_preview_logins():
    raw = os.environ.get('PREVIEW_GITHUB_LOGINS', '')
    if raw.strip():
        return {l.strip().lower() for l in raw.split(',') if l.strip()}
    return set()


class FilteredHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DIRECTORY, **kwargs)

    def do_GET(self):
        path_parts = self.path.strip('/').split('/')
        if path_parts and path_parts[0] in EXCLUDED_DIRS:
            self.send_error(404, "Not Found")
            return

        # Auth routes always pass through
        if self.path.startswith('/auth/callback'):
            self._handle_oauth_callback()
            return
        if self.path == '/auth/logout':
            self._handle_logout()
            return

        # API GET routes
        if self.path == '/api/provenance':
            self._handle_json_success({"datasets": []})
            return
        if self.path == '/api/normalize/formats':
            self._handle_json_success({})
            return
        if self.path == '/api/normalize/scan':
            self._handle_json_success({"files": []})
            return
        if self.path == '/api/timeline-events':
            self._handle_json_success({"events": []})
            return
        if self.path == '/api/config':
            self._handle_json_success({})
            return

        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        clean = parsed.path.rstrip('/')

        # Preview token in URL → issue a preview-only session and redirect (strip token from URL)
        if PREVIEW_TOKEN and params.get('token', [''])[0] == PREVIEW_TOKEN:
            preview_sess_token = create_session('preview-guest', 'Preview Guest', preview_only=True)
            # Rebuild URL without the token param
            remaining = {k: v for k, v in params.items() if k != 'token'}
            dest = parsed.path
            if remaining:
                dest += '?' + urllib.parse.urlencode({k: v[0] for k, v in remaining.items()})
            if not dest:
                dest = '/'
            self.send_response(302)
            self.send_header('Location', dest)
            self.send_header('Set-Cookie', f'gh_session={preview_sess_token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=86400')
            self.send_header('Cache-Control', 'no-store')
            super().end_headers()
            return

        # Static assets always pass through (needed to render the login page itself)
        is_asset = any(clean.startswith(p) for p in ('/assets/', '/favicon'))

        # Determine if this path needs protection
        is_admin = clean in ADMIN_PATHS
        needs_auth = is_admin or (SITE_LOCKED and not is_asset)

        if needs_auth:
            cookie = self.headers.get('Cookie', '')
            session = get_session(cookie)
            if not session:
                redirect_back = self.path if not is_asset else '/'
                self._serve_html(build_login_page(redirect_back), 401)
                return
            # Preview-only sessions can browse the site but never access admin
            if session.get('preview_only') and is_admin:
                self._serve_html(build_unauthorized_page('preview-guest'), 403)
                return
            # Full sessions: check the allow-list
            if not session.get('preview_only'):
                allowed = get_allowed_logins()
                if allowed and session['login'].lower() not in allowed:
                    self._serve_html(build_unauthorized_page(session['login']), 403)
                    return

        super().do_GET()

    def do_POST(self):
        if self.path == '/api/build/manifest':
            self._handle_build_manifest()
            return
        if self.path == '/api/evidence':
            self._handle_save_evidence()
            return
        if self.path == '/api/curated-lists':
            self._handle_save_curated_list()
            return
        if self.path.startswith('/api/curated-lists/'):
             # Handle DELETE /api/curated-lists/ID
            self._handle_delete_curated_list()
            return
        if self.path == '/api/curated-lists/publish':
            self._handle_json_success("Lists published (simulated)")
            return
        if self.path == '/api/normalize/scan':
            self._handle_json_success({"files": []})
            return
        if self.path == '/api/normalize/formats':
             self._handle_json_success({})
             return
        if self.path == '/api/normalize':
            self._handle_json_success({"success": True, "provenance": {}})
            return
        if self.path == '/api/provenance':
            self._handle_json_success({"datasets": []})
            return
        if self.path == '/api/ingest/rawdata':
             self._handle_json_success("Rawdata ingested (simulated)")
             return
        if self.path == '/api/build/timelines':
             self._handle_json_success("Timelines built (simulated)")
             return
        if self.path == '/api/build/all':
             self._handle_json_success("Full build complete (simulated)")
             return
        if self.path == '/api/timeline-events':
             self._handle_save_timeline_event()
             return
        if self.path == '/api/config':
             self._handle_save_config()
             return
        self.send_error(404, "Not Found")

    def _handle_json_success(self, data):
        if isinstance(data, str):
            data = {"status": "success", "message": data}
        self._serve_json(data)

    def _handle_delete_curated_list(self):
        self._serve_json({"status": "success", "message": "List deleted (simulated)"})

    def _handle_save_timeline_event(self):
        self._serve_json({"status": "success", "message": "Event saved (simulated)"})

    def _handle_save_config(self):
        self._serve_json({"status": "success", "message": "Config saved (simulated)"})

    def _handle_save_evidence(self):
        # Placeholder for saving evidence
        self._serve_json({"status": "success", "message": "Evidence saved (simulated)"})

    def _handle_save_curated_list(self):
        # Placeholder for saving curated lists
        self._serve_json({"status": "success", "message": "Curated list saved (simulated)"})

    def _handle_build_manifest(self):
        # In a real app, this would call a script to rebuild the manifest
        # For this demo, we'll just return success
        try:
            # You could trigger a manifest rebuild script here if it exists
            # os.system('python scripts/rebuild_manifest.py')
            result = {"status": "success", "message": "Manifest rebuilt successfully"}
            self._serve_json(result)
        except Exception as e:
            self._serve_json({"status": "error", "message": str(e)}, 500)

    def _serve_json(self, data, status=200):
        encoded = json.dumps(data).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(encoded)))
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()
        self.wfile.write(encoded)

    def _serve_html(self, content, status=200):
        encoded = content.encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(encoded)))
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()
        self.wfile.write(encoded)

    def _handle_oauth_callback(self):
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        code = params.get('code', [''])[0]
        state = params.get('state', ['/admin.html'])[0]
        redirect_to = urllib.parse.unquote(state) if state else '/admin.html'

        # Sanitize redirect target
        if not redirect_to.startswith('/') or '..' in redirect_to:
            redirect_to = '/admin.html'

        if not code:
            self._serve_html('<h1>OAuth error: no code received</h1>', 400)
            return

        try:
            login, name = github_oauth_callback(code, state)
        except Exception as e:
            self._serve_html(f'<h1>OAuth error</h1><p>{html.escape(str(e))}</p>', 500)
            return

        # Determine access tier
        login_lower = login.lower()
        admin_logins = get_allowed_logins()
        preview_logins = get_preview_logins()
        is_admin_user = (admin_logins is None) or (login_lower in admin_logins)
        is_preview_user = login_lower in preview_logins

        if not is_admin_user and not is_preview_user:
            self._serve_html(build_unauthorized_page(login), 403)
            return

        token = create_session(login, name, preview_only=(not is_admin_user))
        self.send_response(302)
        self.send_header('Location', redirect_to)
        self.send_header('Set-Cookie', f'gh_session={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=86400')
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def _handle_logout(self):
        cookie = self.headers.get('Cookie', '')
        for part in cookie.split(';'):
            part = part.strip()
            if part.startswith('gh_session='):
                token = part[len('gh_session='):]
                sessions.pop(token, None)
        self.send_response(302)
        self.send_header('Location', '/')
        self.send_header('Set-Cookie', 'gh_session=; Path=/; HttpOnly; Max-Age=0')
        super().end_headers()

    def end_headers(self):
        # Guard against AttributeError if self.path is not yet set
        path = getattr(self, "path", "/") or "/"
        clean_path = path.split("?")[0]
        if clean_path.endswith((".js", ".json", ".html")):
            self.send_header("Cache-Control", "no-cache, must-revalidate")
        else:
            self.send_header("Cache-Control", "public, max-age=3600")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def log_message(self, format, *args):
        pass  # suppress per-request noise


class ThreadedServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def server_bind(self):
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        super().server_bind()

server = ThreadedServer(("0.0.0.0", PORT), FilteredHandler)
print(f"Serving on port {PORT}", flush=True)
server.serve_forever()
