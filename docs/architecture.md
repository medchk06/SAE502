# Architecture

## Vue d'ensemble

```text
Administrateur (poste Windows)
   │  tunnel SSH → 127.0.0.1:3000 (Grafana) et 127.0.0.1:8025 (Mailpit)
   ▼
VM vm-infra · Ubuntu Server 26.04 · Docker + Ansible
│
├── Ansible ──socket Docker──▶ crée le réseau et les conteneurs
│
└── réseau Docker infra_radius · 172.30.50.0/24
     │
     ├── ct-grafana      .15  ──PromQL 9090──────▶ ct-prometheus
     ├── ct-prometheus   .12  ──scrape 9100 /15 s─▶ ct-probe
     │                        ──alertes 9093─────▶ ct-alertmanager
     ├── ct-alertmanager .13  ──SMTP 1025────────▶ ct-mailpit
     ├── ct-probe        .11  ──UDP 1812 + 18121─▶ ct-radius
     ├── ct-mailpit      .14
     └── ct-radius       .10  (FreeRADIUS)
```

## Machine

| Élément | Valeur |
|---|---|
| VM | `vm-infra`, Ubuntu Server 26.04 LTS, VMware, 2 vCPU, 6 Go de RAM, 30 Go |
| Logiciels | Docker Engine 29.10.1 (dépôt officiel), Docker Compose v5.8.1, ansible-core 2.20.1 |
| Collections Ansible | `community.docker`, `community.crypto`, `community.general` |
| Accès | SSH (port 22, seul port ouvert par ufw) |

Ansible tourne **sur la VM elle-même** (`ansible_connection: local`) et pilote Docker
par son **socket** : aucune connexion SSH vers les conteneurs.

## Conteneurs

| Conteneur | IP | Image | Ports internes | Rôle |
|---|---|---|---|---|
| `ct-radius` | .10 | `freeradius/freeradius-server:3.2.11` | UDP 1812, 1813, 18121 | serveur d'authentification |
| `ct-probe` | .11 | `sae502/probe:<empreinte>` (base `python:3.12-slim`) | TCP 9100 | sonde : vraie authentification toutes les 15 s |
| `ct-prometheus` | .12 | `prom/prometheus:v3.16.0` | TCP 9090 | collecte des métriques, règles d'alerte |
| `ct-alertmanager` | .13 | `prom/alertmanager:v0.35.1` | TCP 9093 | routage des alertes vers le mail |
| `ct-mailpit` | .14 | `axllent/mailpit:v1.34.0` | SMTP 1025, web 8025 | serveur mail de test |
| `ct-grafana` | .15 | `grafana/grafana:13.2.7` | HTTPS 3000 | tableau de bord |

Les versions sont **figées** dans `group_vars/all/vars.yml` (jamais `latest`).
Tous les conteneurs ont `restart: unless-stopped`.

## Réseau et ports

- Un réseau Docker dédié en mode bridge : **`infra_radius`**, `172.30.50.0/24`,
  passerelle `172.30.50.1`, **IP fixes** (plan d'adressage dans `vars.yml`).
- **Ports publiés sur la VM**, uniquement sur la boucle locale :
  - `127.0.0.1:3000` → Grafana (HTTPS)
  - `127.0.0.1:8025` → interface web de Mailpit
- **Les ports RADIUS ne sont jamais publiés** : seule la sonde les utilise, à
  l'intérieur du réseau Docker.
- **ufw** sur la VM : entrée refusée par défaut, sauf SSH.

:::{note}
Docker écrit ses propres règles iptables et contourne ufw pour les ports publiés.
C'est pourquoi les ports web sont publiés **sur 127.0.0.1 seulement** : ils ne sont
joignables que depuis la VM (et donc par tunnel SSH).
:::

## Volumes

Toutes les configurations sont **générées par Ansible** dans `/opt/sae502` puis
montées dans les conteneurs **en lecture seule** (`:ro`) : un conteneur ne peut pas
modifier sa propre configuration.

| Conteneur | Fichiers montés |
|---|---|
| `ct-radius` | `clients.conf`, `mods-config/files/authorize`, `sites-enabled/status` (dans `/etc/freeradius`) |
| `ct-probe` | `/opt/sae502/probe/secrets` → `/run/secrets` |
| `ct-prometheus` | `/opt/sae502/prometheus` → `/etc/prometheus` |
| `ct-alertmanager` | `/opt/sae502/alertmanager` → `/etc/alertmanager` |
| `ct-grafana` | provisioning, tableau de bord, `grafana.crt`, `grafana.key` |
| `ct-mailpit` | aucun |

Les **données** (historique Prometheus, base Grafana, mails) ne sont **pas
persistées** : elles sont recréées à chaque déploiement depuis zéro (voir
{doc}`limites`).

## Flux

| Source → destination | Protocole / port | Contenu |
|---|---|---|
| ct-probe → ct-radius | UDP 1812 | Access-Request de test (bon et mauvais mot de passe) |
| ct-probe → ct-radius | UDP 18121 | Status-Server (statistiques) |
| ct-prometheus → ct-probe | TCP 9100 | collecte des métriques toutes les 15 s |
| ct-prometheus → ct-alertmanager | TCP 9093 | envoi des alertes |
| ct-alertmanager → ct-mailpit | SMTP 1025 | mail FIRING puis RESOLVED |
| ct-grafana → ct-prometheus | TCP 9090 | requêtes PromQL |
| Ansible → Docker | socket Unix | création du réseau et des conteneurs |
| Administrateur → Grafana, Mailpit | tunnel SSH → 127.0.0.1 | consultation |

## Dépendances

Ordre de démarrage (`depends_on` dans le compose) :

```text
radius → probe → prometheus → alertmanager (+ mailpit)
                      ↑
                   grafana
```

`depends_on` ne gère que l'**ordre de démarrage**, pas la **santé** des services :
c'est le rôle de la sonde et du rôle `validation`.

| Si ce composant tombe | Conséquence | Comment on le voit |
|---|---|---|
| ct-radius | plus aucune authentification | alerte `RadiusDown` → mail, Grafana « HORS LIGNE » |
| ct-probe | supervision aveugle | alerte `RadiusProbeDown` |
| ct-prometheus | plus de règles ni d'alertes | Grafana sans données ; rien ne surveille Prometheus (limite) |
| ct-alertmanager | alertes calculées mais pas de mail | alertes visibles dans Grafana et Prometheus |
| ct-mailpit | mail perdu | alerte toujours visible dans Grafana |
| ct-grafana | plus de tableau de bord | les mails d'alerte fonctionnent toujours |
| serveur status (18121) | statistiques figées | alerte `RadiusStatusDown` ; `radius_up` reste juste |
