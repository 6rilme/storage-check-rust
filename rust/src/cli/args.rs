//! Parsing des arguments CLI (équivalent d'`argparse`).
//!
//! Porté depuis `cli.py` : structures `Args` / `ColorMode` / `CliAction`,
//! fonction `parse_args()`, texte d'aide. Sous-module de `cli`.

use std::path::PathBuf;

use crate::display::SortBy;

/// Mode de couleurs ANSI (`--color`).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ColorMode {
    Auto,
    Always,
    Never,
}

/// Arguments parsés du CLI.
#[derive(Debug)]
pub struct Args {
    pub path: PathBuf,
    pub top: usize,
    pub depth: usize,
    pub drill: Option<String>,
    pub export_txt: Option<PathBuf>,
    pub export_csv: Option<PathBuf>,
    pub ignore: Vec<String>,
    pub progress: bool,
    pub folders_only: bool,
    pub min_size: Option<String>,
    pub verbose: bool,
    pub top_files: usize,
    pub sort: SortBy,
    pub ascending: bool,
    pub color: ColorMode,
    pub workers: Option<usize>,
    pub hardlink_dedup: bool,
    pub follow_links: bool,
    pub disk_usage: bool,
}

impl Default for Args {
    fn default() -> Self {
        Self {
            path: PathBuf::from("."),
            top: 30,
            depth: 1,
            drill: None,
            export_txt: None,
            export_csv: None,
            ignore: Vec::new(),
            progress: true,
            folders_only: false,
            min_size: None,
            verbose: false,
            top_files: 0,
            sort: SortBy::Size,
            ascending: false,
            color: ColorMode::Auto,
            workers: None,
            hardlink_dedup: true,
            follow_links: false,
            disk_usage: false,
        }
    }
}

/// Résultat du parsing : exécuter, ou s'arrêter (help / version).
pub enum CliAction {
    Run(Box<Args>),
    Help,
    Version,
}

// ── Parsing ──────────────────────────────────────────────────────────────

/// Sépare un token en `(--nom, valeur_inline)` pour la forme `--nom=valeur`.
fn split_opt(tok: &str) -> (String, Option<String>) {
    if let Some(rest) = tok.strip_prefix("--") {
        if let Some(eq) = rest.find('=') {
            return (
                format!("--{}", &rest[..eq]),
                Some(rest[eq + 1..].to_string()),
            );
        }
    }
    (tok.to_string(), None)
}

/// Récupère la valeur d'une option : inline (`--opt=val`) ou token suivant.
fn take_value(
    argv: &[String],
    i: &mut usize,
    opt: &str,
    inline: Option<&str>,
) -> Result<String, String> {
    if let Some(v) = inline {
        return Ok(v.to_string());
    }
    *i += 1;
    if *i >= argv.len() {
        return Err(format!("argument {} : une valeur est requise", opt));
    }
    Ok(argv[*i].clone())
}

fn parse_usize(text: &str, opt: &str) -> Result<usize, String> {
    text.parse::<usize>()
        .map_err(|_| format!("argument {} : valeur entière invalide : '{}'", opt, text))
}

