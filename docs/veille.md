# Veille technologique

*Points vérifiés en décembre 2026.*

## BlastRADIUS (CVE-2024-3596)

- Publiée en **juillet 2024**. Un attaquant placé sur le chemin réseau peut
  transformer une réponse RADIUS (par exemple un `Access-Reject`) en une autre (un
  `Access-Accept`) grâce à une **collision MD5 à préfixe choisi** sur
  l'authentificateur de réponse.
- Sont concernés les échanges RADIUS sur UDP/TCP **sans Message-Authenticator
  obligatoire** (typiquement PAP). L'EAP, qui impose déjà l'attribut, et RADIUS sur
  TLS ne sont pas concernés.
- **Parade à court terme** : exiger l'attribut Message-Authenticator dans les
  requêtes et les réponses (en premier attribut dans les réponses). FreeRADIUS
  l'impose depuis les versions **3.2.5** et 3.0.27.
- **Parade à long terme** : abandonner RADIUS sur UDP au profit de RadSec.
- **Dans ce projet** : FreeRADIUS 3.2.11 avec `require_message_authenticator = yes`.

Sources : <https://www.blastradius.fail/>, <https://www.freeradius.org/security/>,
<https://ubuntu.com/security/CVE-2024-3596>.

## RadSec (RADIUS sur TLS et DTLS)

- RadSec transporte RADIUS dans **TLS (TCP)** ou **DTLS (UDP)** : le trafic est chiffré
  et authentifié, ce qui supprime la dépendance à MD5.
- Les spécifications d'origine sont **expérimentales** : RFC 6614 (TLS) et
  RFC 7360 (DTLS).
- L'IETF (groupe RADEXT) prépare leur remplacement par un standard :
  `draft-ietf-radext-radiusdtls-bis`, encore à l'état de brouillon fin 2026
  (version 18, septembre 2026).
- Usage connu : le réseau **eduroam** (Wi-Fi des universités).

Source : <https://datatracker.ietf.org/doc/draft-ietf-radext-radiusdtls-bis/>.

## FreeRADIUS 4

- Une version **4.0-alpha** existe depuis octobre 2023. L'équipe la déconseille en
  production : certaines fonctions manquent, dont RadSec, PEAP et TTLS.
- En mai 2026, le développement était toujours « en cours », sans date de sortie.
- La configuration de la version 3 n'est **pas** compatible avec la version 4.
- **Choix du projet** : rester sur la branche stable **3.2** (3.2.11).

Sources : <https://freeradius.org/4.0/alpha.html>,
<https://lists.freeradius.org/pipermail/freeradius-users/2026-May/106198.html>.

## sudo-rs

- Réécriture de `sudo` en **Rust**, pour éviter les failles de sécurité mémoire du code
  C historique. Ubuntu 26.04 l'utilise par défaut.
- Ansible 2.20 ne reconnaît pas son invite de mot de passe (`become` en timeout) : le
  projet revient au sudo classique (`update-alternatives`), en attendant une version
  d'Ansible compatible.

## EAP-TLS

- Authentification par **certificat client** au lieu d'un mot de passe : c'est la
  méthode la plus sûre pour le Wi-Fi 802.1X d'entreprise.
- Elle demande une PKI pour émettre et révoquer les certificats des postes. L'AC de
  test du projet (rôle `security`) en serait une première brique.
- Évolution possible du projet, après EAP-PEAP.
