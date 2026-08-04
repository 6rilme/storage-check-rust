"""Scan récursif d'un dossier avec calcul de taille."""

from __future__ import annotations

import os
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable


# Source unique de vérité pour les dossiers ignorés par défaut (scanner + CLI)
DEFAULT_IGNORE_DIRS: frozenset[str] = frozenset(
    {".git", "__pycache__", "node_modules", ".venv", ".vibecoding"}
)


def _default_workers() -> int:
    """Nombre de threads de scan par défaut (I/O-bound : plus que le nb de CPU)."""
    return max(1, min(32, (os.cpu_count() or 1) + 4))


@dataclass
class _ScanContext:
    """État partagé d'un scan : options + états thread-safe (liens, boucles)."""

    progress_callback: Callable[[Path], None] | None
    ignore_dirs: set[str]
    scan_depth: int | None
    collect_files: bool
    error_callback: Callable[[Path, OSError], None] | None
    hardlink_dedup: bool
    follow_links: bool
    disk_usage: bool
    executor: ThreadPoolExecutor | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)
    seen_inodes: set[tuple[int, int]] = field(default_factory=set)
    visited_dirs: set[tuple[int, int]] = field(default_factory=set)


@dataclass
class FileInfo:
    """Un fichier individuel avec sa taille."""

    path: Path
    size: int

    @property
    def name(self) -> str:
        return self.path.name


@dataclass
class FolderNode:
    """Un dossier avec sa taille cumulée et ses enfants."""

    path: Path
    total_size: int
    files: list[FileInfo] = field(default_factory=list)
    folders: dict[str, FolderNode] = field(default_factory=dict)
    # False quand le dossier a été listé mais pas exploré (profondeur bornée)
    explored: bool = True

    @property
    def name(self) -> str:
        return self.path.name


def scan_folder_tree(
    path: Path,
    *,
    progress_callback: Callable[[Path], None] | None = None,
    ignore_dirs: set[str] | None = None,
    scan_depth: int | None = 1,
    collect_files: bool = True,
    error_callback: Callable[[Path, OSError], None] | None = None,
    workers: int | None = None,
    hardlink_dedup: bool = True,
    follow_links: bool = False,
    disk_usage: bool = False,
) -> FolderNode:
    """Construit un arbre de dossiers avec tailles cumulées.

    Parcourt le dossier jusqu'à la profondeur indiquée par ``scan_depth``.
    Au-delà, les sous-dossiers sont listés mais pas explorés (taille 0).

    Args:
        path: Chemin du dossier racine.
        progress_callback: Appelé à chaque entrée rencontrée.
        ignore_dirs: Ensemble de noms de dossiers à ignorer.
        scan_depth: Profondeur max de scan récursif.
            ``None`` = illimité (scan complet).
            ``0`` = seulement les fichiers du dossier racine.
            ``1`` = racine + enfants immédiats (défaut).
        collect_files: Si False, ignore les fichiers individuels (plus rapide).
        error_callback: Appelé (chemin, exception) quand une entrée est
            inaccessible (PermissionError / OSError). None = silencieux.
        workers: Nombre de threads pour paralléliser les ``stat()`` de
            fichiers (I/O-bound). ``None`` = auto (parallèle), ``1`` = séquentiel.
            La récursion des dossiers reste séquentielle : paralléliser les
            appels récursifs provoquerait un deadlock du ``ThreadPoolExecutor``
            sur les arborescences profondes.
        hardlink_dedup: Si True (défaut), un inode ``(st_dev, st_ino)`` n'est
            compté qu'une seule fois (liens durs dédupliqués).
        follow_links: Si True, suit les liens symboliques (garde anti-boucle
            par ``(st_dev, st_ino)`` des dossiers visités).
        disk_usage: Si True, compte ``st_blocks * 512`` (occupation réelle)
            au lieu de ``st_size`` (utile pour les fichiers creux).

    Returns:
        FolderNode racine contenant l'arbre scanné.
    """
    if ignore_dirs is None:
        ignore_dirs = DEFAULT_IGNORE_DIRS

    if workers is None:
        workers = _default_workers()

    ctx = _ScanContext(
        progress_callback=progress_callback,
        ignore_dirs=ignore_dirs,
        scan_depth=scan_depth,
        collect_files=collect_files,
        error_callback=error_callback,
        hardlink_dedup=hardlink_dedup,
        follow_links=follow_links,
        disk_usage=disk_usage,
    )

    if follow_links:
        _mark_dir_visited(path, ctx)

    if workers <= 1:
        return _build_node(path, 0, ctx)

    with ThreadPoolExecutor(max_workers=workers) as executor:
        ctx.executor = executor
        return _build_node(path, 0, ctx)


