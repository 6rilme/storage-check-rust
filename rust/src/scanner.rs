//! Scan récursif d'un dossier avec calcul de taille.
//!
//! Portage de `python/.../scanner.py`. La logique est répartie dans les
//! sous-modules : `stat` (stat des fichiers), `file_ids` (identifiants
//! `(dev, ino)`, FFI Windows), `pool` (pool de threads) et `scan_node`
//! (construction récursive de l'arbre + garde anti-boucle).
//!
//! Architecture identique au code Python :
//! - la récursion des dossiers reste **séquentielle** (évite tout deadlock) ;
//! - les `stat()` de fichiers sont **parallélisés** par dossier via un petit
//!   pool de threads (I/O-bound) ;
//! - les liens durs sont dédupliqués par `(dev, ino)` ;
//! - en mode `follow_links`, une garde anti-boucle par `(dev, ino)` empêche
//!   de re-explorer un dossier déjà visité.

mod file_ids;
mod pool;
mod scan_node;
mod stat;

use std::collections::{BTreeMap, HashSet};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};

use scan_node::{build_node, mark_dir_visited};

/// Dossiers ignorés par défaut (source unique de vérité, partagée par le CLI).
pub const DEFAULT_IGNORE_DIRS: [&str; 5] = [
    ".git",
    "__pycache__",
    "node_modules",
    ".venv",
    ".vibecoding",
];

/// Type du callback de progression (appelé à chaque entrée, thread principal).
pub type ProgressCb = dyn Fn(&Path) + Send + Sync;
/// Type du callback d'erreur d'accès (appelé aussi depuis les workers).
pub type ErrorCb = dyn Fn(&Path, &str) + Send + Sync;

/// Options de scan.
#[derive(Debug, Clone)]
pub struct ScanOptions {
    /// Noms de dossiers à ignorer.
    pub ignore_dirs: Vec<String>,
    /// Profondeur max de scan récursif.
    /// `None` = illimité. `0` = fichiers de la racine seulement.
    /// `1` = racine + enfants immédiats (défaut).
    pub scan_depth: Option<usize>,
    /// Si false, ignore les fichiers individuels (pas de stat).
    pub collect_files: bool,
    /// Nombre de threads pour paralléliser les `stat()` de fichiers.
    /// `0`/`1` = séquentiel.
    pub workers: usize,
    /// Déduplique les liens durs par `(dev, ino)` (un inode compté une fois).
    pub hardlink_dedup: bool,
    /// Suit les liens symboliques (garde anti-boucle par `(dev, ino)`).
    pub follow_links: bool,
    /// Compte l'occupation réelle (`st_blocks * 512`) au lieu de `st_size`.
    pub disk_usage: bool,
}

impl Default for ScanOptions {
    fn default() -> Self {
        Self {
            ignore_dirs: DEFAULT_IGNORE_DIRS.iter().map(|s| s.to_string()).collect(),
            scan_depth: Some(1),
            collect_files: true,
            workers: 1,
            hardlink_dedup: true,
            follow_links: false,
            disk_usage: false,
        }
    }
}

/// Un fichier individuel avec sa taille.
#[derive(Debug, Clone)]
pub struct FileInfo {
    pub path: PathBuf,
    pub name: String,
    pub size: u64,
}

/// Un dossier avec sa taille cumulée et ses enfants.
#[derive(Debug)]
pub struct FolderNode {
    pub path: PathBuf,
    pub total_size: u64,
    pub files: Vec<FileInfo>,
    pub folders: BTreeMap<String, FolderNode>,
    /// False quand le dossier a été listé mais pas exploré (profondeur bornée).
    pub explored: bool,
}

impl FolderNode {
    pub fn new(path: PathBuf, total_size: u64) -> Self {
        Self {
            path,
            total_size,
            files: Vec::new(),
            folders: BTreeMap::new(),
            explored: true,
        }
    }

    /// Nom du dossier (dernier composant), ou chemin complet si absent
    /// (ex. racine d'un volume `C:\`).
    pub fn name(&self) -> String {
        self.path
            .file_name()
            .and_then(|s| s.to_str())
            .filter(|s| !s.is_empty())
            .map(|s| s.to_string())
            .unwrap_or_else(|| self.path.to_string_lossy().into_owned())
    }
}

/// État partagé d'un scan : options + états thread-safe (liens, boucles).
struct ScanShared {
    ignore_dirs: HashSet<String>,
    scan_depth: Option<usize>,
    collect_files: bool,
    hardlink_dedup: bool,
    follow_links: bool,
    disk_usage: bool,
    seen_inodes: Mutex<HashSet<(u64, u64)>>,
    visited_dirs: Mutex<HashSet<(u64, u64)>>,
    progress: Option<Arc<ProgressCb>>,
    error: Option<Arc<ErrorCb>>,
}

/// Construit un arbre de dossiers avec tailles cumulées.
///
/// Parcourt le dossier jusqu'à la profondeur indiquée par `opts.scan_depth`.
/// Au-delà, les sous-dossiers sont listés mais pas explorés (taille 0).
pub fn scan_folder_tree(
    path: &Path,
    opts: &ScanOptions,
    progress: Option<Arc<ProgressCb>>,
    error: Option<Arc<ErrorCb>>,
) -> FolderNode {
    let shared = Arc::new(ScanShared {
        ignore_dirs: opts.ignore_dirs.iter().cloned().collect(),
        scan_depth: opts.scan_depth,
        collect_files: opts.collect_files,
        hardlink_dedup: opts.hardlink_dedup,
        follow_links: opts.follow_links,
        disk_usage: opts.disk_usage,
        seen_inodes: Mutex::new(HashSet::new()),
        visited_dirs: Mutex::new(HashSet::new()),
        progress,
        error,
    });

    if shared.follow_links {
        mark_dir_visited(path, &shared);
    }

    if opts.workers <= 1 {
        return build_node(path, 0, &shared, None);
    }

    let pool = pool::StatPool::new(opts.workers, shared.clone());
    build_node(path, 0, &shared, Some(&pool))
}
