# WaveTonie Web 🎵

**Studio audio familial, auto-hébergé et responsive pour Tonies créatifs.** Projet indépendant, sans affiliation avec tonies®. Version 2.0.0 — prototype fonctionnel local, intégration cloud à valider sur un vrai compte.

## En quelques mots

Une interface web unique pour consulter les foyers et figurines créatives de ton compte MyTonies, les titres et durées des chapitres, la place disponible, rechercher des vidéos déclarées Creative Commons, sélectionner des pistes ou coller plusieurs URL et les envoyer à la figurine choisie. Le logiciel n'implémente aucune opération de suppression ou remplacement des chapitres. Le mode démo simule une figurine sans compte Tonies ni téléchargement YouTube.

> Utilise exclusivement des contenus dont tu as le droit de télécharger, convertir et transférer l'audio, et pour lesquels l'accès/téléchargement est autorisé par YouTube ou le fournisseur concerné. Une étiquette CC BY ne constitue pas à elle seule une autorisation technique de téléchargement via un client tiers. Respecte l'attribution et les conditions du service. Pas de contournement de DRM, authentification YouTube, proxy, cookies ou restriction d'accès. [Conditions YouTube](https://www.youtube.com/t/terms) · [Creative Commons sur YouTube](https://support.google.com/youtube/answer/2797468).

## 1. Démarrage Windows / Docker Desktop

Prérequis : Windows 10/11 avec Docker Desktop (conteneurs Linux), ou Linux avec Docker Engine et Compose v2. Télécharge Docker uniquement depuis [docker.com](https://www.docker.com/products/docker-desktop/). Aucune installation de Python, Deno, FFmpeg ou Node n'est nécessaire sur ton PC.

1. Extrais le ZIP entièrement, ouvre PowerShell dans le dossier `WaveTonie-Web` contenant `compose.yaml`.
2. Copie la configuration exemple :

   ```powershell
   Copy-Item .env.example .env
   notepad .env
   ```

3. Renseigne `WAVETONIE_PASSWORD` avec un mot de passe **unique et aléatoire**, d'au moins 20 caractères (par exemple généré par ton gestionnaire de mots de passe, idéalement caractères alphanumériques pour éviter les particularités de la syntaxe `.env`). Ne mets jamais le mot de passe MyTonies dans ce fichier. Aucune clé YouTube n’est nécessaire.
4. Lance :

   ```powershell
   docker compose up -d --build
   docker compose ps
   ```

5. Ouvre **http://localhost:8080**. Entre le mot de passe WaveTonie, clique « Essayer sans compte (démo) ». Le mode démo ne contacte ni YouTube pour télécharger ni Tonies pour envoyer. Tu peux essayer l'interface et coller un identifiant vidéo fictif de 11 caractères comme `https://youtu.be/abcdefghijk`. La recherche intégrée, si configurée, reste une vraie recherche.
6. Quitte le mode démo via « Déconnecter MyTonies » et entre les identifiants de ton compte sur localhost. Vérifie que les titres déjà présents correspondent à MyTonies. Commence par une courte piste autorisée, puis contrôle la présence du nouveau chapitre sur MyTonies.

Sous Linux/macOS, remplace `Copy-Item` par `cp` et `notepad` par ton éditeur. Les commandes Docker sont identiques.

### Commandes quotidiennes

```sh
docker compose up -d        # démarrer
docker compose ps          # vérifier l'état
docker compose logs --tail=80 wavetonie  # diagnostic
docker compose down         # arrêter / retirer le conteneur
```

Ne publie pas les logs ou captures contenant des données privées. Les fichiers MP3 temporaires sont supprimés après chaque traitement. Un redémarrage perd les sessions et l'historique temporaire, mais ne touche pas aux pistes dans TonieCloud. Reconnecte-toi et actualise après une interruption avant toute nouvelle tentative.

## 2. Recherche YouTube intégrée (sans clé)

La recherche utilise directement `yt-dlp` (`ytsearch15:` en mode métadonnées uniquement), sans Google Cloud, sans clé API et sans compte YouTube. Recherche une comptine, un artiste ou un titre, sélectionne les résultats ou colle des liens. Les liens externes ouvrent YouTube pour vérifier la source. Les résultats ne sont pas filtrés par licence : une mention « Creative Commons » dans une recherche ne garantit pas les droits sur un enregistrement. Vérifie la licence et l'autorisation de téléchargement avant de cocher la confirmation. Pas de contournement de connexion ni de CAPTCHA. Les évolutions de YouTube peuvent rendre la recherche temporairement indisponible ; mets à jour yt-dlp via le processus de maintenance décrit ci-dessous.

### Mise à niveau depuis la V1

1. Dans l'ancienne installation, termine les transferts et vérifie leur présence sur MyTonies. Ne relance pas une demande ambiguë.
2. `docker compose down` dans l'ancien dossier. Conserve une copie de ton `.env` et de tes certificats éventuels.
3. Extrais la V2 dans un nouveau dossier et recopie ton `.env` existant (et `certs/` si HTTPS). La variable `YOUTUBE_API_KEY` est ignorée et peut être supprimée.
4. `docker compose up -d --build` dans le nouveau dossier (ou la commande HTTPS habituelle). Reconnecte-toi et actualise tes figurines. Les sessions et historiques de transferts V1 ne sont pas conservés ; les contenus distants ne sont pas effacés.

## 3. Utilisation

- Sélectionne une figurine. Les titres, durées et capacité viennent du cloud (90 minutes maximum par Tonie créatif en règle générale). Aucun accès direct au contenu du lecteur ni à sa carte SD.
- Recherche, vérifie la source et la licence, clique « Ajouter » pour construire ta sélection ; ou colle jusqu'à 15 URL vidéo, une par ligne. Les doublons d'un même lot sont retirés. Tu peux donner un titre personnalisé à une piste unique.
- Coche l'attestation de droits, confirme le nom de la destination et lance. Un traitement à la fois sur le serveur ; le navigateur consulte son état toutes les 2 secondes. Fermer l'onglet n'arrête pas le serveur.
- Chaque piste est convertie en MP3 CBR 128 kb/s, 44,1 kHz, stéréo, sans métadonnées source, puis décodée intégralement pour vérification. La durée réelle est contrôlée avant envoi. Limites : 90 min et 150 Mo pour la source, espace temporaire et délais de traitement bornés. Le serveur tente de déterminer le titre, mais ne télécharge pas de miniature ni de vidéo entière par choix de format audio.
- Envoi via TonieCloud : demande d'un emplacement de stockage, dépôt du MP3, ajout d'un nouveau chapitre. L'ajout est demandé à la fin de la liste sans PATCH ni DELETE. Tonies effectue son propre transcodage. Chaque demande est ensuite vérifiée par lecture de TonieCloud, à partir de l’identifiant du fichier ou du chapitre renvoyé. Le statut « Cloud confirmé » exige la présence de la piste, une durée positive et un état de transcodage terminé observé. Il ne garantit pas le téléchargement physique sur la Toniebox.
- Le lot s'arrête au premier échec pour éviter les doublons ou de dépasser la capacité. La confirmation de chaque piste (y compris la dernière) est interrogée toutes les 5 secondes environ, pendant 3 minutes au maximum hors durée d’une requête réseau. Si elle reste inconnue, le statut devient « À vérifier » et le lot s’arrête. Le bouton Actualiser relit les chapitres et peut confirmer un envoi tardif dans la même session sans nouvelle écriture. Une demande ambiguë n’est jamais renvoyée automatiquement.
- Pour récupérer le contenu sur la box, suis la procédure de synchronisation adaptée à ton modèle de Toniebox sur [l'assistance Tonies](https://support.tonies.com/), avec une connexion Wi-Fi active. La figurine ne stocke pas elle-même le MP3.

Les titres et durées des chapitres existants sont consultables, pas leurs fichiers sonores : aucune extraction depuis TonieCloud n'est implémentée. Pour réorganiser ou supprimer, utilise MyTonies. Pour les lots récurrents, l'application ne déduplique pas les chansons déjà présentes (les titres ne sont pas un identifiant fiable).

## 4. Accès depuis le téléphone

Sur le téléphone, `localhost` désigne le téléphone lui-même ! Utilise l'adresse IP de ton PC sur le même Wi-Fi. Sous Windows, `ipconfig` puis relève l'adresse IPv4 de l'adaptateur Wi-Fi/Ethernet (exemple fictif `192.168.1.42`).

**Option recommandée : HTTPS sur réseau privé.** N'expose pas le service publiquement. Tu peux utiliser le fichier `compose.https.yaml` fourni et un certificat local de confiance. Exemple avec [mkcert](https://github.com/FiloSottile/mkcert) sur Windows : installe mkcert depuis sa source officielle, puis :

```powershell
mkcert -install
New-Item -ItemType Directory -Force certs
mkcert -cert-file certs/cert.pem -key-file certs/key.pem localhost 127.0.0.1 192.168.1.42
```

Adapte l'IP à ton PC. Dans `.env` :

```dotenv
BIND_ADDRESS=192.168.1.42
ALLOWED_HOSTS=localhost,127.0.0.1,192.168.1.42
ALLOW_INSECURE_LAN=false
```

Lance `docker compose -f compose.yaml -f compose.https.yaml up -d --build`. Adresse téléphone **https://192.168.1.42:8080**. Pour que le téléphone fasse confiance au certificat, il faut lui installer la **partie publique** de l'autorité locale `rootCA.pem` (emplacement via `mkcert -CAROOT`) selon iOS/Android, puis activer la confiance complète si nécessaire. **Ne transfère jamais `rootCA-key.pem`** ni la clé privée du serveur. N'ignore pas un avertissement TLS. Pour revenir au mode PC, rétablis la configuration `.env` par défaut et relance avec `docker compose up -d --force-recreate`.

L'alternative pour un usage durable : Tailscale/VPN privé et reverse proxy HTTPS. Dans ce cas, configure le proxy pour conserver le Host et transmettre le schéma HTTPS, puis adapte Uvicorn pour ne faire confiance qu'à l'IP du proxy (`--proxy-headers --forwarded-allow-ips <IP_PROXY>` au lieu de `--no-proxy-headers`), jamais à `*`. Bloque l'accès direct au backend. Cette variante dépend de ton réseau et n'est pas fournie préconfigurée.

**Option HTTP pour tester sur un Wi-Fi privé :** même réglage `BIND_ADDRESS` et `ALLOWED_HOSTS`, puis `docker compose up -d --force-recreate`. Ouvre `http://192.168.1.42:8080`. Par défaut, la vraie connexion MyTonies est bloquée via une IP LAN HTTP. Tu peux tester le mode démo avec un mot de passe WaveTonie jetable. `ALLOW_INSECURE_LAN=true` autorise exceptionnellement la connexion réelle, mais les identifiants et le cookie circulent sans chiffrement sur le réseau : **déconseillé**. Ne l'active jamais sur un réseau partagé, invité ou public.

Si le téléphone ne voit pas le serveur : pare-feu Windows, profil réseau privé, autorisation Docker/port 8080 sur le réseau local uniquement, isolation Wi-Fi invités, IP correcte. Ne redirige pas le port de ta box Internet. Si tu as lié le port uniquement à l'IP LAN, l'URL localhost peut ne plus répondre : utilise l'IP LAN sur le PC aussi.

## 5. Mettre sur GitHub

Crée un dépôt GitHub vide **privé** au départ (aucun README généré si tu veux pousser directement). Depuis le dossier :

```powershell
git init -b main
git add .
git status --short
git commit -m "Initial WaveTonie Web"
git remote add origin https://github.com/TON-COMPTE/wavetonie-web.git
git push -u origin main
```

Inspecte impérativement `git status --short` avant le commit : `.env`, `certs/`, MP3, logs et caches sont ignorés. Si un secret a été commité par erreur, révoque-le/change-le immédiatement ; une suppression du fichier seule ne suffit pas à le retirer de l'historique. Aucun identifiant Tonies, clé API ou token GitHub n'est inclus dans cette archive. Aucun push n'a été exécuté pour toi.

### Dépendances et mises à jour

- `requirements.txt` fixe les versions directes, dont `yt-dlp[default]` (inclut le composant EJS compatible via les dépendances). Python 3.13, Deno 2.6.0 et FFmpeg depuis les dépôts Debian signés. Les versions transitives sont résolues lors du build, **pas** verrouillées par hashes. Pour une reproductibilité stricte, adopte un lockfile avec hashes multi-plateforme et des digests d'images, après un premier build vérifié.
- `.github/dependabot.yml` vérifie pip quotidiennement et Docker/GitHub Actions chaque semaine. Dependabot ouvre des PR ; il ne déploie pas ton PC tout seul. Active aussi les alertes et mises à jour de sécurité dans Settings → Code security. Les notifications GitHub peuvent t'avertir.
- `.github/workflows/ci.yml` construit l'image, exécute les tests, vérifie JavaScript et lance `pip-audit`. Exécution sur les push/PR, manuellement et chaque semaine. Les actions sont référencées par tag, non par SHA immuable ; pour renforcer la chaîne d'approvisionnement, fixe leurs SHA après vérification. Le workflow n'a besoin d'aucun secret Tonies/YouTube.
- Configure une protection de `main` avec le contrôle `test` obligatoire, quand disponible sur ton plan. Je déconseille la fusion aveugle des dépendances : un nouveau paquet peut être compromis même sans CVE connue. Relis et fusionne les PR après vérifications. Si tu veux une automatisation poussée, préfère des PR testées et une mise à jour supervisée plutôt qu'un auto-updater root ou Watchtower avec accès au socket Docker.

Après fusion, récupère et reconstruis :

```sh
git pull --ff-only
docker compose build --pull --no-cache
docker compose up -d --force-recreate
```

Avec HTTPS, ajoute `-f compose.yaml -f compose.https.yaml` à chaque commande `docker compose`. Vérifie la santé, le mode démo et un envoi autorisé court. Pour revenir à un commit validé, crée une branche de récupération à ce commit et reconstruis. Les pistes Tonies ne sont pas effacées par une mise à jour.

Pour inspecter les versions :

```sh
docker compose exec wavetonie python -m yt_dlp --version
docker compose exec wavetonie deno --version
docker compose exec wavetonie ffmpeg -version
docker compose exec wavetonie python -m pip list
```

Si YouTube change son protocole, une nouvelle version yt-dlp peut être nécessaire : [releases officielles](https://github.com/yt-dlp/yt-dlp/releases) et [EJS](https://github.com/yt-dlp/yt-dlp/wiki/EJS). Aucun téléchargement de scripts de mise à jour à l'exécution, aucun cookie ou token YouTube, aucun contournement des restrictions. Une version récente ne garantit pas la disponibilité de toutes les vidéos.

## 6. Déploiement durable

GitHub Pages héberge des fichiers statiques ; il ne peut ni lancer le backend Python, ni FFmpeg ni yt-dlp. Tu peux y publier une documentation ou une maquette, mais évite d'y placer les identifiants et ne sépare pas le frontend du backend sans repenser l'authentification et CORS. Pour ton usage, un Docker sur le PC, mini-PC ou NAS, accessible via un VPN privé, est le plus simple. Un VPS est possible, mais exige TLS, authentification, mises à jour, limitation des ressources et contrôle d'accès ; des plateformes cloud peuvent aussi bloquer les téléchargements YouTube ou leurs propres conditions peuvent les interdire. Pas de déploiement public sans audit supplémentaire.

## 7. Sécurité et limites

| Mesure | Mise en œuvre |
|---|---|
| Isolation | utilisateur non-root 10001, système de fichiers en lecture seule, tmpfs limité, capacités Linux supprimées, aucun montage du socket Docker, limites CPU/RAM/processus |
| Accès | mot de passe distinct, session aléatoire en mémoire, cookie HttpOnly/SameSite Strict/Secure sous HTTPS, expiration 8 h, limitation des tentatives, hôtes autorisés |
| Web | contrôle Origin et en-tête spécifique pour POST, pas de CORS permissif, CSP, aucun CDN ni insertion HTML distante |
| Tonies | mot de passe utilisé pour échanger les tokens sur HTTPS, tokens en mémoire, accès en lecture et ajout seulement ; stockage AWS via URL présignée vérifiée, pas de transfert du bearer au stockage |
| Téléchargement | URL normalisée vers YouTube, aucun shell, configuration et plugins yt-dlp désactivés, environnement des sous-processus filtré (sans clé API ni mot de passe WaveTonie), pas de cookies, pas de scripts distants EJS, délais et taille bornés |
| Audio | conversion avec FFmpeg sans flux vidéo, sous-titres ou métadonnées ; validation intégrale ; fichiers temporaires supprimés |
| Maintenance | sources lisibles, versions directes fixées, Dependabot, tests et audit de dépendances en CI |

Il n'est pas possible de garantir zéro virus ou zéro faille. Les paquets tiers, images et parseurs multimédia ont leur propre chaîne d'approvisionnement. `pip-audit` contrôle les vulnérabilités connues, pas les logiciels malveillants inconnus. Le conteneur n'est pas une frontière de sécurité absolue et n'impose pas de filtrage réseau sortant complet. Le mot de passe WaveTonie est dans `.env` local et l'environnement du conteneur, accessibles à l'administrateur Docker ; les protéger. Le mode mono-utilisateur est destiné au foyer, pas à une plateforme multi-locataires. Le code n'a pas reçu d'audit professionnel.

L'API TonieCloud utilisée est non officiellement supportée pour ce client et peut évoluer ; le flux de connexion ou les endpoints peuvent ne plus fonctionner, notamment avec un compte exigeant une authentification différente. Le code se fonde sur la documentation et les échanges du projet `tonie-api` (version récente : `get_households`, `get_all_creative_tonies_by_household`, `upload_file_to_tonie`), mais ne reprend pas sa dépendance pour pouvoir contrôler erreurs et hôtes. Le client accepte les hôtes AWS S3 documentés par ce projet ; si Tonies change de fournisseur, il refuse l'envoi par précaution.

### Dépannage

| Symptôme | Action |
|---|---|
| Hôte non autorisé | Ajouter l'IP/nom exact à ALLOWED_HOSTS, recréer le conteneur |
| Connexion Tonies refusée | Vérifier HTTPS et identifiants sur MyTonies, puis logs ; si l'API a évolué, ne pas multiplier les tentatives |
| Recherche indisponible | Consulter le message affiché, vérifier le réseau et les versions yt-dlp/Deno/EJS, réessayer plus tard |
| Traitement audio impossible | Vérifier URL publique autorisée, durée et versions yt-dlp/Deno ; certains flux sont inaccessibles |
| Capacité inconnue / transcodage | Actualiser MyTonies et attendre que le cloud termine |
| Ajout non confirmé | Vérifier la liste dans MyTonies avant de réessayer ; aucune relance automatique |
| Session expirée | Reconnecter l'application et MyTonies |

## 8. Structure et tests

```text
WaveTonie-Web/
├── app/
│   ├── main.py           # routes, sécurité, sessions, file d'attente
│   ├── media.py          # URL, recherche, téléchargement, conversion
│   ├── tonies.py         # adaptateur TonieCloud et mode démo
│   └── static/           # interface responsive HTML/CSS/JS
├── tests/test_app.py    # tests locaux sans compte ni réseau
├── .github/             # CI et Dependabot
├── Dockerfile
├── compose.yaml
├── compose.https.yaml
├── requirements.txt
├── .env.example
└── README.md
```

Pour les tests dans Docker, depuis PowerShell ou Bash avec Docker disponible (Bash ci-dessous) :

```sh
docker build -t wavetonie:test .
docker run --rm -e WAVETONIE_PASSWORD=test-password-local-only-123 -v "$PWD/tests:/app/tests:ro" wavetonie:test python -m unittest discover -s tests -v
```

**Vérifications V2 :** tests unitaires et d’intégration locale, y compris recherche avec réponse yt-dlp simulée, confirmation par identifiant, transcodage, délai dépassé, reprise en lecture seule et lot démo sans effacement. Compilation Python et vérification de syntaxe JavaScript. Chromium : test de rendu et de sélection avec réponses API simulées, contrôle de largeur à 390 px ; la navigation HTTP réelle a été bloquée dans cet environnement. Docker, YouTube réel et un compte MyTonies réel ne sont pas disponibles ici. Le mode démo ne valide pas les services distants. La CI est fournie mais n’a pas été exécutée sur GitHub.

### Comprendre les états de transfert

| État | Signification |
|---|---|
| En cours | Analyse, téléchargement, conversion, envoi ou vérification. La barre d’étapes n’est pas un pourcentage d’octets. |
| Cloud confirmé | Le nouveau chapitre est identifié sur TonieCloud et son traitement est terminé selon les informations retournées. |
| À vérifier | Le serveur ne peut pas confirmer le résultat ; ne renvoie pas la piste. Actualise la figurine ou vérifie MyTonies. |
| Échec | Une étape a échoué. Vérifie les informations affichées et MyTonies avant toute nouvelle tentative. |
| Simulé | Aucun envoi réel. |

Une fois le chapitre prêt, synchronise la Toniebox sur son Wi-Fi puis pose la figurine. Consulte [l’aide Tonies](https://support.tonies.com/hc/fr-fr/articles/29036477098898-Lecture-de-nouveaux-contenus). Le serveur ne sait pas si la piste a été effectivement téléchargée et lue par la box.

### Avertissements Firefox

Les messages `moz-extension://`, `contentscript.js`, `inpage.js` ou `metamask-multichain-provider` proviennent généralement d’une extension. Essaie une fenêtre privée sans extension et consulte l’onglet Réseau pour voir la réponse `/api/search`. Ne désactive pas la CSP pour les masquer. Les messages d’erreur de recherche sont affichés directement dans le panneau et ne requièrent pas une clé API.
