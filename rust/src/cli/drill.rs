//! Zoom (`--drill`) sur un sous-dossier.
//!
//! Résout la cible du `--drill` : recherche dans l'arbre déjà scanné, chemin
//! relatif au dossier racine, puis recherche par nom sur le système de
//! fichiers ; re-scan ciblé si la cible est hors de la profondeur scannée.
//! Sous-module de `cli`.

use std::collections::HashSet;
use std::path::{Path, PathBuf};
use std::sync::Arc;

use crate::scanner::{self, FolderNode, ScanOptions};

/// Cible du `--drill` : noeud réutilisé ou arbre re-scanné.
pub(crate) enum DrillTarget<'a> {
    InTree(&'a FolderNode),
    Rescanned(FolderNode),
    NotFound,
}

/// Racine d'affichage : réutilisée depuis l'arbre scanné ou issue d'un re-scan.
pub(crate) enum DisplayRoot<'a> {
    Borrowed(&'a FolderNode),
    Owned(FolderNode),
}

impl<'a> DisplayRoot<'a> {
    pub(crate) fn as_node(&self) -> &FolderNode {
        match self {
            DisplayRoot::Borrowed(n) => n,
            DisplayRoot::Owned(n) => n,
        }
    }
}

/// Cherche un sous-dossier dans l'arbre par nom ou chemin relatif.
fn find_drill_node<'a>(node: &'a FolderNode, name: &str) -> Option<&'a FolderNode> {
    use std::path::Component;
    let parts: Vec<String> = std::path::Path::new(name)
        .components()
        .filter_map(|c| match c {
            Component::Normal(s) => Some(s.to_string_lossy().into_owned()),
            Component::ParentDir => Some("..".to_string()),
            _ => None,
        })
        .collect();

    // Chemin relatif (ex : "UserA/Desktop") : on descend composant par composant.
    if parts.len() > 1 {
        let mut current = node;
        if current.name() != parts[0] {
            current = find_drill_node(current, &parts[0])?;
        }
        for part in &parts[1..] {
            current = current.folders.get(part)?;
        }
        return Some(current);
    }

    // En dernier recours : recherche récursive par nom de dossier.
    if node.name() == name {
        return Some(node);
    }
    for child in node.folders.values() {
        if let Some(result) = find_drill_node(child, name) {
            return Some(result);
        }
    }
    None
}

/// Recherche récursivement un dossier par nom sous `base` (dossiers uniquement).
fn find_dir_by_name(base: &Path, name: &str, ignore_dirs: &HashSet<String>) -> Option<PathBuf> {
    let mut stack: Vec<PathBuf> = vec![base.to_path_buf()];
    while let Some(dir) = stack.pop() {
        let entries = match std::fs::read_dir(&dir) {
            Ok(e) => e,
            Err(_) => continue,
        };
        let mut subdirs = Vec::new();
        for entry in entries.flatten() {
            let fname = entry.file_name().to_string_lossy().into_owned();
            if ignore_dirs.contains(&fname) {
                continue;
            }
            let is_dir = entry.file_type().map(|t| t.is_dir()).unwrap_or(false);
            if is_dir {
                if fname == name {
                    return Some(entry.path());
                }
                subdirs.push(entry.path());
            }
        }
        stack.extend(subdirs);
    }
    None
}

/// Résout la cible du `--drill` et la re-scanne si nécessaire.
///
/// Priorité : arbre déjà scanné → chemin relatif au dossier racine →
/// recherche par nom sur le système de fichiers.
pub(crate) fn resolve_drill_target<'a>(
    root: &'a FolderNode,
    drill: &str,
    base_path: &Path,
    opts: &ScanOptions,
    progress: Option<Arc<scanner::ProgressCb>>,
    error: Option<Arc<scanner::ErrorCb>>,
) -> DrillTarget<'a> {
    // 1) Déjà dans l'arbre scanné et exploré → pas de re-scan.
    if let Some(found) = find_drill_node(root, drill) {
        if found.explored {
            return DrillTarget::InTree(found);
        }
    }

    // 2) Chemin relatif au dossier racine (ex : --drill UserA/Desktop).
    let target =
        std::fs::canonicalize(base_path.join(drill)).unwrap_or_else(|_| base_path.join(drill));
    if target.is_dir() {
        let mut rescanned = opts.clone();
        rescanned.scan_depth = None;
        let node = scanner::scan_folder_tree(&target, &rescanned, progress, error);
        return DrillTarget::Rescanned(node);
    }

    // 3) Recherche par nom sur le système de fichiers.
    let name = std::path::Path::new(drill)
        .file_name()
        .map(|s| s.to_string_lossy().into_owned())
        .unwrap_or_else(|| drill.to_string());
    let ignore: HashSet<String> = opts.ignore_dirs.iter().cloned().collect();
    if let Some(found_path) = find_dir_by_name(base_path, &name, &ignore) {
        let mut rescanned = opts.clone();
        rescanned.scan_depth = None;
        let node = scanner::scan_folder_tree(&found_path, &rescanned, progress, error);
        return DrillTarget::Rescanned(node);
    }

    DrillTarget::NotFound
}
