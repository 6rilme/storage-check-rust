//! Export des résultats du scan en fichier texte / CSV.
//!
//! Portage de `python/storage-check/src/storage_check/report.py` (et de la
//! partie `flatten_tree` de `_legacy.py`, utilisée par les exports).

use std::fs;
use std::path::{Path, PathBuf};

use crate::display::format_size;
use crate::scanner::FolderNode;

/// Entrée plate (fichier ou dossier) pour les exports.
#[derive(Debug, Clone)]
pub struct ScanEntry {
    pub path: PathBuf,
    pub size: u64,
    pub is_dir: bool,
}

/// Aplatit un arbre scanné en liste plate d'entrées (aucun accès disque).
///
/// Équivalent de `flatten_tree()` de `_legacy.py`.
pub fn flatten_tree(root: &FolderNode) -> Vec<ScanEntry> {
    let mut entries = Vec::new();
    flatten_node(root, &mut entries);
    entries
}

fn flatten_node(node: &FolderNode, entries: &mut Vec<ScanEntry>) {
    for f in &node.files {
        entries.push(ScanEntry {
            path: f.path.clone(),
            size: f.size,
            is_dir: false,
        });
    }
    for child in node.folders.values() {
        entries.push(ScanEntry {
            path: child.path.clone(),
            size: child.total_size,
            is_dir: true,
        });
        flatten_node(child, entries);
    }
}

/// Trie les entrées par taille décroissante puis applique les filtres
/// `min_size` et `folders_only` (même logique que le code Python).
fn filter_and_sort(entries: &[ScanEntry], folders_only: bool, min_size: u64) -> Vec<&ScanEntry> {
    let mut sorted: Vec<&ScanEntry> = entries.iter().filter(|e| e.size >= min_size).collect();
    if folders_only {
        sorted.retain(|e| e.is_dir);
    }
    sorted.sort_by(|a, b| b.size.cmp(&a.size));
    sorted
}

/// Exporte les résultats triés par taille dans un fichier texte.
pub fn export_txt(
    entries: &[ScanEntry],
    output: &Path,
    folders_only: bool,
    min_size: u64,
) -> std::io::Result<()> {
    let sorted = filter_and_sort(entries, folders_only, min_size);

    let mut content = String::from("=== Rapport storage-check ===\n\n");
    content.push_str(&format!("{:>12}  {:<5}  {}\n", "Taille", "Type", "Chemin"));
    content.push_str(&"-".repeat(80));
    content.push('\n');
    for e in sorted {
        let kind = if e.is_dir { "[D]" } else { "[F]" };
        let size_str = format_size(e.size, 0);
        content.push_str(&format!(
            "{:>12}  {:<5}  {}\n",
            size_str,
            kind,
            e.path.display()
        ));
    }
    fs::write(output, content)?;
    println!("Rapport exporté vers {}", output.display());
    Ok(())
}

/// Exporte les résultats au format CSV (RFC 4180, guillemets minimaux).
pub fn export_csv(
    entries: &[ScanEntry],
    output: &Path,
    folders_only: bool,
    min_size: u64,
) -> std::io::Result<()> {
    let sorted = filter_and_sort(entries, folders_only, min_size);

    let mut content = String::from("path,size,type\n");
    for e in sorted {
        let kind = if e.is_dir { "dir" } else { "file" };
        content.push_str(&format!(
            "{},{},{}\n",
            csv_escape(&e.path.display().to_string()),
            e.size,
            kind
        ));
    }
    fs::write(output, content)?;
    println!("CSV exporté vers {}", output.display());
    Ok(())
}

