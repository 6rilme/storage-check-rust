
> L'objectif de fond de ce projet est la conception d'un Workflow efficient permettant d'utiliser l'IA  de façon optimale, dans des cas d'usage concret.
> Le programme généré permet l'analyse de l'occupation disque de façon arborescente, directement en ligne de commande — développé entièrement en dirigeant une IA, puis porté en Rust, par l'IA également.

# 💾 storage-check

> Analyse l'occupation disque d'un dossier de façon **arborescente**, directement en ligne de commande — développé **entièrement en vibecoding**, puis **porté en Rust**.

Ce dépôt contient **deux implémentations** du même outil :

| Version | Dossier | Langage | Développement |
|---------|---------|---------|---------------|
| **Python** | `python/storage-check/` | Python 3.12+ | **Vibecoding** complet (session par session, cf. ci-dessous) |
| **Rust** | `rust/` | Rust (edition 2021) | **Portage** du programme Python, sortie **byte-identique** |

---

## 🧩 Fonctionnalités

- 📂 **Vue arborescente** de l'occupation disque, dossier par dossier
- 📏 **Tailles lisibles** automatiquement (Ko, Mo, Go…)
- 📊 **Pourcentage** et **barre proportionnelle** de chaque entrée
- 🏆 **`--top-files`** : les N plus gros fichiers, toutes profondeurs confondues
- 🔃 **Tri** par taille ou par nom (`--sort`, `--asc`)
- 🎨 **Couleurs ANSI** (`--color`, `--no-color`)
- 🎯 **Filtres** : taille minimale, dossiers uniquement, profondeur
- 🔍 **Zoom** (`--drill`) sur un sous-dossier
- 📤 **Exports** TXT et CSV
- 📈 **Barre de progression** pendant le scan (désactivable)
- 🔎 **Mode `--verbose`** : signale les entrées inaccessibles
- ⚡ **Scan parallèle** (`--workers`)
- 🔗 **Déduplication des liens durs** par inode
- 🧷 **Suivi des liens symboliques** (`--follow-links`, garde anti-boucle)
- 🧮 **Occupation disque réelle** (`--disk-usage`, `st_blocks`)

---

## 🌀 1. Développement vibecoding de la version Python

La version Python a été développée **entièrement en vibecoding** : chaque session
(plan → spec → code → test → review → commit) est tracée dans
`python/storage-check/.vibecoding/` (sessions archivées, specs, règles, prompts).

### 📅 Journal des sessions

| Date · Heure | Session | Objectif | Résultat |
|--------------|---------|----------|----------|
| 30/07 · 16:09 | `init-structure` | Initialiser le projet + squelette du scan | Scan récursif (`os.scandir`), affichage arborescent, CLI, barre de progression — **15 tests** |
| 30/07 · 16:53 | `scan-arbre-perf` | Refactoriser le scan en arbre | `FolderNode`/`FileInfo`/`scan_folder_tree()`, `--depth`, `--drill` — **31 tests** |
| 30/07 · 17:28 | `folders-min-size-spinner` | Améliorations UX | `--folders-only`, `--min-size`, `parse_size()`, spinner de progression — **47 tests** |
| 01/08 · 09:17 | `workflow-archivage-session` | Améliorer le flux d'archivage | Convention `YYYY-MM-DD-HHmm-titre` + commit/push automatique |
| 01/08 · 09:26 | `readme-maj` | Tenir le README à jour | README dédié au projet (règle « README évolutif ») |
| 01/08 · 10:10 | `fix-top-tri-affichage` *(future_1)* | 🐛 Fix `--top` inopérant | Tri stable par taille + `top_n` + note « N entrée(s) masquée(s) » — **53 tests** |
| 01/08 · 10:23 | `double-scan-export` *(future_2)* | ⚡ Supprimer le double scan à l'export | `flatten_tree()` + scan unique en pleine profondeur — **60 tests** |
| 01/08 · 10:42 | `fix-csv-export` *(future_3)* | 🐛 Export CSV conforme au module `csv` | `csv.writer` + `QUOTE_MINIMAL`, tests virgules/guillemets |
| 01/08 · 10:46 | `fix-drill-hors-profondeur` *(future_4)* | 🐛 `--drill` hors profondeur | `explored` sur `FolderNode`, résolution arbre → chemin → recherche, re-scan ciblé |
| 01/08 · 10:48 | `tests-end-to-end-cli` *(future_5)* | 🧪 Tests bout en bout du CLI | Tests de `main()` (`capsys`/`tmp_path`), renommage des tests dupliqués |
| 01/08 · 10:56 | `refactor-cli-legacy` *(future_6)* | 🛠️ Refactor du CLI | Extraction de `main()`, `_legacy.py`, `DEFAULT_IGNORE_DIRS` centralisé |
| 01/08 · 11:02 | `formatage-taille-verbose` *(future_7)* | 🛠️ Formatage unifié + `--verbose` | `format_size()` unique, `error_callback`, **94 tests — 88 % de couverture** |
| 01/08 · 11:12 | `indicateurs-visuels` *(future_8)* | ✨ Pourcentage + barre + top-files | `format_percent`, `make_bar`, `--top-files`, `--sort`/`--asc`, couleurs ANSI — **143 tests, 90 % de couverture** |
| 01/08 · 11:35 | `perf-scan-parallele-links` *(future_9)* | ⚡ Scan parallèle + liens | `--workers`, dédup liens durs, `--follow-links`, `--disk-usage` |

