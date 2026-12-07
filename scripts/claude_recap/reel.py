"""Builds the recap reel: a 1080x1920 H.264 video for Instagram Reels, TikTok or Shorts.

The video is drawn and encoded by assets/reel.html inside a headless Chromium-family browser.
This module prepares that page from data.json, serves it on 127.0.0.1, receives the finished
file and checks it. Nothing leaves the machine.
"""
import argparse
import copy
import json
import os
import secrets
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import discover

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_OUT = os.path.join(os.path.expanduser('~'), 'claude-recap')

# Every scene the page knows, in playing order. `outro` is the ending with the skill name.
SCENES = ['intro', 'tokens', 'prompts', 'days', 'hours', 'models', 'projects', 'tools', 'prs', 'words', 'scale', 'value', 'records', 'summary', 'outro']
# Only `projects` prints project names. No preset includes it except `full`.
PRESETS = {
    'numbers': ['intro', 'tokens', 'prompts', 'days', 'hours', 'models', 'tools', 'prs', 'words', 'scale', 'value', 'summary'],
    'full': ['intro', 'tokens', 'prompts', 'days', 'hours', 'models', 'projects', 'tools', 'prs', 'words', 'scale', 'value', 'records', 'summary'],
    'short': ['intro', 'tokens', 'days', 'summary'],
}
# The only parts of data.json the page receives.
K_KEYS = ('first', 'last', 'span_days', 'active_days', 'tokens_total', 'tokens_output', 'cache_hit_pct', 'conversations', 'sessions_code', 'chat_convs',
          'prompts', 'words_user', 'words_claude', 'prs_total', 'prs_merged', 'prs_additions', 'prs_deletions', 'hours_active', 'hours_clock',
          'hours_days_equiv', 'streak_best', 'streak_current', 'tool_calls', 'files_edited', 'models_used', 'top_family', 'top_family_pct', 'cost_usd',
          'record_tokens', 'record_tokens_day', 'record_prompts', 'record_prompts_day', 'peak_hour', 'max_concurrent',
          'books', 'book_pages', 'actions_per_hour', 'tokens_per_active_day', 'prompts_per_active_day')

EXIT_OK, EXIT_INPUT, EXIT_CANNOT_RENDER = 0, 2, 3
MUSIC = ('none', 'drive', 'calm')     # tracks made by the page itself with oscillators and noise: nothing to license


def add_arguments(p):
    p.add_argument('--out', default=DEFAULT_OUT, help='output folder of the recap (default: ~/claude-recap)')
    p.add_argument('--preset', choices=sorted(PRESETS), help='numbers (default, no project names), full (adds projects and records) or short (about 14 s)')
    p.add_argument('--scenes', help='comma-separated scene ids, instead of a preset: ' + ', '.join(s for s in SCENES if s != 'outro'))
    p.add_argument('--no-outro', action='store_true', help='leave out the ending with the skill name')
    p.add_argument('--seconds-per-scene', type=float, help='base length of a scene, 1.6 to 6 (default 2.8)')
    p.add_argument('--pace', type=float, help='speed of the motion, 0.7 to 2 (default 1). 1.4 makes numbers, charts and camera 40%% slower and each scene that much longer')
    p.add_argument('--music', choices=MUSIC, help='soundtrack made by code, so free to post: drive (upbeat) or calm; default none (silent file, music added in the app)')
    p.add_argument('--name', help='name shown on the opening scene (default: the name on the cards; "" for none)')
    p.add_argument('--no-render', action='store_true', help='only write site/reel.html, the page where the person can preview and generate')
    p.add_argument('--frames', help='debug: comma-separated seconds; writes those frames as PNG instead of a video')
    p.add_argument('--encoder', choices=['auto', 'browser', 'ffmpeg'], default='auto', help=argparse.SUPPRESS)
    p.add_argument('--timeout', type=int, default=900, help=argparse.SUPPRESS)


def _merge(base, over):
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        else:
            base[k] = v
    return base


