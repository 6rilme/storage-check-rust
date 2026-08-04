//! Tests de l'affichage arborescent et des top-files (portage de `test_display.py`).
//!
//! Les tests de formatage (tailles, pourcentages, barres, couleurs) vivent
//! dans `src/display/format.rs` ; ici on teste l'arbre et les top-files via
//! l'API publique.

use std::path::PathBuf;

use storage_check::display::{render_folder_tree, render_top_files, DisplayOptions, SortBy};
use storage_check::scanner::{FileInfo, FolderNode};

fn make_tree_node() -> FolderNode {
    let mut root = FolderNode::new(PathBuf::from("/root"), 600);
    root.files = vec![
        FileInfo {
            path: PathBuf::from("/root/a.txt"),
            name: "a.txt".into(),
            size: 100,
        },
        FileInfo {
            path: PathBuf::from("/root/b.txt"),
            name: "b.txt".into(),
            size: 50,
        },
        FileInfo {
            path: PathBuf::from("/root/c.txt"),
            name: "c.txt".into(),
            size: 300,
        },
    ];
    root.folders.insert(
        "sub".into(),
        FolderNode::new(PathBuf::from("/root/sub"), 150),
    );
    root
}

fn opts(depth: usize, top_n: usize) -> DisplayOptions {
    DisplayOptions {
        depth,
        top_n,
        folders_only: false,
        min_size: 0,
        color: false,
        sort_by: SortBy::Size,
        ascending: false,
    }
}

fn child_lines(out: &str) -> Vec<&str> {
    out.lines().filter(|l| l.contains("──")).collect()
}

#[test]
fn display_root_line() {
    let out = render_folder_tree(&make_tree_node(), &opts(1, 0));
    assert!(out.contains("root"));
    assert!(out.contains("[D]"));
}

#[test]
fn sort_children_by_size_desc() {
    let out = render_folder_tree(&make_tree_node(), &opts(1, 0));
    let lines = child_lines(&out);
    assert_eq!(lines.len(), 4);
    assert!(lines[0].contains("c.txt"));
    assert!(lines[1].contains("sub"));
    assert!(lines[2].contains("a.txt"));
    assert!(lines[3].contains("b.txt"));
}

#[test]
fn limit_children_to_top_n() {
    let out = render_folder_tree(&make_tree_node(), &opts(1, 2));
    let lines = child_lines(&out);
    assert_eq!(lines.len(), 2);
    assert!(lines[0].contains("c.txt"));
    assert!(lines[1].contains("sub"));
    assert!(out.contains("2 entrée(s) masquée(s)"));
}

#[test]
fn no_limit_when_top_n_zero() {
    let out = render_folder_tree(&make_tree_node(), &opts(1, 0));
    assert_eq!(child_lines(&out).len(), 4);
    assert!(!out.contains("masquée(s)"));
}

#[test]
fn folders_only_hides_files() {
    let mut o = opts(1, 0);
    o.folders_only = true;
    let out = render_folder_tree(&make_tree_node(), &o);
    assert!(!out.contains("[F]"));
    assert!(out.contains("sub"));
    assert!(!out.contains("c.txt"));
}

#[test]
fn filter_children_by_min_size() {
    let mut o = opts(1, 0);
    o.min_size = 200;
    let out = render_folder_tree(&make_tree_node(), &o);
    assert!(out.contains("c.txt"));
    assert!(!out.contains("sub"));
    assert!(!out.contains("a.txt"));
    assert!(!out.contains("b.txt"));
}

#[test]
fn sort_by_name_desc() {
    let mut o = opts(1, 0);
    o.sort_by = SortBy::Name;
    let out = render_folder_tree(&make_tree_node(), &o);
    let lines = child_lines(&out);
    assert!(lines[0].contains("sub"));
    assert!(lines[1].contains("c.txt"));
    assert!(lines[2].contains("b.txt"));
    assert!(lines[3].contains("a.txt"));
}

