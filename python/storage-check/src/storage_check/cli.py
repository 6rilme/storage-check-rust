"""Point d'entrée CLI pour storage-check."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path, PurePath
from typing import Callable

from . import __version__
from ._legacy import flatten_tree
from .display import (
    display_folder_tree,
    display_top_files,
    format_size,
    parse_size,
)
from .report import export_csv, export_txt
from .scanner import DEFAULT_IGNORE_DIRS, FolderNode, scan_folder_tree


def build_parser() -> argparse.ArgumentParser:
    """Construit le parseur d'arguments CLI."""
    parser = argparse.ArgumentParser(
        prog="storage-check",
        description="Analyse l'occupation disque d'un dossier de façon arborescente.",
        epilog="Exemple : storage-check --path C:\\Users --depth 2 --top 10",
    )

    parser.add_argument(
        "--path",
        "-p",
        type=Path,
        default=Path.cwd(),
        help="Dossier à analyser (défaut : dossier courant).",
    )
    parser.add_argument(
        "--top",
        "-t",
        type=int,
        default=30,
        help="Nombre d'entrées à afficher par niveau (défaut : 30).",
    )
    parser.add_argument(
        "--depth",
        "-d",
        type=int,
        default=1,
        help="Profondeur d'affichage de l'arbre (défaut : 1 = dossier racine + enfants).",
    )
    parser.add_argument(
        "--drill",
        type=str,
        default=None,
        help="Nom d'un sous-dossier sur lequel zoomer (ex: --drill Users).",
    )
    parser.add_argument(
        "--export-txt",
        type=Path,
        default=None,
        help="Exporte les résultats dans un fichier texte.",
    )
    parser.add_argument(
        "--export-csv",
        type=Path,
        default=None,
        help="Exporte les résultats dans un fichier CSV.",
    )
    parser.add_argument(
        "--ignore",
        type=str,
        nargs="*",
        default=None,
        help="Noms de dossiers supplémentaires à ignorer.",
    )
    parser.add_argument(
        "--version",
        "-v",
        action="version",
        version=f"storage-check {__version__}",
    )
    parser.add_argument(
        "--no-progress",
        action="store_false",
        dest="progress",
        default=True,
        help="Désactive la barre de progression (activée par défaut).",
    )
    parser.add_argument(
        "--folders-only",
        "-f",
        action="store_true",
        default=False,
        help="N'affiche que les dossiers (masque les fichiers individuels).",
    )
    parser.add_argument(
        "--min-size",
        type=str,
        default=None,
        help="Taille minimale (ex: 10Mo, 1Go). Masque les entrées plus petites.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        default=False,
        help="Signale sur stderr les dossiers/files inaccessibles pendant le scan.",
    )
    parser.add_argument(
        "--top-files",
        type=int,
        default=0,
        help="Affiche les N plus gros fichiers, toutes profondeurs (0 = désactivé).",
    )
    parser.add_argument(
        "--sort",
        choices=("name", "size"),
        default="size",
        help="Tri des entrées : par taille (défaut) ou par nom.",
    )
    parser.add_argument(
        "--asc",
        action="store_true",
        default=False,
        help="Tri croissant (défaut : décroissant).",
    )
    parser.add_argument(
        "--color",
        choices=("auto", "always", "never"),
        default="auto",
        help="Couleurs ANSI : auto (TTY), always ou never (défaut : auto).",
    )
    parser.add_argument(
        "--no-color",
        dest="color",
        action="store_const",
        const="never",
        help="Désactive les couleurs (équivaut à --color never).",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="Nombre de threads de scan (défaut : auto). 1 = scan séquentiel.",
    )
    parser.add_argument(
        "--no-hardlink-dedup",
        action="store_false",
        dest="hardlink_dedup",
        default=True,
        help="Compte chaque lien dur séparément (désactive la déduplication par inode).",
    )
    parser.add_argument(
        "--follow-links",
        action="store_true",
        default=False,
        help="Suit les liens symboliques (garde anti-boucle intégrée).",
    )
    parser.add_argument(
        "--disk-usage",
        action="store_true",
        default=False,
        help="Compte l'occupation disque réelle (st_blocks) au lieu de la taille logique.",
    )

    return parser


