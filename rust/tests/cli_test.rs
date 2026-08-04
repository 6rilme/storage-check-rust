//! Tests d'intégration du binaire CLI (bout en bout).

mod common;

use std::fs;
use std::process::Command;

use common::{create_temp_structure, TempDir};

const BIN: &str = env!("CARGO_BIN_EXE_storage-check");

fn run(args: &[&str], cwd: Option<&std::path::Path>) -> (i32, String, String) {
    let mut cmd = Command::new(BIN);
    cmd.args(args);
    if let Some(dir) = cwd {
        cmd.current_dir(dir);
    }
    let out = cmd.output().unwrap();
    (
        out.status.code().unwrap_or(-1),
        String::from_utf8_lossy(&out.stdout).into_owned(),
        String::from_utf8_lossy(&out.stderr).into_owned(),
    )
}

#[test]
fn cli_scan_end_to_end() {
    let tmp = TempDir::new("cli_scan");
    create_temp_structure(&tmp);
    let (code, stdout, stderr) = run(
        &[
            "--path",
            tmp.to_str().unwrap(),
            "--depth",
            "3",
            "--no-color",
            "--no-progress",
        ],
        None,
    );
    assert_eq!(code, 0, "stderr: {}", stderr);
    assert!(stdout.contains("Scan de"));
    assert!(stdout.contains("Total scanné"));
    assert!(stdout.contains("root.txt"));
    assert!(stdout.contains("dir_a"));
    assert!(stdout.contains("deep.txt"));
}

#[test]
fn cli_export_txt_and_csv() {
    let tmp = TempDir::new("cli_export");
    create_temp_structure(&tmp);
    let (code, _stdout, stderr) = run(
        &[
            "--path",
            tmp.to_str().unwrap(),
            "--export-txt",
            "report.txt",
            "--export-csv",
            "report.csv",
            "--no-color",
            "--no-progress",
        ],
        Some(tmp.as_ref()),
    );
    assert_eq!(code, 0, "stderr: {}", stderr);
    let txt = fs::read_to_string(tmp.join("report.txt")).unwrap();
    assert!(txt.contains("Rapport storage-check"));
    assert!(txt.contains("deep.txt"));
    let csv = fs::read_to_string(tmp.join("report.csv")).unwrap();
    assert!(csv.starts_with("path,size,type"));
    assert!(csv.contains("deep.txt,500,file"));
}

#[test]
fn cli_version_and_help() {
    let (code, stdout, _) = run(&["--version"], None);
    assert_eq!(code, 0);
    assert!(stdout.contains("storage-check 0.1.0"));

    let (code, stdout, _) = run(&["--help"], None);
    assert_eq!(code, 0);
    assert!(stdout.contains("--depth"));
    assert!(stdout.contains("--top-files"));
}

#[test]
fn cli_invalid_path_exits_1() {
    let (code, _stdout, stderr) = run(&["--path", "Z:\\does_not_exist_xyz"], None);
    assert_eq!(code, 1);
    assert!(stderr.contains("n'existe pas"));
}

#[test]
fn cli_unknown_arg_exits_2() {
    let (code, _stdout, stderr) = run(&["--bogus"], None);
    assert_eq!(code, 2);
    assert!(!stderr.is_empty());
}

#[test]
fn cli_top_files() {
    let tmp = TempDir::new("cli_top");
    create_temp_structure(&tmp);
    let (code, stdout, stderr) = run(
        &[
            "--path",
            tmp.to_str().unwrap(),
            "--top-files",
            "5",
            "--no-color",
            "--no-progress",
        ],
        None,
    );
    assert_eq!(code, 0, "stderr: {}", stderr);
    assert!(stdout.contains("deep.txt"));
    assert!(stdout.contains("file_a2.txt"));
}

#[test]
fn cli_drill() {
    let tmp = TempDir::new("cli_drill");
    create_temp_structure(&tmp);
    let (code, stdout, stderr) = run(
        &[
            "--path",
            tmp.to_str().unwrap(),
            "--depth",
            "1",
            "--drill",
            "dir_a",
            "--no-color",
            "--no-progress",
        ],
        None,
    );
    assert_eq!(code, 0, "stderr: {}", stderr);
    assert!(stdout.contains("Zoom sur"));
    assert!(stdout.contains("file_a1.txt"));
}

#[test]
fn cli_min_size_filters() {
    let tmp = TempDir::new("cli_min_size");
    create_temp_structure(&tmp);
    let (code, stdout, stderr) = run(
        &[
            "--path",
            tmp.to_str().unwrap(),
            "--min-size",
            "400",
            "--depth",
            "3",
            "--no-color",
            "--no-progress",
        ],
        None,
    );
    assert_eq!(code, 0, "stderr: {}", stderr);
    assert!(stdout.contains("deep.txt")); // 500 >= 400
    assert!(!stdout.contains("root.txt")); // 100 < 400
}

#[test]
fn cli_parallel_matches_sequential_output() {
    let tmp = TempDir::new("cli_parallel");
    create_temp_structure(&tmp);
    let (code_seq, stdout_seq, _) = run(
        &[
            "--path",
            tmp.to_str().unwrap(),
            "--workers",
            "1",
            "--no-color",
            "--no-progress",
        ],
        None,
    );
    let (code_par, stdout_par, _) = run(
        &[
            "--path",
            tmp.to_str().unwrap(),
            "--workers",
            "4",
            "--no-color",
            "--no-progress",
        ],
        None,
    );
    assert_eq!(code_seq, 0);
    assert_eq!(code_par, 0);
    assert_eq!(stdout_seq, stdout_par);
}