#[test]
fn sort_by_name_asc() {
    let mut o = opts(1, 0);
    o.sort_by = SortBy::Name;
    o.ascending = true;
    let out = render_folder_tree(&make_tree_node(), &o);
    let lines = child_lines(&out);
    assert!(lines[0].contains("a.txt"));
    assert!(lines[1].contains("b.txt"));
    assert!(lines[2].contains("c.txt"));
    assert!(lines[3].contains("sub"));
}

#[test]
fn sort_by_size_asc() {
    let mut o = opts(1, 0);
    o.ascending = true;
    let out = render_folder_tree(&make_tree_node(), &o);
    let lines = child_lines(&out);
    assert!(lines[0].contains("b.txt"));
    assert!(lines[1].contains("a.txt"));
    assert!(lines[2].contains("sub"));
    assert!(lines[3].contains("c.txt"));
}

#[test]
fn no_ansi_when_color_disabled() {
    let out = render_folder_tree(&make_tree_node(), &opts(1, 0));
    assert!(!out.contains("\x1b["));
}

#[test]
fn ansi_when_color_enabled() {
    let mut o = opts(1, 0);
    o.color = true;
    let out = render_folder_tree(&make_tree_node(), &o);
    assert!(out.contains("\x1b["));
}

#[test]
fn percentage_and_bar_shown() {
    let out = render_folder_tree(&make_tree_node(), &opts(1, 0));
    assert!(out.contains("100.0%"));
    assert!(out.contains("50.0%"));
    assert!(out.contains("█"));
    assert!(out.contains("░"));
}

fn make_deep_tree() -> FolderNode {
    let mut root = FolderNode::new(PathBuf::from("/root"), 900);
    root.files = vec![FileInfo {
        path: PathBuf::from("/root/small.txt"),
        name: "small.txt".into(),
        size: 100,
    }];
    let mut sub = FolderNode::new(PathBuf::from("/root/sub"), 800);
    sub.files = vec![
        FileInfo {
            path: PathBuf::from("/root/sub/big.bin"),
            name: "big.bin".into(),
            size: 500,
        },
        FileInfo {
            path: PathBuf::from("/root/sub/mid.txt"),
            name: "mid.txt".into(),
            size: 200,
        },
        FileInfo {
            path: PathBuf::from("/root/sub/tiny.txt"),
            name: "tiny.txt".into(),
            size: 100,
        },
    ];
    root.folders.insert("sub".into(), sub);
    root
}

#[test]
fn top_files_all_depths() {
    let out = render_top_files(&make_deep_tree(), 10, 0, false, SortBy::Size, false);
    assert!(out.contains("big.bin"));
    assert!(out.contains("mid.txt"));
    assert!(out.contains("small.txt"));
    assert!(out.contains("tiny.txt"));
}

#[test]
fn top_files_order_desc() {
    let out = render_top_files(&make_deep_tree(), 10, 0, false, SortBy::Size, false);
    let big = out.find("big.bin").unwrap();
    let mid = out.find("mid.txt").unwrap();
    let small = out.find("small.txt").unwrap();
    assert!(big < mid);
    assert!(mid < small);
}

#[test]
fn top_files_limit() {
    let out = render_top_files(&make_deep_tree(), 2, 0, false, SortBy::Size, false);
    assert!(out.contains("big.bin"));
    assert!(out.contains("mid.txt"));
    assert!(!out.contains("small.txt"));
}

#[test]
fn top_files_min_size() {
    let out = render_top_files(&make_deep_tree(), 10, 200, false, SortBy::Size, false);
    assert!(out.contains("big.bin"));
    assert!(out.contains("mid.txt"));
    assert!(!out.contains("small.txt"));
    assert!(!out.contains("tiny.txt"));
}

#[test]
fn top_files_empty() {
    let root = FolderNode::new(PathBuf::from("/empty"), 0);
    let out = render_top_files(&root, 10, 0, false, SortBy::Size, false);
    assert_eq!(out.trim(), "Aucun fichier à afficher.");
}
