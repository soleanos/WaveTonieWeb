"""Minimal TonieCloud adapter. Only reads and append operations are implemented."""
import re
from urllib.parse import urlsplit
import httpx

BASE = 'https://api.tonie.cloud/v2'
AUTH = 'https://login.tonies.com/auth/realms/tonies/protocol/openid-connect/token'

class CloudError(Exception):
    pass

class Unconfirmed(CloudError):
    def __init__(self, receipt):
        super().__init__('Envoi demandé, réponse incertaine. Ne renvoie pas la piste avant vérification.')
        self.receipt=receipt

class Cloud:
    def __init__(self, token, refresh=None):
        self.token, self.refresh = token, refresh

    @classmethod
    def login(cls, email, password):
        try:
            r = httpx.post(AUTH, data={'grant_type':'password','client_id':'my-tonies','scope':'openid','username':email,'password':password}, timeout=25, trust_env=False)
            r.raise_for_status()
            data = r.json()
            return cls(data['access_token'], data.get('refresh_token'))
        except (httpx.HTTPError, KeyError, ValueError):
            raise CloudError('Connexion Tonies impossible : vérifie les identifiants, le réseau ou une éventuelle évolution de MyTonies.') from None

    def request(self, method, path, body=None):
        try:
            with httpx.Client(timeout=30, trust_env=False) as c:
                r = c.request(method, BASE+path, headers={'Authorization': 'Bearer '+self.token}, json=body)
                if r.status_code == 401 and self.refresh:
                    rr = c.post(AUTH, data={'grant_type':'refresh_token','client_id':'my-tonies','refresh_token':self.refresh})
                    rr.raise_for_status(); d=rr.json(); self.token=d['access_token']; self.refresh=d.get('refresh_token',self.refresh)
                    r = c.request(method, BASE+path, headers={'Authorization':'Bearer '+self.token}, json=body)
                r.raise_for_status()
                return r.json() if r.content else None
        except (httpx.HTTPError, ValueError, KeyError):
            raise CloudError('TonieCloud ne répond pas correctement. Actualise la figurine avant toute nouvelle tentative.') from None

    def list(self):
        output=[]
        for h in self.request('GET','/households') or []:
            hid=identifier(h['id'])
            for t in self.request('GET',f'/households/{hid}/creativetonies') or []:
                output.append(normalize(t, hid, h.get('name','Foyer')))
        return output

    def append(self, target, path, title, seconds):
        current = next((t for t in self.list() if t['key']==target), None)
        check_capacity(current, seconds)
        slot = self.request('POST','/file',{})
        try:
            form=slot['request']; url=form['url']; u=urlsplit(url)
            # Never forward a bearer token to storage. Only AWS S3 endpoints over TLS.
            host=u.hostname or ''
            if u.scheme!='https' or u.username or u.password or u.port not in (None,443) or not re.fullmatch(r'(?:[a-z0-9-]+\.)*s3(?:[.-][a-z0-9-]+)*\.amazonaws\.com',host):
                raise CloudError('Hôte de stockage Tonies non reconnu. Envoi interrompu par sécurité.')
            fields=form['fields']
            with path.open('rb') as f, httpx.Client(timeout=180,trust_env=False,follow_redirects=False) as c:
                r=c.post(url,data=fields,files={'file':('audio.mp3',f,'audio/mpeg')}); r.raise_for_status()
        except (httpx.HTTPError, KeyError, TypeError, ValueError):
            raise CloudError('Le transfert du fichier vers TonieCloud a échoué.') from None
        hid, tid = target.split(':')
        # A failed/ambiguous POST must never be retried automatically.
        try:
            receipt={'file':identifier(slot['fileId']),'chapter':None}
        except (KeyError,CloudError):
            raise CloudError('Identifiant du fichier absent : chapitre non demandé.') from None
        try:
            result=self.request('POST',f'/households/{identifier(hid)}/creativetonies/{identifier(tid)}/chapters',{'title':title,'file':receipt['file']})
        except CloudError:
            raise Unconfirmed(receipt) from None
        if isinstance(result,dict) and isinstance(result.get('id'),str): receipt['chapter']=result['id']
        return receipt


def identifier(value):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}',value):
        raise CloudError('Identifiant Tonies invalide.')
    return value


def normalize(t,hid,household):
    return {'key':hid+':'+identifier(t['id']), 'name':str(t.get('name') or 'Tonie créatif'), 'household':str(household), 'remaining':t.get('secondsRemaining'), 'used':t.get('secondsPresent'), 'slots':t.get('chaptersRemaining'), 'processing':bool(t.get('transcoding')), 'processing_known':isinstance(t.get('transcoding'),bool), 'chapters':[{'id':c.get('id'),'file':c.get('file') if isinstance(c.get('file'),str) else None,'title':str(c.get('title') or 'Sans titre'),'seconds':c.get('seconds'),'processing':bool(c.get('transcoding')), 'processing_known':isinstance(c.get('transcoding'),bool)} for c in t.get('chapters',[])]}


def confirmation(figure,receipt):
    if not figure or not receipt: return 'missing'
    for c in figure['chapters']:
        if not ((receipt.get('file') and c.get('file')==receipt['file']) or (receipt.get('chapter') and c.get('id')==receipt['chapter'])): continue
        if figure['processing'] or c['processing']: return 'processing'
        sec=c.get('seconds')
        if isinstance(sec,(int,float)) and sec>0 and (c.get('processing_known') or figure.get('processing_known')): return 'ready'
        return 'processing'
    return 'missing'


def check_capacity(t,seconds):
    if not t: raise CloudError('Figurine introuvable.')
    if t['processing'] or any(c['processing'] for c in t['chapters']): raise CloudError('Une synchronisation est en cours. Actualise et réessaie ensuite.')
    if t['remaining'] is None or t['slots'] is None: raise CloudError('Capacité inconnue : ajout bloqué par précaution.')
    if seconds > float(t['remaining']) or int(t['slots']) < 1: raise CloudError('Pas assez de place sur cette figurine.')

class Demo:
    def __init__(self):
        self.data=[{'key':'demo:1','name':'Mon Tonie créatif','household':'Maison (démo)','remaining':5160,'used':240,'slots':248,'processing':False,'chapters':[{'title':'Une souris verte','seconds':120,'processing':False},{'title':'Au clair de la lune','seconds':120,'processing':False}]}]
    def list(self):
        import copy
        return copy.deepcopy(self.data)
    def append(self,target,path,title,seconds):
        t=next((x for x in self.data if x['key']==target),None); check_capacity(t,seconds)
        t['chapters'].append({'title':title,'seconds':seconds,'processing':False}); t['remaining']-=seconds; t['used']+=seconds; t['slots']-=1
