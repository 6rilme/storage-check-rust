//! Tests d'intégration du scanner — cas avancés : parallélisme, liens durs,
//! symlinks (boucles, cassés) et `--disk-usage`.

mod common;

use std::fs;
use std::path::Path;
use std::sync::{Arc, Mutex};

use common::{can_create_symlink, make_symlink, tree_files, tree_sizes, TempDir};
use storage_check::scanner::{self, ScanOptions};

fn full_scan_options() -> ScanOptions {
    ScanOptions {
        scan_depth: None,
        ..ScanOptions::default()
    }
}

#[test]
fn parallel_matches_sequential() {
    let tmp = TempDir::new("parallel");
    fs::write(tmp.join("a.txt"), "a".repeat(100)).unwrap();
    let d1 = tmp.join("d1");
    fs::create_dir_all(&d1).unwrap();
    fs::write(d1.join("b.txt"), "b".repeat(200)).unwrap();
    let d2 = d1.join("d2");
    fs::create_dir_all(&d2).unwrap();
    fs::write(d2.join("c.txt"), "c".repeat(300)).unwrap();

    let seq = scanner::scan_folder_tree(
        &tmp,
        &ScanOptions {
            scan_depth: None,
            workers: 1,
            ..ScanOptions::default()
        },
        None,
        None,
    );
    let par = scanner::scan_folder_tree(
        &tmp,
        &ScanOptions {
            scan_depth: None,
            workers: 4,
            ..ScanOptions::default()
        },
        None,
        None,
    );
    assert_eq!(seq.total_size, 600);
    assert_eq!(par.total_size, 600);
    assert_eq!(tree_files(&seq), tree_files(&par));
    assert_eq!(tree_sizes(&seq), tree_sizes(&par));
}

#[test]
fn hardlink_dedup_by_default() {
    let tmp = TempDir::new("hardlink");
    let f1 = tmp.join("f1.bin");
    fs::write(&f1, "x".repeat(500)).unwrap();
    match fs::hard_link(&f1, tmp.join("f2.bin")) {
        Ok(()) => {
            let tree = scanner::scan_folder_tree(&tmp, &full_scan_options(), None, None);
            assert_eq!(tree.total_size, 500);
            assert_eq!(tree.files.len(), 2);
            assert_eq!(
                tree.files
                    .iter()
                    .map(|f| f.name.as_str())
                    .collect::<std::collections::HashSet<_>>(),
                std::collections::HashSet::from(["f1.bin", "f2.bin"])
            );
            let opts = ScanOptions {
                hardlink_dedup: false,
                ..full_scan_options()
            };
            let tree2 = scanner::scan_folder_tree(&tmp, &opts, None, None);
            assert_eq!(tree2.total_size, 1000);
        }
        Err(_) => {
            eprintln!("hard link non supporté sur ce système, test ignoré");
        }
    }
}

#[test]
fn symlink_loop_no_explosion() {
    let tmp = TempDir::new("symloop");
    if !can_create_symlink(&tmp) {
        eprintln!("symlinks non supportés sur ce système, test ignoré");
        return;
    }
    let sub = tmp.join("sub");
    fs::create_dir_all(&sub).unwrap();
    fs::write(sub.join("a.txt"), "x".repeat(100)).unwrap();
    make_symlink(&sub, &sub.join("loop"));

    let opts = ScanOptions {
        scan_depth: None,
        follow_links: true,
        workers: 1,
        ..ScanOptions::default()
    };
    let tree = scanner::scan_folder_tree(&tmp, &opts, None, None);
    assert_eq!(tree.total_size, 100);
    assert!(!tree.folders["sub"].folders["loop"].explored);
}

#[test]
fn symlink_loop_parallel() {
    let tmp = TempDir::new("symloop_par");
    if !can_create_symlink(&tmp) {
        eprintln!("symlinks non supportés sur ce système, test ignoré");
        return;
    }
    let sub = tmp.join("sub");
    fs::create_dir_all(&sub).unwrap();
    fs::write(sub.join("a.txt"), "x".repeat(100)).unwrap();
    make_symlink(&sub, &sub.join("loop"));

    let opts = ScanOptions {
        scan_depth: None,
        follow_links: true,
        workers: 4,
        ..ScanOptions::default()
    };
    let tree = scanner::scan_folder_tree(&tmp, &opts, None, None);
    assert_eq!(tree.total_size, 100);
}

#[cfg(windows)]
#[test]
fn disk_usage_falls_back_to_size_on_windows() {
    let tmp = TempDir::new("diskusage_win");
    fs::write(tmp.join("data.bin"), "x".repeat(1000)).unwrap();
    let opts = ScanOptions {
        scan_depth: None,
        disk_usage: true,
        ..ScanOptions::default()
    };
    let tree = scanner::scan_folder_tree(&tmp, &opts, None, None);
    // Windows : st_blocks non exposé par std → repli sur st_size.
    assert_eq!(tree.files[0].size, 1000);
}

#[cfg(unix)]
#[test]
fn disk_usage_counts_blocks_on_unix() {
    use std::os::unix::fs::MetadataExt;
    let tmp = TempDir::new("diskusage_unix");
    fs::write(tmp.join("data.bin"), "x".repeat(1000)).unwrap();
    let opts = ScanOptions {
        scan_depth: None,
        disk_usage: true,
        ..ScanOptions::default()
    };
    let tree = scanner::scan_folder_tree(&tmp, &opts, None, None);
    let blocks = fs::metadata(tmp.join("data.bin")).unwrap().blocks();
    assert_eq!(tree.files[0].size, blocks * 512);
}

#[test]
fn broken_symlink_reports_error_when_following() {
    let tmp = TempDir::new("broken");
    if !can_create_symlink(&tmp) {
        eprintln!("symlinks non supportés sur ce système, test ignoré");
        return;
    }
    make_symlink(&tmp.join("absent"), &tmp.join("broken"));

    let errors: Arc<Mutex<Vec<String>>> = Arc::new(Mutex::new(Vec::new()));
    let err_cb: Arc<scanner::ErrorCb> = {
        let errors = errors.clone();
        Arc::new(move |p: &Path, _k: &str| {
            errors.lock().unwrap().push(p.display().to_string());
        })
    };
    let opts = ScanOptions {
        scan_depth: None,
        follow_links: true,
        workers: 1,
        ..ScanOptions::default()
    };
    let tree = scanner::scan_folder_tree(&tmp, &opts, None, Some(err_cb));
    // Symlink cassé → traité comme fichier de taille 0, erreur signalée.
    assert_eq!(tree.total_size, 0);
    assert_eq!(errors.lock().unwrap().len(), 1);
}
