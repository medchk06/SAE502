# Journal de suivi du projet

| Date | Événement / échange | Décision |
|---|---|---|
| 19/11/2026 | Rédaction du cahier des charges v1.0 | Sujet : déploiement et supervision de FreeRADIUS |
| 20/11/2026 | Révision du cahier des charges (v1.1) | Périmètre ajusté à 20 h ; EAP-PEAP en évolution ; certificats utilisés pour Grafana en HTTPS |
| 20/11/2026 | Proposition du sujet au prof | Sujet validé le 29/11 |
| 29/11/2026 | Validation du sujet par M. Martini | CDC complet demandé (temps par rôle, réseau, méthode RADIUS, sonde, alertes, idempotence) |
| 29/11/2026 | Installation de la VM vm-infra | Ubuntu Server 26.04 LTS, 2 vCPU, 6 Go RAM, 30 Go (autoinstall) |
| 30/11/2026 | Envoi du CDC complet v2.0 ; structure Ansible, variables et Vault | GitHub retenu à la place de GitLab |
| 02/12/2026 | Rôle `prerequisites` | Ansible bloqué par `sudo-rs` (become en timeout) → retour au sudo classique (`update-alternatives`) ; Python 3.14 sans `crypt` → `python3-passlib` |
| 03/12/2026 | Rôle `freeradius` | FreeRADIUS redémarrait en boucle (`Permission denied` vu en mode `-X`) → fichiers en 101:101, droits `0640` |
| 04/12/2026 | Réserves du prof sur le CDC v2.0 | CDC v2.1 : versions exactes, compatibilité 26.04, prototype PAP + Message-Authenticator, effet du sel fixe, `radius_up` redéfini + `radius_status_up`, marge du rôle freeradius |
| 05/12/2026 | Fin du socle (tag v0.1, PR fusionnée) ; sonde, Prometheus, Alertmanager, Mailpit | Chaîne d'alerte validée : mails FIRING puis RESOLVED reçus |
| 06/12/2026 | Rôle `security` | ufw (SSH autorisé avant activation), AC de test, Grafana en HTTPS |
| 07/12/2026 | Tableau de bord Grafana provisionné, tags par rôle | Panneaux « INCONNU » au lieu de « FAILLE » quand RADIUS ne répond pas |
| 07/12/2026 | Rôle `validation`, `chaos_test.yml`, `teardown.yml`, `tests/idempotence.sh` | Test de panne réussi : mail FIRING en environ 1 min 10 |
| 08/12/2026 | Grafana et Mailpit injoignables depuis la VM après les mises à jour automatiques | `systemctl restart docker` ; lancer `validate.yml` avant chaque séance |
| 08/12/2026 | Alerte `RadiusSlow` (1,1 s par connexion) | Cause : passlib applique 656 000 tours de SHA-512 → `rounds=5000`, latence 0,07 s |
| 08/12/2026 | Tests de validation exécutés trop tôt après un redémarrage | Réessais ajoutés ; validation déplacée en `post_tasks`, après les handlers |
| 08/12/2026 | Test `--from-scratch` | Tout reconstruit depuis zéro, 2ᵉ exécution `changed=0` |
| 09/12/2026 | Préparation de la séance 1 (présentation synthétique) | Plan calqué sur la grille d’évaluation |
| 13/12/2026 | Documentation Sphinx, tutoriel du repreneur, veille | Tests `promtool` étendus aux 6 alertes |