def _find_drill_node(node, name: str):
    """Cherche un sous-dossier dans l'arbre par nom ou chemin relatif.

    Gère aussi les chemins relatifs (ex: ``UserA/Desktop``) : on descend
    composant par composant dans l'arbre. En dernier recours, recherche
    récursive par nom de dossier.

    Args:
        node: Noeud racine de l'arbre scanné.
        name: Nom de dossier ou chemin relatif à chercher.

    Returns:
        Le noeud trouvé, ou None s'il est absent de l'arbre.
    """
    parts = [p for p in PurePath(name).parts if p not in ("", ".")]
    if len(parts) > 1:
        current = node
        if current.name != parts[0]:
            current = _find_drill_node(current, parts[0])
            if current is None:
                return None
        for part in parts[1:]:
            if part not in current.folders:
                return None
            current = current.folders[part]
        return current

    if node.name == name:
        return node
    for child in node.folders.values():
        result = _find_drill_node(child, name)
        if result is not None:
            return result
    return None


def _find_dir_by_name(
    base_path: Path, name: str, ignore_dirs: set[str]
) -> Path | None:
    """Recherche récursivement un dossier par nom sous ``base_path``.

    Ne parcourt que les noms de dossiers (pas de stat des fichiers), ne suit
    pas les liens symboliques et ignore les dossiers de la liste noire.

    Args:
        base_path: Dossier racine de la recherche.
        name: Nom du dossier recherché.
        ignore_dirs: Dossiers à ignorer.

    Returns:
        Le premier dossier trouvé, ou None s'il n'existe pas.
    """
    for current, dirnames, _filenames in os.walk(base_path, followlinks=False):
        dirnames[:] = [d for d in dirnames if d not in ignore_dirs]
        if name in dirnames:
            return Path(current) / name
    return None


def _resolve_drill_target(
    root: FolderNode,
    drill: str,
    base_path: Path,
    ignore_dirs: set[str],
    progress_callback: Callable[[Path], None] | None,
    error_callback: Callable[[Path, OSError], None] | None = None,
) -> tuple[FolderNode | None, bool]:
    """Résout la cible du ``--drill`` et la re-scanne si nécessaire.

    Priorité :
    1. Recherche dans l'arbre déjà scanné (dossier exploré) → pas de re-scan.
    2. Interprétation de ``drill`` comme un chemin relatif au dossier racine.
    3. Recherche par nom dans le système de fichiers (dossiers uniquement).

    Si la cible n'est pas dans l'arbre (hors profondeur) ou n'a pas été
    explorée, on déclenche un re-scan ciblé (profondeur illimitée).

    Args:
        root: Arbre scanné (profondeur éventuellement bornée).
        drill: Argument ``--drill`` (nom ou chemin relatif).
        base_path: Dossier racine du scan (résolution des chemins relatifs).
        ignore_dirs: Dossiers à ignorer pendant un éventuel re-scan.
        progress_callback: Callback de progression (réutilisé au re-scan).
        error_callback: Callback d'erreurs d'accès (réutilisé au re-scan).

    Returns:
        (node, rescanned) : noeud racine du zoom (None si introuvable) et
        booléen indiquant si un re-scan ciblé a eu lieu.
    """
    # 1) Déjà dans l'arbre scanné et exploré → on réutilise, pas de re-scan
    found = _find_drill_node(root, drill)
    if found is not None and found.explored:
        return found, False

    # 2) Chemin relatif au dossier racine (ex: --drill UserA/Desktop)
    target_path = (base_path / drill).resolve()
    if target_path.is_dir():
        node = scan_folder_tree(
            target_path,
            progress_callback=progress_callback,
            ignore_dirs=ignore_dirs,
            scan_depth=None,
            error_callback=error_callback,
        )
        return node, True

    # 3) Recherche par nom sur le système de fichiers
    name = Path(drill).name
    found_path = _find_dir_by_name(base_path, name, ignore_dirs)
    if found_path is not None:
        node = scan_folder_tree(
            found_path,
            progress_callback=progress_callback,
            ignore_dirs=ignore_dirs,
            scan_depth=None,
            error_callback=error_callback,
        )
        return node, True

    return None, False


