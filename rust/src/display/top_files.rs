//! Liste des N plus gros fichiers, toutes profondeurs confondues.
//! Sous-module de `display`.

use crate::scanner::{FileInfo, FolderNode};

use super::format::{
    format_percent, format_size, ljust, make_bar, paint, rjust, safe_ratio, SortBy,
};

/// Collecte récursivement tous les fichiers d'un arbre.
fn collect_files<'a>(node: &'a FolderNode, acc: &mut Vec<&'a FileInfo>) {
    acc.extend(node.files.iter());
    for child in node.folders.values() {
        collect_files(child, acc);
    }
}

/// Rend la liste des N plus gros fichiers, toutes profondeurs confondues.
pub fn render_top_files(
    root: &FolderNode,
    top_n: usize,
    min_size: u64,
    color: bool,
    sort_by: SortBy,
    ascending: bool,
) -> String {
    let mut files: Vec<&FileInfo> = Vec::new();
    collect_files(root, &mut files);
    files.retain(|f| f.size >= min_size);

    match sort_by {
        SortBy::Name => files.sort_by(|a, b| {
            let ord = a.name.to_lowercase().cmp(&b.name.to_lowercase());
            if ascending {
                ord
            } else {
                ord.reverse()
            }
        }),
        SortBy::Size => files.sort_by(|a, b| {
            let ord = a.size.cmp(&b.size);
            if ascending {
                ord
            } else {
                ord.reverse()
            }
        }),
    }
    if top_n > 0 {
        files.truncate(top_n);
    }

    if files.is_empty() {
        return "Aucun fichier à afficher.\n".to_string();
    }

    let total = root.total_size;
    let mut out = String::new();
    out.push('\n');
    let header = format!(
        "{:>4}  {:>10}  {:>6}  {:<10}  {}",
        "#", "Taille", "Pct.", "Barre", "Chemin"
    );
    out.push_str(&paint(&header, Some("bold"), color));
    out.push('\n');
    out.push_str(&"-".repeat(98));
    out.push('\n');

    for (rank, fi) in files.iter().enumerate() {
        let size_str = rjust(&format_size(fi.size, 1), 10);
        let pct_str = rjust(&format_percent(fi.size, total, 1), 6);
        let bar_str = ljust(&make_bar(safe_ratio(fi.size, total), 10), 10);
        out.push_str(&format!(
            "{:>4}  {}  {}  {}  {}\n",
            rank + 1,
            paint(&size_str, Some("yellow"), color),
            paint(&pct_str, Some("cyan"), color),
            paint(&bar_str, Some("green"), color),
            fi.path.display()
        ));
    }
    out
}

/// Affiche les N plus gros fichiers, toutes profondeurs confondues.
pub fn display_top_files(
    root: &FolderNode,
    top_n: usize,
    min_size: u64,
    color: bool,
    sort_by: SortBy,
    ascending: bool,
) {
    print!(
        "{}",
        render_top_files(root, top_n, min_size, color, sort_by, ascending)
    );
    let _ = std::io::Write::flush(&mut std::io::stdout());
}
