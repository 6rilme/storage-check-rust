//! Affichage arborescent des résultats du scan.
//!
//! Portage de `python/.../display.py`. Le formatage (tailles, pourcentages,
//! barres, couleurs ANSI) vit dans le sous-module `format`, et la liste des
//! N plus gros fichiers dans `top_files`.

mod format;
mod top_files;

use crate::scanner::FolderNode;

pub use format::{format_percent, format_size, make_bar, paint, parse_size, SortBy};
use format::{ljust, rjust, safe_ratio};
pub use top_files::{display_top_files, render_top_files};

/// Options d'affichage de l'arbre.
#[derive(Debug, Clone)]
pub struct DisplayOptions {
    /// Profondeur max d'affichage (0 = racine uniquement).
    pub depth: usize,
    /// Nombre max d'enfants par niveau (`0` = pas de limite).
    pub top_n: usize,
    /// Si true, masque les fichiers (dossiers uniquement).
    pub folders_only: bool,
    /// Taille minimale en octets (entrées plus petites masquées).
    pub min_size: u64,
    /// Active les couleurs ANSI.
    pub color: bool,
    /// Tri par taille ou par nom.
    pub sort_by: SortBy,
    /// Tri croissant si true (défaut : décroissant).
    pub ascending: bool,
}

/// Un enfant (fichier ou dossier) prêt à être trié puis affiché.
struct Child<'a> {
    size: u64,
    name: String,
    sort_key: String, // nom en minuscules pour le tri par nom
    node: Option<&'a FolderNode>,
}

/// Rend l'arbre sous forme de texte (sans l'envoyer sur stdout).
pub fn render_folder_tree(root: &FolderNode, opts: &DisplayOptions) -> String {
    let mut out = String::new();
    print_tree(root, opts, "", 0, root.total_size, &mut out);
    out
}

/// Affiche l'arbre des dossiers avec taille, pourcentage et barre.
pub fn display_folder_tree(root: &FolderNode, opts: &DisplayOptions) {
    print!("{}", render_folder_tree(root, opts));
    let _ = std::io::Write::flush(&mut std::io::stdout());
}

fn print_tree(
    root: &FolderNode,
    opts: &DisplayOptions,
    indent: &str,
    current_depth: usize,
    root_total: u64,
    out: &mut String,
) {
    if current_depth == 0 {
        out.push('\n');
        print_header(out);
        print_node_line(
            out,
            Some(root),
            indent,
            NodeLine {
                is_root: true,
                is_last: true,
                name: None,
                size: 0,
                root_total,
                color: opts.color,
            },
        );
    }

    if current_depth >= opts.depth {
        return;
    }

    // Enfants : fichiers + dossiers, filtrés par min_size.
    let mut children: Vec<Child> = Vec::new();
    if !opts.folders_only {
        for f in &root.files {
            if f.size >= opts.min_size {
                children.push(Child {
                    size: f.size,
                    name: f.name.clone(),
                    sort_key: f.name.to_lowercase(),
                    node: None,
                });
            }
        }
    }
    for (folder_name, child_node) in &root.folders {
        if child_node.total_size >= opts.min_size {
            children.push(Child {
                size: child_node.total_size,
                name: folder_name.clone(),
                sort_key: folder_name.to_lowercase(),
                node: Some(child_node),
            });
        }
    }

    // Tri stable puis limitation à top_n (top_n = 0 → pas de limite).
    match opts.sort_by {
        SortBy::Name => children.sort_by(|a, b| {
            let ord = a.sort_key.cmp(&b.sort_key);
            if opts.ascending {
                ord
            } else {
                ord.reverse()
            }
        }),
        SortBy::Size => children.sort_by(|a, b| {
            let ord = a.size.cmp(&b.size);
            if opts.ascending {
                ord
            } else {
                ord.reverse()
            }
        }),
    }

    let mut hidden_count = 0usize;
    if opts.top_n > 0 && children.len() > opts.top_n {
        hidden_count = children.len() - opts.top_n;
        children.truncate(opts.top_n);
    }

    let count = children.len();
    for (i, child) in children.iter().enumerate() {
        let is_last = i + 1 == count;
        let child_indent = format!("{}{}", indent, if is_last { "    " } else { "│   " });
        print_node_line(
            out,
            child.node,
            indent,
            NodeLine {
                is_root: false,
                is_last,
                name: Some(&child.name),
                size: child.size,
                root_total,
                color: opts.color,
            },
        );
        // Descend dans les sous-dossiers.
        if let Some(node) = child.node {
            if current_depth + 1 < opts.depth {
                print_tree(
                    node,
                    opts,
                    &child_indent,
                    current_depth + 1,
                    root_total,
                    out,
                );
            }
        }
    }

    // Note si des entrées ont été masquées par la limite top_n.
    if hidden_count > 0 {
        let note_indent = format!("{}    ", indent);
        out.push_str(&format!(
            "{:>10}  {:>6}  {:<10}  {:<3}    {}… et {} entrée(s) masquée(s)\n",
            "", "", "", "", note_indent, hidden_count
        ));
    }
}

/// Paramètres d'une ligne de noeud.
struct NodeLine<'a> {
    is_root: bool,
    is_last: bool,
    name: Option<&'a str>,
    size: u64,
    root_total: u64,
    color: bool,
}

fn print_node_line(out: &mut String, node: Option<&FolderNode>, indent: &str, p: NodeLine) {
    if p.is_root {
        let node = node.expect("noeud racine requis");
        let display_name = node.name();
        let size_str = rjust(&format_size(node.total_size, 1), 10);
        let pct_str = rjust(&format_percent(node.total_size, p.root_total, 1), 6);
        let bar_str = ljust(&make_bar(safe_ratio(node.total_size, p.root_total), 10), 10);
        let kind = paint("[D]", Some("blue"), p.color);
        let label = paint(&display_name, Some("bold"), p.color);
        out.push_str(&format!(
            "{}  {}  {}  {}    {}\n",
            size_str, pct_str, bar_str, kind, label
        ));
        return;
    }

    if let Some(node) = node {
        let prefix = if p.is_last {
            "└── "
        } else {
            "├── "
        };
        let size_str = rjust(&format_size(node.total_size, 1), 10);
        let pct_str = rjust(&format_percent(node.total_size, p.root_total, 1), 6);
        let bar_str = ljust(&make_bar(safe_ratio(node.total_size, p.root_total), 10), 10);
        let kind = paint("[D]", Some("blue"), p.color);
        out.push_str(&format!(
            "{}  {}  {}  {}    {}{}{}\n",
            size_str,
            pct_str,
            bar_str,
            kind,
            indent,
            prefix,
            node.name()
        ));
    } else {
        let prefix = if p.is_last {
            "└── "
        } else {
            "├── "
        };
        let size = p.size;
        let size_str = rjust(&format_size(size, 1), 10);
        let pct_str = rjust(&format_percent(size, p.root_total, 1), 6);
        let bar_str = ljust(&make_bar(safe_ratio(size, p.root_total), 10), 10);
        let kind = paint("[F]", Some("dim"), p.color);
        out.push_str(&format!(
            "{}  {}  {}  {}    {}{}{}\n",
            size_str,
            pct_str,
            bar_str,
            kind,
            indent,
            prefix,
            p.name.unwrap_or("")
        ));
    }
}

fn print_header(out: &mut String) {
    out.push_str(&format!(
        "{:>10}  {:>6}  {:<10}  {:<3}    {}\n",
        "Taille", "Pct.", "Barre", "Type", "Arborescence"
    ));
    out.push_str(&"-".repeat(99));
    out.push('\n');
}
