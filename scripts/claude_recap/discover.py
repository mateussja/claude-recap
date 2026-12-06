"""Finds data sources and tools on this machine.

Everything here reads names, sizes and dates only. No conversation content is opened.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import datetime, timezone

HOME = os.path.expanduser('~')

# Hosts allowed for export links found in the manifest or in the e-mail.
EXPORT_HOSTS = ('claude.ai', 'claude.com', 'anthropic.com')
# Export categories this tool reads. The other ones (voice recordings, memories, ...) are never downloaded.
EXPORT_CATEGORIES = ('conversations', 'design_chats')


def claude_dirs():
    """Claude Code config folders that hold a projects/ folder. CLAUDE_CONFIG_DIR, when set, replaces ~/.claude."""
    env = os.environ.get('CLAUDE_CONFIG_DIR')
    d = os.path.abspath(os.path.expanduser(env)) if env else os.path.join(HOME, '.claude')
    return [d] if os.path.isdir(os.path.join(d, 'projects')) else []


def transcript_files(dirs, extra_dirs=()):
    """All .jsonl transcripts under <dir>/projects for each config dir, plus any extra folder."""
    roots = [os.path.join(d, 'projects') for d in dirs] + [os.path.abspath(os.path.expanduser(d)) for d in extra_dirs]
    seen = set()
    files = []
    for root in roots:
        for base, _dirs, names in os.walk(root):
            for n in names:
                if n.endswith('.jsonl'):
                    p = os.path.join(base, n)
                    if p not in seen:
                        seen.add(p)
                        files.append(p)
    return files


def cleanup_days(dirs):
    """Value of cleanupPeriodDays in the first settings.json found, or None when unset."""
    for d in dirs:
        p = os.path.join(d, 'settings.json')
        try:
            with open(p, encoding='utf-8') as fh:
                v = json.load(fh).get('cleanupPeriodDays')
            if v is not None:
                return v
        except (OSError, ValueError, AttributeError):
            continue
    return None


def download_dirs():
    """Folders where a browser normally saves files."""
    out = []
    cfg = os.path.join(HOME, '.config', 'user-dirs.dirs')
    try:
        with open(cfg, encoding='utf-8') as fh:
            m = re.search(r'XDG_DOWNLOAD_DIR="([^"]+)"', fh.read())
        if m:
            out.append(m.group(1).replace('$HOME', HOME))
    except OSError:
        pass
    out.append(os.path.join(HOME, 'Downloads'))
    return [d for i, d in enumerate(out) if os.path.isdir(d) and d not in out[:i]]


def _zip_kind(path):
    """'conversations', 'design_chats' or None, from the member names of a zip."""
    try:
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
    except (OSError, zipfile.BadZipFile):
        return None
    if any(os.path.basename(n) == 'conversations.json' for n in names):
        return 'conversations'
    if any(n.startswith('design_chats/') and n.endswith('.json') for n in names):
        return 'design_chats'
    return None


def _read_manifest(path):
    try:
        with open(path, encoding='utf-8') as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return None
    files = d.get('data_files') if isinstance(d, dict) else None
    if not isinstance(files, list):
        return None
    created = d.get('created_at')
    age_h = None
    try:
        t = datetime.fromisoformat(str(created).replace('Z', '+00:00'))
        age_h = (datetime.now(timezone.utc) - t).total_seconds() / 3600
    except ValueError:
        pass
    folder = os.path.dirname(path)
    items = []
    for f in files:
        if not isinstance(f, dict):
            continue
        name = os.path.basename(str(f.get('filename') or ''))
        local = os.path.join(folder, name) if name else None
        items.append({
            'category': f.get('category'), 'filename': name, 'url': f.get('export_url'),
            'downloaded': bool(local and os.path.isfile(local)), 'path': local,
        })
    return {'path': path, 'created_at': created, 'age_hours': age_h, 'expired': age_h is not None and age_h >= 24, 'files': items}


def find_exports(paths=(), scan_downloads=True, max_age_days=60):
    """Locates claude.ai export material.

    Returns {'archives': [{path, kind}], 'folders': [{path, kind}], 'manifests': [...]}.
    Explicit paths may be zips, an extracted folder or a manifest file.
    """
    archives, folders, manifests = [], [], []
    seen = set()

    def add_zip(p):
        p = os.path.abspath(p)
        if p in seen:
            return
        seen.add(p)
        kind = _zip_kind(p)
        if kind:
            archives.append({'path': p, 'kind': kind, 'mtime': os.path.getmtime(p), 'size': os.path.getsize(p)})

    def add_manifest(p):
        p = os.path.abspath(p)
        if p in seen:
            return
        seen.add(p)
        m = _read_manifest(p)
        if m:
            manifests.append(m)
            for f in m['files']:
                if f['downloaded'] and f['category'] in EXPORT_CATEGORIES:
                    add_zip(f['path'])

    def add_folder(p):
        for base, _dirs, names in os.walk(p):
            if 'conversations.json' in names:
                folders.append({'path': os.path.join(base, 'conversations.json'), 'kind': 'conversations'})
            if os.path.basename(base) == 'design_chats' and any(n.endswith('.json') for n in names):
                folders.append({'path': base, 'kind': 'design_chats'})
            for n in names:
                if n.lower().endswith('.zip'):
                    add_zip(os.path.join(base, n))
                elif n.startswith('manifest-') and n.endswith('.json'):
                    add_manifest(os.path.join(base, n))

    for p in paths:
        p = os.path.abspath(os.path.expanduser(p))
        if os.path.isdir(p):
            add_folder(p)
        elif p.lower().endswith('.zip'):
            add_zip(p)
        elif p.lower().endswith('.json'):
            if os.path.basename(p) == 'conversations.json':
                folders.append({'path': p, 'kind': 'conversations'})
            else:
                add_manifest(p)

    if scan_downloads:
        limit = time.time() - max_age_days * 86400
        pat = re.compile(r'^(manifest-.*\.json|(conversations|design_chats|data)-.*\.zip)$', re.I)
        for d in download_dirs():
            try:
                names = os.listdir(d)
            except OSError:
                continue
            for n in names:
                if not pat.match(n):
                    continue
                p = os.path.join(d, n)
                try:
                    if os.path.getmtime(p) < limit:
                        continue
                except OSError:
                    continue
                if n.lower().endswith('.json'):
                    add_manifest(p)
                else:
                    add_zip(p)
    return {'archives': archives, 'folders': folders, 'manifests': manifests}


def export_link_ok(url):
    """True when a link is https and points at a Claude or Anthropic host."""
    m = re.match(r'^https://([^/:?#]+)(?::443)?(/|$)', str(url or ''))
    if not m:
        return False
    host = m.group(1).lower()
    return any(host == h or host.endswith('.' + h) for h in EXPORT_HOSTS)


def find_browser():
    """Path of a Chromium-family browser able to take headless screenshots, or None."""
    env = os.environ.get('CLAUDE_RECAP_BROWSER')
    if env and os.path.isfile(env):
        return env
    cands = []
    if sys.platform == 'darwin':
        apps = [
            'Google Chrome.app/Contents/MacOS/Google Chrome', 'Chromium.app/Contents/MacOS/Chromium',
            'Microsoft Edge.app/Contents/MacOS/Microsoft Edge', 'Brave Browser.app/Contents/MacOS/Brave Browser',
            'Google Chrome Canary.app/Contents/MacOS/Google Chrome Canary',
        ]
        for root in ('/Applications', os.path.join(HOME, 'Applications')):
            cands += [os.path.join(root, a) for a in apps]
    elif os.name == 'nt':
        roots = [os.environ.get(k) for k in ('PROGRAMFILES', 'PROGRAMFILES(X86)', 'LOCALAPPDATA')]
        rel = [r'Google\Chrome\Application\chrome.exe', r'Microsoft\Edge\Application\msedge.exe',
               r'BraveSoftware\Brave-Browser\Application\brave.exe', r'Chromium\Application\chrome.exe']
        for r in rel:
            cands += [os.path.join(root, r) for root in roots if root]
    for c in cands:
        if os.path.isfile(c):
            return c
    for name in ('google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'microsoft-edge',
                 'microsoft-edge-stable', 'brave-browser', 'chrome', 'msedge'):
        p = shutil.which(name)
        if p:
            return p
    return None


def gh_login():
    """GitHub login when the gh CLI is installed and authenticated, else None."""
    if not shutil.which('gh'):
        return None
    try:
        r = subprocess.run(['gh', 'api', 'user', '--jq', '.login'], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    login = (r.stdout or '').strip()
    return login if r.returncode == 0 and login else None


def system_language():
    """Language of the operating system as a code such as 'pt-BR', or None."""
    try:
        if sys.platform == 'darwin':
            r = subprocess.run(['defaults', 'read', '-g', 'AppleLanguages'], capture_output=True, text=True, timeout=10)
            m = re.search(r'"?([A-Za-z]{2,3}(?:-[A-Za-z0-9]+)*)"?', r.stdout.replace('(', ''))
            if m:
                parts = m.group(1).split('-')
                return parts[0] if len(parts) == 1 else parts[0] + '-' + parts[-1].upper() if len(parts[-1]) == 2 else parts[0]
        if os.name == 'nt':
            import ctypes
            import locale
            code = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage())
            if code:
                return code.replace('_', '-')
    except Exception:
        pass
    for var in ('LC_ALL', 'LC_MESSAGES', 'LANG'):
        v = (os.environ.get(var) or '').split('.')[0]
        if v and v not in ('C', 'POSIX'):
            return v.replace('_', '-')
    return None