def load_locale(lang, out_dir=None):
    """Strings for the reel: exact language, then its base language, then English, with <out>/locale.json["reel"] on top."""
    with open(os.path.join(ROOT, 'assets', 'reel-locales.json'), encoding='utf-8') as fh:
        table = json.load(fh)
    lang = str(lang or 'en')
    base = table.get(lang)
    if base is None:
        short = lang.split('-')[0].lower()
        base = next((v for k, v in table.items() if k.split('-')[0].lower() == short), table['en'])
    loc = copy.deepcopy(base)
    if out_dir:
        try:
            with open(os.path.join(out_dir, 'locale.json'), encoding='utf-8') as fh:
                extra = json.load(fh)
            if isinstance(extra, dict) and isinstance(extra.get('reel'), dict):
                _merge(loc, extra['reel'])
        except (OSError, ValueError):
            pass
    return loc


def resolve_options(cfg, args, data):
    """Merges config.json["reel"] with the command line (flags win). Returns (options, error message)."""
    cfg = cfg if isinstance(cfg, dict) else {}
    preset = getattr(args, 'preset', None) or cfg.get('preset') or 'numbers'
    if preset not in PRESETS:
        return None, 'Unknown preset "%s". Use one of: %s.' % (preset, ', '.join(sorted(PRESETS)))
    raw = getattr(args, 'scenes', None)
    explicit = [s.strip() for s in raw.split(',') if s.strip()] if raw else (None if getattr(args, 'preset', None) else cfg.get('scenes'))
    if explicit:
        bad = [s for s in explicit if s not in SCENES]
        if bad:
            return None, 'Unknown scene: %s. Scenes: %s.' % (', '.join(bad), ', '.join(SCENES))
        scenes, label, outro_default = [s for s in SCENES if s in explicit and s != 'outro'], 'custom', True
    else:
        scenes, label, outro_default = list(PRESETS[preset]), preset, True
        if preset == 'short' and not (data.get('k') or {}).get('tokens_total'):
            scenes = ['intro', 'prompts', 'days', 'summary']
    outro = outro_default and cfg.get('outro', True) is not False and not getattr(args, 'no_outro', False)
    seconds = getattr(args, 'seconds_per_scene', None) or cfg.get('seconds_per_scene') or 2.8
    try:
        seconds = min(6.0, max(1.6, float(seconds)))
    except (TypeError, ValueError):
        seconds = 2.8
    pace = getattr(args, 'pace', None) or cfg.get('pace') or 1.0
    try:
        pace = round(min(2.0, max(0.7, float(pace))), 2)
    except (TypeError, ValueError):
        pace = 1.0
    music = getattr(args, 'music', None) or cfg.get('music') or 'none'
    if music not in MUSIC:
        return None, 'Unknown music "%s". Use one of: %s.' % (music, ', '.join(MUSIC))
    name = getattr(args, 'name', None)
    if name is None:
        name = cfg.get('name') if cfg.get('name') is not None else (data.get('meta') or {}).get('name', '')
    return {'preset': label, 'scenes': scenes + (['outro'] if outro else []), 'outro': bool(outro), 'seconds': seconds, 'pace': pace, 'music': music,
            'name': str(name or '').strip(), 'fps': 30, 'presets': PRESETS}, None


def weekday_avg(days):
    """Prompts of an average active day for each weekday, Monday first. Empty when no day can be read."""
    tot, n = [0] * 7, [0] * 7
    for d in days or []:
        try:
            a = date.fromisoformat(str(d.get('date'))).weekday()
        except ValueError:
            continue
        p = d.get('prompts') or 0
        if d.get('active') or p:
            n[a] += 1
            tot[a] += p
    return [round(tot[a] / n[a], 1) if n[a] else 0 for a in range(7)] if any(n) else []


