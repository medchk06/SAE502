# Variables

Toutes les variables partagées sont dans `group_vars/all/vars.yml`. Les secrets sont
dans `group_vars/all/vault.yml` (voir {doc}`securite`). On change le comportement du
déploiement **sans toucher aux tâches**.

## `group_vars/all/vars.yml`

| Variable | Valeur | Effet |
|---|---|---|
| `admin_user` | `etudiant` | utilisateur ajouté au groupe `docker` |
| `sae_dir` | `/opt/sae502` | dossier des fichiers générés |
| `radius_conf_dir` | `/etc/freeradius` | dossier de configuration dans l'image FreeRADIUS |
| `radius_net.name` / `.subnet` / `.gateway` | `infra_radius` / `172.30.50.0/24` / `.1` | réseau Docker |
| `ips.radius` … `ips.grafana` | `.10` à `.15` | IP fixes des conteneurs |
| `versions.freeradius` | `3.2.11` | version des images (une entrée par image) |
| `probe_interval` | `15` | secondes entre deux cycles de la sonde |
| `probe_uid` | `10001` | utilisateur non-root de la sonde |
| `radius_users` | `sonde_ok`, `alice`, `bob` | comptes RADIUS (nom, mot de passe et sel depuis le Vault) |
| `alert_mail_to` | `admin-reseau@sae502.lab` | destinataire des alertes |
| `alert_mail_from` | `alertmanager@sae502.lab` | expéditeur des alertes |

Variables propres au rôle `freeradius` (`roles/freeradius/defaults/main.yml`) :
`freerad_uid` et `freerad_gid` (101), l'utilisateur de FreeRADIUS **dans l'image**.

## Exemples de modification

| Je veux… | Je modifie | Je relance |
|---|---|---|
| tester toutes les 30 s | `probe_interval: 30` | `ansible-playbook site.yml --tags radius_probe,stack -K` |
| changer le destinataire des alertes | `alert_mail_to` | `--tags alertmanager` |
| monter de version Grafana | `versions.grafana` | `--tags radius_probe,stack` |
| ajouter un compte RADIUS | `radius_users` + mot de passe et sel dans le Vault | `--tags freeradius` |

```{important}
Le rôle `stack` utilise la variable `probe_tag`, calculée par le rôle `radius_probe`.
Toujours lancer **`--tags radius_probe,stack`** ensemble, jamais `--tags stack` seul
(sinon : `'probe_tag' is undefined`).
```

Après chaque modification, `ansible-playbook validate.yml -K` vérifie que tout
fonctionne.
