# SAÉ 5.02 – Déploiement automatisé et supervision de FreeRADIUS

> BUT Réseaux & Télécommunications, 3ᵉ année – IUT de Roanne
> Auteur : **Mohammed-Islam Choukri** · Encadrant : P. Martini
> 🇬🇧 English version: [README.en.md](README.en.md)

## Présentation

RADIUS authentifie les utilisateurs du Wi-Fi d'entreprise (802.1X), des VPN et des
équipements réseau. S'il tombe, plus personne ne se connecte, et sans supervision,
personne n'est prévenu.

Ce projet déploie un serveur **FreeRADIUS** de façon **100 % automatisée** avec Ansible
et Docker, et le supervise de façon **fonctionnelle** : une sonde réalise une vraie
authentification toutes les 15 secondes, et un mail d'alerte part dès que
l'authentification échoue.

📄 Cahier des charges : [CAHIER_DES_CHARGES.md](CAHIER_DES_CHARGES.md)

## Technologies

- **Automatisation :** Ansible (10 rôles), Ansible Vault, Docker Compose
- **Authentification :** FreeRADIUS 3.2
- **Supervision :** Prometheus, Alertmanager, Grafana, sonde en Python
- **Tests :** pytest, promtool, playbooks de validation et de panne

## Architecture

Une VM Ubuntu Server 26.04 (VMware) avec Docker, Docker Compose et Ansible.
Les conteneurs sont sur un réseau Docker dédié, `infra_radius` (172.30.50.0/24) :

| Conteneur | IP | Rôle |
|---|---|---|
| `ct-radius` | .10 | FreeRADIUS (UDP 1812, 1813, 18121) |
| `ct-probe` | .11 | Sonde Python : vraie authentification toutes les 15 s, métriques sur `:9100` |
| `ct-prometheus` | .12 | Collecte des métriques et règles d'alerte |
| `ct-alertmanager` | .13 | Routage des alertes |
| `ct-mailpit` | .14 | Serveur mail de test (reçoit les alertes) |
| `ct-grafana` | .15 | Tableau de bord (HTTPS) |

```mermaid
flowchart LR
    admin["Administrateur<br/>tunnel SSH"]
    subgraph vm["VM Ubuntu Server 26.04"]
        subgraph net["Réseau Docker infra_radius"]
            probe["ct-probe<br/>sonde Python"]
            radius["ct-radius<br/>FreeRADIUS"]
            prom["ct-prometheus<br/>métriques et 6 alertes"]
            am["ct-alertmanager"]
            mail["ct-mailpit<br/>mails de test"]
            graf["ct-grafana<br/>tableau de bord"]
        end
    end
    probe -->|"authentification<br/>toutes les 15 s<br/>UDP 1812"| radius
    probe -->|"statistiques<br/>UDP 18121"| radius
    prom -->|"métriques<br/>TCP 9100"| probe
    prom -->|"alertes<br/>TCP 9093"| am
    am -->|"SMTP 1025"| mail
    graf -->|"requêtes<br/>TCP 9090"| prom
    admin -.->|"HTTPS 3000"| graf
    admin -.->|"HTTP 8025"| mail
```

Seuls Grafana (3000) et Mailpit (8025) sont publiés, et uniquement sur `127.0.0.1`.
Les ports RADIUS ne sont jamais exposés.

## Playbooks

| Playbook | Rôle |
|---|---|
| `site.yml` | déploiement complet et idempotent depuis une VM vierge |
| `validate.yml` | 6 vérifications, ne modifie rien |
| `chaos_test.yml` | arrête FreeRADIUS exprès, attend l'alerte, le redémarre |
| `teardown.yml` | supprime toute l'infrastructure |

## Installation

Prérequis : Ubuntu Server 26.04 avec `sudo`. Sur 26.04, revenir d'abord au sudo
classique (`sudo update-alternatives --config sudo` → `sudo.ws`) : le `become`
d'Ansible ne reconnaît pas l'invite de mot de passe de `sudo-rs`.

```bash
sudo apt install -y git ansible-core
git clone https://github.com/medchk06/SAE502.git ~/SAE502 && cd ~/SAE502
ansible-galaxy collection install -r requirements.yml

# Le Vault du dépôt est chiffré avec mon mot de passe : créer le sien
echo 'mot-de-passe-du-vault' > .vault_pass && chmod 600 .vault_pass   # jamais commité
cp vault.example.yml group_vars/all/vault.yml
nano group_vars/all/vault.yml       # remplacer toutes les valeurs
ansible-vault encrypt group_vars/all/vault.yml

ansible-playbook site.yml -K        # déploiement complet + 6 vérifications
ansible-playbook site.yml -K        # 2ᵉ exécution : changed=0
```

