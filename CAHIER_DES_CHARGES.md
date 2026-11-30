# Cahier des charges — SAÉ 5.02

**Projet :** Déploiement automatisé et supervision d'un serveur d'authentification réseau (FreeRADIUS)  
**Auteur :** Mohammed-Islam Choukri — BUT Réseaux & Télécommunications, 3e année  
**Encadrant :** P. Martini — IUT de Roanne  
**Dépôt GitHub :** https://github.com/medchk06/SAE502  
**Version :** 2.0 — 29 novembre 2026

| Version | Date | Modification |
|---|---|---|
| 1.0 | 19/11/2026 | Première version |
| 1.1 | 20/11/2026 | Périmètre ajusté à 20 h, EAP en extension |
| 2.0 | 29/11/2026 | CDC complet après validation du sujet : méthode RADIUS, sonde, règles d'alerte, idempotence, estimation par rôle et par tâche |

---

## 1. Sujet

### 1.1 Contexte

RADIUS authentifie les utilisateurs du Wi-Fi d'entreprise (802.1X), des VPN et des équipements réseau. C'est un point unique de défaillance : s'il tombe, plus personne ne se connecte. Un serveur peut aussi être démarré alors que les authentifications échouent (secret partagé erroné, fichier de comptes cassé) : un simple contrôle « le conteneur tourne » ne le détecte pas. Installé à la main, le service est en outre difficile à reproduire et à réparer.

### 1.2 Problématique

Comment déployer un service RADIUS de façon **100 % reproductible**, vérifier en continu qu'il **authentifie réellement**, et **prévenir l'administrateur** en cas de panne ?

### 1.3 Périmètre

- **Socle (20 h)** : tout ce qui est nécessaire à la démonstration. Décrit dans les parties 2 à 8.
- **Extensions** : réalisées seulement si le socle est terminé et validé. Décrites en partie 9.

---

## 2. Architecture

### 2.1 Machine

| Élément | Valeur |
|---|---|
| VM | `vm-infra` — Ubuntu Server 26.04 LTS sous VMware, 2 vCPU, 6 Go RAM, 30 Go disque |
| Logiciels | Docker Engine, plugin Docker Compose v2, Ansible, collections `community.docker`, `community.crypto`, `community.general` |
| Pilotage | Ansible s'exécute sur la VM (inventaire `localhost`, connexion `local`) et pilote Docker via le socket. Aucun SSH vers les conteneurs : leur configuration est générée par des templates et montée en volume. |
| Images | Images officielles avec un **tag de version fixe** défini dans `group_vars` (jamais `latest`), pour garantir la reproductibilité. |

### 2.2 Réseau Docker

Réseau défini dans le `docker-compose.yml` généré par Ansible :

| Paramètre | Valeur |
|---|---|
| Nom | `infra_radius` |
| Pilote | `bridge` |
| Sous-réseau | `172.30.50.0/24` |
| Passerelle | `172.30.50.1` |
| DNS | Serveur DNS intégré de Docker (`127.0.0.11`) : chaque service est joignable par son nom |

**Pourquoi des IP fixes ?** FreeRADIUS n'accepte une requête que si l'adresse source est déclarée comme client dans `clients.conf`. La sonde doit donc avoir une IP connue (`172.30.50.11/32`). Les autres composants s'adressent par nom DNS, et les IP fixes rendent le plan d'adressage lisible.

### 2.3 Conteneurs, IP, noms DNS et ports

