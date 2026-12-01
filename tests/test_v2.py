import json, tempfile, unittest, os
from pathlib import Path
from unittest.mock import patch
from app import media, main
from app.tonies import confirmation, normalize, Unconfirmed

class V2(unittest.TestCase):
    def test_search_no_key(self):
        data={'entries':[{'id':'abcdefghijk','title':'Example','duration':30,'channel':'Artist'},{'id':'abcdefghijk'},{'id':'ABCDEFGHIJK','duration':9999},{'id':'malicious/invalid'},{'id':'01234567890','is_live':True},None]}
        with patch.object(media,'run',return_value=json.dumps(data).encode()) as run:
            out=media.search('test --option')
            self.assertEqual(len(out),1)
            self.assertEqual(out[0]['seconds'],30)
            self.assertIn('vérifier',out[0]['license'])
            self.assertEqual(run.call_args.args[0][-2:],['--','ytsearch15:test --option'])
    def test_cloud_match(self):
        raw={'id':'t','transcoding':False,'chapters':[{'id':'old','file':'old','title':'Titre','seconds':10,'transcoding':False},{'id':'new','file':'file','title':'Titre','seconds':0,'transcoding':True}]}
        self.assertEqual(confirmation(normalize(raw,'h','H'),{'file':'missing'}),'missing')
        self.assertEqual(confirmation(normalize(raw,'h','H'),{'file':'file'}),'processing')
        raw['chapters'][1].update(seconds=10,transcoding=False)
        self.assertEqual(confirmation(normalize(raw,'h','H'),{'file':'file'}),'ready')
        self.assertEqual(confirmation(normalize(raw,'h','H'),{'chapter':'new'}),'ready')
        del raw['transcoding'];del raw['chapters'][1]['transcoding']
        self.assertEqual(confirmation(normalize(raw,'h','H'),{'file':'file'}),'processing')
    def test_real_path_mock_confirm_or_timeout(self):
        class Fake:
            def __init__(self,ready,ambiguous=False): self.ready=ready;self.ambiguous=ambiguous;self.sent=0
            def list(self):
                c={'id':'t','secondsRemaining':1000,'secondsPresent':0,'chaptersRemaining':4,'transcoding':False,'chapters':[]}
                if self.sent and self.ready:c['chapters']=[{'id':'new','file':'f','seconds':10,'transcoding':False}]
                return [normalize(c,'h','H')]
            def append(self,*args):
                self.sent+=1
                if self.ambiguous:raise Unconfirmed({'file':'f'})
                return {'file':'f'}
        for ready,ambiguous in [(True,False),(True,True),(False,True)]:
            c=Fake(ready,ambiguous);s={'cloud':c,'id':'owner','busy':True};j={'owner':'owner','target':'h:t','status':'running','demo':False,'items':[{'status':'queued'},{'status':'queued'}]}
            with patch.object(media,'download',return_value=(Path('/tmp/a'),'Track')),patch.object(media,'encode',return_value=10),patch.object(main.time,'monotonic',side_effect=[0,181,362,543]),patch.object(main.time,'sleep'):
                main.process(s,j,['url','url2'],'')
            self.assertEqual(j['status'],'finished');self.assertFalse(s['busy']);self.assertEqual(j['items'][0]['status'],'done' if ready else 'pending')
            if not ready:
                self.assertEqual(c.sent,1);self.assertEqual(j['items'][1]['status'],'skipped')
                c.ready=True
                with patch.dict(main.jobs,{'test':j}):main.reconcile(s,c.list())
                self.assertEqual(j['items'][0]['status'],'done');self.assertEqual(c.sent,1)