def slim(data, scenes):
    """What the page gets. Project names go in only when the projects scene was asked for."""
    k = data.get('k') or {}
    meta = data.get('meta') or {}
    return {
        'meta': {x: meta.get(x) for x in ('lang', 'name', 'label', 'single_year', 'link', 'timeline')},
        'k': {x: k.get(x) for x in K_KEYS},
        'days': [{x: d.get(x, 0) for x in ('date', 'tokens', 'hours', 'prompts', 'activity', 'active', 'prs_opened')} for d in data.get('days') or []],
        'months': [{'month': m.get('month'), 'prompts': m.get('prompts', 0)} for m in data.get('months') or []],
        'models': [{x: m.get(x) for x in ('name', 'family', 'tokens')} for m in data.get('models') or []],
        'projects': [{x: p.get(x) for x in ('name', 'tokens', 'sessions')} for p in (data.get('projects') or [])[:5]] if 'projects' in scenes else [],
        'tools': [{'key': t.get('key'), 'count': t.get('count', 0)} for t in data.get('tools') or []],
        'hours': list(data.get('hours') or []), 'weekdays': list(data.get('weekdays') or []), 'weekday_avg': weekday_avg(data.get('days')),
        'words': [{'word': w.get('word'), 'count': w.get('count', 0)} for w in (data.get('words') or [])[:9]],
    }


def write_page(out_dir, data, opts, loc):
    with open(os.path.join(ROOT, 'assets', 'reel.html'), encoding='utf-8') as fh:
        tpl = fh.read()

    def blob(o):
        return json.dumps(o, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
    page = slim(data, opts['scenes'])
    lang = page['meta'].get('lang') or 'en'
    html = (tpl.replace('/*__DATA__*/null', blob(page)).replace('/*__OPTS__*/null', blob(opts)).replace('/*__L__*/null', blob(loc))
            .replace('__LANG__', lang).replace('__TITLE__', (loc.get('ui') or {}).get('title', 'Recap reel')))
    site = os.path.join(out_dir, 'site')
    os.makedirs(site, exist_ok=True)
    path = os.path.join(site, 'reel.html')
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(html)
    return path


def inspect_mp4(path):
    """Reads the structure of an MP4. Returns {codec, width, height, duration, samples, faststart} or raises ValueError."""
    with open(path, 'rb') as fh:
        buf = fh.read()
    info = {'codec': None, 'width': 0, 'height': 0, 'duration': 0.0, 'samples': 0, 'faststart': False, 'audio': None}
    order = []

    def walk(a, b, depth):
        while a + 8 <= b:
            size, typ = struct.unpack('>I4s', buf[a:a + 8])
            if size < 8 or a + size > b:
                raise ValueError('broken box at %d' % a)
            if depth == 0:
                order.append(typ)
            body = a + 8
            if typ in (b'moov', b'trak', b'mdia', b'minf', b'stbl'):
                walk(body, a + size, depth + 1)
            elif typ == b'mvhd':
                ts, dur = struct.unpack('>II', buf[body + 12:body + 20])
                info['duration'] = dur / float(ts or 1)
            elif typ == b'tkhd':
                w, h = struct.unpack('>II', buf[a + size - 8:a + size])
                if w and h:                                    # the sound track has no size
                    info['width'], info['height'] = w >> 16, h >> 16
            elif typ == b'stsd':
                kind = buf[body + 12:body + 16].decode('ascii', 'replace')
                if kind in ('mp4a', 'Opus', 'opus'):
                    info['audio'] = kind
                else:
                    info['codec'] = kind
            elif typ == b'stsz' and not info['samples']:
                info['samples'] = struct.unpack('>I', buf[body + 8:body + 12])[0]
            a += size
    walk(0, len(buf), 0)
    if b'moov' not in order or b'mdat' not in order:
        raise ValueError('not a complete MP4 (moov or mdat missing)')
    info['faststart'] = order.index(b'moov') < order.index(b'mdat')
    return info


class _Job(object):
    def __init__(self, html, frames_dir):
        self.html = html
        self.frames_dir = frames_dir
        self.token = secrets.token_urlsafe(12)
        self.events = []
        self.video = None
        self.audio = None
        self.pngs = []
        self.ffmpeg = None
        self.lock = threading.Lock()

    def last(self, stage):
        with self.lock:
            return next((e for e in reversed(self.events) if e.get('stage') == stage), None)


def _handler(job):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *_a):
            pass

        def _send(self, code, body=b'', ctype='text/plain'):
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            if body:
                self.wfile.write(body)

        def do_GET(self):
            if urlparse(self.path).path == '/reel.html':
                self._send(200, job.html, 'text/html; charset=utf-8')
            else:
                self._send(404)

        def do_POST(self):
            u = urlparse(self.path)
            prefix = '/t/%s/' % job.token
            if not u.path.startswith(prefix):
                self._send(403)
                return
            body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
            what, q = u.path[len(prefix):], parse_qs(u.query)
            if what == 'status':
                try:
                    with job.lock:
                        job.events.append(json.loads(body.decode('utf-8')))
                except ValueError:
                    pass
            elif what == 'video':
                job.video = body
            elif what == 'audio':
                job.audio = body
            elif what == 'png':
                name = os.path.basename((q.get('name') or ['frame.png'])[0])
                os.makedirs(job.frames_dir, exist_ok=True)
                p = os.path.join(job.frames_dir, name)
                with open(p, 'wb') as fh:
                    fh.write(body)
                job.pngs.append(p)
            elif what == 'frame' and job.ffmpeg is not None:
                try:
                    job.ffmpeg.stdin.write(body)
                except (OSError, ValueError):
                    pass
            self._send(200)
    return H