def _build_node(
    dir_path: Path,
    current_depth: int,
    ctx: _ScanContext,
) -> FolderNode:
    """Construit récursivement un FolderNode (séquentiel ou parallèle).

    Args:
        dir_path: Chemin du dossier à scanner.
        current_depth: Profondeur actuelle (interne).
        ctx: Contexte de scan partagé (options + états thread-safe).
    """
    total = 0
    files: list[FileInfo] = []
    folders: dict[str, FolderNode] = {}
    may_descend = ctx.scan_depth is None or current_depth < ctx.scan_depth

    # Liste les entrées du dossier (les erreurs d'accès sont signalées)
    dir_entries: list[tuple] = []
    try:
        with os.scandir(dir_path) as it:
            for entry in it:
                entry_path = Path(entry.path)
                if ctx.progress_callback is not None:
                    ctx.progress_callback(entry_path)
                dir_entries.append((entry, entry_path))
    except (PermissionError, OSError) as exc:
        if ctx.error_callback is not None:
            ctx.error_callback(dir_path, exc)
        return FolderNode(path=dir_path, total_size=0)

    # Classe les entrées : sous-dossiers à explorer vs fichiers à stat
    subdirs: list[tuple] = []
    file_entries: list[tuple] = []
    for entry, entry_path in dir_entries:
        if _entry_is_dir(entry, ctx):
            if entry.name in ctx.ignore_dirs:
                continue
            subdirs.append((entry, entry_path))
        elif ctx.collect_files:
            file_entries.append((entry, entry_path))
        # collect_files=False → fichiers ignorés (pas de stat)

    # Tailles des fichiers : batch parallélisable par dossier
    for file_info, counted in _stat_file_batch(file_entries, ctx):
        files.append(file_info)
        total += counted

    # Récursion sur les sous-dossiers (bornée par scan_depth)
    if subdirs and may_descend:
        child_folders, sub_total = _build_subdirs(subdirs, current_depth, ctx)
        folders.update(child_folders)
        total += sub_total
    elif subdirs:
        # Dossier connu mais pas exploré → taille 0
        for entry, entry_path in subdirs:
            folders[entry.name] = FolderNode(
                path=entry_path, total_size=0, explored=False
            )

    return FolderNode(path=dir_path, total_size=total, files=files, folders=folders)


def _build_subdirs(
    subdirs: list[tuple],
    current_depth: int,
    ctx: _ScanContext,
) -> tuple[dict[str, FolderNode], int]:
    """Explore les sous-dossiers séquentiellement (récursion sûre).

    Retourne ``(dossiers construits, taille cumulée)``. Les dossiers déjà
    visités (boucle de symlink) sont représentés non explorés (taille 0).

    La récursion des dossiers reste séquentielle : soumettre les appels
    récursifs au ``ThreadPoolExecutor`` provoquerait un deadlock (les workers
    du pool bloqués à attendre d'autres futures du même pool quand la
    profondeur dépasse le nombre de workers). Le parallélisme se fait sur
    les ``stat()`` de fichiers via ``_stat_file_batch`` (coût dominant).

    Args:
        subdirs: Entrées de sous-dossiers (entry, chemin).
        current_depth: Profondeur actuelle (interne).
        ctx: Contexte de scan partagé.
    """
    folders: dict[str, FolderNode] = {}
    total = 0
    for entry, entry_path in subdirs:
        if not _can_descend(entry_path, ctx):
            folders[entry.name] = FolderNode(
                path=entry_path, total_size=0, explored=False
            )
            continue
        child = _build_node(entry_path, current_depth + 1, ctx)
        folders[entry.name] = child
        total += child.total_size
    return folders, total


