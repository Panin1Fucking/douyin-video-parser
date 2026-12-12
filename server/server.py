"""Local development server. Put behind HTTPS and authentication before deployment."""
import json
import re
import threading
import time
import uuid
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / 'cache'
CACHE.mkdir(exist_ok=True)
LOCK = threading.BoundedSemaphore(2)
MAX_SIZE = 100 * 1024 * 1024


def extract_url(text):
    for candidate in re.findall(r'https?://[^\s<>"\u3000]+', text):
        candidate = candidate.rstrip('，。；！）)】')
        parsed = urlsplit(candidate)
        host = (parsed.hostname or '').lower()
        if (host == 'douyin.com' or host.endswith('.douyin.com')) and not parsed.username and parsed.port in (None, 80, 443):
            return candidate
    raise ValueError('请输入有效的抖音分享链接')


def cleanup():
    for path in CACHE.iterdir():
        if path.is_file() and time.time() - path.stat().st_mtime > 3600:
            path.unlink(missing_ok=True)


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(CACHE), **kwargs)

    def reply(self, status, body):
        data = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        # Expose only generated MP4 files; never directory listings.
        if not re.fullmatch(r'/[a-f0-9]{32}\.mp4', self.path):
            self.send_error(404)
            return
        super().do_GET()

    def do_HEAD(self):
        if not re.fullmatch(r'/[a-f0-9]{32}\.mp4', self.path):
            self.send_error(404)
            return
        super().do_HEAD()

    def do_POST(self):
        if self.path != '/api/parse':
            self.reply(404, {'error': '接口不存在'})
            return
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 8192:
                raise ValueError('分享内容过长或为空')
            payload = json.loads(self.rfile.read(size))
            url = extract_url(str(payload.get('text', '')))
        except (ValueError, AttributeError):
            self.reply(400, {'error': '请输入有效的抖音分享链接，内容不超过 2000 字'})
            return
        if not LOCK.acquire(blocking=False):
            self.reply(429, {'error': '正在处理其他视频，请稍后再试'})
            return
        token = uuid.uuid4().hex
        target = CACHE / (token + '.mp4')
        try:
            import yt_dlp
            cleanup()

            def limit(progress):
                if progress.get('downloaded_bytes', 0) > MAX_SIZE:
                    raise ValueError('视频超过 100MB')

            options = {
                'outtmpl': str(target), 'format': 'best[ext=mp4][vcodec!=none][acodec!=none]',
                'noplaylist': True, 'max_filesize': MAX_SIZE, 'socket_timeout': 20,
                'retries': 1, 'quiet': True, 'progress_hooks': [limit],
            }
            with yt_dlp.YoutubeDL(options) as downloader:
                info = downloader.extract_info(url, download=True)
            if not target.exists() or target.stat().st_size == 0:
                raise ValueError('未获得可下载的视频')
            self.reply(200, {'video': {'title': info.get('title') or '抖音视频', 'path': '/' + target.name}})
        except Exception:
            for path in CACHE.glob(token + '*'):
                path.unlink(missing_ok=True)
            self.reply(422, {'error': '解析失败：视频可能受访问限制、需要登录或暂不支持。请先尝试抖音自带的保存功能。'})
        finally:
            LOCK.release()


if __name__ == '__main__':
    print('开发后端已启动：http://127.0.0.1:8787（Ctrl+C 停止）')
    ThreadingHTTPServer(('127.0.0.1', 8787), Handler).serve_forever()
