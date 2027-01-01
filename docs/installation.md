# Installation et déploiement

## Prérequis

- une VM **Ubuntu Server 26.04 LTS** (2 vCPU, 4 à 6 Go de RAM, 30 Go de disque) ;
- un utilisateur avec `sudo` (ici `etudiant`) ;
- un accès Internet (paquets, images Docker).

## 1. Préparer la VM

```bash
sudo apt update && sudo apt install -y git ansible-core
```

:::{warning}
Ubuntu 26.04 utilise **sudo-rs** par défaut. Ansible 2.20 ne reconnaît pas son invite
de mot de passe et s'arrête avec `Timed out waiting for become password prompt`.
Revenir au sudo classique :

```bash
sudo update-alternatives --config sudo     # choisir sudo.ws
sudo --version                             # doit afficher « Sudo version 1.9… »
```
:::

## 2. Récupérer le projet

```bash
git clone https://github.com/medchk06/SAE502.git ~/SAE502
cd ~/SAE502
ansible-galaxy collection install -r requirements.yml
```

## 3. Le Vault

Le fichier `group_vars/all/vault.yml` est chiffré. Créer le fichier du mot de passe
(jamais commité) :

```bash
echo 'mot-de-passe-du-vault' > .vault_pass
chmod 600 .vault_pass
ansible-vault view group_vars/all/vault.yml     # vérifier qu'il se déchiffre
```

Pour repartir avec ses propres secrets, copier le modèle, remplacer toutes les valeurs,
puis chiffrer :

```bash
cp vault.example.yml group_vars/all/vault.yml
nano group_vars/all/vault.yml
ansible-vault encrypt group_vars/all/vault.yml
```

## 4. Déployer

```bash
ansible-playbook site.yml -K
```

`-K` demande le mot de passe sudo. Le déploiement complet depuis zéro prend quelques
minutes (téléchargement des images, construction de la sonde). Il se termine par les
6 tests du rôle `validation`.

Relancer la même commande : la seconde exécution doit afficher **`changed=0`**.

## 5. Accéder aux interfaces

Depuis le poste de l'administrateur, ouvrir un tunnel SSH :

```bash
ssh -L 3000:127.0.0.1:3000 -L 8025:127.0.0.1:8025 etudiant@<IP-de-la-VM>
```

| Interface | Adresse | Identifiant |
|---|---|---|
| Grafana | <https://localhost:3000> | `admin` + `vault_grafana_admin_password` |
| Mailpit | <http://localhost:8025> | aucun |

Mot de passe Grafana : `ansible-vault view group_vars/all/vault.yml | grep grafana`.

## 6. Construire cette documentation

```bash
sudo apt install -y python3-sphinx python3-myst-parser python3-sphinx-rtd-theme
sphinx-build -b html docs docs/_build/html
```

Ouvrir ensuite `docs/_build/html/index.html` (le dossier `_build` est ignoré par Git).
