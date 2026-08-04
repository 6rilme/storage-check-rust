//! Tests du parsing CLI (portage de `test_cli.py`).
//!
//! Le parsing vit dans `cli/args.rs` ; ces tests sont intégrés car ils
//! n'accèdent qu'à l'API publique (`parse_args`, `Args`, `CliAction`).

use std::path::PathBuf;

use storage_check::cli::{parse_args, Args, CliAction, ColorMode};
use storage_check::display::SortBy;

fn parse(args: &[&str]) -> Result<CliAction, String> {
    let argv: Vec<String> = args.iter().map(|s| s.to_string()).collect();
    parse_args(&argv)
}

fn run_args(args: &[&str]) -> Args {
    match parse(args).unwrap() {
        CliAction::Run(a) => *a,
        _ => panic!("attendu CliAction::Run"),
    }
}

#[test]
fn default_path_is_cwd() {
    let a = run_args(&[]);
    assert_eq!(a.path, PathBuf::from("."));
    assert_eq!(a.depth, 1);
    assert_eq!(a.top, 30);
    assert_eq!(a.sort, SortBy::Size);
    assert!(!a.ascending);
    assert_eq!(a.color, ColorMode::Auto);
    assert!(a.progress);
    assert!(a.hardlink_dedup);
}

#[test]
fn accepts_path_argument() {
    let a = run_args(&["--path", "C:\\"]);
    assert_eq!(a.path, PathBuf::from("C:\\"));
    let a = run_args(&["-p", "C:\\Users"]);
    assert_eq!(a.path, PathBuf::from("C:\\Users"));
}

#[test]
fn accepts_inline_value() {
    let a = run_args(&["--path=C:\\Data", "--depth=3", "--top=5"]);
    assert_eq!(a.path, PathBuf::from("C:\\Data"));
    assert_eq!(a.depth, 3);
    assert_eq!(a.top, 5);
}

#[test]
fn accepts_depth_and_top() {
    let a = run_args(&["--depth", "3", "--top", "50"]);
    assert_eq!(a.depth, 3);
    assert_eq!(a.top, 50);
    let a = run_args(&["-d", "2", "-t", "10"]);
    assert_eq!(a.depth, 2);
    assert_eq!(a.top, 10);
}

#[test]
fn accepts_drill() {
    let a = run_args(&["--drill", "Users"]);
    assert_eq!(a.drill.as_deref(), Some("Users"));
    let a = run_args(&[]);
    assert!(a.drill.is_none());
}

#[test]
fn accepts_exports() {
    let a = run_args(&["--export-txt", "report.txt", "--export-csv", "report.csv"]);
    assert_eq!(a.export_txt, Some(PathBuf::from("report.txt")));
    assert_eq!(a.export_csv, Some(PathBuf::from("report.csv")));
}

#[test]
fn accepts_folders_only() {
    assert!(run_args(&["-f"]).folders_only);
    assert!(run_args(&["--folders-only"]).folders_only);
    assert!(!run_args(&[]).folders_only);
}

#[test]
fn accepts_min_size() {
    assert_eq!(
        run_args(&["--min-size", "10Mo"]).min_size.as_deref(),
        Some("10Mo")
    );
    assert!(run_args(&[]).min_size.is_none());
}

#[test]
fn accepts_verbose_and_top_files() {
    assert!(run_args(&["--verbose"]).verbose);
    assert_eq!(run_args(&["--top-files", "5"]).top_files, 5);
    assert_eq!(run_args(&[]).top_files, 0);
}

#[test]
fn accepts_sort() {
    assert_eq!(run_args(&["--sort", "name"]).sort, SortBy::Name);
    assert_eq!(run_args(&["--sort", "size"]).sort, SortBy::Size);
    assert!(parse(&["--sort", "bogus"]).is_err());
}

#[test]
fn accepts_asc() {
    assert!(run_args(&["--asc"]).ascending);
    assert!(!run_args(&[]).ascending);
}

#[test]
fn accepts_color_modes() {
    assert_eq!(run_args(&["--color", "always"]).color, ColorMode::Always);
    assert_eq!(run_args(&["--color", "never"]).color, ColorMode::Never);
    assert_eq!(run_args(&["--color", "auto"]).color, ColorMode::Auto);
    assert!(parse(&["--color", "bogus"]).is_err());
}

#[test]
fn no_color_overrides() {
    let a = run_args(&["--no-color"]);
    assert_eq!(a.color, ColorMode::Never);
    // Le dernier argument gagne (comme argparse).
    let a = run_args(&["--color", "always", "--no-color"]);
    assert_eq!(a.color, ColorMode::Never);
    let a = run_args(&["--no-color", "--color", "always"]);
    assert_eq!(a.color, ColorMode::Always);
}

#[test]
fn accepts_workers_and_flags() {
    assert_eq!(run_args(&["--workers", "8"]).workers, Some(8));
    assert!(run_args(&["--workers", "1"]).workers == Some(1));
    assert!(run_args(&[]).workers.is_none());
    assert!(!run_args(&["--no-hardlink-dedup"]).hardlink_dedup);
    assert!(run_args(&["--follow-links"]).follow_links);
    assert!(run_args(&["--disk-usage"]).disk_usage);
    assert!(!run_args(&["--no-progress"]).progress);
}

#[test]
fn accepts_ignore_values() {
    let a = run_args(&["--ignore", "cache", "tmp", "--depth", "2"]);
    assert_eq!(a.ignore, vec!["cache", "tmp"]);
    let a = run_args(&["--ignore", "cache"]);
    assert_eq!(a.ignore, vec!["cache"]);
    let a = run_args(&["--ignore=one", "two"]);
    assert_eq!(a.ignore, vec!["one", "two"]);
}

#[test]
fn help_and_version() {
    assert!(matches!(parse(&["-h"]).unwrap(), CliAction::Help));
    assert!(matches!(parse(&["--help"]).unwrap(), CliAction::Help));
    assert!(matches!(parse(&["-v"]).unwrap(), CliAction::Version));
    assert!(matches!(parse(&["--version"]).unwrap(), CliAction::Version));
}

#[test]
fn rejects_unknown_args() {
    assert!(parse(&["--bogus"]).is_err());
    assert!(parse(&["positional"]).is_err());
    assert!(parse(&["--top"]).is_err()); // valeur manquante
    assert!(parse(&["--top", "abc"]).is_err()); // valeur non entière
}
