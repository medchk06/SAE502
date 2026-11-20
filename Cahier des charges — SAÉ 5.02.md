
**Projet :** Déploiement automatisé et supervision d'une infrastructure d'authentification réseau centralisée (FreeRADIUS)  


---

## 1. Sujet

### 1.1 Contexte

RADIUS authentifie les utilisateurs du Wi-Fi d'entreprise (802.1X), des VPN et des équipements réseau. C'est un point unique de défaillance : si le serveur RADIUS tombe, plus personne ne peut se connecter. Sans supervision, aucune alerte n'est envoyée et l'administrateur découvre la panne par les utilisateurs. Installé à la main, le service est en outre difficile à reproduire, à documenter et à réparer.

### 1.2 Problématique

Comment déployer un service RADIUS de façon **100 % reproductible**, vérifier en continu qu'il **authentifie réellement** (et pas seulement que le conteneur tourne), et **prévenir l'administrateur** en cas de panne ?

### 1.3 Origine du sujet

[À compléter : intérêt personnel pour la sécurité réseau / besoin observé en entreprise, etc.]

### 1.4 Objectifs

- Déployer toute l'infrastructure à partir des seuls playbooks Ansible, sur une VM vierge.
- Superviser le fonctionnement réel : une sonde effectue une vraie authentification toutes les 15 s.
- Alerter automatiquement par courriel en cas de panne, puis constater le retour à la normale.
- Garantir l'idempotence : un second lancement de `site.yml` ne modifie rien (`changed=0`).
- Sécuriser l'environnement : secrets chiffrés, exposition minimale, certificats, pare-feu.
- Documenter le projet pour un technicien repreneur.

---

## 2. Architecture

### 2.1 Machine et outils

Une VM **Ubuntu Server** sous **VMware** (`vm-infra`) avec Docker, Docker Compose et Ansible.  
Ansible s'exécute sur la VM et pilote Docker via la collection `community.docker` (socket Docker). Aucun SSH vers les conteneurs : leur configuration est générée par des templates Ansible et montée en volume.

### 2.2 Plan d'adressage

Réseau Docker dédié **`infra_radius` — 172.30.50.0/24**

