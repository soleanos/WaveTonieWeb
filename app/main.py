import os, secrets, time, threading, tempfile, logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from . import media
from .tonies import Cloud, Demo, CloudError, Unconfirmed, confirmation, check_capacity

ROOT=Path(__file__).parent
APP_KEY=os.getenv('WAVETONIE_PASSWORD','')
ALLOW_LAN=os.getenv('ALLOW_INSECURE_LAN','false').lower()=='true'
HOSTS=set(x.strip().lower() for x in os.getenv('ALLOWED_HOSTS','localhost,127.0.0.1,[::1]').split(',') if x.strip())
TTL=8*3600
app=FastAPI(title='WaveTonie Web',version='2.0.0',docs_url=None,redoc_url=None,openapi_url=None)
lock=threading.RLock()
worker=ThreadPoolExecutor(max_workers=1)
sessions={}; jobs={}; attempts={}; searches={}
logging.getLogger('httpx').setLevel(logging.WARNING)


def local_host(request):
    host=request.url.hostname or ''
    return host in ('localhost','127.0.0.1','::1')

@app.middleware('http')
async def guard(request,call_next):
    hostname=(request.url.hostname or '').lower()
    if hostname not in HOSTS and ('['+hostname+']') not in HOSTS:
        return JSONResponse({'detail':'Hôte non autorisé. Configure ALLOWED_HOSTS dans .env.'},400)
    if request.method not in ('GET','HEAD','OPTIONS'):
        expected=f'{request.url.scheme}://{request.headers.get("host","")}'
        if request.headers.get('origin')!=expected or request.headers.get('x-wave-request')!='1':
            return JSONResponse({'detail':'Requête externe refusée.'},403)
        size=request.headers.get('content-length')
        if size and (not size.isdigit() or int(size)>65536):
            return JSONResponse({'detail':'Requête trop volumineuse.'},413)
    if request.url.path.startswith('/api/') and request.url.path not in ('/api/health','/api/login','/api/session') and not session(request,False):
        return JSONResponse({'detail':'Session expirée. Reconnecte-toi.'},401)
    response=await call_next(request)
    response.headers.update({'X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Referrer-Policy':'no-referrer','Permissions-Policy':'camera=(), microphone=(), geolocation=()','Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",'Cache-Control':'no-store'})
    return response


def session(request,required=True):
    token=request.cookies.get('wave_session','')
    with lock:
        now=time.monotonic()
        for k in list(sessions):
            if sessions[k]['expires']<now and not sessions[k]['busy']: sessions.pop(k,None)
        s=sessions.get(token)
        if s and s['expires']>=now: return s
    if required: raise HTTPException(401,'Session expirée.')
    return None


def require_cloud(s):
    if not s['cloud']: raise HTTPException(409,'Connecte d’abord un compte Tonies ou ouvre le mode démo.')
    return s['cloud']


def cloud_call(fn):
    try: return fn()
    except (CloudError,media.MediaError) as e: raise HTTPException(502,str(e)) from None
    except Exception: raise HTTPException(502,'Service distant indisponible ou format inattendu.') from None

class Login(BaseModel):
    password:str=Field(max_length=256)
class Credentials(BaseModel):
    email:str=Field(min_length=3,max_length=254)
    password:str=Field(min_length=1,max_length=256)
class Batch(BaseModel):
    target:str=Field(min_length=1,max_length=260)
    urls:list[str]=Field(min_length=1,max_length=15)
    authorized:bool=False
    title:str=Field(default='',max_length=120)

@app.get('/api/health')
def health(): return {'ok':True,'version':'2.0.0'}
@app.get('/api/session')
def status(request:Request):
    s=session(request,False)
    return {'authenticated':bool(s),'connected':bool(s and s['cloud']),'demo':bool(s and isinstance(s['cloud'],Demo)),'searchConfigured':True,'safeTransport':request.url.scheme=='https' or local_host(request),'lanOverride':ALLOW_LAN}

@app.post('/api/login')
def login(data:Login,request:Request,response:Response):
    if len(APP_KEY)<20: raise HTTPException(503,'Configure WAVETONIE_PASSWORD (20 caractères minimum) dans .env puis relance Docker.')
    ip=request.client.host if request.client else 'unknown'; now=time.monotonic()
    with lock:
        for k in list(attempts):
            if attempts[k][1]<now-600: attempts.pop(k,None)
        count,stamp=attempts.get(ip,(0,now))
        if count>=8: raise HTTPException(429,'Trop de tentatives. Réessaie dans quelques minutes.')
        if not secrets.compare_digest(data.password.encode(),APP_KEY.encode()):
            attempts[ip]=(count+1,now);raise HTTPException(401,'Mot de passe WaveTonie incorrect.')
        attempts.pop(ip,None)
        for k in list(sessions):
            if sessions[k]['expires']<now and not sessions[k]['busy']: sessions.pop(k,None)
        if len(sessions)>=32: raise HTTPException(429,'Trop de sessions actives. Déconnecte un autre appareil.')
        token=secrets.token_urlsafe(32); sessions[token]={'id':token,'cloud':None,'expires':now+TTL,'busy':False}
    response.set_cookie('wave_session',token,httponly=True,samesite='strict',secure=request.url.scheme=='https',max_age=TTL,path='/')
    return {'ok':True}

@app.post('/api/logout')
def logout(request:Request,response:Response):
    s=session(request)
    with lock:
        if s['busy']: raise HTTPException(409,'Attends la fin du transfert avant de te déconnecter.')
        sessions.pop(s['id'],None); searches.pop(s['id'],None)
        for k in list(jobs):
            if jobs[k]['owner']==s['id']: jobs.pop(k,None)
    response.delete_cookie('wave_session');return {'ok':True}

@app.post('/api/tonies/connect')
def connect(data:Credentials,request:Request):
    s=session(request)
    if not (request.url.scheme=='https' or local_host(request) or ALLOW_LAN):
        raise HTTPException(403,'Connexion MyTonies bloquée sur HTTP réseau. Connecte-toi sur localhost ou utilise HTTPS. (Voir README.)')
    with lock:
        if s['busy']: raise HTTPException(409,'Transfert en cours.')
        s['busy']=True
    try:
        cloud=cloud_call(lambda:Cloud.login(data.email,data.password))
        items=cloud_call(cloud.list)
        s['cloud']=cloud
        return {'tonies':items}
    finally: s['busy']=False

@app.post('/api/tonies/demo')
def demo(request:Request):
    s=session(request)
    with lock:
        if s['busy']: raise HTTPException(409,'Transfert en cours.')
        s['cloud']=Demo()
    return {'tonies':s['cloud'].list()}

@app.post('/api/tonies/disconnect')
def disconnect(request:Request):
    s=session(request)
    with lock:
        if s['busy']: raise HTTPException(409,'Transfert en cours.')
        s['cloud']=None
    return {'ok':True}

@app.get('/api/tonies')
def tonies(request:Request):
    s=session(request); cloud=require_cloud(s)
    with lock:
        if s['busy']: raise HTTPException(409,'Un traitement est en cours. Actualise après sa fin.')
        s['busy']=True
    try:
        items=cloud_call(cloud.list)
        reconcile(s,items)
        return {'tonies':items}
    finally: s['busy']=False

@app.get('/api/search')
def search(request:Request,q:str):
    s=session(request); q=q.strip()
    if not 2<=len(q)<=120: raise HTTPException(400,'Saisis entre 2 et 120 caractères.')
    with lock:
        now=time.monotonic()
        if now-searches.get(s['id'],-100)<3: raise HTTPException(429,'Patiente quelques secondes entre deux recherches.')
        searches[s['id']]=now
    return {'results':cloud_call(lambda:media.search(q))}


def update(job,**kwargs):
    with lock: job.update(kwargs)


def reconcile(s,figures):
    # Manual refresh may confirm a previous timeout without sending anything again.
    with lock:
        for job in jobs.values():
            if job['owner']!=s['id'] or job['status']!='finished' or job['demo']!=isinstance(s['cloud'],Demo): continue
            figure=next((x for x in figures if x['key']==job['target']),None)
            for row in job['items']:
                if row['status']=='pending' and confirmation(figure,row.get('receipt'))=='ready':
                    row.update(status='done',phase=5,message='Piste retrouvée et traitée dans TonieCloud.')


def process(s,job,urls,title):
    cloud=s['cloud']; simulated=isinstance(cloud,Demo)
    try:
        for i,url in enumerate(urls):
            row=job['items'][i]; update(row,status='working',phase=1,message='Analyse du lien…')
            try:
                current=next((x for x in cloud.list() if x['key']==job['target']),None)
                check_capacity(current,1)
                if simulated:
                    update(row,title=title or 'Piste démo '+url[-11:],phase=2,message='Simulation du téléchargement…');time.sleep(.4)
                    update(row,phase=3,message='Simulation de la conversion…');time.sleep(.3)
                    cloud.append(job['target'],None,row['title'],60)
                    update(row,status='done',phase=5,message='Ajout simulé, aucun transfert réel.')
                else:
                    with tempfile.TemporaryDirectory(prefix='wave-') as td:
                        folder=Path(td)
                        update(row,phase=2,message='Téléchargement audio depuis YouTube…')
                        source,original=media.download(url,folder)
                        update(row,title=title or original,phase=3,message='Conversion et validation intégrale du MP3…')
                        out=folder/'audio.mp3'; duration=media.encode(source,out)
                        update(row,phase=4,message='Envoi vers TonieCloud…')
                        try: receipt=cloud.append(job['target'],out,title or original,duration)
                        except Unconfirmed as e: receipt=e.receipt
                    update(row,receipt=receipt,phase=5,message='Envoi demandé. Vérification du chapitre sur TonieCloud…')
                    deadline=time.monotonic()+180
                    while True:
                        try:
                            fresh=next((x for x in cloud.list() if x['key']==job['target']),None)
                            result=confirmation(fresh,receipt)
                        except CloudError: result='unreachable'
                        if result=='ready':
                            update(row,status='done',phase=5,message='Piste retrouvée et traitée dans TonieCloud. Synchronise ta Toniebox.');break
                        if time.monotonic()>=deadline:
                            update(row,status='pending',phase=5,message='Confirmation non obtenue. Actualise la figurine, ne renvoie pas la piste.');break
                        update(row,message={'processing':'Piste présente : transcodage TonieCloud en cours…','missing':'En attente de l’apparition du chapitre…','unreachable':'TonieCloud temporairement inaccessible : vérification en cours…'}[result])
                        time.sleep(5)
            except (media.MediaError,CloudError) as e: update(row,status='pending' if row.get('receipt') else 'error',message=str(e))
            except Exception: update(row,status='pending' if row.get('receipt') else 'error',message='Erreur inattendue. Actualise MyTonies avant de réessayer.')
            if row['status']!='done':
                for pending in job['items'][i+1:]: update(pending,status='skipped',message='Lot arrêté par précaution.')
                break
    finally:
        with lock: job['status']='finished';s['busy']=False

@app.post('/api/jobs')
def create_job(data:Batch,request:Request):
    s=session(request);cloud=require_cloud(s)
    if not data.authorized: raise HTTPException(400,'Confirme que le téléchargement et la réutilisation sont autorisés.')
    if data.title and len(data.urls)!=1: raise HTTPException(400,'Titre personnalisé : une seule piste à la fois.')
    try:
        urls=list(dict.fromkeys(media.canonical(u) for u in data.urls if len(u)<=500))
        if len(urls)==0 or any(len(u)>500 for u in data.urls): raise media.MediaError('Lien trop long ou absent.')
    except media.MediaError as e: raise HTTPException(400,str(e)) from None
    with lock:
        if s['busy'] or any(j['status']=='running' for j in jobs.values()): raise HTTPException(409,'Un transfert est déjà en cours. Réessaie après sa fin.')
        if any(j['owner']==s['id'] and j['target']==data.target and j['demo']==isinstance(cloud,Demo) and any(i['status']=='pending' and i['url'] in urls for i in j['items']) for j in jobs.values()):
            raise HTTPException(409,'Un ajout de cette piste reste non confirmé. Actualise MyTonies avant de renvoyer quoi que ce soit.')
        s['busy']=True
    try:
        current=next((x for x in cloud_call(cloud.list) if x['key']==data.target),None)
        cloud_call(lambda:check_capacity(current,1))
        with lock:
            if any(j['status']=='running' for j in jobs.values()): raise HTTPException(409,'Un transfert est déjà en cours.')
            for k in list(jobs)[:-39]:
                if jobs[k]['status']=='finished': jobs.pop(k,None)
            ident=secrets.token_hex(16)
            job={'id':ident,'owner':s['id'],'target':data.target,'targetName':current['name'],'demo':isinstance(cloud,Demo),'status':'running','items':[{'url':u,'status':'queued','phase':0,'message':'En attente'} for u in urls]};jobs[ident]=job
        worker.submit(process,s,job,urls,data.title.strip())
        return {'id':ident}
    except Exception:
        s['busy']=False;raise

@app.get('/api/jobs')
def list_jobs(request:Request):
    s=session(request)
    with lock:
        import copy
        return {'jobs':[copy.deepcopy({k:v for k,v in j.items() if k!='owner'}) for j in reversed(list(jobs.values())) if j['owner']==s['id']]}

@app.get('/')
def index(): return FileResponse(ROOT/'static'/'index.html')
app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')
