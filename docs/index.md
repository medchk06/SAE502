# SAÉ 5.02 – Déploiement automatisé et supervision de FreeRADIUS

**Auteur :** Mohammed-Islam Choukri · BUT R&T 3ᵉ année · IUT de Roanne
**Encadrant :** P. Martini · **Dépôt :** <https://github.com/medchk06/SAE502>

## Le projet en bref

RADIUS authentifie les utilisateurs du Wi-Fi d'entreprise (802.1X), des VPN et des
équipements réseau. S'il tombe, plus personne ne se connecte. Un serveur peut aussi
être « démarré » alors qu'il refuse tout le monde (secret partagé faux, fichier de
comptes cassé) : un simple contrôle « le conteneur tourne » ne le voit pas.

Ce projet :

- **déploie** un serveur FreeRADIUS et sa supervision avec **une seule commande**
  Ansible, depuis une VM vierge, de façon **idempotente** ;
- **vérifie en continu** qu'il authentifie réellement : une sonde envoie une vraie
  demande d'authentification toutes les 15 s ;
- **prévient l'administrateur** par mail en cas de panne, puis au retour à la normale.

```text
ansible-playbook site.yml -K        → déploie tout et lance 6 vérifications
ansible-playbook site.yml -K        → 2ᵉ exécution : changed=0
```

## Sommaire

```{toctree}
:maxdepth: 2
:caption: Comprendre

architecture
roles-playbooks
supervision
securite
```

```{toctree}
:maxdepth: 2
:caption: Utiliser

installation
variables
tests
exploitation
```

```{toctree}
:maxdepth: 1
:caption: Recul

limites
veille
suivi
```