`-K` demande le mot de passe sudo ; le mot de passe du Vault est lu dans `.vault_pass`
(voir `ansible.cfg`).

## Utilisation

Accès à Grafana et Mailpit par un tunnel SSH depuis le poste de l'administrateur :

```bash
ssh -L 3000:127.0.0.1:3000 -L 8025:127.0.0.1:8025 etudiant@<IP-de-la-VM>
```

Puis ouvrir Grafana sur `https://localhost:3000` (utilisateur `admin`, mot de passe
dans le Vault) et Mailpit sur `http://localhost:8025`.

## Tests

| Commande | Ce qui est vérifié |
|---|---|
| `ansible-playbook validate.yml -K` | bon mot de passe accepté, mauvais refusé, métriques, cibles Prometheus, aucune alerte en cours, Grafana en HTTPS |
| `ansible-playbook chaos_test.yml -K` | FreeRADIUS arrêté exprès → mail FIRING → redémarrage → mail RESOLVED |
| `./tests/idempotence.sh --from-scratch -K` | suppression, reconstruction complète, 2ᵉ exécution `changed=0` |
| `cd probe && python3 -m pytest -q` | tests unitaires de la sonde |
| `docker exec ct-prometheus promtool test rules /etc/prometheus/rules_test.yml` | tests unitaires des 6 règles d'alerte |

## Sécurité

- Secrets (secret partagé RADIUS, comptes de test, admin Grafana) chiffrés avec **Ansible Vault**
- Mots de passe des comptes stockés **hachés** (SHA-512 crypt, un sel par compte)
- `require_message_authenticator = yes` contre BlastRADIUS (CVE-2024-3596)
- Autorité de certification de test générée par Ansible, Grafana servi en HTTPS
- Pare-feu `ufw` ; ports RADIUS jamais publiés

## Difficultés et apprentissages

| Problème rencontré | Cause | Solution |
|---|---|---|
| Ansible bloqué à l'élévation de droits | Ubuntu 26.04 utilise `sudo-rs`, dont Ansible ne reconnaît pas l'invite | retour au sudo classique |
| FreeRADIUS redémarrait en boucle | fichiers illisibles par l'utilisateur du conteneur (vu en mode `-X`) | propriétaire `101:101`, droits `0640` |
| Authentification en 1,1 s, signalée par l'alerte `RadiusSlow` | 656 000 tours de SHA-512 par défaut | `rounds=5000`, latence de 0,07 s |
| Validation en échec juste après un redémarrage | services pas encore prêts | réessais limités dans le temps |
| Fausse « FAILLE » dans Grafana pendant une panne | absence de réponse confondue avec un mauvais résultat | état « INCONNU » quand RADIUS ne répond pas |

Ce que j'en retiens :

- un conteneur démarré ne prouve pas que le service fonctionne : il faut tester l'usage réel ;
- une alerte se teste comme du code, avec `promtool` puis avec une vraie panne ;
- mesurer la performance dès le prototype évite de découvrir la lenteur à la fin.

Dans le test de panne, le mail d'alerte arrive environ **1 min 10** après l'arrêt de
FreeRADIUS. Les limites connues (un seul serveur, supervision sur la même VM, PAP
seulement) sont détaillées dans [docs/limites.md](docs/limites.md).

## Ma part

J'ai rédigé le cahier des charges, écrit les rôles Ansible, la sonde Python, les règles
d'alerte, le tableau de bord, les tests et la documentation.

## Avancement

- [x] Cahier des charges
- [x] Structure du dépôt et rôles Ansible
- [x] Rôle FreeRADIUS
- [x] Sonde Python + tests unitaires
- [x] Prometheus, Alertmanager, Mailpit
- [x] Tableau de bord Grafana
- [x] Rôle security (ufw, certificats, HTTPS)
- [x] Validation, test de panne, suppression, test d'idempotence
- [x] Documentation Sphinx et tutoriel du technicien repreneur
- [ ] Test sans Message-Authenticator (pyrad)
- [ ] Évolutions : EAP-PEAP, second serveur RADIUS, supervision externe

## Documentation

- Cahier des charges : [CAHIER_DES_CHARGES.md](CAHIER_DES_CHARGES.md)
- Journal de suivi : [docs/suivi.md](docs/suivi.md)
- Documentation technique (Sphinx) : dossier `docs/`
  - construction : `sudo apt install -y python3-sphinx python3-myst-parser python3-sphinx-rtd-theme`
    puis `sphinx-build -b html docs docs/_build/html`
  - tutoriel du technicien repreneur : [docs/exploitation.md](docs/exploitation.md)
