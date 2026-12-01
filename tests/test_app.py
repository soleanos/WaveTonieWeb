import os, tempfile, time, subprocess, unittest
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('WAVETONIE_PASSWORD','test-password-local-only-123')
os.environ.setdefault('ALLOWED_HOSTS','testserver,localhost,127.0.0.1')
from fastapi.testclient import TestClient
from app import main,media
from app.tonies import Demo, check_capacity, CloudError, normalize

class TestMedia(unittest.TestCase):
    def test_links(self):
        expected='https://www.youtube.com/watch?v=abcdefghijk'
        for url in ['https://youtu.be/abcdefghijk?t=5','https://www.youtube.com/watch?v=abcdefghijk&list=foo','https://m.youtube.com/shorts/abcdefghijk','abcdefghijk']:
            self.assertEqual(media.canonical(url),expected)
        for url in ['https://evil.com/watch?v=abcdefghijk','http://youtube.com/watch?v=abcdefghijk','https://youtube.com.evil.com/watch?v=abcdefghijk','https://youtube.com@evil.com/watch?v=abcdefghijk','file:///etc/passwd','https://www.youtube.com/playlist?list=x','https://www.youtube.com:444/watch?v=abcdefghijk','https://www.youtube.com/watch?v=../../etc']:
            with self.assertRaises(media.MediaError): media.canonical(url)
    def test_audio(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);source=p/'test.wav';out=p/'audio.mp3'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=440:duration=1',str(source)],check=True)
            self.assertTrue(1<=media.encode(source,out)<=2);self.assertGreater(out.stat().st_size,1000)
    def test_capacity(self):
        t=Demo().list()[0]
        with self.assertRaises(CloudError): check_capacity(t,5401)
        t['remaining']=None
        with self.assertRaises(CloudError): check_capacity(t,1)

class TestWeb(unittest.TestCase):
    def setUp(self):
        main.sessions.clear();main.jobs.clear();main.attempts.clear();main.searches.clear()
        self.client=TestClient(main.app,base_url='http://testserver');self.headers={'Origin':'http://testserver','X-Wave-Request':'1'}
    def post(self,path,body):return self.client.post('/api/'+path,json=body,headers=self.headers)
    def login(self): self.assertEqual(self.post('login',{'password':main.APP_KEY}).status_code,200)
    def test_security(self):
        self.assertEqual(self.client.get('/api/tonies').status_code,401)
        self.assertEqual(self.client.post('/api/login',json={'password':main.APP_KEY}).status_code,403)
        self.assertEqual(self.client.get('/api/health',headers={'Host':'evil.test'}).status_code,400)
        self.assertEqual(self.post('login',{'password':'wrong'}).status_code,401)
        self.login();self.assertEqual(self.client.post('/api/tonies/demo',json={},headers={'Origin':'http://evil.test','X-Wave-Request':'1'}).status_code,403)
        self.assertEqual(self.post('tonies/connect',{'email':'test@example.com','password':'secret'}).status_code,403)
    def test_demo_batch(self):
        self.login();d=self.post('tonies/demo',{});self.assertEqual(d.status_code,200);old=d.json()['tonies'][0]['chapters']
        body={'target':'demo:1','urls':['https://youtu.be/abcdefghijk','https://youtu.be/abcdefghijk','https://youtu.be/ABCDEFGHIJK'],'authorized':False}
        self.assertEqual(self.post('jobs',body).status_code,400)
        body['authorized']=True;self.assertEqual(self.post('jobs',body).status_code,200)
        for _ in range(60):
            job=self.client.get('/api/jobs').json()['jobs'][0]
            if job['status']=='finished':break
            time.sleep(.1)
        self.assertEqual(job['status'],'finished');self.assertEqual(len(job['items']),2);self.assertTrue(all(x['status']=='done' for x in job['items']))
        now=self.client.get('/api/tonies').json()['tonies'][0]['chapters'];self.assertEqual(now[:2],old);self.assertEqual(len(now),4)
        self.assertEqual(self.post('logout',{}).status_code,200);self.assertEqual(self.client.get('/api/jobs').status_code,401)
    def test_headers(self):
        r=self.client.get('/');self.assertEqual(r.status_code,200);self.assertIn("script-src 'self'",r.headers['Content-Security-Policy']);self.assertIn('WaveTonie',r.text)

if __name__=='__main__':unittest.main()