def main(argv: list[str] | None = None) -> int:
    """Point d'entrée principal du CLI.

    Args:
        argv: Arguments en ligne de commande (None = sys.argv).

    Returns:
        Code de retour (0 = succès).
    """
    _configure_output_encoding()
    parser = build_parser()
    args = parser.parse_args(argv)

    path, err = _resolve_path(args.path)
    if err:
        return err

    ignore_dirs = _build_ignore_dirs(args.ignore)

    # Couleurs ANSI : résolu une seule fois pour tout l'affichage
    color = _resolve_color(args.color)

    # Callback de progression
    progress_callback = None
    if args.progress:
        progress_callback = _make_progress_callback()

    # Suivi des erreurs d'accès : signalées sur stderr en mode --verbose
    error_stats = {"errors": 0}
    error_callback = None
    if args.verbose:
        error_callback = _make_error_callback(error_stats)

    # Un export ou --top-files demande la profondeur complète : on scanne UNE
    # SEULE fois en profondeur illimitée ; l'affichage reste borné par --depth,
    # mais exports et top-files réutilisent le même arbre sans re-scanner.
    need_export = bool(args.export_txt or args.export_csv)
    need_full_scan = need_export or bool(args.top_files)
    scan_depth = None if need_full_scan else args.depth

    print(f"Scan de {path}…")
    root = _run_scan(
        path,
        progress_callback=progress_callback,
        ignore_dirs=ignore_dirs,
        scan_depth=scan_depth,
        error_callback=error_callback,
        workers=args.workers,
        hardlink_dedup=args.hardlink_dedup,
        follow_links=args.follow_links,
        disk_usage=args.disk_usage,
    )

    if root.total_size == 0 and not root.files and not root.folders:
        print("Aucune entrée trouvée.")
        return 0

    # Drill : zoom sur un sous-dossier (re-scan ciblé si hors profondeur)
    display_root = root
    if args.drill:
        display_root, drill_rescanned = _resolve_drill_target(
            root,
            args.drill,
            path,
            ignore_dirs,
            progress_callback,
            error_callback,
        )
        if display_root is None:
            print(
                f"Erreur : dossier '{args.drill}' introuvable.",
                file=sys.stderr,
            )
            return 1
        print(f"Zoom sur : {display_root.path}")
        if drill_rescanned:
            print("  (re-scan ciblé : la cible était hors de la profondeur scannée)")
        if display_root is not root:
            print(f"  (taille : {format_size(display_root.total_size)})")

    # Synthèse
    print(f"\n{'='*50}")
    print(f"Total scanné : {format_size(root.total_size)}")
    print(f"  Dossiers : {len(root.folders)}   Fichiers : {len(root.files)}")

    min_size, err = _parse_min_size(args.min_size)
    if err:
        return err
    if args.min_size is not None:
        print(f"  Seuil minimum : {format_size(min_size)}")

    print(f"{'='*50}")

    # Affichage arborescent
    if args.depth == 0:
        # Mode résumé : une seule ligne
        print(f"{format_size(display_root.total_size):>10}  [D]  {display_root.path}")
    else:
        display_folder_tree(
            display_root,
            depth=args.depth,
            top_n=args.top,
            folders_only=args.folders_only,
            min_size=min_size,
            color=color,
            sort_by=args.sort,
            ascending=args.asc,
        )

    # Top fichiers : réutilise l'arbre déjà scanné — aucun re-scan disque
    if args.top_files:
        display_top_files(
            display_root,
            args.top_files,
            min_size=min_size,
            color=color,
            sort_by=args.sort,
            ascending=args.asc,
        )

    # Export : réutilise l'arbre déjà scanné — aucun re-scan disque
    if need_export:
        _handle_exports(root, args, min_size)

    # Bilan des erreurs d'accès (mode --verbose)
    if args.verbose and error_stats["errors"]:
        n = error_stats["errors"]
        print(
            f"\n⚠ {n} entrée(s) inaccessible(s) pendant le scan (--verbose).",
            file=sys.stderr,
        )

    return 0


