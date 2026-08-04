//! Helpers partagés par les tests d'intégration.
//!
//! Chaque crate de test (`tests/*_test.rs`) compile ce module séparément et
//! n'utilise pas forcément tous les helpers → `dead_code` est autorisé ici.

#![allow(dead_code)]

use std::collections::{HashMap, HashSet};
use std::fs;
use std::ops::Deref;
use std::path::{Path, PathBuf};

use storage_check::scanner::FolderNode;

/// Dossier temporaire auto-nettoyé (équivalent de `tempfile.mkdtemp`).
pub struct TempDir(PathBuf);

impl TempDir {
    pub fn new(name: &str) -> Self {
        let dir =
            std::env::temp_dir().join(format!("storage_check_rs_{}_{}", name, std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        TempDir(dir)
    }
}

impl Deref for TempDir {
    type Target = Path;
    fn deref(&self) -> &Path {
        &self.0
    }
}

impl Drop for TempDir {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

/// Crée l'arborescence type des tests (identique à `test_scanner.py`).
///
/// - `root.txt` (100 o)
/// - `dir_a/file_a1.txt` (200 o), `dir_a/file_a2.txt` (300 o)
/// - `dir_b/` (vide)
/// - `dir_c/sub_c/deep.txt` (500 o)
pub fn create_temp_structure(dir: &Path) {
    fs::write(dir.join("root.txt"), "a".repeat(100)).unwrap();

    let dir_a = dir.join("dir_a");
    fs::create_dir_all(&dir_a).unwrap();
    fs::write(dir_a.join("file_a1.txt"), "b".repeat(200)).unwrap();
    fs::write(dir_a.join("file_a2.txt"), "c".repeat(300)).unwrap();

    let dir_b = dir.join("dir_b");
    fs::create_dir_all(&dir_b).unwrap();

    let dir_c = dir.join("dir_c");
    fs::create_dir_all(&dir_c).unwrap();
    let sub_c = dir_c.join("sub_c");
    fs::create_dir_all(&sub_c).unwrap();
    fs::write(sub_c.join("deep.txt"), "d".repeat(500)).unwrap();
}

/// Crée un lien symbolique (fichier ou dossier selon la cible).
#[cfg(unix)]
pub fn make_symlink(target: &Path, link: &Path) {
    std::os::unix::fs::symlink(target, link).unwrap();
}

#[cfg(windows)]
pub fn make_symlink(target: &Path, link: &Path) {
    let is_dir = fs::metadata(target).map(|m| m.is_dir()).unwrap_or(false);
    if is_dir {
        std::os::windows::fs::symlink_dir(target, link).unwrap();
    } else {
        std::os::windows::fs::symlink_file(target, link).unwrap();
    }
}

/// Vrai si on peut créer des liens symboliques sur ce système.
#[cfg(unix)]
pub fn can_create_symlink(dir: &Path) -> bool {
    let link = dir.join("_probe_link");
    let target = dir.join("_probe_target");
    let _ = fs::write(&target, "x");
    let ok = std::os::unix::fs::symlink(&target, &link).is_ok();
    let _ = fs::remove_file(&link);
    ok
}

#[cfg(windows)]
pub fn can_create_symlink(dir: &Path) -> bool {
    let link = dir.join("_probe_link");
    let target = dir.join("_probe_target");
    let _ = fs::write(&target, "x");
    let ok = std::os::windows::fs::symlink_file(&target, &link).is_ok();
    let _ = fs::remove_file(&link);
    ok
}

/// Ensemble `(chemin, taille)` des fichiers d'un arbre, pour comparaison.
pub fn tree_files(node: &FolderNode) -> HashSet<(PathBuf, u64)> {
    fn walk(node: &FolderNode, set: &mut HashSet<(PathBuf, u64)>) {
        for f in &node.files {
            set.insert((f.path.clone(), f.size));
        }
        for child in node.folders.values() {
            walk(child, set);
        }
    }
    let mut set = HashSet::new();
    walk(node, &mut set);
    set
}

/// `{chemin: total_size}` pour chaque dossier de l'arbre, pour comparaison.
pub fn tree_sizes(node: &FolderNode) -> HashMap<PathBuf, u64> {
    fn walk(node: &FolderNode, map: &mut HashMap<PathBuf, u64>) {
        map.insert(node.path.clone(), node.total_size);
        for child in node.folders.values() {
            walk(child, map);
        }
    }
    let mut map = HashMap::new();
    walk(node, &mut map);
    map
}
