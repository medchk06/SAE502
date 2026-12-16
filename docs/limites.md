# Limites et évolutions

## Limites identifiées

| Limite | Conséquence | Piste |
|---|---|---|
| **Un seul serveur RADIUS** | il reste un point unique de défaillance | second serveur FreeRADIUS, déclaré comme secours sur les équipements |
| **Supervision sur la même VM** | si la VM tombe, aucune alerte ne part ; rien ne surveille Prometheus lui-même | supervision externe, ou alerte « watchdog » envoyée en continu et surveillée ailleurs |
| **Données non persistantes** | l'historique des métriques et des mails est perdu au `teardown` | volume nommé pour Prometheus |
| **PAP seulement** | pas de test EAP (Wi-Fi 802.1X réel) | EAP-PEAP, puis EAP-TLS |
| **Mailpit** | serveur SMTP de test : aucun vrai mail ne part | vrai relais SMTP (seules les variables changent) |
| **Comptes dans un fichier** | ajout manuel dans `vars.yml` et le Vault | base SQL ou annuaire LDAP |
| **Pas de healthcheck Docker** | `depends_on` n'attend que le démarrage, pas la disponibilité | `healthcheck` + `condition: service_healthy` |
| **Rôle `mailpit` vide** | rôle présent pour la lisibilité, sans tâche | y placer un healthcheck ou le supprimer |
| **Validation avant les handlers** | après une modification, la validation du même passage peut voir l'ancienne configuration | relancer `validate.yml` ; ou passer la validation en `post_tasks` |
| **Tag `stack` dépendant de `radius_probe`** | `--tags stack` seul échoue (`probe_tag` non défini) | calculer `probe_tag` dans `stack`, ou le garder dans un fichier |
| **Mises à jour automatiques d'Ubuntu** | ont déjà coupé la liaison VM ↔ conteneurs | redémarrage de Docker après mise à jour ; fenêtre de maintenance |
| **RADIUS sur UDP** | même avec Message-Authenticator, MD5 reste la base du protocole | RadSec (RADIUS sur TLS) quand FreeRADIUS et les équipements le permettent |

## Test restant

Le serveur exige le Message-Authenticator. `radclient` l'ajoutant toujours, l'absence
de l'attribut doit être testée avec un paquet construit en Python (bibliothèque
`pyrad`). Attendu : aucune réponse du serveur et une trace dans ses logs.

## Ce que je ferais autrement

- **Mesurer la performance dès le prototype** : le hachage à 656 000 tours n'a été vu
  qu'à cause de l'alerte `RadiusSlow`.
- **Vérifier la compatibilité de la distribution plus tôt** : `sudo-rs` sur Ubuntu
  26.04 a bloqué Ansible.
- **Écrire les tests de règles en même temps que les règles**, pour chaque alerte.