|Conteneur|IP|Service|Ports|
|---|---|---|---|
|`ct-radius`|172.30.50.10|FreeRADIUS|UDP 1812 (auth), 1813 (accounting), 18121 (serveur virtuel _status_)|
|`ct-probe`|172.30.50.11|Sonde Python (radclient + prometheus_client)|TCP 9100 (`/metrics`)|
|`ct-prometheus`|172.30.50.12|Prometheus (collecte, règles d'alerte)|TCP 9090|
|`ct-alertmanager`|172.30.50.13|Alertmanager (routage des alertes)|TCP 9093|
|`ct-mailpit`|172.30.50.14|Mailpit (serveur mail de test)|SMTP 1025, web 8025|
|`ct-grafana`|172.30.50.15|Grafana (tableaux de bord, HTTPS)|TCP 3000|

**Exposition :** seuls Grafana (3000) et Mailpit (8025) sont publiés, et uniquement sur `127.0.0.1` de la VM. Les ports RADIUS ne sont jamais publiés.

### 2.3 Rôle de la sonde

Toutes les 15 s, `ct-probe` :

1. envoie un `Access-Request` avec un compte de test valide (attendu : `Access-Accept`) ;
2. envoie un `Access-Request` avec un mauvais mot de passe (attendu : `Access-Reject`) ;
3. interroge le serveur virtuel _status_ (`Status-Server`) pour lire les statistiques ;
4. expose les métriques : `radius_up`, `radius_auth_ok`, `radius_reject_ok`, `radius_auth_latency_seconds`, compteurs FreeRADIUS.

### 2.4 Inventaire

|Élément|Nombre|
|---|---|
|Machine virtuelle|1|
|Conteneurs / services applicatifs|6|
|Rôles Ansible|10|
|Playbooks|4|
|Dockerfile (sonde)|1|
|`docker-compose.yml` (généré par template)|1|
|Fichier Ansible Vault|1|

---

## 3. Automatisation

### 3.1 Playbooks

|Playbook|Rôle|
|---|---|
|`site.yml`|Déploiement complet, idempotent|
|`validate.yml`|Tests : auth valide acceptée, invalide refusée, métriques présentes, cibles Prometheus `up`|
|`chaos_test.yml`|Arrêt volontaire de FreeRADIUS, attente de l'alerte, redémarrage, vérification du retour|
|`teardown.yml`|Suppression propre des conteneurs, du réseau et des fichiers générés|

### 3.2 Rôles de `site.yml` (ordre d'exécution)

1. **prerequisites** — paquets, Docker, utilisateur, arborescence
2. **security** — pare-feu ufw, autorité de test et certificat (`community.crypto`), permissions des fichiers
3. **docker_network** — réseau `infra_radius`
4. **freeradius** — `clients.conf`, comptes de test, serveur virtuel _status_, secrets issus du Vault
5. **radius_probe** — build de l'image Python, lancement du conteneur
6. **prometheus** — configuration de scrape, règles d'alerte `RadiusDown` et `RadiusAuthFailing`
7. **mailpit** — serveur mail de test
8. **alertmanager** — routage des alertes vers Mailpit
9. **grafana** — datasource et tableau de bord provisionnés par fichiers, HTTPS
10. **validation** — tests de bon fonctionnement en fin de déploiement

### 3.3 Arborescence du dépôt

```text
sae502-radius/
├── ansible.cfg
├── inventory/hosts.yml          # localhost
├── requirements.yml             # community.docker, community.crypto
├── group_vars/all/
│   ├── vars.yml
│   └── vault.yml                # chiffré (ansible-vault)
├── site.yml  validate.yml  chaos_test.yml  teardown.yml
├── roles/
│   ├── prerequisites/  security/  docker_network/  freeradius/
│   ├── radius_probe/   prometheus/  mailpit/  alertmanager/
│   └── grafana/        validation/
├── probe/                       # code Python, Dockerfile, tests pytest
├── docs/                        # Sphinx
├── CAHIER_DES_CHARGES.md
└── README.md
```

---

## 4. Liens entre les composants

|Source|Destination|Protocole / port|Usage|
|---|---|---|---|
|Ansible (VM)|Docker|socket Unix|création du réseau et des conteneurs|
|`ct-probe`|`ct-radius`|UDP 1812|`Access-Request` de test|
|`ct-probe`|`ct-radius`|UDP 18121|`Status-Server` (statistiques)|
|`ct-prometheus`|`ct-probe`|TCP 9100|scrape toutes les 15 s|
|`ct-prometheus`|`ct-alertmanager`|TCP 9093|envoi des alertes|
|`ct-alertmanager`|`ct-mailpit`|SMTP 1025|courriel d'alerte|
|`ct-grafana`|`ct-prometheus`|TCP 9090|requêtes PromQL|
|Administrateur|Grafana / Mailpit|HTTPS 127.0.0.1:3000 / HTTP 127.0.0.1:8025|consultation|

**Ordre de démarrage (`depends_on`) :** radius → probe → prometheus → alertmanager / mailpit → grafana.

---

## 5. Sécurité

|Mesure|Mise en œuvre|
|---|---|
|Secrets chiffrés|Secret partagé RADIUS, mots de passe des comptes de test et admin Grafana dans Ansible Vault. Mot de passe du Vault hors Git (`.gitignore`).|
|Exposition minimale|Ports RADIUS non publiés ; Grafana et Mailpit publiés sur `127.0.0.1` uniquement.|
|Certificats|Autorité de test et certificat autosigné générés par Ansible ; Grafana servi en HTTPS.|
|Pare-feu|ufw : refus par défaut en entrée, SSH autorisé. Docker écrivant ses propres règles iptables et contournant ufw, la publication sur `127.0.0.1` reste la protection principale.|
|Hygiène Ansible|`no_log: true` sur les tâches sensibles, fichiers de secrets en `0600`.|

---

## 6. Tests et validation

- **Tests unitaires** (pytest) sur la sonde : analyse de la sortie de `radclient` et des statistiques.
- **Tests d'intégration** (`validate.yml`) : `Access-Accept` pour un compte valide, `Access-Reject` pour un compte invalide, métriques présentes, cibles Prometheus `up`.
- **Test de panne** (`chaos_test.yml`) : arrêt de FreeRADIUS → alerte `RadiusDown` reçue dans Mailpit → redémarrage → retour à la normale.
- **Idempotence** : second lancement de `site.yml` avec `changed=0`.
- **Reproductibilité** : déploiement complet rejoué depuis un snapshot VMware de VM vierge.

---

## 7. Gestion de projet

- Dépôt GitLab, branches `dev` (développement) et `main` (version validée).
- Un ticket par rôle Ansible, regroupés en jalons ; un commit au moins par bloc de travail.
- Documentation technique générée avec Sphinx et tutoriel pour le technicien repreneur.
- Espace de veille technologique (FreeRADIUS 4, RadSec, supervision RADIUS).

### 7.1 Estimation du temps de développement (20 h)

|#|Bloc|Durée|
|---|---|---|
|0|Dépôt GitLab, tickets, structure Ansible, README|1 h|
|1|Rôles prerequisites et docker_network, Vault|2 h|
|2|Rôle freeradius (clients, comptes, serveur _status_)|3 h 30|
|3|Sonde Python, Dockerfile, tests unitaires|3 h|
|4|Rôles prometheus, alertmanager, mailpit|2 h 30|
|5|Rôle grafana (provisioning)|2 h|
|6|Rôle security (ufw, certificats, HTTPS)|1 h 30|
|7|Rôle validation, `validate.yml`, `chaos_test.yml`, `teardown.yml`|2 h|
|8|Documentation Sphinx, tutoriel, veille|1 h 30|
|9|Répétitions de la démonstration|1 h|
||**Total**|**20 h**|

**Risque principal :** la configuration de FreeRADIUS, traitée en priorité (bloc 2).

---

## 8. Démonstration prévue

1. Lancement de `site.yml` sur une VM vierge.
2. Authentification valide acceptée, invalide refusée.
3. Métriques visibles dans Grafana.
4. Arrêt de FreeRADIUS avec `chaos_test.yml`.
5. Alerte `RadiusDown` reçue dans Mailpit.
6. Redémarrage et retour à la normale, puis second lancement de `site.yml` : `changed=0`.

---

## 9. Évolutions

- Authentification EAP-PEAP (802.1X) avec les certificats déjà générés.
- Base SQL pour les utilisateurs.
- Annuaire LDAP.
- Sauvegarde automatique de la configuration.