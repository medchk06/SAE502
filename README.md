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

```text
ct-probe ──UDP 1812──▶ ct-radius
ct-prometheus ──TCP 9100──▶ ct-probe
ct-prometheus ──TCP 9093──▶ ct-alertmanager ──SMTP 1025──▶ ct-mailpit
ct-grafana ──TCP 9090──▶ ct-prometheus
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

## Démarrage rapide

Prérequis : Ubuntu Server 26.04 avec `sudo`. Sur 26.04, revenir d'abord au sudo
classique (`sudo update-alternatives --config sudo` → `sudo.ws`) : le `become`
d'Ansible ne reconnaît pas l'invite de mot de passe de `sudo-rs`.

```bash
sudo apt install -y git ansible-core
git clone https://github.com/medchk06/SAE502.git ~/SAE502 && cd ~/SAE502
ansible-galaxy collection install -r requirements.yml
echo 'mot-de-passe-du-vault' > .vault_pass && chmod 600 .vault_pass   # jamais commité
ansible-playbook site.yml -K        # déploiement complet + 6 vérifications
ansible-playbook site.yml -K        # 2ᵉ exécution : changed=0
```

`-K` demande le mot de passe sudo ; le mot de passe du Vault est lu dans `.vault_pass`
(voir `ansible.cfg`).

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
