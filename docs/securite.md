# Sécurité

## Ansible Vault

Fichier : `group_vars/all/vault.yml`, chiffré en AES-256.

| Variable | Contenu |
|---|---|
| `vault_radius_secret` | secret partagé entre la sonde et FreeRADIUS (port 1812) |
| `vault_radius_status_secret` | secret du serveur de statut (port 18121) |
| `vault_pw_sonde`, `vault_pw_alice`, `vault_pw_bob` | mots de passe des comptes RADIUS |
| `vault_salt_sonde`, `vault_salt_alice`, `vault_salt_bob` | sels des hachages |
| `vault_grafana_admin_password` | mot de passe admin de Grafana |

- Le mot de passe du Vault est dans `.vault_pass`, **listé dans `.gitignore`** : il
  n'est jamais dans Git. Il faut en garder une copie ailleurs (gestionnaire de mots
  de passe) : sans lui, le Vault est illisible.
- Les tâches qui manipulent des secrets ont `no_log: true` : rien n'apparaît dans la
  sortie d'Ansible.
- Pourquoi c'est important : le dépôt est sur GitHub. Avec le secret partagé, un
  attaquant pourrait se faire passer pour un client RADIUS.

## Mots de passe des comptes RADIUS

Les mots de passe sont stockés **hachés** dans `authorize` :

```text
sonde_ok  Crypt-Password := "$6$<sel>$<empreinte>"
```

- algorithme **SHA-512 crypt** (`$6$`), filtre `password_hash` d'Ansible (bibliothèque
  passlib, car Python 3.14 n'a plus le module `crypt`) ;
- **un sel par compte**, tiré au hasard une fois puis gardé dans le Vault ;
- **5 000 tours** (`rounds=5000`), la valeur standard de `/etc/shadow`.

### Pourquoi un sel fixe ?

Avec un sel aléatoire à chaque exécution, `authorize` changerait à chaque
`site.yml`, FreeRADIUS redémarrerait pour rien et l'idempotence (`changed=0`) serait
perdue. Le sel reste propre à chaque compte : les tables précalculées sont inutiles
et deux mots de passe identiques donnent des hachages différents. Seule perte : en
comparant deux versions du fichier, on voit **si** un mot de passe a changé, pas
lequel. Règle d'exploitation : **nouveau mot de passe = nouveau sel**.

### Pourquoi 5 000 tours ?

Sans précision, passlib applique 656 000 tours : chaque authentification prenait
environ 1,1 s et déclenchait l'alerte `RadiusSlow`. Avec 5 000 tours, l'Access-Accept
arrive en 0,07 s. Le fichier reste protégé : propriétaire `freerad`, droits `0640`,
monté en lecture seule.

## Message-Authenticator (BlastRADIUS)

L'attaque **BlastRADIUS** (CVE-2024-3596, 2024) permet à un attaquant placé sur le
chemin réseau de transformer un `Access-Reject` en `Access-Accept`, en exploitant une
collision MD5 sur l'authentificateur de réponse.

Protection appliquée : `require_message_authenticator = yes` sur tous les clients
(`clients.conf`, serveur `status`). Le serveur exige l'attribut
**Message-Authenticator** (HMAC sur tout le paquet) et signe ses réponses.
L'option existe depuis FreeRADIUS **3.2.5** ; le projet utilise 3.2.11.

## Réseau

- **ufw** : entrée refusée par défaut, SSH autorisé. La règle SSH est posée **avant**
  l'activation du pare-feu, pour ne pas se couper l'accès.
- Ports RADIUS **jamais publiés** ; Grafana et Mailpit publiés **sur 127.0.0.1
  seulement**, joignables par tunnel SSH.

## HTTPS de Grafana

Le rôle `security` crée avec `community.crypto` :

| Fichier | Contenu | Droits |
|---|---|---|
| `pki/ca.key`, `pki/ca.crt` | autorité de certification de test, valable 10 ans | `0600` / `0644` |
| `pki/grafana.key` | clé de Grafana | `0400`, propriétaire 472 (utilisateur grafana) |
| `pki/grafana.crt` | certificat signé par l'AC, 1 an, SAN `grafana`, `localhost`, `127.0.0.1` | `0644` |

Le navigateur affiche un avertissement, car l'AC de test n'est pas reconnue. Le test de
validation vérifie quand même la chaîne de confiance avec `ca.crt`. En production, on
utiliserait l'AC de l'entreprise.

## Moindre privilège

- la sonde tourne sous un utilisateur **non-root** (uid 10001) ; ses secrets sont en
  `0400` dans un dossier en `0500` ;
- tous les fichiers de configuration sont montés **en lecture seule** ;
- `docker-compose.yml` est en `0600` (il contient le mot de passe admin de Grafana).
