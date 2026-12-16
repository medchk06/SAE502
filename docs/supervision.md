# Supervision

## Principe : une supervision fonctionnelle

Vérifier que le conteneur « tourne » ne suffit pas : un FreeRADIUS démarré peut
refuser tout le monde. La sonde fait donc ce que ferait un vrai client.

Toutes les 15 s (`probe_interval`), `ct-probe` :

1. envoie un **Status-Server** sur le port 18121 et lit les statistiques ;
2. envoie un **Access-Request** avec le **bon** mot de passe de `sonde_ok` →
   attendu : `Access-Accept` ;
3. envoie un **Access-Request** avec un mot de passe **aléatoire** → attendu :
   `Access-Reject` ;
4. met à jour ses métriques, exposées sur `http://ct-probe:9100/metrics`.

La sonde utilise `radclient` (paquet `freeradius-utils`). Les attributs passent par
l'entrée standard et le secret par un fichier (`-S`) : aucun secret n'apparaît dans
la liste des processus.

## Métriques de la sonde

| Métrique | Type | Signification |
|---|---|---|
| `radius_up` | gauge 0/1 | 1 si le serveur a répondu (Accept **ou** Reject) à au moins un test sur 1812 |
| `radius_status_up` | gauge 0/1 | 1 si le serveur de statut (18121) a répondu |
| `radius_auth_ok{case="valid"}` | gauge 0/1 | 1 si le bon mot de passe a reçu `Access-Accept` |
| `radius_auth_ok{case="invalid"}` | gauge 0/1 | 1 si le mauvais mot de passe a reçu `Access-Reject` |
| `radius_auth_duration_seconds{case}` | gauge | durée de la dernière requête |
| `radius_probe_checks_total{case,result}` | counter | nombre de tests par cas et par résultat |
| `radius_probe_last_run_timestamp_seconds` | gauge | horodatage du dernier cycle |
| `freeradius_total_access_requests` / `_accepts` / `_rejects` | gauge | compteurs lus dans les statistiques FreeRADIUS |

`radius_up` ne dépend **pas** du serveur de statut : une panne du port 18121 ne
provoque donc ni faux `RadiusDown`, ni masquage des alertes d'authentification.

## Règles d'alerte (Prometheus)

Fichier : `roles/prometheus/files/rules.yml`. Collecte et évaluation toutes les 15 s.

| Alerte | Condition | Durée | Gravité | Cas détecté |
|---|---|---|---|---|
| `RadiusDown` | `radius_up == 0` | 30 s | critical | FreeRADIUS ne répond plus sur 1812 |
| `RadiusAuthFailing` | `radius_up == 1 and on() radius_auth_ok{case="valid"} == 0` | 30 s | critical | le serveur répond mais refuse un compte valide |
| `RadiusAcceptsInvalid` | `radius_up == 1 and on() radius_auth_ok{case="invalid"} == 0` | 30 s | critical | le serveur accepte un mauvais mot de passe (faille) |
| `RadiusSlow` | `radius_auth_duration_seconds{case="valid"} > 1` | 2 min | warning | temps de réponse dégradé |
| `RadiusStatusDown` | `radius_up == 1 and radius_status_up == 0` | 2 min | warning | statistiques figées |
| `RadiusProbeDown` | `up{job="radius_probe"} == 0` | 1 min | warning | la sonde ne répond plus : supervision aveugle |

30 s correspondent à **deux cycles de sonde** en échec : un paquet UDP perdu ne
déclenche pas d'alerte. Délai mesuré entre l'arrêt de FreeRADIUS et la réception du
mail : **environ 1 min 10**.

## Alertmanager

| Paramètre | Valeur |
|---|---|
| Serveur SMTP | `mailpit:1025`, sans TLS (réseau interne de test) |
| Expéditeur / destinataire | `alert_mail_from` / `alert_mail_to` (`vars.yml`) |
| Groupement | par `alertname` ; `group_wait` 10 s ; `group_interval` 1 min |
| Répétition | 1 h pour `critical`, 4 h pour `warning` |
| Résolution | `send_resolved: true` : un second mail annonce le retour à la normale |
| Objet | `[FIRING] RadiusDown - critical`, puis `[RESOLVED] RadiusDown - critical` |
| Corps | gabarit HTML `radius.tmpl` : gravité, résumé, détail, début/fin, lien vers le tableau de bord, première action (`docker logs ct-radius`) |

## Tableau de bord Grafana

Provisionné par fichiers (`roles/grafana/files/`), donc recréé à l'identique à chaque
déploiement. Datasource Prometheus d'uid fixe `prometheus`. Tableau de bord d'uid
`radius` : `https://127.0.0.1:3000/d/radius`.

| Panneau | Requête | Affichage |
|---|---|---|
| RADIUS en ligne | `radius_up` | EN LIGNE (vert) / HORS LIGNE (rouge) |
| Statistiques disponibles | `radius_status_up` | OK / INDISPONIBLE |
| Bon mot de passe accepté | `radius_auth_ok{case="valid"} and on() radius_up == 1` (instantanée) | OK / ECHEC, **INCONNU** (gris) si RADIUS ne répond pas |
| Mauvais mot de passe refusé | `radius_auth_ok{case="invalid"} and on() radius_up == 1` (instantanée) | OK / FAILLE, **INCONNU** si RADIUS ne répond pas |
| Temps de réponse | `radius_auth_duration_seconds` | courbe par cas (`valid`, `invalid`) |
| Requêtes RADIUS / s | `rate(freeradius_total_access_requests[5m])` | ≈ 0,13/s (trafic de la sonde) |
| Alertes actives | alertes de Prometheus | liste des alertes en attente ou déclenchées |

La condition `and on() radius_up == 1` évite d'afficher une fausse « FAILLE » pendant
une panne : sans réponse du serveur, le résultat est **inconnu**, pas mauvais.
