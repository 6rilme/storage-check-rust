//! Point d'entrée CLI pour storage-check.
//!
//! Portage de `python/storage-check/src/storage_check/cli.py`. Le parsing des
//! arguments vit dans `cli/args.rs`, le zoom (`--drill`) dans `cli/drill.rs`
//! et la console (progression, ANSI) dans `cli/console.rs`.

mod args;
mod console;
mod drill;

use std::io::IsTerminal;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Arc;

use crate::display::{self, DisplayOptions};
use crate::report::{export_csv, export_txt, flatten_tree};
use crate::scanner::{self, ScanOptions};
use crate::VERSION;

// API de parsing exposée (utilisée aussi par les tests d'intégration).
pub use args::{parse_args, Args, CliAction, ColorMode};

use args::print_help;
use console::{enable_ansi_if_console, make_error_callback, make_progress_callback};
use drill::{resolve_drill_target, DisplayRoot, DrillTarget};

/// Point d'entrée principal (code de retour process).
pub fn main() -> i32 {
    // Windows : active les séquences ANSI et l'UTF-8 sur la console.
    enable_ansi_if_console();

    let argv: Vec<String> = std::env::args().skip(1).collect();
    let args = match parse_args(&argv) {
        Ok(CliAction::Run(args)) => *args,
        Ok(CliAction::Help) => {
            print_help();
            return 0;
        }
        Ok(CliAction::Version) => {
            println!("storage-check {}", VERSION);
            return 0;
        }
        Err(msg) => {
            eprintln!("usage: storage-check [-h] [options]");
            eprintln!("storage-check: error: {}", msg);
            eprintln!("Essayez 'storage-check --help' pour plus d'informations.");
            return 2;
        }
    };

    run(args)
}

fn run(args: Args) -> i32 {
    let path = match resolve_path(&args.path) {
        Ok(p) => p,
        Err(code) => return code,
    };

    let ignore_dirs = build_ignore_dirs(&args.ignore);
    let color = resolve_color(&args.color);

    // Callback de progression.
    let progress: Option<Arc<scanner::ProgressCb>> = if args.progress {
        Some(make_progress_callback())
    } else {
        None
    };

    // Suivi des erreurs d'accès : signalées sur stderr en mode --verbose.
    let error_count = Arc::new(AtomicUsize::new(0));
    let error: Option<Arc<scanner::ErrorCb>> = if args.verbose {
        Some(make_error_callback(error_count.clone()))
    } else {
        None
    };

    // Un export ou --top-files demande la profondeur complète : on scanne UNE
    // SEULE fois en profondeur illimitée ; l'affichage reste borné par --depth.
    let need_export = args.export_txt.is_some() || args.export_csv.is_some();
    let need_full_scan = need_export || args.top_files > 0;
    let scan_depth = if need_full_scan {
        None
    } else {
        Some(args.depth)
    };

    println!("Scan de {}…", path.display());

    let scan_opts = ScanOptions {
        ignore_dirs,
        scan_depth,
        collect_files: true,
        workers: args.workers.unwrap_or_else(default_workers),
        hardlink_dedup: args.hardlink_dedup,
        follow_links: args.follow_links,
        disk_usage: args.disk_usage,
    };

    let root = scanner::scan_folder_tree(&path, &scan_opts, progress.clone(), error.clone());

    if root.total_size == 0 && root.files.is_empty() && root.folders.is_empty() {
        println!("Aucune entrée trouvée.");
        return 0;
    }

    // Drill : zoom sur un sous-dossier (re-scan ciblé si hors profondeur).
    let display_root: DisplayRoot = if let Some(drill) = &args.drill {
        match resolve_drill_target(&root, drill, &path, &scan_opts, progress, error) {
            DrillTarget::InTree(node) => {
                println!("Zoom sur : {}", node.path.display());
                if !std::ptr::eq(node, &root) {
                    println!("  (taille : {})", display::format_size(node.total_size, 1));
                }
                DisplayRoot::Borrowed(node)
            }
            DrillTarget::Rescanned(node) => {
                println!("Zoom sur : {}", node.path.display());
                println!("  (re-scan ciblé : la cible était hors de la profondeur scannée)");
                println!("  (taille : {})", display::format_size(node.total_size, 1));
                DisplayRoot::Owned(node)
            }
            DrillTarget::NotFound => {
                eprintln!("Erreur : dossier '{}' introuvable.", drill);
                return 1;
            }
        }
    } else {
        DisplayRoot::Borrowed(&root)
    };

    // Synthèse.
    println!("\n{}", "=".repeat(50));
    println!(
        "Total scanné : {}",
        display::format_size(root.total_size, 1)
    );
    println!(
        "  Dossiers : {}   Fichiers : {}",
        root.folders.len(),
        root.files.len()
    );

    let min_size = match parse_min_size(args.min_size.as_deref()) {
        Ok(v) => v,
        Err(_) => return 1,
    };
    if args.min_size.is_some() {
        println!("  Seuil minimum : {}", display::format_size(min_size, 1));
    }
    println!("{}", "=".repeat(50));

    // Affichage arborescent.
    let display_opts = DisplayOptions {
        depth: args.depth,
        top_n: args.top,
        folders_only: args.folders_only,
        min_size,
        color,
        sort_by: args.sort,
        ascending: args.ascending,
    };
    let display_node = display_root.as_node();
    if args.depth == 0 {
        // Mode résumé : une seule ligne.
        println!(
            "{:>10}  [D]  {}",
            display::format_size(display_node.total_size, 1),
            display_node.path.display()
        );
    } else {
        display::display_folder_tree(display_node, &display_opts);
    }

    // Top fichiers : réutilise l'arbre déjà scanné — aucun re-scan disque.
    if args.top_files > 0 {
        display::display_top_files(
            display_node,
            args.top_files,
            min_size,
            color,
            args.sort,
            args.ascending,
        );
    }

    // Export : réutilise l'arbre déjà scanné — aucun re-scan disque.
    if need_export {
        let entries = flatten_tree(&root);
        if let Some(out) = &args.export_txt {
            if let Err(e) = export_txt(&entries, out, args.folders_only, min_size) {
                eprintln!("Erreur : export TXT échoué : {}", e);
                return 1;
            }
        }
        if let Some(out) = &args.export_csv {
            if let Err(e) = export_csv(&entries, out, args.folders_only, min_size) {
                eprintln!("Erreur : export CSV échoué : {}", e);
                return 1;
            }
        }
    }

    // Bilan des erreurs d'accès (mode --verbose).
    if args.verbose {
        let n = error_count.load(Ordering::SeqCst);
        if n > 0 {
            eprintln!(
                "\n⚠ {} entrée(s) inaccessible(s) pendant le scan (--verbose).",
                n
            );
        }
    }

    0
}

