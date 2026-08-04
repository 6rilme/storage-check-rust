//! `stat()` des fichiers : taille logique/occupation + déduplication des
//! liens durs. Sous-module de `scanner`.

use std::fs;
use std::path::Path;

use super::file_ids::{file_ids_from_meta, file_ids_from_path};
use super::{FileInfo, ScanShared};

/// Taille d'un fichier : `st_size` ou `st_blocks * 512` si `disk_usage`.
pub(super) fn size_from_meta(md: &fs::Metadata, disk_usage: bool) -> u64 {
    if disk_usage {
        #[cfg(unix)]
        {
            use std::os::unix::fs::MetadataExt;
            let blocks = md.blocks();
            if blocks > 0 {
                return blocks * 512;
            }
        }
        // Sur les plateformes sans st_blocks (Windows), repli sur st_size.
    }
    md.len()
}

fn file_name_of(path: &Path) -> String {
    path.file_name()
        .map(|s| s.to_string_lossy().into_owned())
        .unwrap_or_default()
}

/// Détermine si une entrée est un dossier (en suivant ou non les liens).
pub(super) fn entry_is_dir(entry: &fs::DirEntry, follow_links: bool) -> bool {
    if follow_links {
        fs::metadata(entry.path())
            .map(|m| m.is_dir())
            .unwrap_or(false)
    } else {
        entry.file_type().map(|t| t.is_dir()).unwrap_or(false)
    }
}

/// Stat un fichier et retourne `(FileInfo, taille comptée)`.
///
/// La taille comptée peut être 0 quand l'inode `(dev, ino)` a déjà été
/// rencontré (déduplication des liens durs). Le `FileInfo` garde sa taille
/// réelle pour l'affichage.
pub(super) fn stat_one(path: &Path, shared: &ScanShared) -> (FileInfo, u64) {
    let md = if shared.follow_links {
        fs::metadata(path)
    } else {
        fs::symlink_metadata(path)
    };
    let md = match md {
        Ok(m) => m,
        Err(e) => {
            if let Some(err) = &shared.error {
                err(path, &format!("{:?}", e.kind()));
            }
            return (
                FileInfo {
                    path: path.to_path_buf(),
                    name: file_name_of(path),
                    size: 0,
                },
                0,
            );
        }
    };

    let size = size_from_meta(&md, shared.disk_usage);
    let mut counted = size;
    if size > 0 && shared.hardlink_dedup {
        // Priorité au Metadata déjà obtenu (aucun syscall supplémentaire sur
        // Unix) ; repli sur une ouverture du fichier (Windows).
        let key = file_ids_from_meta(&md).or_else(|| file_ids_from_path(path));
        if let Some(key) = key {
            let mut seen = shared.seen_inodes.lock().unwrap();
            if seen.contains(&key) {
                counted = 0;
            } else {
                seen.insert(key);
            }
        }
    }
    (
        FileInfo {
            path: path.to_path_buf(),
            name: file_name_of(path),
            size,
        },
        counted,
    )
}
