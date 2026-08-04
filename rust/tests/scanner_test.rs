//! Tests d'intégration du scanner — cas de base (portage de `test_scanner.py`).
//!
//! Les cas avancés (parallélisme, liens durs, symlinks, `--disk-usage`)
//! vivent dans `scanner_advanced_test.rs`.

mod common;

use std::fs;
use std::path::Path;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};

use common::{create_temp_structure, TempDir};
use storage_check::scanner::{self, ScanOptions};

fn full_scan_options() -> ScanOptions {
    ScanOptions {
        scan_depth: None,
        ..ScanOptions::default()
    }
}

#[test]
fn builds_tree_structure() {
    let tmp = TempDir::new("tree");
    create_temp_structure(&tmp);
    let tree = scanner::scan_folder_tree(&tmp, &full_scan_options(), None, None);
    assert_eq!(tree.name(), tmp.file_name().unwrap().to_string_lossy());
    assert!(tree.folders.contains_key("dir_a"));
    assert!(tree.folders.contains_key("dir_b"));
    assert!(tree.folders.contains_key("dir_c"));
    assert!(tree.files.iter().any(|f| f.name == "root.txt"));
}

#[test]
fn cumulative_sizes_full_scan() {
    let tmp = TempDir::new("sizes");
    create_temp_structure(&tmp);
    let tree = scanner::scan_folder_tree(&tmp, &full_scan_options(), None, None);
    assert_eq!(tree.folders["dir_a"].total_size, 500);
    assert_eq!(tree.folders["dir_b"].total_size, 0);
    assert_eq!(tree.folders["dir_c"].folders["sub_c"].total_size, 500);
    assert_eq!(tree.folders["dir_c"].total_size, 500);
    assert_eq!(tree.total_size, 1100);
}

#[test]
fn depth_limited_scan() {
    let tmp = TempDir::new("depth");
    create_temp_structure(&tmp);
    let opts = ScanOptions {
        scan_depth: Some(1),
        ..ScanOptions::default()
    };
    let tree = scanner::scan_folder_tree(&tmp, &opts, None, None);
    assert!(tree.folders.contains_key("dir_c"));
    assert_eq!(tree.folders["dir_c"].total_size, 0);
    assert!(tree.folders["dir_c"].folders.contains_key("sub_c"));
    assert_eq!(tree.folders["dir_c"].folders["sub_c"].total_size, 0);
    assert!(!tree.folders["dir_c"].folders["sub_c"].explored);
    assert_eq!(tree.folders["dir_a"].total_size, 500);
    assert_eq!(tree.total_size, 600);
}

#[test]
fn ignores_default_dirs() {
    let tmp = TempDir::new("ignore_default");
    create_temp_structure(&tmp);
    fs::create_dir_all(tmp.join(".git")).unwrap();
    fs::write(tmp.join(".git").join("config"), "fake").unwrap();
    let tree = scanner::scan_folder_tree(&tmp, &full_scan_options(), None, None);
    assert!(!tree.folders.contains_key(".git"));
}

#[test]
fn ignores_custom_dirs() {
    let tmp = TempDir::new("ignore_custom");
    create_temp_structure(&tmp);
    fs::create_dir_all(tmp.join("custom_cache")).unwrap();
    fs::write(tmp.join("custom_cache").join("data"), "x").unwrap();
    let opts = ScanOptions {
        ignore_dirs: vec!["custom_cache".to_string()],
        ..full_scan_options()
    };
    let tree = scanner::scan_folder_tree(&tmp, &opts, None, None);
    assert!(!tree.folders.contains_key("custom_cache"));
}

#[test]
fn progress_callback_called_per_entry() {
    let tmp = TempDir::new("progress");
    create_temp_structure(&tmp);
    let count = Arc::new(AtomicUsize::new(0));
    let prog_cb: Arc<scanner::ProgressCb> = {
        let count = count.clone();
        Arc::new(move |_p: &Path| {
            count.fetch_add(1, Ordering::SeqCst);
        })
    };
    scanner::scan_folder_tree(&tmp, &full_scan_options(), Some(prog_cb), None);
    // root.txt, dir_a (x2 fichiers), dir_b, dir_c, sub_c, deep.txt = 8 entrées.
    assert!(count.load(Ordering::SeqCst) >= 8);
}

#[test]
fn no_errors_on_normal_scan() {
    let tmp = TempDir::new("no_errors");
    create_temp_structure(&tmp);
    let errors = Arc::new(Mutex::new(Vec::new()));
    let err_cb: Arc<scanner::ErrorCb> = {
        let errors = errors.clone();
        Arc::new(move |p: &Path, _k: &str| {
            errors.lock().unwrap().push(p.display().to_string());
        })
    };
    scanner::scan_folder_tree(&tmp, &full_scan_options(), None, Some(err_cb));
    assert!(errors.lock().unwrap().is_empty());
}
