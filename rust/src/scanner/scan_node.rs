//! Construction récursive de l'arbre (séquentielle) + garde anti-boucle.
//!
//! La récursion des dossiers reste **séquentielle** (comme en Python) : seul
//! le `stat()` des fichiers est parallélisé via le pool. Sous-module de
//! `scanner`.

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::sync::Arc;

use super::file_ids::file_ids_from_path;
use super::pool::StatPool;
use super::stat::{entry_is_dir, stat_one};
use super::{FileInfo, FolderNode, ScanShared};

/// Construit récursivement un `FolderNode` (séquentiel ou parallèle).
pub(super) fn build_node(
    dir_path: &Path,
    current_depth: usize,
    shared: &Arc<ScanShared>,
    pool: Option<&StatPool>,
) -> FolderNode {
    let mut total: u64 = 0;
    let mut files: Vec<FileInfo> = Vec::new();
    let mut folders: BTreeMap<String, FolderNode> = BTreeMap::new();
    let may_descend = shared.scan_depth.is_none_or(|d| current_depth < d);

    // Liste les entrées du dossier (les erreurs d'accès sont signalées).
    let read_dir = match std::fs::read_dir(dir_path) {
        Ok(it) => it,
        Err(e) => {
            if let Some(err) = &shared.error {
                err(dir_path, &format!("{:?}", e.kind()));
            }
            return FolderNode::new(dir_path.to_path_buf(), 0);
        }
    };

    // Classe les entrées : sous-dossiers à explorer vs fichiers à stat.
    let mut subdirs: Vec<(String, PathBuf)> = Vec::new();
    let mut file_paths: Vec<PathBuf> = Vec::new();

    for entry in read_dir {
        let entry = match entry {
            Ok(e) => e,
            Err(e) => {
                if let Some(err) = &shared.error {
                    err(dir_path, &format!("{:?}", e.kind()));
                }
                continue;
            }
        };
        let entry_path = entry.path();
        if let Some(progress) = &shared.progress {
            progress(&entry_path);
        }
        if entry_is_dir(&entry, shared.follow_links) {
            let fname = entry.file_name().to_string_lossy().into_owned();
            if shared.ignore_dirs.contains(&fname) {
                continue;
            }
            subdirs.push((fname, entry_path));
        } else if shared.collect_files {
            file_paths.push(entry_path);
        }
    }

    // Tailles des fichiers : séquentiel ou parallèle par batch de dossier.
    let results = match pool {
        Some(pool) => pool.stat_batch(file_paths),
        None => file_paths
            .into_iter()
            .map(|p| stat_one(&p, shared))
            .collect::<Vec<_>>(),
    };
    for (fi, counted) in results {
        total += counted;
        files.push(fi);
    }

    // Récursion sur les sous-dossiers (bornée par scan_depth).
    if !subdirs.is_empty() && may_descend {
        for (fname, sub_path) in subdirs {
            if !can_descend(&sub_path, shared) {
                folders.insert(
                    fname,
                    FolderNode {
                        path: sub_path,
                        total_size: 0,
                        files: Vec::new(),
                        folders: BTreeMap::new(),
                        explored: false,
                    },
                );
                continue;
            }
            let child = build_node(&sub_path, current_depth + 1, shared, pool);
            total += child.total_size;
            folders.insert(fname, child);
        }
    } else if !subdirs.is_empty() {
        // Dossier connu mais pas exploré → taille 0.
        for (fname, sub_path) in subdirs {
            folders.insert(
                fname,
                FolderNode {
                    path: sub_path,
                    total_size: 0,
                    files: Vec::new(),
                    folders: BTreeMap::new(),
                    explored: false,
                },
            );
        }
    }

    FolderNode {
        path: dir_path.to_path_buf(),
        total_size: total,
        files,
        folders,
        explored: true,
    }
}

/// Vrai si on peut descendre dans ce dossier (garde anti-boucle).
///
/// En mode `follow_links`, un dossier déjà visité via son inode
/// `(dev, ino)` n'est pas re-exploré (boucle évitée).
pub(super) fn can_descend(entry_path: &Path, shared: &ScanShared) -> bool {
    if !shared.follow_links {
        return true;
    }
    let key = match file_ids_from_path(entry_path) {
        Some(k) => k,
        None => return true,
    };
    let mut visited = shared.visited_dirs.lock().unwrap();
    if visited.contains(&key) {
        return false;
    }
    visited.insert(key);
    true
}

/// Marque la racine comme visitée (anti-boucle via symlink).
pub(super) fn mark_dir_visited(dir_path: &Path, shared: &ScanShared) {
    if let Some(key) = file_ids_from_path(dir_path) {
        shared.visited_dirs.lock().unwrap().insert(key);
    }
}
