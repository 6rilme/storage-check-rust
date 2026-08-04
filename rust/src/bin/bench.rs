//! Benchmark du scan : séquentiel vs parallèle (stat vs scandir seul).
//!
//! Équivalent Rust de `python/storage-check/scripts/benchmark_scan.py`.
//!
//! Usage :
//!     cargo run --release --bin storage-check-bench -- --path C:\Users --repeat 3 --workers 4

use std::path::{Path, PathBuf};
use std::time::Instant;

use storage_check::scanner::{self, ScanOptions};

fn default_workers() -> usize {
    let cpus = std::thread::available_parallelism()
        .map(|n| n.get())
        .unwrap_or(1);
    (cpus + 4).clamp(1, 32)
}

/// Retourne le meilleur temps (s) de `repeat` scans du même dossier.
fn time_scan(path: &Path, workers: usize, collect_files: bool, repeat: usize) -> f64 {
    let mut best = f64::INFINITY;
    for _ in 0..repeat {
        let opts = ScanOptions {
            ignore_dirs: scanner::DEFAULT_IGNORE_DIRS
                .iter()
                .map(|s| s.to_string())
                .collect(),
            scan_depth: None,
            collect_files,
            workers,
            hardlink_dedup: true,
            follow_links: false,
            disk_usage: false,
        };
        let start = Instant::now();
        scanner::scan_folder_tree(path, &opts, None, None);
        best = best.min(start.elapsed().as_secs_f64());
    }
    best
}

fn main() {
    let argv: Vec<String> = std::env::args().skip(1).collect();
    let mut path = PathBuf::from(".");
    let mut repeat = 3usize;
    let mut workers: Option<usize> = None;

    let mut i = 0;
    while i < argv.len() {
        match argv[i].as_str() {
            "--path" => {
                i += 1;
                path = PathBuf::from(&argv[i]);
            }
            "--repeat" => {
                i += 1;
                repeat = argv[i].parse().unwrap_or(3);
            }
            "--workers" => {
                i += 1;
                workers = argv[i].parse().ok();
            }
            _ => {}
        }
        i += 1;
    }

    if !path.is_dir() {
        eprintln!("Erreur : '{}' n'est pas un dossier.", path.display());
        std::process::exit(1);
    }
    let workers = workers.unwrap_or_else(default_workers);

    println!(
        "Benchmark sur : {}  ({} répétitions)",
        path.display(),
        repeat
    );
    println!("{:<28}{:>12}", "Mode", "Temps (s)");
    println!("{}", "-".repeat(40));

    let t_scandir = time_scan(&path, 1, false, repeat);
    println!("{:<28}{:>12.3}", "scandir seul (workers=1)", t_scandir);

    let t_seq = time_scan(&path, 1, true, repeat);
    println!("{:<28}{:>12.3}", "séquentiel complet", t_seq);
    println!(
        "{:<28}{:>12.3}",
        "  → coût du stat (séquentiel)",
        t_seq - t_scandir
    );

    let t_par = time_scan(&path, workers, true, repeat);
    println!(
        "{:<28}{:>12.3}",
        format!("parallèle (workers={})", workers),
        t_par
    );
    println!(
        "{:<28}{:>12.3}",
        "  → coût du stat (parallèle)",
        t_par - t_scandir
    );

    println!("{}", "-".repeat(40));
    let speedup = if t_par > 0.0 {
        t_seq / t_par
    } else {
        f64::INFINITY
    };
    println!("Speedup parallèle vs séquentiel : {:.2}×", speedup);
    println!("Critère de succès : > 1,5×");

    let opts_seq = ScanOptions {
        ignore_dirs: vec![],
        scan_depth: None,
        collect_files: true,
        workers: 1,
        hardlink_dedup: true,
        follow_links: false,
        disk_usage: false,
    };
    let opts_par = ScanOptions {
        workers,
        ..opts_seq.clone()
    };
    let tree_seq = scanner::scan_folder_tree(&path, &opts_seq, None, None);
    let tree_par = scanner::scan_folder_tree(&path, &opts_par, None, None);
    if tree_seq.total_size == tree_par.total_size {
        println!(
            "Total identique séquentiel/parallèle : {} ✅",
            tree_seq.total_size
        );
    } else {
        println!(
            "⚠ Totaux différents : séquentiel={} parallèle={}",
            tree_seq.total_size, tree_par.total_size
        );
    }
}