def _configure_output_encoding() -> None:
    """Force l'encodage UTF-8 de stdout/stderr.

    Sur Windows, une sortie redirigée (pipe/fichier) utilise cp1252 par défaut,
    qui ne sait pas encoder les caractères Unicode de l'affichage (barres,
    arborescence, accents). On bascule en UTF-8 pour des sorties stables,
    y compris dans les scripts.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8")
        except (ValueError, OSError):
            pass


def _resolve_path(path: Path) -> tuple[Path, int | None]:
    """Valide et résout le chemin à analyser.

    Args:
        path: Chemin fourni en argument (peut être relatif).

    Returns:
        (chemin_résolu, code_erreur) : code_erreur est None si valide,
        sinon 1 (chemin inexistant ou fichier au lieu d'un dossier).
    """
    resolved = path.resolve()
    if not resolved.exists():
        print(f"Erreur : le chemin '{resolved}' n'existe pas.", file=sys.stderr)
        return resolved, 1
    if not resolved.is_dir():
        print(f"Erreur : '{resolved}' n'est pas un dossier.", file=sys.stderr)
        return resolved, 1
    return resolved, None


def _build_ignore_dirs(extra: list[str] | None) -> set[str]:
    """Construit la liste des dossiers à ignorer (défaut + extras).

    Args:
        extra: Noms de dossiers supplémentaires (option ``--ignore``).

    Returns:
        Ensemble des noms de dossiers à ignorer.
    """
    ignore_dirs = set(DEFAULT_IGNORE_DIRS)
    if extra:
        ignore_dirs.update(extra)
    return ignore_dirs


def _run_scan(
    path: Path,
    *,
    progress_callback: Callable[[Path], None] | None,
    ignore_dirs: set[str],
    scan_depth: int | None,
    error_callback: Callable[[Path, OSError], None] | None = None,
    workers: int | None = None,
    hardlink_dedup: bool = True,
    follow_links: bool = False,
    disk_usage: bool = False,
) -> FolderNode:
    """Scanne le dossier et construit l'arbre des tailles.

    Args:
        path: Dossier racine.
        progress_callback: Callback de progression.
        ignore_dirs: Dossiers à ignorer.
        scan_depth: Profondeur max (None = illimité).
        error_callback: Callback (chemin, exception) sur entrée inaccessible.
        workers: Nombre de threads de scan (None = auto).
        hardlink_dedup: Déduplique les liens durs (défaut True).
        follow_links: Suit les liens symboliques.
        disk_usage: Compte st_blocks au lieu de st_size.

    Returns:
        FolderNode racine de l'arbre scanné.
    """
    return scan_folder_tree(
        path,
        progress_callback=progress_callback,
        ignore_dirs=ignore_dirs,
        scan_depth=scan_depth,
        collect_files=True,
        error_callback=error_callback,
        workers=workers,
        hardlink_dedup=hardlink_dedup,
        follow_links=follow_links,
        disk_usage=disk_usage,
    )


def _parse_min_size(min_size_text: str | None) -> tuple[int, int | None]:
    """Parse l'option ``--min-size``.

    Args:
        min_size_text: Valeur brute (ex: ``10Mo``), None si absente.

    Returns:
        (min_size, code_erreur) : code None si le format est valide.
    """
    if min_size_text is None:
        return 0, None
    try:
        return parse_size(min_size_text), None
    except ValueError as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 0, 1


def _resolve_color(mode: str) -> bool:
    """Convertit le mode ``--color`` en booléen d'activation des couleurs.

    Args:
        mode: ``"auto"``, ``"always"`` ou ``"never"``.

    Returns:
        True si les couleurs doivent être affichées.
    """
    if mode == "always":
        return True
    if mode == "never":
        return False
    return sys.stdout.isatty()


def _handle_exports(
    root: FolderNode, args: argparse.Namespace, min_size: int
) -> None:
    """Gère les exports TXT / CSV à partir de l'arbre déjà scanné.

    Args:
        root: Arbre scanné (aucun re-scan disque).
        args: Arguments du CLI (contient ``export_txt`` / ``export_csv``).
        min_size: Seuil de taille minimum appliqué aux exports.
    """
    entries = flatten_tree(root)
    if args.export_txt:
        export_txt(
            entries,
            args.export_txt,
            folders_only=args.folders_only,
            min_size=min_size,
        )
    if args.export_csv:
        export_csv(
            entries,
            args.export_csv,
            folders_only=args.folders_only,
            min_size=min_size,
        )


def _make_progress_callback():
    """Crée un callback de progression avec dossier courant et sablier."""
    spinner = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
    state: dict = {"last_parent": "", "idx": 0, "count": 0}

    def callback(path: Path) -> None:
        parent = str(path.parent)
        if parent != state["last_parent"]:
            state["last_parent"] = parent
            state["count"] = 0

        state["count"] += 1
        # N'affiche que toutes les 50 entrées pour éviter le flood
        if state["count"] % 50 == 0:
            state["idx"] = (state["idx"] + 1) % len(spinner)
            char = spinner[state["idx"]]
            print(f"\r  {char} Scan… {parent}", end="", flush=True)

    return callback


def _make_error_callback(stats: dict) -> Callable[[Path, OSError], None]:
    """Crée un callback qui signale les entrées inaccessibles sur stderr.

    Args:
        stats: Dictionnaire partagé avec un compteur ``errors``.

    Returns:
        Callback appelé par le scanner sur chaque erreur d'accès.
    """

    def callback(path: Path, exc: OSError) -> None:
        stats["errors"] += 1
        print(
            f"  ⚠ Accès refusé : {path}  ({type(exc).__name__})",
            file=sys.stderr,
        )

    return callback


if __name__ == "__main__":
    sys.exit(main())
