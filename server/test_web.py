import os
import unittest
from unittest.mock import patch

os.environ['SITE_PASSWORD'] = 'local-test-password'
import web


class WebsiteTest(unittest.TestCase):
    def test_login_and_download_flow(self):
        client = web.app.test_client()
        headers = {'X-Requested-With': 'VideoSave'}
        self.assertEqual(client.get('/').status_code, 200)
        self.assertEqual(client.get('/health').status_code, 200)
        self.assertEqual(client.get('/api/jobs/missing').status_code, 401)
        self.assertEqual(client.post('/api/login', json={'password': 'wrong'}, headers=headers).status_code, 401)
        self.assertEqual(client.post('/api/login', json={'password': 'local-test-password'}, headers=headers).status_code, 200)
        self.assertEqual(client.post('/api/parse', json={'text': 'https://example.com'}, headers=headers).status_code, 400)
        with patch.object(web.pool, 'submit') as submit:
            response = client.post('/api/parse', json={'text': 'https://v.douyin.com/example/'}, headers=headers)
            self.assertEqual(response.status_code, 202)
            token = response.json['id']
            self.assertEqual(client.get('/api/jobs/' + token).json['status'], 'processing')
            submit.assert_called_once()
        web.slots.release()
        path = web.CACHE / (token + '.mp4')
        try:
            path.write_bytes(b'0123456789')
            response = client.get('/media/' + path.name, headers={'Range': 'bytes=2-5'})
            self.assertEqual(response.status_code, 206)
            self.assertEqual(response.data, b'2345')
            response.close()
            response = client.get('/media/' + path.name + '?download=1')
            self.assertIn('attachment', response.headers['Content-Disposition'])
            response.close()
        finally:
            path.unlink(missing_ok=True)
            web.jobs.pop(token, None)


if __name__ == '__main__':
    unittest.main()