/// Analyse la ligne de commande (équivalent d'`argparse`).
pub fn parse_args(argv: &[String]) -> Result<CliAction, String> {
    let mut args = Args::default();
    let mut i = 0;
    let mut pending_ignore = false; // --ignore consomme N valeurs (nargs="*")

    while i < argv.len() {
        let tok = argv[i].as_str();

        if pending_ignore {
            if tok.starts_with('-') {
                pending_ignore = false;
            } else {
                args.ignore.push(tok.to_string());
                i += 1;
                continue;
            }
        }

        let (opt, inline) = split_opt(tok);

        match opt.as_str() {
            "-h" | "--help" => return Ok(CliAction::Help),
            "-v" | "--version" => return Ok(CliAction::Version),
            "-p" | "--path" => {
                args.path = PathBuf::from(take_value(argv, &mut i, "--path", inline.as_deref())?)
            }
            "-t" | "--top" => {
                args.top = parse_usize(
                    &take_value(argv, &mut i, "--top", inline.as_deref())?,
                    "--top",
                )?
            }
            "-d" | "--depth" => {
                args.depth = parse_usize(
                    &take_value(argv, &mut i, "--depth", inline.as_deref())?,
                    "--depth",
                )?
            }
            "--drill" => args.drill = Some(take_value(argv, &mut i, "--drill", inline.as_deref())?),
            "--export-txt" => {
                args.export_txt = Some(PathBuf::from(take_value(
                    argv,
                    &mut i,
                    "--export-txt",
                    inline.as_deref(),
                )?))
            }
            "--export-csv" => {
                args.export_csv = Some(PathBuf::from(take_value(
                    argv,
                    &mut i,
                    "--export-csv",
                    inline.as_deref(),
                )?))
            }
            "--ignore" => {
                if let Some(v) = inline {
                    args.ignore.push(v);
                }
                pending_ignore = true;
            }
            "--no-progress" => args.progress = false,
            "-f" | "--folders-only" => args.folders_only = true,
            "--min-size" => {
                args.min_size = Some(take_value(argv, &mut i, "--min-size", inline.as_deref())?)
            }
            "--verbose" => args.verbose = true,
            "--top-files" => {
                args.top_files = parse_usize(
                    &take_value(argv, &mut i, "--top-files", inline.as_deref())?,
                    "--top-files",
                )?
            }
            "--sort" => {
                let v = take_value(argv, &mut i, "--sort", inline.as_deref())?;
                args.sort = match v.as_str() {
                    "size" => SortBy::Size,
                    "name" => SortBy::Name,
                    _ => {
                        return Err(format!(
                            "argument --sort : choix invalide : '{}' (choix : size, name)",
                            v
                        ))
                    }
                };
            }
            "--asc" => args.ascending = true,
            "--color" => {
                let v = take_value(argv, &mut i, "--color", inline.as_deref())?;
                args.color = match v.as_str() {
                    "auto" => ColorMode::Auto,
                    "always" => ColorMode::Always,
                    "never" => ColorMode::Never,
                    _ => {
                        return Err(format!(
                        "argument --color : choix invalide : '{}' (choix : auto, always, never)",
                        v
                    ))
                    }
                };
            }
            "--no-color" => args.color = ColorMode::Never,
            "--workers" => {
                args.workers = Some(parse_usize(
                    &take_value(argv, &mut i, "--workers", inline.as_deref())?,
                    "--workers",
                )?)
            }
            "--no-hardlink-dedup" => args.hardlink_dedup = false,
            "--follow-links" => args.follow_links = true,
            "--disk-usage" => args.disk_usage = true,
            "--" => {
                // Fin des options : tout le reste serait positionnel (aucun).
                if let Some(extra) = argv.get(i + 1) {
                    return Err(format!("argument non reconnu : '{}'", extra));
                }
                return Ok(CliAction::Run(Box::new(args)));
            }
            _ => return Err(format!("argument non reconnu : '{}'", tok)),
        }
        i += 1;
    }

    Ok(CliAction::Run(Box::new(args)))
}

// ── Help ─────────────────────────────────────────────────────────────────

/// Affiche l'aide du CLI.
pub(crate) fn print_help() {
    println!(
        "usage: storage-check [-h] [-v] [-p PATH] [-t TOP] [-d DEPTH] [--drill DRILL]\n\
         \x20                    [--export-txt EXPORT_TXT] [--export-csv EXPORT_CSV]\n\
         \x20                    [--ignore [IGNORE ...]] [--no-progress] [-f]\n\
         \x20                    [--min-size MIN_SIZE] [--verbose] [--top-files TOP_FILES]\n\
         \x20                    [--sort {{size,name}}] [--asc] [--color {{auto,always,never}}]\n\
         \x20                    [--no-color] [--workers WORKERS] [--no-hardlink-dedup]\n\
         \x20                    [--follow-links] [--disk-usage]\n\
         \n\
         Analyse l'occupation disque d'un dossier de façon arborescente.\n\
         \n\
         options :\n\
         \x20 -h, --help            affiche ce message et quitte\n\
         \x20 -v, --version         affiche la version et quitte\n\
         \x20 -p, --path PATH       dossier à analyser (défaut : dossier courant)\n\
         \x20 -t, --top TOP         nombre d'entrées affichées par niveau (défaut : 30)\n\
         \x20 -d, --depth DEPTH     profondeur d'affichage de l'arbre (défaut : 1)\n\
         \x20     --drill DRILL     zoom sur un sous-dossier par nom ou chemin relatif\n\
         \x20     --export-txt F    exporte les résultats dans un fichier texte\n\
         \x20     --export-csv F    exporte les résultats dans un fichier CSV\n\
         \x20     --ignore [N ...]  noms de dossiers supplémentaires à ignorer\n\
         \x20     --no-progress     désactive la barre de progression\n\
         \x20 -f, --folders-only    n'affiche que les dossiers\n\
         \x20     --min-size S      taille minimale (ex : 10Mo, 1Go)\n\
         \x20     --verbose         signale sur stderr les entrées inaccessibles\n\
         \x20     --top-files N     affiche les N plus gros fichiers (toutes profondeurs)\n\
         \x20     --sort {{size,name}} tri par taille (défaut) ou par nom\n\
         \x20     --asc             tri croissant (défaut : décroissant)\n\
         \x20     --color {{auto,always,never}} couleurs ANSI (défaut : auto)\n\
         \x20     --no-color        équivaut à --color never\n\
         \x20     --workers N       nombre de threads de scan (défaut : auto, 1 = séquentiel)\n\
         \x20     --no-hardlink-dedup  compte chaque lien dur séparément\n\
         \x20     --follow-links    suit les liens symboliques (garde anti-boucle)\n\
         \x20     --disk-usage      compte l'occupation réelle (st_blocks)\n\
         \n\
         Exemple : storage-check --path C:\\Users --depth 2 --top 10"
    );
}