def _can_descend(entry_path: Path, ctx: _ScanContext) -> bool:
    """Vrai si on peut descendre dans ce dossier (garde anti-boucle).

    En mode ``follow_links``, un dossier déjà visité via son inode
    ``(st_dev, st_ino)`` n'est pas re-exploré (boucle évitée).

    Args:
        entry_path: Chemin du sous-dossier.
        ctx: Contexte de scan partagé.
    """
    if not ctx.follow_links:
        return True
    try:
        st = os.stat(entry_path, follow_symlinks=True)
    except OSError:
        return True
    key = (st.st_dev, st.st_ino)
    with ctx.lock:
        if key in ctx.visited_dirs:
            return False
        ctx.visited_dirs.add(key)
    return True


def _mark_dir_visited(dir_path: Path, ctx: _ScanContext) -> None:
    """Marque la racine comme visitée (anti-boucle via symlink).

    Args:
        dir_path: Dossier racine du scan.
        ctx: Contexte de scan partagé.
    """
    try:
        st = dir_path.stat(follow_symlinks=True)
    except OSError:
        return
    with ctx.lock:
        ctx.visited_dirs.add((st.st_dev, st.st_ino))


def _entry_is_dir(entry, ctx: _ScanContext) -> bool:
    """Détermine si une entrée est un dossier (en suivant ou non les liens).

    Un symlink cassé est traité comme un fichier (taille 0).

    Args:
        entry: Entrée ``os.DirEntry``.
        ctx: Contexte de scan partagé.
    """
    try:
        return entry.is_dir(follow_symlinks=ctx.follow_links)
    except OSError:
        return False


def _stat_file_batch(
    file_entries: list[tuple], ctx: _ScanContext
) -> list[tuple[FileInfo, int]]:
    """Calcule la taille des fichiers, en parallèle par batch de dossier.

    Les ``os.DirEntry`` ne sont pas thread-safe : on ne transmet que les
    chemins aux threads, qui font leur propre ``os.stat``.

    Args:
        file_entries: Entrées de fichiers (entry, chemin).
        ctx: Contexte de scan partagé.

    Returns:
        Liste de ``(FileInfo, taille comptée)`` dans le même ordre.
    """
    if ctx.executor is None:
        return [_stat_one(entry_path, ctx) for _entry, entry_path in file_entries]
    futures = [
        ctx.executor.submit(_stat_one, entry_path, ctx)
        for _entry, entry_path in file_entries
    ]
    return [future.result() for future in futures]


def _stat_one(entry_path: Path, ctx: _ScanContext) -> tuple[FileInfo, int]:
    """Stat un fichier et retourne (FileInfo, taille comptée).

    La taille comptée peut être 0 quand l'inode ``(st_dev, st_ino)`` a déjà
    été rencontré (déduplication des liens durs). Le ``FileInfo`` garde sa
    taille réelle pour l'affichage.

    Args:
        entry_path: Chemin du fichier.
        ctx: Contexte de scan partagé.
    """
    try:
        st = os.stat(entry_path, follow_symlinks=ctx.follow_links)
        size = _size_from_stat(st, ctx.disk_usage)
    except OSError as exc:
        if ctx.error_callback is not None:
            ctx.error_callback(entry_path, exc)
        return FileInfo(entry_path, 0), 0

    counted = size
    if size > 0 and ctx.hardlink_dedup:
        key = (st.st_dev, st.st_ino)
        with ctx.lock:
            if key in ctx.seen_inodes:
                counted = 0
            else:
                ctx.seen_inodes.add(key)
    return FileInfo(entry_path, size), counted


def _size_from_stat(st, disk_usage: bool) -> int:
    """Taille d'un fichier : ``st_size`` ou ``st_blocks * 512`` si disk_usage.

    Args:
        st: Résultat de ``os.stat`` / ``DirEntry.stat``.
        disk_usage: True pour compter l'occupation disque réelle.
    """
    if disk_usage:
        blocks = getattr(st, "st_blocks", None)
        if blocks:
            return blocks * 512
    return st.st_size
