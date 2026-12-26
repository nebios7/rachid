# rachid

Développé par ABDESSEMED Mohamed.

rachid est une application macOS pour exécuter `Qwen4-35B-A3B` en local sur Apple Silicon avec le moteur Metal de `llama.cpp`.

## Fonctionnalités

- Serveur local sur `127.0.0.1:8087`.
- Application de barre de menus `Rechid.app`.
- Lanceur `rechid` pour démarrer, arrêter, vérifier et tester le serveur.
- Assistant de configuration des agents : `pi`, `omp`, `claude-code`, `codex`, `opencode`.
- Compatibilité avec les endpoints OpenAI, Anthropic et Responses.
- Gestion des deux shards GGUF, dont le shard `per_layer_token_embd`.

## Prérequis

- macOS 14 ou plus récent sur Apple Silicon.
- 32 Go de RAM recommandés.
- `llama.cpp` via Homebrew : `brew install llama.cpp`.
- Le modèle dans `~/models/qwen4-35b-a3b-q4km/UD-Q4_K_M/`.

## Démarrage rapide

```sh
cd ~/Desktop/rachid
./rachid doctor
./rachid start
./rachid status
./rachid chat
./rachid stop
./rachid bench
```

## Configuration des agents

```sh
./rachid setup --list
./rachid setup pi --apply
./rachid setup omp --apply
./rachid setup claude-code --apply
./rachid setup codex --apply
./rachid setup opencode --apply
```

La commande est en aperçu par défaut. Ajoutez `--apply` pour écrire la configuration.

## Variables d'environnement

- `RECHID_PORT` : port HTTP, défaut `8087`
- `RECHID_CTX` : taille de contexte, défaut `16384`
- `RECHID_MODEL` : chemin vers le premier shard GGUF
- `RECHID_MODEL_DIR` : dossier du modèle
- `RECHID_LLAMA_SERVER` : chemin vers `llama-server`
- `RECHID_API_KEY` : clé annoncée aux agents
- `RECHID_START_TIMEOUT` : délai d'attente au démarrage

### Connexion manuelle des clients (OpenAI / Anthropic)

Le serveur expose deux endpoints compatibles. Aucune clé API n'est requise côté serveur, mais les SDK en ont besoin pour passer la vérification. Utilisez des valeurs factices :

**Clients OpenAI (Codex, etc.) :**
```sh
export OPENAI_BASE_URL="http://127.0.0.1:8087/v1"
export OPENAI_API_KEY="local-rachid"
```

**Clients Anthropic (Claude Code) :**
```sh
export ANTHROPIC_BASE_URL="http://127.0.0.1:8087"
export ANTHROPIC_API_KEY="local-rachid"
export ANTHROPIC_MODEL="qwen4-35b-a3b"
```

Ces variables satisfairent les vérifications des SDK. `setup.py --apply` les écrit déjà automatiquement dans les fichiers de configuration des agents.

**Authentification côté serveur (optionnel) :**
Ajoutez `--api-key` au lanceur pour exiger une clé. Sans cette option, le serveur accepte tout.

## Structure

- `rachid` : lanceur du serveur.
- `setup.py` : configuration des agents.
- `Rechid.app` : application de barre de menus.
- `Rechid.command` : lanceur de secours.
- `RechidApp.swift` : source de l'application.
- `server/` : journal et PID du serveur.
- `README.md` : documentation.

## Licence

MIT License

Copyright (c) 2026 ABDESSEMED Mohamed