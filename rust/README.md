# 💾 storage-check (portage Rust)

Portage en **Rust** du programme Python `python/storage-check` — analyse de
l'occupation disque d'un dossier de façon **arborescente**, en ligne de
commande, avec une **sortie strictement identique** au programme original.

> **Aucune dépendance externe** : comme le programme Python (`dependencies = []`),
> ce portage ne repose que sur la bibliothèque standard.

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
- 🔎 **Mode `--verbose`** : signale les dossiers/fichiers inaccessibles
- ⚡ **Scan parallèle** (`--workers`) : gain significatif sur les gros volumes
- 🔗 **Déduplication des liens durs** par inode (désactivable)
- 🧷 **Suivi des liens symboliques** (`--follow-links`, garde anti-boucle)
- 🧮 **Occupation disque réelle** (`--disk-usage`) : compte `st_blocks`

## 🚀 Compilation

```bash
cd rust
cargo build --release
# binaire : target/release/storage-check(.exe)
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
| `--verbose` | Signale sur stderr les entrées inaccessibles |
| `--top-files N` | Affiche les N plus gros fichiers, toutes profondeurs |
| `--sort` | Tri des entrées : `size` (défaut) ou `name` |
| `--asc` | Tri croissant (défaut : décroissant) |
| `--color` | Couleurs ANSI : `auto` (défaut), `always`, `never` |
| `--no-color` | Désactive les couleurs (équivaut à `--color never`) |
| `--workers N` | Nombre de threads de scan (défaut : auto). `1` = séquentiel |
| `--no-hardlink-dedup` | Compte chaque lien dur séparément |
| `--follow-links` | Suit les liens symboliques (garde anti-boucle intégrée) |
| `--disk-usage` | Compte l'occupation disque réelle (`st_blocks`) |
| `-v, --version` | Affiche la version |

> Les dossiers `.git`, `__pycache__`, `node_modules`, `.venv` et `.vibecoding`
> sont ignorés par défaut.

> 💡 **Exports / `--top-files`** : demander un export ou `--top-files`
> déclenche un **scan unique en pleine profondeur** ; l'affichage reste borné
> par `--depth`, mais exports et top-files réutilisent le même arbre (aucun
> double scan disque).

> ⚡ **Scan parallèle & liens** : par défaut, le scan est **parallèle**
> (threads auto) et les **liens durs sont dédupliqués**. `--workers 1`
> restaure un scan strictement séquentiel. La récursion des dossiers reste
> séquentielle (comme en Python) ; seuls les `stat()` de fichiers sont
> parallélisés via un petit pool de threads (aucun deadlock possible).

## 🧪 Tests

```bash
cargo test          # 73 tests (unitaires + intégration)
cargo clippy        # lint propre
```

## 📁 Structure

```
rust/
├── Cargo.toml          Configuration (aucune dépendance)
├── src/
│   ├── main.rs         Point d'entrée du binaire
│   ├── lib.rs          Bibliothèque (modules + version)
│   ├── cli.rs          Orchestration CLI (portage de cli.py)
│   │   ├── args.rs     Parsing des arguments (équivalent argparse)
│   │   ├── drill.rs    Zoom `--drill` sur un sous-dossier
│   │   └── console.rs  Progression, erreurs, ANSI/UTF-8 (Windows)
│   ├── scanner.rs      Scan du disque (portage de scanner.py)
│   │   ├── scan_node.rs  Construction récursive + garde anti-boucle
│   │   ├── stat.rs       Stat des fichiers + dédup liens durs
│   │   ├── file_ids.rs   Identifiants (dev, ino) + FFI Windows
│   │   └── pool.rs       Pool de threads pour les stat()
│   ├── display.rs      Affichage arborescent (portage de display.py)
│   │   ├── format.rs   Formatage (tailles, pourcentages, barres, ANSI)
│   │   └── top_files.rs Top fichiers (N plus gros)
│   ├── report.rs       Exports TXT / CSV (portage de report.py)
│   └── bin/
│       └── bench.rs    Benchmark séquentiel vs parallèle (benchmark_scan.py)
└── tests/
    ├── common/         Helpers partagés (dossiers temporaires, arborescences)
    ├── cli_test.rs     Tests bout en bout du binaire
    ├── args_test.rs    Tests du parsing CLI
    ├── display_test.rs Tests de l'affichage / top-files
    ├── scanner_test.rs Tests du scanner (cas de base)
    └── scanner_advanced_test.rs Tests avancés (liens durs, symlinks, parallèle…)
```

> **Organisation** : chaque module tient en **~300 lignes max** ; au-delà, il
> est découpé en sous-modules (voir l'arborescence ci-dessus).

## 🔁 Fidélité du portage

- Sortie **octet pour octet identique** au programme Python (vérifiée sur les
  affichages, exports TXT/CSV, codes de sortie et messages d'erreur).
- **`st_blocks`** (`--disk-usage`) : exposé par `std` sur Unix ; sur Windows,
  repli sur `st_size` (comme Python sans `st_blocks`).
- **Déduplication des liens durs** : `(dev, ino)` sur Unix ; sur Windows,
  `GetFileInformationByHandle` via FFI (équivalent des `st_ino`/`st_dev` de
  Python, que `std` n'expose pas encore sur stable).

## 📄 Licence

MIT
