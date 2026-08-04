"""Export des résultats du scan en fichier texte / CSV."""

from __future__ import annotations

import csv
from pathlib import Path

from ._legacy import ScanEntry
from .display import format_size


def export_txt(
    entries: list[ScanEntry],
    output_path: Path,
    *,
    folders_only: bool = False,
    min_size: int = 0,
) -> None:
    """Exporte les résultats triés par taille dans un fichier texte.

    Args:
        entries: Liste des entrées scannées.
        output_path: Chemin du fichier de sortie.
        folders_only: Si True, n'exporte que les dossiers.
        min_size: Taille minimale en octets.
    """
    sorted_entries = sorted(entries, key=lambda e: e.size, reverse=True)
    sorted_entries = [e for e in sorted_entries if e.size >= min_size]
    if folders_only:
        sorted_entries = [e for e in sorted_entries if e.is_dir]

    with open(output_path, "w", encoding="utf-8") as f:
        f.write("=== Rapport storage-check ===\n\n")
        f.write(f"{'Taille':>12}  {'Type':<5}  {'Chemin'}\n")
        f.write("-" * 80 + "\n")

        for entry in sorted_entries:
            kind = "[D]" if entry.is_dir else "[F]"
            size_str = format_size(entry.size, decimals=0)
            f.write(f"{size_str:>12}  {kind:<5}  {entry.path}\n")

    print(f"Rapport exporté vers {output_path}")


def export_csv(
    entries: list[ScanEntry],
    output_path: Path,
    *,
    folders_only: bool = False,
    min_size: int = 0,
) -> None:
    """Exporte les résultats au format CSV.

    Args:
        entries: Liste des entrées scannées.
        output_path: Chemin du fichier CSV de sortie.
        folders_only: Si True, n'exporte que les dossiers.
        min_size: Taille minimale en octets.
    """
    sorted_entries = sorted(entries, key=lambda e: e.size, reverse=True)
    sorted_entries = [e for e in sorted_entries if e.size >= min_size]
    if folders_only:
        sorted_entries = [e for e in sorted_entries if e.is_dir]

    with open(output_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, quoting=csv.QUOTE_MINIMAL)
        writer.writerow(("path", "size", "type"))
        for entry in sorted_entries:
            kind = "dir" if entry.is_dir else "file"
            writer.writerow((str(entry.path), entry.size, kind))

    print(f"CSV exporté vers {output_path}")
