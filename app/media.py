"""Download only canonical public YouTube video IDs, no cookies/plugins/config."""
import json, math, os, re, subprocess, sys
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

MAX_SECONDS=5400
MAX_BYTES=150*1024*1024
ID=re.compile(r'[A-Za-z0-9_-]{11}\Z')
class MediaError(Exception): pass

def canonical(value):
    value=value.strip()
    if ID.fullmatch(value): return 'https://www.youtube.com/watch?v='+value
    try:
        u=urlsplit(value); host=u.hostname
        if u.scheme!='https' or u.username or u.password or u.port not in (None,443): raise ValueError()
        if host=='youtu.be' and len(u.path.split('/'))==2: vid=u.path[1:]
        elif host in ('youtube.com','www.youtube.com','m.youtube.com','music.youtube.com'):
            if u.path=='/watch': vid=parse_qs(u.query).get('v',[''])[0]
            elif u.path.startswith(('/shorts/','/live/')) and len(u.path.split('/'))==3: vid=u.path.split('/')[-1]
            else: raise ValueError()
        else: raise ValueError()
        if not ID.fullmatch(vid): raise ValueError()
    except (ValueError,TypeError): raise MediaError('Lien YouTube vidéo invalide (HTTPS, pas de playlist seule).') from None
    return 'https://www.youtube.com/watch?v='+vid


def run(args, timeout):
    try:
        env={k:v for k,v in os.environ.items() if k in ('PATH','HOME','DENO_DIR','LANG','LC_ALL','SYSTEMROOT','WINDIR','TEMP','TMP','TMPDIR')}
        r=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,check=True,env=env)
        return r.stdout
    except subprocess.TimeoutExpired:
        raise MediaError('Délai de traitement dépassé. Vérifie le réseau puis réessaie.') from None
    except subprocess.CalledProcessError as e:
        # Never display raw stderr: URLs, filesystem paths and tokens may be present.
        msg=(e.stderr or b'').decode('utf-8','replace').lower()
        if 'sign in' in msg or 'not a bot' in msg or 'captcha' in msg:
            detail='YouTube demande une vérification de connexion. Réessaie plus tard ou utilise un fichier autorisé.'
        elif '429' in msg: detail='YouTube limite temporairement les requêtes (429). Réessaie plus tard.'
        elif '403' in msg: detail='Accès distant refusé (403). Vérifie le lien et la version de yt-dlp.'
        elif 'javascript' in msg or 'js runtime' in msg or 'signature' in msg: detail='Extraction YouTube incompatible. Vérifie yt-dlp, Deno et EJS.'
        elif 'private video' in msg or 'unavailable' in msg: detail='Vidéo privée ou indisponible.'
        else: detail='Échec du traitement (code '+str(e.returncode)+'). Vérifie le lien et les versions dans Docker.'
        raise MediaError(detail) from None
    except OSError:
        raise MediaError('Outil audio introuvable. Reconstruis le conteneur Docker.') from None


def ytdlp():
    return [sys.executable,'-m','yt_dlp','--ignore-config','--no-plugin-dirs','--no-playlist','--no-cache-dir','--no-warnings','--no-progress','--socket-timeout','20','--retries','2','--fragment-retries','2','--js-runtimes','deno']


def inspect(url):
    data=json.loads(run(ytdlp()+['--skip-download','--dump-single-json','--',canonical(url)],75))
    sec=data.get('duration')
    if data.get('is_live') or not isinstance(sec,(float,int)) or not 0<sec<=MAX_SECONDS: raise MediaError('Vidéo en direct, durée inconnue ou supérieure à 90 min.')
    return {'title':str(data.get('title') or 'Audio')[:120],'seconds':math.ceil(sec),'license':str(data.get('license') or 'Non renseignée')[:100]}


def download(url,folder):
    meta=inspect(url)
    run(ytdlp()+['--max-filesize','150M','--match-filter','!is_live & duration <= 5400','-f','bestaudio','-o',str(folder/'source.%(ext)s'),'--',canonical(url)],600)
    files=[f for f in folder.glob('source.*') if f.is_file() and f.suffix not in ('.part','.ytdl')]
    if len(files)!=1 or files[0].stat().st_size>MAX_BYTES: raise MediaError('Source absente ou supérieure à 150 Mo.')
    return files[0],meta['title']


def encode(source,output):
    # Inputs are local files only. Disable network protocols, remove extra streams/metadata.
    run(['ffmpeg','-nostdin','-v','error','-xerror','-protocol_whitelist','file,pipe','-i',str(source),'-map','0:a:0','-vn','-sn','-dn','-map_metadata','-1','-t','5401','-c:a','libmp3lame','-b:a','128k','-ar','44100','-ac','2','-id3v2_version','3',str(output)],180)
    seconds=float(run(['ffprobe','-v','error','-show_entries','format=duration','-of','default=noprint_wrappers=1:nokey=1',str(output)],20))
    if not math.isfinite(seconds) or not 0<seconds<=MAX_SECONDS: raise MediaError('Durée audio hors limite (90 min).')
    run(['ffmpeg','-nostdin','-v','error','-xerror','-i',str(output),'-f','null','-'],180)
    return math.ceil(seconds)


def search(query):
    # Flat search keeps latency low, does not download media and requires no API key.
    # The returned metadata does NOT certify a Creative Commons licence.
    try:
        raw=run(ytdlp()+['--flat-playlist','--skip-download','--dump-single-json','--','ytsearch15:'+query],75)
        data=json.loads(raw)
        out=[]; seen=set()
        for item in (data.get('entries') or []):
            if not isinstance(item,dict): continue
            vid=item.get('id')
            if not isinstance(vid,str) or not ID.fullmatch(vid) or vid in seen: continue
            seconds=item.get('duration')
            if item.get('is_live') or item.get('live_status') in ('is_live','is_upcoming'): continue
            if isinstance(seconds,(int,float)) and (not math.isfinite(seconds) or not 0<seconds<=MAX_SECONDS): continue
            seen.add(vid)
            out.append({'id':vid,'url':canonical(vid),'title':str(item.get('title') or 'Vidéo YouTube')[:200],
                        'channel':str(item.get('channel') or item.get('uploader') or 'Chaîne inconnue')[:120],
                        'seconds':math.ceil(seconds) if isinstance(seconds,(int,float)) else None,
                        'license':'Licence à vérifier sur YouTube'})
        return out[:15]
    except (MediaError,ValueError,TypeError,AttributeError) as e:
        raise MediaError('Recherche YouTube indisponible : '+str(e) if isinstance(e,MediaError) else 'Réponse YouTube illisible. Mets à jour yt-dlp.') from None
