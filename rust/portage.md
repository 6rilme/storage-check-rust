# 📓 Journal du portage Python → Rust

> Document de suivi : consigne **l'intégralité des opérations** effectuées pour
> le portage de `storage-check` (Python → Rust), demandes de l'utilisateur et
> actions réalisées, dans l'ordre chronologique.
>
> Période : 01/08/2026 — Outillage : `rustc`/`cargo 1.94.0`, OS Windows.

---

## Table des matières

1. [Demande 1 — Portage du programme Python en Rust](#demande-1--portage-du-programme-python-en-rust)
2. [Demande 2 — Adaptation de `copilot-instructions.md`](#demande-2--adaptation-de-copilot-instructionsmd)
3. [Demande 3 — Portage du dossier `.vibecoding`](#demande-3--portage-du-dossier-vibecoding)
4. [Demande 4 — Règle « ~300 lignes par fichier »](#demande-4--règle--300-lignes-par-fichier)
5. [État final](#état-final)

---

## Demande 1 — Portage du programme Python en Rust

**Demande utilisateur :** « porte le programme situé dans le dossier python en rust. »

### 1.1 Analyse du programme Python

Lecture complète du projet source `python/storage-check/` :

- **`README.md`** — fonctionnalités, options, structure.
- **`src/storage_check/cli.py`** — point d'entrée CLI (parsing argparse, orchestration, drill, exports).
- **`src/storage_check/scanner.py`** — scan récursif, arbre `FolderNode`, scan parallèle (`ThreadPoolExecutor`), déduplication des liens durs, garde anti-boucle symlinks, `st_blocks`.
- **`src/storage_check/display.py`** — formatage (`format_size`, `parse_size`, `format_percent`, `make_bar`, `paint`), affichage arborescent, top-files.
- **`src/storage_check/report.py`** — exports TXT/CSV.
- **`src/storage_check/_legacy.py`** — API plate héritée (`ScanEntry`, `flatten_tree`).
- **`pyproject.toml`** — zéro dépendance (`dependencies = []`), scripts, tests.
- **`tests/`** — 5 fichiers de tests (parse_size, display, scanner, cli, report).
- **`scripts/benchmark_scan.py`** — benchmark séquentiel vs parallèle.

**Contraintes identifiées :** sortie **byte-identique** à produire, **aucune dépendance** externe (comme le Python).

### 1.2 Création du projet Cargo

Vérification de l'outillage (`rustc 1.94.0`, `cargo 1.94.0`), puis création de la structure :

```
rust/
├── Cargo.toml          # zéro dépendance ; lib + 2 binaires
├── src/
│   ├── main.rs         # point d'entrée du binaire storage-check
│   ├── lib.rs          # bibliothèque (modules + VERSION 0.1.0)
│   ├── cli.rs          # parsing + orchestration      (← cli.py)
│   ├── scanner.rs      # scan + pool parallèle        (← scanner.py)
│   ├── display.rs      # affichage + formatage        (← display.py)
│   ├── report.rs       # exports TXT/CSV + flatten    (← report.py + _legacy.py)
│   └── bin/bench.rs    # benchmark séq. vs parallèle  (← benchmark_scan.py)
└── tests/
    ├── common/mod.rs   # helpers (TempDir, arborescences)
    ├── cli_test.rs     # tests bout en bout
    └── scanner_test.rs # tests du scanner
```

### 1.3 Portage des modules

Chaque module Python a été porté en Rust en respectant l'architecture et la
sémantique d'origine :

| Module Python | Module Rust | Points clés du portage |
|---------------|-------------|------------------------|
| `scanner.py` | `scanner.rs` | `FileInfo`/`FolderNode` (avec `BTreeMap`), `ScanOptions`, `scan_folder_tree`, pool de threads maison, déduplication `(dev, ino)`, garde anti-boucle, `st_blocks` |
| `display.py` | `display.rs` | `format_size`, `parse_size`, `format_percent`, `make_bar` (arrondi « banker's rounding »), `paint`, `render_folder_tree`, `render_top_files` |
| `report.py` | `report.rs` | `ScanEntry`, `flatten_tree`, `export_txt`, `export_csv` (échappement CSV minimal) |
| `cli.py` | `cli.rs` | `Args`, parsing manuel (équivalent argparse), `ColorMode`, `SortBy`, drill, exports, callbacks |
| — | `bin/bench.rs` | benchmark (équivalent `benchmark_scan.py`) |

### 1.4 Erreurs de compilation corrigées

1. **Format string du help** — accolades `{size,name}`/`{auto,always,never}` non échappées dans `println!`.
2. **`const STD_OUTPUT_HANDLE`** — `u32::from(...)` non const-stable → cast `-11i32 as u32`.
3. **API Windows instable** — `std::os::windows::fs::MetadataExt::file_index()`/`volume_serial_number()` sont derrière le feature `windows_by_handle` (instable). → **FFI `kernel32` `GetFileInformationByHandle`** dans `scanner.rs::windows_file_ids`.
4. **`mpsc::Receiver` non clonable** — le pool de threads ne pouvait pas partager le récepteur → `Arc<Mutex<Receiver<StatJob>>>` (distribution sérialisée, traitement parallèle).
5. **Inférence de type** — `let (idx, path) = ...` inférait `path: Path` (unsized) → annotation explicite du type du canal `(SyncSender<StatJob>, Receiver<StatJob>)`.

### 1.5 Tests écrits

- **51 tests unitaires** dans les modules (`display.rs`, `report.rs`, `cli.rs`) — portage des tests Python.
- **9 tests d'intégration CLI** (`tests/cli_test.rs`) — bout en bout via le binaire (`CARGO_BIN_EXE_*`).
- **13 tests d'intégration scanner** (`tests/scanner_test.rs`) — arbre, tailles, profondeur, ignore, parallèle = séquentiel, liens durs, symlinks/boucles, `--disk-usage`, callbacks.

Correction d'assertions de tests : `deep.txt` est en profondeur 3 → utiliser `--depth 3`.

### 1.6 Corrections clippy

- `never_loop` sur le gestionnaire `--` → `if let Some(extra) = argv.get(i+1)`.
- `large_enum_variant` → `CliAction::Run(Box<Args>)`.
- `needless_lifetimes` dans `report.rs::filter_and_sort`.
- `unnecessary_map_or` → `is_none_or`.
- `cargo clippy --fix` appliqué aux fichiers de test.

### 1.7 Vérification de la fidélité (Python ↔ Rust)

Comparaison ligne à ligne (`Compare-Object`) sur une arborescence d'exemple :

- ✅ **Arborescence** (`--depth 3`) : **SORTIES IDENTIQUES**.
- ✅ **7 scénarios** : `--top-files`, `--sort name --asc`, `--depth 0`, `--folders-only`, `--min-size`, `--color always`, `--drill` — tous **identiques**.
- ✅ **Exports TXT et CSV** : fichiers **identiques**.
- ✅ **Version** : `storage-check 0.1.0` (identique).
- ✅ **Erreurs** : message + code de sortie `1` (chemin invalide) et `2` (option inconnue) identiques.
- ✅ **`--ignore`** : exclusions identiques.

### 1.8 Corrections spécifiques Windows

- **Préfixe verbeux `\\?\`** : `fs::canonicalize` renvoie `\\?\C:\...` sous Windows alors que `Path.resolve()` de Python renvoie `C:\...` → `strip_verbatim_prefix()` dans `cli.rs` (gère aussi les chemins UNC `\\?\UNC\`).
- **Codepage console UTF-8** : ajout de `SetConsoleOutputCP(CP_UTF8)` + activation des séquences ANSI (`ENABLE_VIRTUAL_TERMINAL_PROCESSING`) pour les couleurs sur console Windows.

### 1.9 Benchmark de performance

Sur une arborescence de 1600 fichiers (`target/release/storage-check-bench`):

```
scandir seul (workers=1)      0.004 s
séquentiel complet            0.152 s
parallèle (workers=8)         0.068 s
Speedup parallèle vs séquentiel : 2.22×   (critère : > 1,5×)
Total identique séquentiel/parallèle : 4092578 ✅
```

### 1.10 Livrables complémentaires

- **`README.md`** — présentation, usage, options, structure, fidélité du portage.
- **`.gitignore`** — ignore `/target` (binaire) ; `Cargo.lock` versionné.
- **Mémoire repo** (`/memories/repo/storage-check-rust.md`) — pièges rencontrés et solutions pour les sessions futures.

### 1.11 Validation finale

- ✅ `cargo test` : **73 tests** (51 unitaires + 9 CLI + 13 scanner), 0 échec.
- ✅ `cargo clippy --all-targets` : **exit 0**, aucun avertissement.
- ✅ `cargo fmt` : appliqué.
- ✅ Binaire `release` fonctionnel.

---

## Demande 2 — Adaptation de `copilot-instructions.md`

**Demande utilisateur :** « inspire toi et adapte ce fichier pour la version rust, dans le dossier rust » (fichier ouvert : `.github/copilot-instructions.md` Python).

**Actions :**
- Lecture de `python/storage-check/.github/copilot-instructions.md` (règles générales, structure, conventions, workflow, commandes, références).
- Création de **`rust/.github/copilot-instructions.md`**, adapté :
  - Structure du projet Rust (`src/`, `tests/`, binaires `storage-check` + `storage-check-bench`).
  - Conventions **Rust** : nommage `snake_case`/`PascalCase`/`SCREAMING_SNAKE_CASE`, rustfmt, doc `///`/`//!`, `Result` sans `unwrap()`/`panic!` dans la bibliothèque, `unsafe` limité au FFI, **zéro dépendance**.
  - Tests : unitaires `#[cfg(test)]` + intégration `tests/`, nommage `<action>_<sujet>`.
  - Commandes : `cargo build/test/clippy/fmt/run`.
  - Nouvelle règle **parité Python** (sortie identique aux deux versions).

---

## Demande 3 — Portage du dossier `.vibecoding`

**Demande utilisateur :** « porte le dossier .vibecoding de python dans la version Rust, en l'adaptant aux spécificités du langage. »

**Actions :**
- Exploration du dossier Python `.vibecoding/` (vision, architecture, workflow, règles, session, specs, prompts) et lecture des fichiers.
- Création de **`rust/.vibecoding/`** (structure miroir) :

| Fichier | Adaptation |
|---------|------------|
| `project-vision.md` | MVP coché, implémentations Python + Rust, roadmap |
| `architecture.md` | Stack **Rust** + ADR adaptés (ADR-004 zéro dépendance, ADR-005 FFI inodes Windows) |
| `vibecoding-workflow.md` | Commandes `cargo` (test/clippy/fmt), revue adaptée |
| `rules/code-style.md` | Conventions Rust (rustfmt, `Result`, `unsafe`, doc `///`) |
| `rules/conventions.md` | Erreurs via `Result`, codes de sortie 0/1/2, **parité Python** |
| `session/current.md` | Template de session (inchangé) |
| `session/archive/README.md` | Structure prête pour les archives des sessions **Rust** (l'historique Python reste dans le projet Python) |
| `session/future/.gitkeep` | Structure prête pour les sessions futures |
| `specs/template.md` | Gabarit avec API Rust |
| `specs/scan-arbre-perf.md` | ✅ Livrée — API `FolderNode`/`FileInfo`/`scan_folder_tree` |
| `specs/scan-perf-parallele-links.md` | ✅ Livrée — API `ScanOptions` + pool de threads Rust |
| `prompts/debug.md` | `cargo test` / `cargo clippy` |
| `prompts/new-feature.md` | `cargo test` / `cargo clippy` |
| `prompts/review.md` | Conformité règles + `cargo clippy` |

**Choix documenté :** les 14 archives de sessions **Python** n'ont pas été copiées
(elles référencent des fichiers Python) — un README dans `session/archive/` l'explique.

---

## Demande 4 — Règle « ~300 lignes par fichier »

**Demande utilisateur :** « la version python indiquait : max ~300 lignes par fichier. Pourquoi n'as-tu pas appliqué cela dans la version Rust ? »

### 4.1 Constat

La règle du projet Python (`max ~300 lignes par fichier`) n'avait **pas été reprise**
dans les instructions Rust, et surtout **pas appliquée au code** :

| Fichier avant | Lignes | |
|---|---|---|
| `src/cli.rs` | **935** | ❌ |
| `src/display.rs` | **802** | ❌ |
| `src/scanner.rs` | **551** | ❌ |
| `tests/scanner_test.rs` | **344** | ⚠️ |

### 4.2 Actions

1. **Règle ajoutée** aux instructions :
   - `rust/.github/copilot-instructions.md` → « **max ~300 lignes par fichier** (découper en sous-modules si besoin) ».
   - `rust/.vibecoding/rules/code-style.md` → « **Max ~300 lignes par fichier** » dans la section Fichiers.
2. **Découpage des gros fichiers** en sous-modules (API publique inchangée) :
   - `cli/` → `args.rs` (parsing), `drill.rs` (zoom), `console.rs` (progression/ANSI) + `cli.rs` (orchestration).
   - `scanner/` → `scan_node.rs` (récursion + anti-boucle), `stat.rs` (stat + dédup), `file_ids.rs` (identifiants + FFI Windows), `pool.rs` (pool de threads) + `scanner.rs` (types + API).
   - `display/` → `format.rs` (formatage), `top_files.rs` (top-files) + `display.rs` (arbre).
3. **Tests déplacés / découpés** (les tests unitaires sortis des modules deviennent des tests d'intégration) :
   - `tests/args_test.rs` (parsing), `tests/display_test.rs` (arbre/top-files).
   - `tests/scanner_test.rs` (cas de base) + `tests/scanner_advanced_test.rs` (liens durs, symlinks, parallèle, `--disk-usage`).
   - Helpers partagés dans `tests/common/mod.rs` (`make_symlink`, `can_create_symlink`, `tree_files`, `tree_sizes`).
4. **Corrections** de compilation : import `PathBuf` manquant (`scan_node.rs`), trait `IsTerminal` manquant (`cli/console.rs`), visibilité `pub` pour les fonctions ré-exportées (`display/top_files.rs`).

### 4.3 Résultat

- ✅ **73 tests verts** (17 lib + 17 args + 17 display + 9 CLI + 6 scanner + 7 scanner avancé).
- ✅ **clippy / fmt propres**.
- ✅ **Aucun fichier `.rs` > 300 lignes** (le plus gros : `src/display.rs` ~290).
- ✅ **Sortie toujours byte-identique au Python** (vérifié après refactor).

---

## État final

- **Projet Rust** : `rust/` — binaire `storage-check` (+ `storage-check-bench`), **zéro dépendance**, **73 tests verts**, **clippy/fmt propres**.
- **Sortie** : **byte-identique** au programme Python (affichage, exports, codes de sortie).
- **Performance** : scan parallèle **~2,2×** plus rapide que séquentiel.
- **Organisation** : modules découpés en sous-modules (chaque fichier **≤ ~300 lignes**).
- **Documentation IA** : `rust/.github/copilot-instructions.md` + `rust/.vibecoding/` (adaptés au langage).
- **Projet Python** : inchangé (`python/storage-check/`) — source de vérité du comportement.

---
*Fin du journal de portage — 01/08/2026.*
