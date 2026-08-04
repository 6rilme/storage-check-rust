"""Affichage arborescent des résultats du scan."""

from __future__ import annotations

from .scanner import FileInfo, FolderNode


# ── Couleurs ANSI ────────────────────────────────────────────────────────
ANSI_RESET = "\033[0m"
ANSI_BOLD = "\033[1m"
ANSI_DIM = "\033[2m"
ANSI_RED = "\033[31m"
ANSI_GREEN = "\033[32m"
ANSI_YELLOW = "\033[33m"
ANSI_BLUE = "\033[34m"
ANSI_MAGENTA = "\033[35m"
ANSI_CYAN = "\033[36m"

_ANSI_CODES: dict[str, str] = {
    "bold": ANSI_BOLD,
    "dim": ANSI_DIM,
    "red": ANSI_RED,
    "green": ANSI_GREEN,
    "yellow": ANSI_YELLOW,
    "blue": ANSI_BLUE,
    "magenta": ANSI_MAGENTA,
    "cyan": ANSI_CYAN,
}


def paint(text: str, color: str | None, enabled: bool) -> str:
    """Enveloppe ``text`` dans une couleur ANSI si ``enabled``.

    Args:
        text: Texte à colorer.
        color: Nom de la couleur (clé de ``_ANSI_CODES``) ou None.
        enabled: Si False, retourne le texte inchangé (sortie stable).

    Returns:
        Texte coloré si activé, sinon le texte brut.
    """
    if not enabled or color is None:
        return text
    return f"{_ANSI_CODES[color]}{text}{ANSI_RESET}"


def format_percent(part: int, total: int, decimals: int = 1) -> str:
    """Calcule le pourcentage de ``part`` par rapport à ``total``.

    Args:
        part: Partie en octets.
        total: Total en octets (0 → 0.0 % pour éviter la division par zéro).
        decimals: Nombre de décimales à afficher (défaut : 1).

    Returns:
        Chaîne comme ``"12.3%"``.
    """
    if total <= 0:
        return f"{0.0:.{decimals}f}%"
    return f"{part / total * 100:.{decimals}f}%"


def make_bar(ratio: float, width: int = 10) -> str:
    """Construit une barre ASCII proportionnelle à ``ratio``.

    Args:
        ratio: Proportion entre 0.0 et 1.0 (bornée automatiquement).
        width: Largeur en caractères de la barre (défaut : 10).

    Returns:
        Chaîne de ``width`` caractères (ex: ``"█████░░░░░"``).
    """
    ratio = max(0.0, min(1.0, ratio))
    filled = round(ratio * width)
    return "█" * filled + "░" * (width - filled)


def _safe_ratio(part: int, total: int) -> float:
    """Ratio part/total, sécurisé contre la division par zéro."""
    return part / total if total > 0 else 0.0


def format_size(size: int, decimals: int = 1) -> str:
    """Formate une taille en octets en unité lisible.

    Args:
        size: Taille en octets.
        decimals: Nombre de décimales à afficher (défaut : 1).

    Exemples : 1.5 Ko, 23.0 Mo, 4.2 Go ; avec ``decimals=0`` : 23 Mo
    """
    for unit in ("o", "Ko", "Mo", "Go", "To"):
        if abs(size) < 1024.0:
            return f"{size:.{decimals}f} {unit}"
        size //= 1024
    return f"{size:.{decimals}f} Po"


def parse_size(text: str) -> int:
    """Convertit une chaîne comme '10Mo' ou '1.5Go' en octets.

    Args:
        text: Chaîne à parser (ex: '500Ko', '10Mo', '1Go', '1000').

    Returns:
        Nombre d'octets correspondant.

    Raises:
        ValueError: Si le format est invalide.
    """
    text = text.strip().upper()
    if not text:
        msg = "Chaîne vide"
        raise ValueError(msg)

    units = {
        "O": 1,
        "KO": 1024,
        "MO": 1024**2,
        "GO": 1024**3,
        "TO": 1024**4,
    }

    # Cherche l'unité la plus longue correspondante
    for unit, multiplier in sorted(units.items(), key=lambda x: -len(x[0])):
        if text.endswith(unit):
            num_part = text[: -len(unit)].strip()
            try:
                value = float(num_part)
            except ValueError as exc:
                msg = f"Nombre invalide : '{num_part}'"
                raise ValueError(msg) from exc
            return int(value * multiplier)

    # Pas d'unité trouvée → on suppose des octets
    try:
        return int(text)
    except ValueError as exc:
        msg = f"Format de taille invalide : '{text}' (ex: 10Mo, 1Go)"
        raise ValueError(msg) from exc


