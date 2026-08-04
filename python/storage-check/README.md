# 💾 storage-check

Analyse l'occupation disque d'un dossier de façon **arborescente**, directement en ligne de commande.

---

## ✨ Fonctionnalités

- 📂 **Vue arborescente** de l'occupation disque, dossier par dossier
- 📏 **Tailles lisibles** automatiquement (Ko, Mo, Go…)
- 📊 **Pourcentage** et **barre proportionnelle** de chaque entrée
- 🏆 **`--top-files`** : les N plus gros fichiers, toutes profondeurs confondues
- 🔃 **Tri** par taille ou par nom (`--sort`, `--asc`)
- 🎨 **Couleurs ANSI** dans le terminal (`--color`, désactivables pour scripts)
- 🎯 **Filtres** : taille minimale, dossiers uniquement, profondeur
- 🔍 **Zoom** (`--drill`) sur un sous-dossier
- 📤 **Exports** TXT et CSV
- 📈 **Barre de progression** pendant le scan (désactivable)
- 🔎 **Mode `--verbose`** : signale les dossiers/files inaccessibles (permissions)
- ⚡ **Scan parallèle** (`--workers`) : gain significatif sur les gros volumes (I/O-bound)
- 🔗 **Déduplication des liens durs** par inode (désactivable avec `--no-hardlink-dedup`)
- 🧷 **Suivi des liens symboliques** (`--follow-links`, avec garde anti-boucle)
- 🧮 **Occupation disque réelle** (`--disk-usage`) : compte `st_blocks` (fichiers creux)

## 🚀 Installation

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
# .venv/bin/activate          # Linux / macOS

pip install -e .
```

## 🧰 Utilisation

```bash
# Analyse du dossier courant (profondeur 1)
storage-check

# Analyse d'un dossier précis, profondeur 2
storage-check --path "C:\Users" --depth 2

# Dossiers uniquement, taille minimale 1 Go, profondeur 8
storage-check -f -p "C:\Users" --min-size 1Go -d 8

# Export TXT / CSV
storage-check -p "C:\Data" --export-txt resultat.txt --export-csv resultat.csv

# Zoom sur un sous-dossier
storage-check -p "C:\Users" --drill Cyril --depth 3

# Les 10 plus gros fichiers, toutes profondeurs confondues
storage-check -p "C:\Data" --top-files 10

# Tri par nom croissant, sans couleurs (sortie stable pour scripts)
storage-check -p "C:\Data" --sort name --asc --no-color

# Occupation disque réelle (fichiers creux) avec scan parallèle
storage-check -p "C:\Data" --disk-usage

# Suivre les liens symboliques (anti-boucle intégré)
storage-check -p "C:\Data" --follow-links

# Compter chaque lien dur séparément (déduplication désactivée)
storage-check -p "C:\Data" --no-hardlink-dedup

# Forcer le nombre de threads de scan
storage-check -p "C:\Data" --workers 8
```

### Options

| Option | Description |
|--------|-------------|
| `-p, --path` | Dossier à analyser (défaut : dossier courant) |
| `-t, --top` | Nombre d'entrées par niveau (défaut : 30) |
| `-d, --depth` | Profondeur d'affichage (défaut : 1) |
| `--drill` | Zoom sur un sous-dossier par nom |
| `-f, --folders-only` | N'affiche que les dossiers |
| `--min-size` | Taille minimale (ex : `10Mo`, `1Go`) |
| `--ignore` | Noms de dossiers supplémentaires à ignorer |
| `--export-txt` | Export dans un fichier texte |
| `--export-csv` | Export dans un fichier CSV |
| `--no-progress` | Désactive la barre de progression (activée par défaut) |
| `--verbose` | Signale sur stderr les entrées inaccessibles + bilan en fin de scan |
| `--top-files N` | Affiche les N plus gros fichiers, toutes profondeurs |
| `--sort` | Tri des entrées : `size` (défaut) ou `name` |
| `--asc` | Tri croissant (défaut : décroissant) |
| `--color` | Couleurs ANSI : `auto` (défaut), `always`, `never` |
| `--no-color` | Désactive les couleurs (équivaut à `--color never`) |
| `--workers N` | Nombre de threads de scan (défaut : auto). `1` = séquentiel |
| `--no-hardlink-dedup` | Compte chaque lien dur séparément (déduplication désactivée) |
| `--follow-links` | Suit les liens symboliques (garde anti-boucle intégrée) |
| `--disk-usage` | Compte l'occupation disque réelle (`st_blocks`) au lieu de la taille logique |
| `-v, --version` | Affiche la version |

> Les dossiers `.git`, `__pycache__`, `node_modules`, `.venv` et `.vibecoding` sont ignorés par défaut.

> 💡 **Exports / `--top-files`** : demander un export (`--export-txt` / `--export-csv`) ou `--top-files` déclenche un **scan unique en pleine profondeur** — l'affichage reste borné par `--depth`, mais le fichier exporté / la liste top-files contient toutes les profondeurs. Pas de double scan disque.

> ⚡ **Scan parallèle & liens** : par défaut, le scan est **parallèle** (nombre de threads auto) et les **liens durs sont dédupliqués** (un inode compté une seule fois, occupation réelle). `--workers 1` restaure un scan strictement séquentiel. `--disk-usage` compte `st_blocks × 512` quand la plateforme l'expose (sinon repli sur `st_size`).

> 🎨 **Couleurs** : `--color auto` active les couleurs uniquement si la sortie est un terminal (`isatty`). `--no-color` garantit une sortie stable pour les scripts. La sortie est encodée en UTF-8 même en redirection.

## 🧪 Tests

```bash
python -m pytest
python -m pytest -v          # mode verbeux
python -m pytest --cov=src   # avec couverture
```

## 📁 Structure

```
src/storage_check/
├── cli.py        Point d'entrée CLI (arguments)
├── scanner.py    Scan du disque (arbre de dossiers)
├── display.py    Affichage arborescent + formatage des tailles
├── report.py     Exports TXT / CSV
└── _legacy.py    Ancienne API « liste plate » (rétrocompatibilité)
```

## 📄 Licence

MIT
