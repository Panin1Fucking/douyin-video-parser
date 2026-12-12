import hmac
import os
import secrets
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from flask import Flask, jsonify, render_template, request, send_file, session
from server import CACHE, MAX_SIZE, extract_url

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY') or secrets.token_hex(32)
app.config.update(MAX_CONTENT_LENGTH=8192, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Strict', SESSION_COOKIE_SECURE=os.environ.get('RENDER') == 'true')
PASSWORD = os.environ.get('SITE_PASSWORD', '')
jobs = {}
slots = threading.BoundedSemaphore(2)
pool = ThreadPoolExecutor(max_workers=2)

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
        with yt_dlp.YoutubeDL(options) as downloader:
            info = downloader.extract_info(url, download=True)
        if not target.exists() or not 0 < target.stat().st_size <= MAX_SIZE:
            raise ValueError('没有可下载的视频')
        jobs[token].update(status='done', title=info.get('title') or '抖音视频', path='/media/' + target.name)
    except Exception:
        for path in CACHE.glob(token + '*'):
            path.unlink(missing_ok=True)
        jobs[token].update(status='error', error='解析失败：视频可能需要登录、受平台限制或暂不支持。请尝试抖音自带的保存功能。')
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
