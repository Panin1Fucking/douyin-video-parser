import hmac
from http.cookiejar import Cookie, MozillaCookieJar
import os
import secrets
import shutil
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from flask import Flask, jsonify, render_template, request, send_file, session
from server import CACHE, MAX_SIZE, extract_url

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY') or secrets.token_hex(32)
app.config.update(MAX_CONTENT_LENGTH=8192, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Strict', SESSION_COOKIE_SECURE=os.environ.get('RENDER') == 'true')
PASSWORD = os.environ.get('SITE_PASSWORD', '')
jobs = {}
slots = threading.BoundedSemaphore(2)
pool = ThreadPoolExecutor(max_workers=2)

class CookieConfigurationError(ValueError):
    pass

def cookie_source():
    configured = os.environ.get('DOUYIN_COOKIE_FILE')
    path = Path(configured or '/etc/secrets/douyin-cookies.txt')
    if configured and not path.is_file():
        raise CookieConfigurationError('DOUYIN_COOKIE_FILE 指向的文件不存在。使用单行方式时请移除该路径变量，并设置 DOUYIN_COOKIE。')
    return path if path.is_file() else None

def prepare_cookies(directory):
    raw = os.environ.get('DOUYIN_COOKIE', '').strip()
    destination = Path(directory) / 'cookies.txt'
    if raw:
        if raw.lower().startswith('cookie:'):
            raw = raw.split(':', 1)[1].strip()
        if any(character in raw for character in ('\r', '\n', '\t')):
            raise CookieConfigurationError('DOUYIN_COOKIE 包含换行或制表符。请只粘贴请求标头 Cookie 的单行值，不要粘贴整组标头或 Cookie 表格。')
        jar = MozillaCookieJar(str(destination))
        for part in raw.split(';'):
            if not part.strip():
                continue
            name, separator, value = part.strip().partition('=')
            if not separator or not name or any(c.isspace() for c in name):
                raise CookieConfigurationError('DOUYIN_COOKIE 格式不正确。应为 name=value; name=value，不要填变量名、文件路径或 Copy as cURL 内容。')
            jar.set_cookie(Cookie(0, name, value, None, False, '.douyin.com', True,
                                  True, '/', True, True, None, True, None, None, {}))
        if not list(jar):
            raise CookieConfigurationError('DOUYIN_COOKIE 没有有效的 Cookie 记录。')
        jar.save(ignore_discard=True, ignore_expires=True)
        return destination
    source = cookie_source()
    if source:
        shutil.copyfile(source, destination)
        return destination
    return None

def failure_message(error):
    if isinstance(error, CookieConfigurationError):
        return '配置错误：' + str(error)
    detail = str(error).lower()
    if 'cookie' in detail:
        return '解析失败：Cookie 未配置、已失效或不被抖音接受。请更新 Render 中的 DOUYIN_COOKIE（或 Cookie 私密文件）后重试。'
    if '403' in detail or 'forbidden' in detail:
        return '解析失败：抖音拒绝服务器访问（403）。即使配置 Cookie，也可能受服务器 IP 限制。'
    if '视频过大' in detail or '100mb' in detail:
        return '下载失败：视频超过 100MB 上限。'
    if 'timeout' in detail or 'timed out' in detail or '超时' in detail:
        return '解析或下载超时，请稍后重试。'
    return '解析失败：暂时无法取得视频，请查看 Render 运行日志中的错误原因。'

@app.before_request
def protect():
    if request.method == 'POST' and request.headers.get('X-Requested-With') != 'VideoSave':
        return jsonify(error='请刷新页面重试'), 403
    if request.path not in ('/', '/health', '/api/login') and PASSWORD and not session.get('authenticated'):
        return jsonify(error='请先登录'), 401

@app.get('/')
def index():
    return render_template('index.html', logged_in=not PASSWORD or session.get('authenticated'))

@app.get('/health')
def health():
    return jsonify(status='ok')

@app.post('/api/login')
def login():
    body = request.get_json(silent=True)
    value = body.get('password', '') if isinstance(body, dict) else ''
    if not isinstance(value, str) or not hmac.compare_digest(value.encode(), PASSWORD.encode()):
        return jsonify(error='密码不正确'), 401
    session.clear()
    session['authenticated'] = True
    return jsonify(ok=True)

def download(token, url):
    target = CACHE / (token + '.mp4')
    try:
        import yt_dlp
        def limit(progress):
            if progress.get('downloaded_bytes', 0) > MAX_SIZE or time.time() - jobs[token]['created'] > 180:
                raise ValueError('视频过大或超时')
        options = {'outtmpl': str(target), 'format': 'best[ext=mp4][vcodec!=none][acodec!=none]', 'noplaylist': True, 'max_filesize': MAX_SIZE, 'socket_timeout': 15, 'retries': 1, 'quiet': True, 'progress_hooks': [limit]}
        # yt-dlp writes its cookie jar on exit. Copy read-only Render secrets
        # into an isolated temporary directory for each concurrent task.
        with tempfile.TemporaryDirectory(prefix='douyin-session-') as temporary:
            cookie_copy = prepare_cookies(temporary)
            if cookie_copy:
                options['cookiefile'] = str(cookie_copy)
            with yt_dlp.YoutubeDL(options) as downloader:
                info = downloader.extract_info(url, download=True)
        if not target.exists() or not 0 < target.stat().st_size <= MAX_SIZE:
            raise ValueError('没有可下载的视频')
        jobs[token].update(status='done', title=info.get('title') or '抖音视频', path='/media/' + target.name)
    except Exception as error:
        for path in CACHE.glob(token + '*'):
            path.unlink(missing_ok=True)
        # Never expose exception text: it can contain signed media URLs.
        app.logger.warning('Video task %s failed (%s)', token, type(error).__name__)
        if isinstance(error, CookieConfigurationError):
            app.logger.warning('Cookie configuration: %s', error)
        jobs[token].update(status='error', error=failure_message(error))
    finally:
        slots.release()

@app.post('/api/parse')
def parse():
    try:
        body = request.get_json(silent=True) or {}
        url = extract_url(str(body.get('text', '')))
    except (ValueError, AttributeError):
        return jsonify(error='请输入有效的抖音分享链接'), 400
    if not slots.acquire(blocking=False):
        return jsonify(error='服务正忙，请稍后再试'), 429
    token = uuid.uuid4().hex
    jobs[token] = dict(status='processing', created=time.time())
    pool.submit(download, token, url)
    return jsonify(id=token), 202

@app.get('/api/jobs/<token>')
def job(token):
    result = jobs.get(token)
    return (jsonify(result), 200) if result else (jsonify(error='任务已过期，请重新解析'), 404)

@app.get('/media/<name>')
def media(name):
    import re
    if not re.fullmatch(r'[a-f0-9]{32}\.mp4', name) or not (CACHE / name).is_file():
        return jsonify(error='视频已过期，请重新解析'), 404
    return send_file(CACHE / name, mimetype='video/mp4', conditional=True, as_attachment=request.args.get('download') == '1', download_name='douyin-video.mp4')

def clean_loop():
    while True:
        time.sleep(60)
        for token, value in list(jobs.items()):
            if value['status'] != 'processing' and time.time() - value['created'] > 3600:
                for path in CACHE.glob(token + '*'):
                    path.unlink(missing_ok=True)
                jobs.pop(token, None)
        for path in CACHE.iterdir():
            if path.is_file() and time.time() - path.stat().st_mtime > 7200:
                path.unlink(missing_ok=True)

threading.Thread(target=clean_loop, daemon=True).start()
if __name__ == '__main__':
    app.run(host='127.0.0.1', port=int(os.environ.get('PORT', '8787')))