/// Échappe un champ CSV (équivalent de `csv.writer` avec `QUOTE_MINIMAL`) :
/// un champ contenant `,`, `"`, `\n` ou `\r` est mis entre guillemets, et les
/// guillemets internes sont doublés.
fn csv_escape(field: &str) -> String {
    let needs_quotes =
        field.contains(',') || field.contains('"') || field.contains('\n') || field.contains('\r');
    if !needs_quotes {
        return field.to_string();
    }
    format!("\"{}\"", field.replace('"', "\"\""))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sample_entries() -> Vec<ScanEntry> {
        vec![
            ScanEntry {
                path: PathBuf::from("/big/folder"),
                size: 5000,
                is_dir: true,
            },
            ScanEntry {
                path: PathBuf::from("/big/file.bin"),
                size: 3000,
                is_dir: false,
            },
            ScanEntry {
                path: PathBuf::from("/small/file.txt"),
                size: 100,
                is_dir: false,
            },
        ]
    }

    fn tmp_file(suffix: &str) -> PathBuf {
        let nanos = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        std::env::temp_dir().join(format!(
            "storage_check_rs_report_{}_{}{}",
            std::process::id(),
            nanos,
            suffix
        ))
    }

    #[test]
    fn export_txt_writes_report() {
        let out = tmp_file(".txt");
        export_txt(&sample_entries(), &out, false, 0).unwrap();
        let content = fs::read_to_string(&out).unwrap();
        assert!(content.contains("Rapport storage-check"));
        assert!(content.contains("4 Ko"));
        assert!(content.contains("big"));
        assert!(content.contains("small"));
        let _ = fs::remove_file(&out);
    }

    #[test]
    fn export_txt_folders_only() {
        let out = tmp_file("_fo.txt");
        export_txt(&sample_entries(), &out, true, 0).unwrap();
        let content = fs::read_to_string(&out).unwrap();
        assert!(content.contains("[D]"));
        assert!(!content.contains("file.bin"));
        assert!(!content.contains("file.txt"));
        let _ = fs::remove_file(&out);
    }

    #[test]
    fn export_txt_min_size() {
        let out = tmp_file("_min.txt");
        export_txt(&sample_entries(), &out, false, 4000).unwrap();
        let content = fs::read_to_string(&out).unwrap();
        assert_eq!(content.matches("[D]").count(), 1);
        assert_eq!(content.matches("[F]").count(), 0);
        let _ = fs::remove_file(&out);
    }

    #[test]
    fn export_csv_writes() {
        let out = tmp_file(".csv");
        export_csv(&sample_entries(), &out, false, 0).unwrap();
        let content = fs::read_to_string(&out).unwrap();
        assert!(content.starts_with("path,size,type"));
        assert!(content.contains("folder,5000,dir"));
        assert!(content.contains("file.bin,3000,file"));
        let _ = fs::remove_file(&out);
    }

    #[test]
    fn export_csv_folders_only() {
        let out = tmp_file("_fo.csv");
        export_csv(&sample_entries(), &out, true, 0).unwrap();
        let content = fs::read_to_string(&out).unwrap();
        assert!(content.contains("folder,5000,dir"));
        assert!(!content.contains("file.bin"));
        assert!(!content.contains("file.txt"));
        let _ = fs::remove_file(&out);
    }

    #[test]
    fn export_csv_min_size() {
        let out = tmp_file("_min.csv");
        export_csv(&sample_entries(), &out, false, 4000).unwrap();
        let content = fs::read_to_string(&out).unwrap();
        assert!(content.contains("folder,5000,dir"));
        assert!(!content.contains("file.bin,3000,file"));
        let _ = fs::remove_file(&out);
    }

    #[test]
    fn export_csv_quotes_comma_field() {
        let out = tmp_file("_q.csv");
        let entry = ScanEntry {
            path: PathBuf::from("répertoire,un/vrai nom.csv"),
            size: 100,
            is_dir: false,
        };
        export_csv(&[entry], &out, false, 0).unwrap();
        let content = fs::read_to_string(&out).unwrap();
        assert!(content.contains("\"répertoire,un/vrai nom.csv\",100,file"));
        let _ = fs::remove_file(&out);
    }

    #[test]
    fn export_csv_doubles_inner_quotes() {
        let out = tmp_file("_qq.csv");
        let entry = ScanEntry {
            path: PathBuf::from("répertoire,un/vrai\"nom.csv"),
            size: 100,
            is_dir: false,
        };
        export_csv(&[entry], &out, false, 0).unwrap();
        let content = fs::read_to_string(&out).unwrap();
        assert!(content.contains("\"répertoire,un/vrai\"\"nom.csv\",100,file"));
        let _ = fs::remove_file(&out);
    }
}