// ── Helpers ──────────────────────────────────────────────────────────────

/// Valide et résout le chemin à analyser.
fn resolve_path(path: &Path) -> Result<PathBuf, i32> {
    let resolved = std::fs::canonicalize(path)
        .unwrap_or_else(|_| std::path::absolute(path).unwrap_or_else(|_| path.to_path_buf()));
    let resolved = strip_verbatim_prefix(resolved);
    if !resolved.exists() {
        eprintln!("Erreur : le chemin '{}' n'existe pas.", resolved.display());
        return Err(1);
    }
    if !resolved.is_dir() {
        eprintln!("Erreur : '{}' n'est pas un dossier.", resolved.display());
        return Err(1);
    }
    Ok(resolved)
}

/// Windows : `canonicalize` renvoie parfois le préfixe verbeux `\\?\`.
/// Python (`Path.resolve`) l'enlève — on normalise pour une sortie identique.
#[cfg(windows)]
fn strip_verbatim_prefix(p: PathBuf) -> PathBuf {
    let s = p.to_string_lossy();
    if let Some(rest) = s.strip_prefix(r"\\?\UNC\") {
        return PathBuf::from(format!(r"\\{}", rest));
    }
    if let Some(rest) = s.strip_prefix(r"\\?\") {
        return PathBuf::from(rest);
    }
    p
}

#[cfg(not(windows))]
fn strip_verbatim_prefix(p: PathBuf) -> PathBuf {
    p
}

/// Construit la liste des dossiers à ignorer (défaut + extras).
fn build_ignore_dirs(extra: &[String]) -> Vec<String> {
    let mut dirs: Vec<String> = scanner::DEFAULT_IGNORE_DIRS
        .iter()
        .map(|s| s.to_string())
        .collect();
    dirs.extend(extra.iter().cloned());
    dirs
}

/// Nombre de threads de scan par défaut (I/O-bound : plus que le nb de CPU).
fn default_workers() -> usize {
    let cpus = std::thread::available_parallelism()
        .map(|n| n.get())
        .unwrap_or(1);
    (cpus + 4).clamp(1, 32)
}

/// Convertit le mode `--color` en booléen d'activation des couleurs.
fn resolve_color(mode: &ColorMode) -> bool {
    match mode {
        ColorMode::Always => true,
        ColorMode::Never => false,
        ColorMode::Auto => std::io::stdout().is_terminal(),
    }
}

/// Parse l'option `--min-size`.
fn parse_min_size(text: Option<&str>) -> Result<u64, ()> {
    match text {
        None => Ok(0),
        Some(t) => match display::parse_size(t) {
            Ok(v) => Ok(v),
            Err(msg) => {
                eprintln!("Erreur : {}", msg);
                Err(())
            }
        },
    }
}