| Conteneur | Nom DNS | IP | Image | Ports internes | Publié sur la VM |
|---|---|---|---|---|---|
| `ct-radius` | `radius` | 172.30.50.10 | `freeradius/freeradius-server` (3.2.x) | UDP 1812 (auth), 1813 (accounting), 18121 (status) | Non |
| `ct-probe` | `probe` | 172.30.50.11 | image construite (Python 3.12 + `freeradius-utils`) | TCP 9100 (`/metrics`) | Non |
| `ct-prometheus` | `prometheus` | 172.30.50.12 | `prom/prometheus` | TCP 9090 | Non |
| `ct-alertmanager` | `alertmanager` | 172.30.50.13 | `prom/alertmanager` | TCP 9093 | Non |
| `ct-mailpit` | `mailpit` | 172.30.50.14 | `axllent/mailpit` | SMTP 1025, HTTP 8025 | `127.0.0.1:8025` |
| `ct-grafana` | `grafana` | 172.30.50.15 | `grafana/grafana` | HTTPS 3000 | `127.0.0.1:3000` |

Les ports RADIUS ne sont **jamais publiés**. Grafana et Mailpit ne sont publiés que sur `127.0.0.1` : depuis le poste hôte, l'administrateur y accède par tunnel SSH (`ssh -L 3000:127.0.0.1:3000 -L 8025:127.0.0.1:8025 vm-infra`). Toutes les vérifications sont aussi faisables en terminal (`curl` sur les API de Prometheus et de Mailpit).

### 2.4 Flux

| # | Source | Destination | Protocole / port | Usage |
|---|---|---|---|---|
| F1 | Ansible (VM) | Docker | socket Unix | création du réseau et des conteneurs |
| F2 | `ct-probe` | `radius` | UDP 1812 | `Access-Request` de test (toutes les 15 s) |
| F3 | `ct-probe` | `radius` | UDP 18121 | `Status-Server` (statistiques) |
| F4 | `ct-prometheus` | `probe` | TCP 9100 | collecte des métriques (15 s) |
| F5 | `ct-prometheus` | `alertmanager` | TCP 9093 | envoi des alertes |
| F6 | `ct-alertmanager` | `mailpit` | SMTP 1025 | courriel d'alerte et de résolution |
| F7 | `ct-grafana` | `prometheus` | TCP 9090 | requêtes PromQL |
| F8 | Administrateur | Grafana / Mailpit | HTTPS 3000 / HTTP 8025 via `127.0.0.1` | consultation |
| F9 | Tous les conteneurs | `127.0.0.11` | UDP/TCP 53 | résolution des noms (DNS Docker) |

**Ordre de démarrage (`depends_on`) :** radius → probe → prometheus → alertmanager / mailpit → grafana.

---

## 3. Méthode RADIUS retenue : PAP

### 3.1 Choix

La sonde testera l'authentification **PAP** (`User-Name` + `User-Password`), avec l'attribut **`Message-Authenticator`** obligatoire sur chaque requête. Ce choix sera confirmé par un prototype au début du rôle `freeradius`.

### 3.2 Justification

| Méthode | Stockage requis côté serveur | Testable par `radclient` | Décision |
|---|---|---|---|
| **PAP** | mot de passe **haché** possible (`Crypt-Password`, SHA-512) | oui | **retenue pour le socle** |
| CHAP | mot de passe **en clair** obligatoire | oui | rejetée : impose le stockage en clair |
| MSCHAPv2 | mot de passe en clair ou hachage NT (MD4, faible) | oui | rejetée : stockage faible |
| EAP (PEAP, TTLS) | dépend de la méthode interne | non (`eapol_test` nécessaire) | **extension E1** |

- **Sécurité du stockage** : PAP est la seule méthode qui permet de stocker les mots de passe **hachés** côté serveur. Le serveur reçoit le mot de passe, le hache et compare.
- **Sécurité du transport** : en PAP, le mot de passe n'est pas transmis en clair ; il est masqué avec le secret partagé RADIUS. Le trafic ne quitte pas le réseau Docker interne et n'est jamais publié sur la VM.
- **Protection BlastRADIUS (CVE-2024-3596)** : `require_message_authenticator = yes` est activé pour les clients. FreeRADIUS rejette toute requête sans `Message-Authenticator`.
- **Testable automatiquement** : `radclient` envoie une requête PAP et renvoie un code de sortie exploitable par la sonde.
- **Évolution naturelle** : EAP-TTLS avec PAP en méthode interne conserve les mots de passe hachés. C'est l'extension 802.1X prévue (E1).