def display_folder_tree(
    root: FolderNode,
    *,
    depth: int = 1,
    top_n: int = 30,
    folders_only: bool = False,
    min_size: int = 0,
    indent: str = "",
    current_depth: int = 0,
    root_total: int | None = None,
    color: bool = False,
    sort_by: str = "size",
    ascending: bool = False,
) -> None:
    """Affiche l'arbre des dossiers avec taille, pourcentage et barre.

    Args:
        root: Noeud racine à afficher.
        depth: Profondeur max d'affichage (0 = racine uniquement).
        top_n: Nombre max d'enfants par niveau (<= 0 = pas de limite).
        folders_only: Si True, masque les fichiers, n'affiche que les dossiers.
        min_size: Taille minimale en octets (les entrées plus petites sont masquées).
        indent: Indentation pour la récursion interne.
        current_depth: Profondeur actuelle (interne).
        root_total: Total de référence pour les pourcentages (par défaut
            ``root.total_size`` ; transmis en récursion pour rester stable).
        color: Active les couleurs ANSI.
        sort_by: ``"size"`` (défaut) ou ``"name"``.
        ascending: Tri croissant si True (défaut : décroissant).
    """
    if root_total is None:
        root_total = root.total_size

    if current_depth == 0:
        print()
        _print_header()
        _print_node_line(root, indent, is_root=True, root_total=root_total, color=color)

    if current_depth >= depth:
        return

    # Enfants : fichiers + dossiers, filtrés puis triés (taille ou nom)
    children: list[tuple[int, str, FolderNode | None]] = []

    if not folders_only:
        for f in root.files:
            if f.size >= min_size:
                children.append((f.size, f.name, None))

    for folder_name, child_node in root.folders.items():
        if child_node.total_size >= min_size:
            children.append((child_node.total_size, folder_name, child_node))

    # Tri stable puis limitation à top_n. top_n <= 0 → pas de limite.
    if sort_by == "name":
        children.sort(key=lambda c: c[1].lower(), reverse=not ascending)
    else:
        children.sort(key=lambda c: c[0], reverse=not ascending)

    hidden_count = 0
    if top_n > 0 and len(children) > top_n:
        hidden_count = len(children) - top_n
        children = children[:top_n]

    for i, (size, cname, child_node) in enumerate(children):
        c_is_last = i == len(children) - 1
        is_dir = child_node is not None
        child_indent = indent + ("    " if c_is_last else "│   ")

        # Affiche l'enfant
        _print_node_line(
            child_node if is_dir else None,
            indent,
            name=cname,
            size=size,
            is_last=c_is_last,
            root_total=root_total,
            color=color,
        )

        # Descend dans les sous-dossiers
        if is_dir and child_node is not None and current_depth + 1 < depth:
            display_folder_tree(
                child_node,
                depth=depth,
                top_n=top_n,
                folders_only=folders_only,
                min_size=min_size,
                indent=child_indent,
                current_depth=current_depth + 1,
                root_total=root_total,
                color=color,
                sort_by=sort_by,
                ascending=ascending,
            )

    # Note si des entrées ont été masquées par la limite top_n
    if hidden_count:
        note_indent = indent + "    "
        print(
            f"{'':>10}  {'':>6}  {'':<10}  {'':<3}    {note_indent}… "
            f"et {hidden_count} entrée(s) masquée(s)"
        )


