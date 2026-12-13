# Tests

Le projet est vérifié à cinq niveaux, du code de la sonde jusqu'à la reconstruction
complète de l'infrastructure.

| Niveau | Outil | Ce qui est vérifié | Commande |
|---|---|---|---|
| Code de la sonde | `pytest` | analyse des réponses de `radclient`, mise à jour des métriques | `cd probe && python3 -m pytest -q` |
| Règles d'alerte | `promtool test rules` | chacune des 6 alertes se déclenche au bon moment | voir ci-dessous |
| Déploiement | rôle `validation` | le service fonctionne réellement | `ansible-playbook validate.yml -K` |
| Panne | `chaos_test.yml` | une panne est détectée, signalée par mail, puis résolue | `ansible-playbook chaos_test.yml -K` |
| Reproductibilité | `tests/idempotence.sh` | tout se reconstruit depuis zéro, puis `changed=0` | `./tests/idempotence.sh --from-scratch -K` |

## Tests unitaires de la sonde (pytest)

`probe/tests/test_probe.py`, 7 tests. Les appels à `radclient` sont simulés.

| Test | Vérifie |
|---|---|
| `test_accept`, `test_reject`, `test_timeout`, `test_illisible` | la sortie de `radclient` est bien classée : accept, reject, timeout, error |
| `test_stats` | les compteurs `FreeRADIUS-Total-*` sont extraits du Status-Server |
| `test_check_auth_valid` | un Accept sur le bon mot de passe donne `radius_auth_ok{case="valid"} = 1` |
| `test_check_auth_server_accepts_bad_password` | un Accept sur un mauvais mot de passe donne `radius_auth_ok{case="invalid"} = 0` |

## Tests des règles d'alerte (promtool)

`roles/prometheus/files/rules_test.yml` simule des séries de métriques et vérifie, pour
chaque alerte, qu'elle **ne** se déclenche **pas** trop tôt puis qu'elle se déclenche
avec les bons labels et le bon texte.

```bash
docker exec ct-prometheus promtool check rules /etc/prometheus/rules.yml
docker exec ct-prometheus promtool test rules /etc/prometheus/rules_test.yml
```

Résultat attendu : `SUCCESS`.

## Rôle `validation` (6 vérifications)

Exécuté à la fin de `site.yml` et par `validate.yml`. Chaque test **réessaie** pendant
un délai limité (un service qui vient de redémarrer a besoin de quelques secondes),
puis échoue en rouge si le problème persiste.

| # | Test | Méthode | Attendu |
|---|---|---|---|
| 1 | Métriques de la sonde | `wget` depuis ct-prometheus vers `ct-probe:9100/metrics` | `radius_up 1.0` et `radius_status_up 1.0` (60 s max) |
| 2 | Compte valide accepté | `radclient` depuis ct-probe, bon mot de passe | `Access-Accept` |
| 3 | Mauvais mot de passe refusé | `radclient` depuis ct-probe, mot de passe `mauvais` | `Access-Reject` |
| 4 | Cibles Prometheus | API `/api/v1/targets` | toutes `up`, aucune `down` ni `unknown` (60 s max) |
| 5 | Aucune alerte en cours | API `/api/v1/alerts` | aucune alerte `firing` (2 min max) |
| 6 | Grafana en HTTPS | `uri` vers `https://127.0.0.1:3000/api/health` avec `ca.crt` | `"database": "ok"` |

Le rôle ne modifie rien : il affiche toujours `changed=0`.

## Test de panne (`chaos_test.yml`)

1. vide la boîte Mailpit ;
2. **arrête** `ct-radius` ;
3. attend un mail `[FIRING]` (3 min max) ;
4. **redémarre** `ct-radius` ;
5. attend un mail `[RESOLVED]` (6 min max) ;
6. relance le rôle `validation`.

Mesures : mail FIRING environ **1 min 10** après l'arrêt, RESOLVED environ 40 s après
le redémarrage.

## Test d'idempotence (`tests/idempotence.sh`)

```bash
./tests/idempotence.sh --from-scratch -K
```

1. `teardown.yml` : supprime tout (conteneurs, réseau, volumes, image, `/opt/sae502`) ;
2. `site.yml` : reconstruit tout depuis zéro, validation comprise ;
3. `site.yml` une seconde fois : le script vérifie `changed=0 failed=0`.

Résultat attendu : `✅ IDEMPOTENT : changed=0 failed=0`. Sinon, le script liste les
tâches qui ont changé.