def _browser_args(browser, profile, no_sandbox):
    args = [browser, '--headless', '--user-data-dir=' + profile, '--no-first-run', '--no-default-browser-check', '--disable-extensions',
            '--hide-scrollbars', '--window-size=1080,1920', '--force-device-scale-factor=1', '--mute-audio',
            '--disable-background-timer-throttling', '--disable-renderer-backgrounding', '--disable-backgrounding-occluded-windows',
            '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader']
    if no_sandbox or (hasattr(os, 'geteuid') and os.geteuid() == 0):
        args.append('--no-sandbox')
    return args


def _drive(browser, html, query, frames_dir, timeout, log, ffmpeg_cmd=None):
    """Opens the page headless and waits for it to report. Returns (job, final event or None)."""
    job = _Job(html.encode('utf-8'), frames_dir)
    srv = ThreadingHTTPServer(('127.0.0.1', 0), _handler(job))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = 'http://127.0.0.1:%d/reel.html?t=%s&%s' % (srv.server_address[1], job.token, query)
    final = None
    try:
        for attempt in (0, 1):
            profile = tempfile.mkdtemp(prefix='claude-recap-reel-')
            if ffmpeg_cmd:
                job.ffmpeg = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            proc = None
            try:
                proc = subprocess.Popen(_browser_args(browser, profile, attempt == 1) + [url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                t0, shown = time.time(), -1
                while time.time() - t0 < timeout:
                    final = job.last('done') or job.last('error')
                    if final:
                        break
                    pr = job.last('progress')
                    if pr and pr.get('n'):
                        pct = int(pr['i'] * 10 / pr['n']) * 10
                        if pct > shown:
                            shown = pct
                            log('  reel: %d%%' % pct)
                    if not job.events and time.time() - t0 > 25:
                        break                                   # the page never started
                    if proc.poll() is not None and not job.events:
                        break
                    time.sleep(0.15)
            except OSError as e:
                final = {'stage': 'error', 'code': 'browser', 'message': str(e)}
            finally:
                if proc is not None and proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                if job.ffmpeg is not None:
                    try:
                        job.ffmpeg.stdin.close()
                        job.ffmpeg.wait(timeout=600)
                    except (OSError, subprocess.TimeoutExpired):
                        job.ffmpeg.kill()
                shutil.rmtree(profile, ignore_errors=True)
            # Linux systems that block user namespaces need --no-sandbox; the page loaded is the local file written above.
            if final or job.events or not sys.platform.startswith('linux'):
                break
    finally:
        srv.shutdown()
        srv.server_close()
    return job, final


def _add_music(job, target, tmp):
    """When the page could render the music but not encode it, ffmpeg adds it. Returns a note, or None when the page already did."""
    if not job.audio:
        return None
    wav = os.path.join(tmp, 'music.wav')
    with open(wav, 'wb') as fh:
        fh.write(job.audio)
    ffmpeg = shutil.which('ffmpeg')
    if ffmpeg:
        mixed = os.path.join(tmp, 'with-music.mp4')
        cmd = [ffmpeg, '-y', '-loglevel', 'error', '-i', target, '-i', wav, '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', mixed]
        try:
            ok = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300).returncode == 0
        except (OSError, subprocess.SubprocessError):
            ok = False
        if ok and os.path.getsize(mixed) > 1000:
            shutil.move(mixed, target)
            return 'added with ffmpeg'
    keep = os.path.splitext(target)[0] + '-music.wav'
    shutil.move(wav, keep)
    return 'this browser cannot put sound in the file and ffmpeg is not installed. The track is next to the video, to add in any editor: ' + keep


def run(args):
    def log(*a):
        print(*a, flush=True)

    out = os.path.abspath(os.path.expanduser(args.out))
    try:
        with open(os.path.join(out, 'data', 'data.json'), encoding='utf-8') as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        log('No recap data in %s. Run `recap.py run` first, then `recap.py reel`.' % out)
        return EXIT_INPUT
    try:
        with open(os.path.join(out, 'config.json'), encoding='utf-8') as fh:
            cfg = json.load(fh).get('reel')
    except (OSError, ValueError, AttributeError):
        cfg = None
    opts, err = resolve_options(cfg, args, data)
    if err:
        log(err)
        return EXIT_INPUT
    lang = (data.get('meta') or {}).get('lang') or 'en'
    page = write_page(out, data, opts, load_locale(lang, out))
    with open(page, encoding='utf-8') as fh:
        html = fh.read()
    shows_names = 'projects' in opts['scenes']
    log('claude-recap reel: preset %s, language %s, %s%s' % (opts['preset'], lang, 'WITH project names' if shows_names else 'no project names',
                                                         '' if opts['music'] == 'none' else ', music "%s"' % opts['music']))
    log('  scenes asked: ' + ', '.join(opts['scenes']))
    log('Page    %s  (opens in any browser: preview, pick scenes, generate)' % page)
    if args.no_render:
        return EXIT_OK

    browser = discover.find_browser()
    if not browser:
        log('CANNOT RENDER HERE: no Chrome, Edge, Brave or Chromium found.')
        log('Open the page above in the person\'s browser; the "generate video" button there builds and downloads the MP4.')
        return EXIT_CANNOT_RENDER
    reel_dir = os.path.join(out, 'reel')
    os.makedirs(reel_dir, exist_ok=True)
    stem = os.path.join(reel_dir, 'claude-recap-reel-%s%s' % (opts['preset'], '' if opts['music'] == 'none' else '-' + opts['music']))

    if args.frames:
        fdir = os.path.join(reel_dir, 'frames')
        shutil.rmtree(fdir, ignore_errors=True)
        job, final = _drive(browser, html, 'auto=frames&at=' + args.frames, fdir, args.timeout, log)
        if not final or final.get('stage') != 'done':
            log('Frames failed: %s' % ((final or {}).get('message') or 'the browser did not answer'))
            return EXIT_CANNOT_RENDER
        for p in sorted(job.pngs):
            log('Frame   ' + p)
        return EXIT_OK

    tmp = tempfile.mkdtemp(prefix='claude-recap-reel-out-')
    target, t0, final, mode = stem + '.mp4', time.time(), None, None
    try:
        if args.encoder in ('auto', 'browser'):
            job, final = _drive(browser, html, 'auto=1', tmp, args.timeout, log)
            if final and final.get('stage') == 'done' and job.video:
                with open(target, 'wb') as fh:
                    fh.write(job.video)
                mode = 'browser'
        if mode is None and args.encoder in ('auto', 'ffmpeg'):
            ffmpeg = shutil.which('ffmpeg')
            if ffmpeg:
                if final:
                    log('  browser encoder not usable (%s); using ffmpeg' % (final.get('code') or 'error'))
                raw = os.path.join(tmp, 'reel.mp4')
                cmd = [ffmpeg, '-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', '30', '-c:v', 'mjpeg', '-i', '-', '-c:v', 'libx264', '-preset', 'medium',
                       '-crf', '17', '-vf', 'scale=in_range=pc:out_range=tv,format=yuv420p', '-color_range', 'tv', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', '-movflags', '+faststart', '-an', raw]
                job, final = _drive(browser, html, 'auto=jpeg', tmp, args.timeout, log, ffmpeg_cmd=cmd)
                if final and final.get('stage') == 'done' and os.path.isfile(raw) and os.path.getsize(raw) > 1000:
                    shutil.move(raw, target)
                    mode = 'ffmpeg'
        if mode is None:
            why = (final or {}).get('message') or 'the browser did not answer'
            log('CANNOT RENDER HERE: %s' % str(why).splitlines()[0][:200])
            log('Open the page above in the person\'s own Chrome or Edge; the "generate video" button there builds and downloads the MP4.')
            return EXIT_CANNOT_RENDER
        poster = os.path.join(tmp, 'poster.png')
        if os.path.isfile(poster):
            shutil.move(poster, stem + '.png')
        music_note = _add_music(job, target, tmp) if opts['music'] != 'none' else None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    try:
        info = inspect_mp4(target)
    except (ValueError, OSError, struct.error) as e:
        log('PROBLEM The video file is not valid: %s' % e)
        return 1
    start = job.last('start') or {}
    problems = []
    if info['codec'] != 'avc1' or (info['width'], info['height']) != (1080, 1920):
        problems.append('unexpected format: %s %dx%d' % (info['codec'], info['width'], info['height']))
    if start.get('seconds') and abs(info['duration'] - start['seconds']) > 0.5:
        problems.append('length is %.1f s, expected %.1f s' % (info['duration'], start['seconds']))
    if start.get('fonts') is False:
        problems.append('web fonts did not load (offline?): the video uses fallback fonts. Run again when online.')
    if start.get('webgl') is False:
        problems.append('WebGL was not available: the 3D layers are missing. Generate from the page in a normal browser window.')
    size = os.path.getsize(target)
    log('')
    log('REEL BUILT  %.1f s, 1080x1920, 30 fps, H.264, %.1f MB, rendered in %.0f s (%s encoder)' % (info['duration'], size / 1048576.0, time.time() - t0, mode))
    log('  scenes in the video: ' + ', '.join(start.get('scenes') or opts['scenes']))
    left = [s for s in opts['scenes'] if s not in (start.get('scenes') or opts['scenes'])]
    if left:
        log('  left out for lack of data: ' + ', '.join(left))
    for p in problems:
        log('  PROBLEM ' + p)
    if opts['music'] != 'none':
        log('  music: ' + (music_note or '"%s", an original track made by code (free to post)' % opts['music']) if info['audio'] or music_note else '  music: not added, the browser did not produce it')
    log('Video   ' + target)
    if os.path.isfile(stem + '.png'):
        log('Poster  ' + stem + '.png  (one frame, to look at before showing the video)')
    log('Change scenes with --preset, --scenes or config.json key "reel"; details in references/reel.md.')
    return 1 if problems else EXIT_OK


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(prog='recap.py reel', description='Build the recap reel (1080x1920 MP4).')
    add_arguments(ap)
    return run(ap.parse_args(argv))


if __name__ == '__main__':
    sys.exit(main())
