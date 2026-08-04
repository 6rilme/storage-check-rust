"""Benchmark du scan : séquentiel vs parallèle, stat vs scandir seul.

Compare :
- ``workers=1`` (séquentiel) vs ``workers=N`` (parallèle) : gain du parallélisme.
- ``collect_files=False`` (scandir seul) vs ``collect_files=True`` (scandir + stat) :
  coût relatif du ``stat()`` par fichier.

Usage :
    python scripts/benchmark_scan.py --path C:\\Users --repeat 3 --workers 4
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from storage_check.scanner import scan_folder_tree  # noqa: E402


def _time_scan(
    path: Path, *, workers: int, collect_files: bool, repeat: int
) -> float:
    """Retourne le meilleur temps (s) de ``repeat`` scans du même dossier.

    Args:
        path: Dossier à analyser.
        workers: Nombre de threads (1 = séquentiel).
        collect_files: False pour ne faire que scandir (pas de stat).
        repeat: Nombre de répétitions (on garde le minimum, plus stable).

    Returns:
        Meilleur temps mesuré en secondes.
    """
    best = float("inf")
    for _ in range(repeat):
        start = time.perf_counter()
        scan_folder_tree(
            path,
            scan_depth=None,
            workers=workers,
            collect_files=collect_files,
            hardlink_dedup=True,
            follow_links=False,
            disk_usage=False,
        )
        best = min(best, time.perf_counter() - start)
    return best


def main(argv: list[str] | None = None) -> int:
    """Point d'entrée du benchmark.

    Args:
        argv: Arguments en ligne de commande (None = sys.argv).

    Returns:
        Code de retour (0 = succès).
    """
    parser = argparse.ArgumentParser(
        prog="benchmark_scan",
        description="Compare scan séquentiel vs parallèle (stat vs scandir seul).",
    )
    parser.add_argument(
        "--path", type=Path, default=Path.cwd(), help="Dossier à analyser."
    )
    parser.add_argument(
        "--repeat", type=int, default=3, help="Répétitions par mode (défaut : 3)."
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="Threads parallèles (défaut : auto, comme le CLI).",
    )
    args = parser.parse_args(argv)

    if not args.path.is_dir():
        print(f"Erreur : '{args.path}' n'est pas un dossier.", file=sys.stderr)
        return 1

    workers = args.workers
    if workers is None:
        workers = max(1, min(32, (os.cpu_count() or 1) + 4))

    print(f"Benchmark sur : {args.path}  ({args.repeat} répétitions)")
    print(f"{'Mode':<28}{'Temps (s)':>12}")
    print("-" * 40)

    t_scandir = _time_scan(
        args.path, workers=1, collect_files=False, repeat=args.repeat
    )
    print(f"{'scandir seul (workers=1)':<28}{t_scandir:>12.3f}")

    t_seq = _time_scan(args.path, workers=1, collect_files=True, repeat=args.repeat)
    print(f"{'séquentiel complet':<28}{t_seq:>12.3f}")
    print(f"{'  → coût du stat (séquentiel)':<28}{t_seq - t_scandir:>12.3f}")

    t_par = _time_scan(
        args.path, workers=workers, collect_files=True, repeat=args.repeat
    )
    print(f"{f'parallèle (workers={workers})':<28}{t_par:>12.3f}")
    print(f"{'  → coût du stat (parallèle)':<28}{t_par - t_scandir:>12.3f}")

    print("-" * 40)
    speedup = t_seq / t_par if t_par > 0 else float("inf")
    print(f"Speedup parallèle vs séquentiel : {speedup:.2f}×")
    print("Critère de succès (future_9) : > 1,5×")

    tree_seq = scan_folder_tree(args.path, scan_depth=None, workers=1)
    tree_par = scan_folder_tree(args.path, scan_depth=None, workers=workers)
    if tree_seq.total_size == tree_par.total_size:
        print(f"Total identique séquentiel/parallèle : {tree_seq.total_size} ✅")
    else:
        print(
            f"⚠ Totaux différents : séquentiel={tree_seq.total_size} "
            f"parallèle={tree_par.total_size}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