### 3.3 Comptes de test

Les mots de passe sont dans Ansible Vault. Dans le fichier `authorize` de FreeRADIUS, ils sont stockés **hachés** (`Crypt-Password`, SHA-512, généré par le filtre Ansible `password_hash` avec un **sel fixe** stocké dans le Vault, pour l'idempotence).

| Compte | Usage | Résultat attendu |
|---|---|---|
| `sonde_ok` + bon mot de passe | test automatique de la sonde | `Access-Accept` |
| `sonde_ok` + mauvais mot de passe | test automatique de la sonde | `Access-Reject` |
| `alice`, `bob` | salariés fictifs pour la démonstration manuelle (`radtest`) | `Access-Accept` |

### 3.4 Clients RADIUS déclarés (`clients.conf`)

| Client | Adresse | Secret | Usage |
|---|---|---|---|
| `sonde` | `172.30.50.11/32` | secret partagé (Vault) | tests d'authentification (1812) |
| `sonde_status` | `172.30.50.11/32` | secret dédié (Vault) | `Status-Server` sur le serveur virtuel `status` (18121) |

---

## 4. Fonctionnement de la sonde

### 4.1 Principe

`ct-probe` est un petit programme Python 3.12 (bibliothèque `prometheus_client`) qui appelle `radclient`. Il tourne en boucle **toutes les 15 secondes** et expose ses résultats sur `http://probe:9100/metrics`.

### 4.2 Cycle de test (toutes les 15 s)

1. **Test d'acceptation** — `Access-Request` avec `sonde_ok` et le bon mot de passe. Succès si la réponse est `Access-Accept`.
2. **Test de refus** — `Access-Request` avec `sonde_ok` et un mauvais mot de passe. Succès si la réponse est `Access-Reject`. Ce test détecte un serveur qui accepterait n'importe quoi.
3. **Statistiques** — `Status-Server` sur le port 18121 (`FreeRADIUS-Statistics-Type = All`). Succès si le serveur répond.

Paramètres de `radclient` : délai d'attente **3 s**, **1 nouvel essai**, secret lu depuis un fichier monté en lecture seule (option `-S`). Le secret n'apparaît donc ni dans la ligne de commande ni dans les variables d'environnement. Un cycle dure au plus environ 12 s, ce qui tient dans les 15 s.

Exemple de requête envoyée :

```text
User-Name = "sonde_ok", User-Password = "********",
NAS-Identifier = "ct-probe", Message-Authenticator = 0x00
```

### 4.3 Métriques exposées

| Métrique | Type | Signification |
|---|---|---|
| `radius_up` | gauge (0/1) | 1 si le serveur a répondu au `Status-Server` |
| `radius_auth_ok{case="valid"}` | gauge (0/1) | 1 si le bon mot de passe a reçu `Access-Accept` |
| `radius_auth_ok{case="invalid"}` | gauge (0/1) | 1 si le mauvais mot de passe a reçu `Access-Reject` |
| `radius_auth_duration_seconds{case}` | gauge | temps de réponse de la dernière requête |
| `radius_probe_checks_total{case,result}` | counter | nombre de tests par cas et par résultat |
| `radius_probe_last_run_timestamp_seconds` | gauge | horodatage du dernier cycle |
| `freeradius_total_access_requests` | gauge | compteur lu dans les statistiques FreeRADIUS |
| `freeradius_total_access_accepts` | gauge | idem |
| `freeradius_total_access_rejects` | gauge | idem |

Prometheus fournit en plus `up{job="radius_probe"}`, qui indique si la sonde elle-même répond.

### 4.4 Tests unitaires de la sonde

`pytest` sur l'analyse de la sortie de `radclient` (Accept, Reject, délai dépassé, réponse illisible) et sur la mise à jour des métriques. Les appels à `radclient` sont simulés.

---

## 5. Règles d'alerte

### 5.1 Règles Prometheus

Prometheus collecte la sonde toutes les **15 s** et évalue les règles toutes les **15 s**.

| Alerte | Condition (PromQL) | Durée (`for`) | Gravité | Cas détecté |
|---|---|---|---|---|
| `RadiusDown` | `radius_up == 0` | 30 s | critical | FreeRADIUS ne répond plus |
| `RadiusAuthFailing` | `radius_up == 1 and radius_auth_ok{case="valid"} == 0` | 30 s | critical | le serveur répond mais refuse un compte valide (secret ou comptes cassés) |
| `RadiusAcceptsInvalid` | `radius_up == 1 and radius_auth_ok{case="invalid"} == 0` | 30 s | critical | le serveur accepte un mauvais mot de passe (faille) |
| `RadiusSlow` | `radius_auth_duration_seconds{case="valid"} > 0.5` | 2 min | warning | temps de réponse dégradé |
| `RadiusProbeDown` | `up{job="radius_probe"} == 0` | 1 min | warning | la sonde ne répond plus : supervision aveugle |

La durée de 30 s correspond à **deux cycles de sonde consécutifs en échec**. Elle évite les fausses alertes sur un paquet UDP perdu. Délai de notification attendu : **environ 1 minute, 2 minutes au plus** (cycle de sonde, collecte, 30 s de `for`, attente de groupement d'Alertmanager).

Les règles sont vérifiées par `promtool check rules` et testées par **`promtool test rules`** : on simule des séries de métriques et on vérifie que chaque alerte se déclenche au bon moment.

### 5.2 Alertmanager : routage et destinataire

| Paramètre | Valeur |
|---|---|
| Serveur SMTP | `mailpit:1025` (sans TLS, réseau interne de test uniquement) |
| Expéditeur | `alertmanager@sae502.lab` |
| Destinataire | `admin-reseau@sae502.lab` (adresse fictive, reçue dans Mailpit) |
| Groupement | par `alertname` ; `group_wait` 10 s, `group_interval` 1 min |
| Répétition | toutes les 1 h (critical), toutes les 4 h (warning) |
| Résolution | `send_resolved: true` : un second courriel annonce le retour à la normale |

En production, il suffit de remplacer le serveur SMTP et le destinataire dans les variables Ansible.

### 5.3 Contenu du courriel

- **Objet** : `[FIRING] RadiusDown – critical` (ou `[RESOLVED] RadiusDown – critical`)
- **Corps** : nom de l'alerte, gravité, résumé (« FreeRADIUS ne répond plus »), description avec la dernière valeur mesurée, heure de début (et de fin si résolue), conteneur concerné, lien vers le tableau de bord Grafana, première action conseillée (`docker logs ct-radius`).

---

## 6. Automatisation

### 6.1 Playbooks

| Playbook | Rôle |
|---|---|
| `site.yml` | déploiement complet et idempotent depuis une VM vierge |
| `validate.yml` | tests de fonctionnement (rôle `validation`) |
| `chaos_test.yml` | arrêt de `ct-radius`, attente de l'alerte `RadiusDown` dans Mailpit (API), redémarrage, attente du courriel `RESOLVED` |
| `teardown.yml` | suppression des conteneurs, du réseau, de l'image de la sonde et des fichiers générés |

### 6.2 Rôles de `site.yml` (ordre d'exécution)

1. **prerequisites** — Docker Engine, plugin Compose, `python3-docker`, utilisateur, arborescence `/opt/sae502`
2. **security** — ufw, autorité de test et certificat Grafana, permissions
3. **freeradius** — `clients.conf`, comptes hachés, serveur virtuel `status`
4. **radius_probe** — code de la sonde, construction de l'image
5. **prometheus** — `prometheus.yml`, règles d'alerte
6. **mailpit** — paramètres du serveur mail de test
7. **alertmanager** — routage, récepteur e-mail, gabarit du courriel
8. **grafana** — datasource et tableau de bord provisionnés, HTTPS
9. **stack** — génération du `docker-compose.yml` (réseau, IP, ports) et lancement avec `community.docker.docker_compose_v2` ; handlers de redémarrage ciblé
10. **validation** — tests de bon fonctionnement en fin de déploiement

Les rôles 3 à 8 génèrent les fichiers de configuration. Le rôle `stack` crée le réseau et les conteneurs en une fois, avec Docker Compose.

### 6.3 Sécurité

| Mesure | Mise en œuvre |
|---|---|
| Secrets | secret partagé RADIUS, secret `status`, mots de passe et sels des comptes, admin Grafana : chiffrés avec Ansible Vault. Le fichier `.vault_pass` est exclu de Git (`.gitignore`). |
| Mots de passe | stockés hachés (SHA-512) dans FreeRADIUS |
| Exposition | ports RADIUS non publiés ; Grafana et Mailpit sur `127.0.0.1` uniquement |
| Certificats | autorité de test et certificat générés par `community.crypto` ; Grafana en HTTPS ; clé privée en `0400` |
| Pare-feu | ufw : entrant refusé par défaut, SSH (22/tcp) autorisé. Docker contourne ufw par ses propres règles iptables : la publication sur `127.0.0.1` reste la protection principale. |
| Ansible | `no_log: true` sur les tâches manipulant des secrets ; fichiers de secrets en `0600` |
| RADIUS | `require_message_authenticator = yes` (protection BlastRADIUS) |

---

## 7. Tests

### 7.1 Tests de fonctionnement (`validate.yml`)

- `sonde_ok` + bon mot de passe → `Access-Accept` ; mauvais mot de passe → `Access-Reject`
- `alice` → `Access-Accept`
- `/metrics` de la sonde contient `radius_up 1`
- les cibles Prometheus sont `up`
- aucune alerte active dans Prometheus

### 7.2 Tests d'idempotence

**Critère :** une seconde exécution de `site.yml` sur une infrastructure déjà déployée donne `changed=0` et `failed=0` dans le `PLAY RECAP`, sans redémarrage de conteneur.

**Procédure** (script `tests/idempotence.sh`) :

1. retour au snapshot VMware « VM vierge » ;
2. première exécution de `site.yml` → `changed > 0` attendu ;
3. seconde exécution → le script vérifie `changed=0 failed=0` dans le récapitulatif et échoue sinon ;
4. `validate.yml` → tous les tests passent.

**Test complémentaire :** après modification d'une seule variable (par exemple ajout d'un compte), `site.yml` ne modifie que le fichier concerné et ne redémarre que `ct-radius`.

**Points d'attention traités dans le code :**

| Risque de non-idempotence | Solution |
|---|---|
| `password_hash` génère un sel aléatoire à chaque exécution | sel fixe par compte, stocké dans le Vault |
| Certificats régénérés à chaque exécution | modules `community.crypto` qui ne régénèrent pas un fichier existant et valide |
| Image de la sonde reconstruite à chaque fois | tag d'image calculé à partir de l'empreinte du code ; construction seulement si le tag n'existe pas |
| Conteneurs recréés sans raison | `docker_compose_v2` avec `state: present` ; redémarrage uniquement par handler |
| Tâches `command`/`shell` toujours « changed » | évitées, ou encadrées par `changed_when` |
| Horodatage dans les templates | pas de date dans `ansible_managed` |

### 7.3 Qualité

`ansible-lint`, `yamllint`, `promtool check rules`, `promtool test rules`, `amtool check-config`, `pytest`.

---

## 8. Estimation du temps — socle (20 h)

| Rôle / lot | Tâche | Durée |
|---|---|---|
| Gestion de projet | Dépôt GitHub : branches `dev`/`main`, Issues, Milestones, Pull Requests, README | 0 h 30 |
| | Structure Ansible : `ansible.cfg`, inventaire, `requirements.yml`, Vault | 0 h 45 |
| prerequisites | Installation Docker Engine, plugin Compose, `python3-docker` | 0 h 30 |
| | Utilisateur, groupe `docker`, arborescence `/opt/sae502` | 0 h 15 |
| security | ufw | 0 h 30 |
| | Autorité de test et certificat Grafana | 0 h 30 |
| | Permissions, revue des `no_log` | 0 h 15 |
| freeradius | `clients.conf`, `require_message_authenticator` | 0 h 30 |
| | Comptes hachés (`Crypt-Password`, sel fixe) | 0 h 45 |
| | Serveur virtuel `status` et client dédié | 0 h 30 |
| | Handlers, tests manuels `radtest` / `radclient` | 1 h 00 |
| radius_probe | Script Python : tests Accept/Reject, `Status-Server`, analyse des réponses | 1 h 30 |
| | Exposition des métriques (`prometheus_client`) | 0 h 30 |
| | Dockerfile, construction idempotente | 0 h 30 |
| | Tests unitaires `pytest` | 0 h 30 |
| prometheus | `prometheus.yml` (collecte 15 s, lien Alertmanager) | 0 h 15 |
| | Règles d'alerte et `promtool test rules` | 1 h 00 |
| mailpit | Paramétrage du conteneur | 0 h 15 |
| alertmanager | Route, récepteur e-mail, `send_resolved` | 0 h 30 |
| | Gabarit du courriel | 0 h 30 |
| grafana | Datasource provisionnée | 0 h 15 |
| | Tableau de bord : création, export JSON, provisioning | 1 h 15 |
| | HTTPS, mot de passe admin depuis le Vault | 0 h 15 |
| stack | `docker-compose.yml.j2` : réseau, IP, ports, `depends_on` | 0 h 45 |
| | Lancement `docker_compose_v2`, handlers de redémarrage ciblé | 0 h 30 |
| validation | Assertions : authentifications, métriques, cibles, alertes | 0 h 45 |
| | Playbook `validate.yml` | 0 h 15 |
| Playbooks | `chaos_test.yml` | 0 h 45 |
| | `teardown.yml` | 0 h 15 |
| | Script et rejeu du test d'idempotence | 0 h 30 |
| Documentation | Sphinx : architecture, installation, exploitation | 0 h 45 |
| | Tutoriel pour le technicien repreneur | 0 h 30 |
| | Veille technologique | 0 h 15 |
| Démonstration | Répétitions depuis le snapshot vierge | 0 h 45 |
| Marge | Imprévus | 0 h 45 |
| | **Total socle** | **20 h 00** |

**Risque principal :** la configuration de FreeRADIUS. Elle est traitée juste après les prérequis.

---

## 9. Extensions (hors socle)

| # | Extension | Durée estimée |
|---|---|---|
| E1 | Authentification 802.1X EAP-TTLS/PAP, testée par la sonde avec `eapol_test` | 4 h |
| E2 | Alerte sur un taux d'échec anormal (force brute), en excluant le trafic de la sonde | 1 h |
| E3 | Comptes dans une base PostgreSQL (`rlm_sql`) | 4 h |
| E4 | Comptes dans un annuaire OpenLDAP | 5 h |
| E5 | Sauvegarde automatique de la configuration | 1 h 30 |
| E6 | Lancement des playbooks depuis AWX | 3 h |

---

## 10. Démonstration prévue

1. Retour au snapshot « VM vierge », lancement de `site.yml`.
2. `radtest` : `alice` acceptée, mauvais mot de passe refusé.
3. Métriques dans Grafana (et `curl http://probe:9100/metrics`).
4. `chaos_test.yml` arrête FreeRADIUS.
5. Le courriel `[FIRING] RadiusDown` arrive dans Mailpit.
6. Redémarrage : courriel `[RESOLVED]`, tableau de bord de nouveau au vert.
7. Seconde exécution de `site.yml` : `changed=0`.
