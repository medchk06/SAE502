# Rôles et playbooks

## Organisation du dépôt

```text
SAE502/
├── README.md                    présentation et démarrage rapide (anglais)
├── CAHIER_DES_CHARGES.md        cahier des charges (français)
├── ansible.cfg                  inventaire, chemin des rôles, fichier du Vault
├── requirements.yml             collections Ansible
├── inventory/hosts.yml          hôte vm-infra, connexion locale
├── group_vars/all/vars.yml      variables (IP, versions, comptes…)
├── group_vars/all/vault.yml     secrets chiffrés (Ansible Vault)
├── site.yml                     déploiement complet
├── validate.yml                 tests seuls
├── chaos_test.yml               test de panne
├── teardown.yml                 suppression complète
├── roles/                       10 rôles
├── probe/                       code de la sonde, Dockerfile, tests pytest
├── tests/idempotence.sh         test d'idempotence
└── docs/                        cette documentation, CDC en PDF, journal
```

## Playbooks

| Playbook | Commande | Ce qu'il fait |
|---|---|---|
| `site.yml` | `ansible-playbook site.yml -K` | déploie tout, dans l'ordre des rôles ci-dessous, puis lance la validation |
| `validate.yml` | `ansible-playbook validate.yml -K` | lance uniquement les 6 tests, sans rien modifier (`changed=0`) |
| `chaos_test.yml` | `ansible-playbook chaos_test.yml -K` | vide Mailpit, arrête FreeRADIUS, attend le mail FIRING (3 min max), redémarre, attend RESOLVED (6 min max), relance la validation |
| `teardown.yml` | `ansible-playbook teardown.yml -K` | supprime conteneurs, réseau, volumes, image de la sonde et `/opt/sae502` |

`-K` demande le mot de passe sudo (les playbooks utilisent `become: true`).
Le mot de passe du Vault est lu automatiquement dans `.vault_pass` (`ansible.cfg`).

## Rôles de `site.yml`, dans l'ordre

Chaque rôle porte un **tag** du même nom : `ansible-playbook site.yml --tags grafana -K`
ne redéploie que Grafana.

| # | Rôle | Tâches principales | Handler |
|---|---|---|---|
| 1 | `prerequisites` | paquets de base (`python3-docker`, `python3-passlib`, `ufw`…), dépôt officiel Docker (format deb822), Docker Engine et plugin Compose, service Docker activé, utilisateur dans le groupe `docker`, arborescence `/opt/sae502` | — |
| 2 | `security` | ufw : autoriser SSH **puis** refuser le reste et activer ; AC de test (10 ans) ; clé et certificat de Grafana signés par l'AC (1 an, SAN `grafana`, `localhost`, `127.0.0.1`) | — |
| 3 | `freeradius` | génère `clients.conf`, `authorize` (mots de passe hachés) et `status`, propriétaire `freerad` (101:101), droits `0640`, `no_log` | Redémarrer radius |
| 4 | `radius_probe` | copie le code de la sonde, calcule un **tag = empreinte** des fichiers, construit l'image **seulement si ce tag n'existe pas**, dépose les secrets (`0400`, uid 10001) | Redémarrer probe |
| 5 | `prometheus` | `prometheus.yml` (collecte 15 s), règles d'alerte et leurs tests | Redémarrer prometheus |
| 6 | `mailpit` | vide : Mailpit n'a besoin d'aucune configuration, son service est défini dans le compose | — |
| 7 | `alertmanager` | `alertmanager.yml` (route, destinataire, `send_resolved`), gabarit HTML du mail | Redémarrer alertmanager |
| 8 | `grafana` | datasource Prometheus (uid `prometheus`) et tableau de bord `radius.json` provisionnés par fichiers | Redémarrer grafana |
| 9 | `stack` | génère `docker-compose.yml` (`0600`, contient le mot de passe admin Grafana) et lance la stack (`docker_compose_v2`) | — |
| 10 | `validation` | 6 tests automatiques (voir {doc}`tests`), avec réessais | — |

### Pourquoi cet ordre ?

- `prerequisites` d'abord : sans Docker ni passlib, rien ne fonctionne.
- `security` avant `grafana` et `stack` : le certificat doit exister avant que
  Grafana démarre en HTTPS.
- Les rôles de service (3 à 8) **préparent seulement leurs fichiers** dans
  `/opt/sae502`.
- `stack` génère le compose et lance tout quand tous les fichiers sont prêts.
- `validation` vérifie à la fin. Ses tests **réessaient** pendant un délai limité, le temps qu'un service fraîchement démarré réponde.

:::{note}
Ansible exécute les **handlers** à la fin du play, donc **après** le rôle `validation`. Après une modification de configuration, la validation de ce même passage peut encore voir l'ancienne configuration. Il faut relancer `ansible-playbook validate.yml -K` pour vérifier la nouvelle. Amélioration possible : déplacer la validation dans `post_tasks`, qui s'exécutent après les handlers.
:::

### Pourquoi un rôle par service ?

- une responsabilité par rôle : le code est plus lisible ;
- relance ciblée avec les tags ;
- un handler par service : seul le service dont la configuration change est
  redémarré.

## Handlers

Un handler est une tâche lancée **seulement si** une autre tâche a fait un
changement. Exemple : si `authorize` change, « Redémarrer radius » redémarre
uniquement `ct-radius`.

Les handlers sont protégés par `when: (sae_dir ~ '/docker-compose.yml') is file` :
au tout premier déploiement, le compose n'existe pas encore, il n'y a donc rien à
redémarrer.

## Idempotence

Une seconde exécution de `site.yml` ne modifie rien (`changed=0`) grâce à :

- des modules déclaratifs (`template`, `copy`, `file`, `apt`…) ;
- un **sel fixe par compte** pour le hachage des mots de passe (sinon le fichier
  `authorize` changerait à chaque exécution) ;
- une image de sonde reconstruite **seulement si son code change** (tag = empreinte) ;
- des tâches de lecture marquées `changed_when: false`.

Vérification : `tests/idempotence.sh` (voir {doc}`tests`).
