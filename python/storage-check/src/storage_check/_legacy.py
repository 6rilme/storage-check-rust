"""API plate héritée — conservée pour rétrocompatibilité.

Les anciennes fonctions et classes de l'API « liste plate » (``ScanEntry``,
``flatten_tree``, ``scan_directory``) ainsi que ``display_tree`` sont
regroupées ici. Les modules principaux (``scanner``, ``display``) n'exposent
plus que l'API arborescente (``FolderNode`` / ``scan_folder_tree`` /
``display_folder_tree``).
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from .display import format_size
from .scanner import FileInfo, FolderNode, scan_folder_tree


class ScanEntry:
    """Représente un fichier ou dossier avec sa taille calculée.

    .. deprecated::
        Préférer l'API arborescente ``FolderNode`` / ``FileInfo``.
    """

    def __init__(self, path: Path, size: int, is_dir: bool) -> None:
        self.path = path
        self.size = size
        self.is_dir = is_dir

    @property
    def name(self) -> str:
        return self.path.name

    def __repr__(self) -> str:
        return f"<ScanEntry {self.path} size={self.size}>"


def flatten_tree(root: FolderNode) -> list[ScanEntry]:
    """Aplatit un arbre scanné en liste plate d'entrées.

    Convertit un ``FolderNode`` (sortie de ``scan_folder_tree()``) en liste
    d'``ScanEntry``, typiquement pour les exports TXT / CSV. Aucun accès
    disque supplémentaire : on réutilise les données déjà scannées.

    Args:
        root: Noeud racine de l'arbre à aplatir.

    Returns:
        Liste plate de toutes les entrées avec leur taille cumulée.
    """
    entries: list[ScanEntry] = []
    _flatten_node(root, entries)
    return entries


def _flatten_node(node: FolderNode, entries: list[ScanEntry]) -> None:
    """Aplatit récursivement un FolderNode en liste de ScanEntry."""
    for file_info in node.files:
        entries.append(ScanEntry(file_info.path, file_info.size, is_dir=False))

    for child in node.folders.values():
        entries.append(ScanEntry(child.path, child.total_size, is_dir=True))
        _flatten_node(child, entries)


def scan_directory(
    path: Path,
    *,
    progress_callback: Callable[[Path], None] | None = None,
    ignore_dirs: set[str] | None = None,
) -> list[ScanEntry]:
    """Parcourt récursivement un dossier et calcule la taille de chaque entrée.

    .. deprecated::
        Préférer ``scan_folder_tree()`` (puis ``flatten_tree()`` si besoin).
        Cette fonction scanne en profondeur illimitée puis aplatit l'arbre,
        pour la rétrocompatibilité (exports).

    Args:
        path: Chemin du dossier à scanner.
        progress_callback: Appelé à chaque fichier rencontré.
        ignore_dirs: Ensemble de noms de dossiers à ignorer.

    Returns:
        Liste plate de toutes les entrées avec leur taille cumulée.
    """
    root = scan_folder_tree(
        path,
        progress_callback=progress_callback,
        ignore_dirs=ignore_dirs,
        scan_depth=None,
    )
    return flatten_tree(root)


def display_tree(entries: list[ScanEntry], top_n: int = 30) -> None:
    """Affiche les N plus grosses entrées sous forme de liste triée.

    .. deprecated::
        Préférer ``display_folder_tree()``.

    Args:
        entries: Liste des entrées scannées.
        top_n: Nombre d'entrées à afficher.
    """
    sorted_entries = sorted(entries, key=lambda e: e.size, reverse=True)[:top_n]

    if not sorted_entries:
        print("Aucune entrée trouvée.")
        return

    max_name_len = max(len(e.name) for e in sorted_entries)
    max_name_len = min(max_name_len, 60)

    print(f"\n{'Taille':>10}  {'Type':<5}  {'Nom':<{max_name_len}}  {'Chemin'}")
    print("-" * (10 + 2 + 5 + 2 + max_name_len + 2 + 60))

    for entry in sorted_entries:
        size_str = format_size(entry.size)
        kind = "[D]" if entry.is_dir else "[F]"
        name = entry.name[:max_name_len]
        parent = str(entry.path.parent)
        print(f"{size_str:>10}  {kind:<5}  {name:<{max_name_len}}  {parent}")

    print(f"\nAffichage des {len(sorted_entries)} plus grosses entrées.")