def _print_node_line(
    node: FolderNode | None,
    indent: str,
    *,
    is_root: bool = False,
    name: str | None = None,
    size: int | None = None,
    is_last: bool = True,
    root_total: int = 0,
    color: bool = False,
) -> None:
    """Affiche une ligne dans l'arbre (taille + pourcentage + barre)."""
    if is_root and node is not None:
        display_name = node.name or str(node.path)
        size_str = format_size(node.total_size).rjust(10)
        pct_str = format_percent(node.total_size, root_total).rjust(6)
        bar_str = make_bar(_safe_ratio(node.total_size, root_total)).ljust(10)
        kind = paint("[D]", "blue", color)
        label = paint(display_name, "bold", color)
        print(f"{size_str}  {pct_str}  {bar_str}  {kind}    {label}")
    elif node is not None:
        prefix = "└── " if is_last else "├── "
        size_str = format_size(node.total_size).rjust(10)
        pct_str = format_percent(node.total_size, root_total).rjust(6)
        bar_str = make_bar(_safe_ratio(node.total_size, root_total)).ljust(10)
        kind = paint("[D]", "blue", color)
        print(f"{size_str}  {pct_str}  {bar_str}  {kind}    {indent}{prefix}{node.name}")
    else:
        prefix = "└── " if is_last else "├── "
        size_str = format_size(size or 0).rjust(10)
        pct_str = format_percent(size or 0, root_total).rjust(6)
        bar_str = make_bar(_safe_ratio(size or 0, root_total)).ljust(10)
        kind = paint("[F]", "dim", color)
        print(f"{size_str}  {pct_str}  {bar_str}  {kind}    {indent}{prefix}{name}")


def _print_header() -> None:
    """Affiche l'en-tête du tableau (taille, pourcentage, barre, type)."""
    print(f"{'Taille':>10}  {'Pct.':>6}  {'Barre':<10}  {'Type':<3}    {'Arborescence'}")
    print("-" * (10 + 2 + 6 + 2 + 10 + 2 + 3 + 4 + 60))


def _collect_files(
    node: FolderNode, acc: list[FileInfo] | None = None
) -> list[FileInfo]:
    """Collecte récursivement tous les fichiers d'un arbre.

    Args:
        node: Noeud à parcourir.
        acc: Liste accumulatrice (interne).

    Returns:
        Liste de tous les FileInfo, toutes profondeurs confondues.
    """
    if acc is None:
        acc = []
    acc.extend(node.files)
    for child in node.folders.values():
        _collect_files(child, acc)
    return acc


def display_top_files(
    root: FolderNode,
    top_n: int = 10,
    *,
    min_size: int = 0,
    color: bool = False,
    sort_by: str = "size",
    ascending: bool = False,
) -> None:
    """Affiche les N plus gros fichiers, toutes profondeurs confondues.

    Réutilise l'arbre déjà scanné — aucun accès disque supplémentaire.

    Args:
        root: Noeud racine de l'arbre scanné.
        top_n: Nombre de fichiers à afficher (<= 0 = tous).
        min_size: Taille minimale en octets (filtre).
        color: Active les couleurs ANSI.
        sort_by: ``"size"`` (défaut) ou ``"name"``.
        ascending: Tri croissant si True (défaut : décroissant).
    """
    files = [f for f in _collect_files(root) if f.size >= min_size]

    if sort_by == "name":
        files.sort(key=lambda f: f.name.lower(), reverse=not ascending)
    else:
        files.sort(key=lambda f: f.size, reverse=not ascending)

    if top_n > 0:
        files = files[:top_n]

    if not files:
        print("Aucun fichier à afficher.")
        return

    total = root.total_size
    print()
    header = f"{'#':>4}  {'Taille':>10}  {'Pct.':>6}  {'Barre':<10}  {'Chemin'}"
    print(paint(header, "bold", color))
    print("-" * (4 + 2 + 10 + 2 + 6 + 2 + 10 + 2 + 60))

    for rank, file_info in enumerate(files, 1):
        size_str = format_size(file_info.size).rjust(10)
        pct_str = format_percent(file_info.size, total).rjust(6)
        bar_str = make_bar(_safe_ratio(file_info.size, total)).ljust(10)
        print(
            f"{rank:>4}  {paint(size_str, 'yellow', color)}  "
            f"{paint(pct_str, 'cyan', color)}  "
            f"{paint(bar_str, 'green', color)}  "
            f"{file_info.path}"
        )