> **Méthode** : plan dans `.vibecoding/session/current.md` → spec dans `.vibecoding/specs/` →
> code → tests → revue (qualité + couverture) → archivage + commit automatique.
> Les specs, règles, prompts et l'historique complet sont dans `.vibecoding/`.

---

## 🔁 2. Portage en Rust

Le programme Python a ensuite été **entièrement porté en Rust**, avec une sortie
**octet pour octet identique** et **aucune dépendance externe** (stdlib seule, comme
le Python `dependencies = []`).

### 📅 Opérations de portage

| # | Opération | Résultat |
|---|-----------|----------|
| 1 | **Portage des modules** | `cli`, `scanner`, `display`, `report` + binaire de benchmark — `rust/` |
| 2 | **Tests** | **73 tests** (unitaires + intégration), sortie **byte-identique** au Python |
| 3 | **Perf** | Scan parallèle **~2,2×** plus rapide que séquentiel (pool de threads `std`) |
| 4 | **Fidélité Windows** | FFI `GetFileInformationByHandle` (inodes), codepage UTF-8 + ANSI, préfixe `\\?\` normalisé |
| 5 | **Instructions IA** | `rust/.github/copilot-instructions.md` adapté au langage |
| 6 | **Portage `.vibecoding`** | `rust/.vibecoding/` (vision, architecture, règles, specs, prompts) |
| 7 | **Journal** | `rust/portage.md` — l'intégralité des demandes et actions |
| 8 | **Organisation** | Modules découpés en sous-modules (**≤ ~300 lignes/fichier**) |

### 🧪 Validation du portage

- ✅ `cargo test` : **73 tests verts** · `cargo clippy` : **0 avertissement** · `cargo fmt`
- ✅ Sorties **identiques** au Python : arborescence, exports TXT/CSV, codes de sortie, messages d'erreur
- ✅ Benchmark : **2,22×** de speedup parallèle vs séquentiel, totaux identiques

---

## 📁 Structure du dépôt

```
storage-check/
├── README.md                   ← vous êtes ici
├── python/
│   └── storage-check/          Version Python (vibecoding)
│       ├── src/storage_check/  cli.py, scanner.py, display.py, report.py, _legacy.py
│       ├── tests/              tests pytest
│       └── .vibecoding/        vision, architecture, règles, specs, prompts, archives
└── rust/
    ├── src/                    Version Rust (portage)
    │   ├── cli.rs              (+ cli/{args,drill,console}.rs)
    │   ├── scanner.rs          (+ scanner/{scan_node,stat,file_ids,pool}.rs)
    │   ├── display.rs          (+ display/{format,top_files}.rs)
    │   └── report.rs, bin/bench.rs
    ├── tests/                  tests d'intégration
    ├── .vibecoding/            porté et adapté à Rust
    └── portage.md              journal complet du portage
```

## 📚 Documentation

- `python/storage-check/README.md` — version **Python** : installation, options, tests
- `rust/README.md` — version **Rust** : compilation, options, structure, fidélité
- `rust/portage.md` — **journal détaillé** du portage (demandes + actions)
- `python/storage-check/.vibecoding/` — historique et méthode **vibecoding** (Python)
- `rust/.vibecoding/` — méthodologie **vibecoding** adaptée à Rust

## 🧰 Exemples d'utilisation

```bash
# Version Python
python -m storage_check --path "C:\Users" --depth 2 --top 10

# Version Rust (binaire compilé)
storage-check --path "C:\Users" --depth 2 --top 10
storage-check -p "C:\Data" --top-files 10 --no-color
storage-check -p "C:\Data" --export-txt resultat.txt --export-csv resultat.csv
```

## 📄 Licence

MIT
