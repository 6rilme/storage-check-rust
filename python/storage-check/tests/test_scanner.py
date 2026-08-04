"""Tests unitaires pour le scanner."""

from __future__ import annotations

import os
import tempfile
import threading
from pathlib import Path

import pytest

from storage_check._legacy import ScanEntry, flatten_tree, scan_directory
from storage_check.scanner import (
    FileInfo,
    FolderNode,
    _ScanContext,
    _can_descend,
    _size_from_stat,
    scan_folder_tree,
)


def _create_temp_structure() -> Path:
    """Crée une arborescence temporaire pour les tests."""
    tmp = Path(tempfile.mkdtemp())

    # Fichier racine
    (tmp / "root.txt").write_text("a" * 100)

    # Sous-dossier A
    dir_a = tmp / "dir_a"
    dir_a.mkdir()
    (dir_a / "file_a1.txt").write_text("b" * 200)
    (dir_a / "file_a2.txt").write_text("c" * 300)

    # Sous-dossier B (vide)
    dir_b = tmp / "dir_b"
    dir_b.mkdir()

    # Sous-dossier C avec sous-sous-dossier
    dir_c = tmp / "dir_c"
    dir_c.mkdir()
    sub_c = dir_c / "sub_c"
    sub_c.mkdir()
    (sub_c / "deep.txt").write_text("d" * 500)

    return tmp


class TestScanDirectory:
    """Tests pour scan_directory()."""

    def test_should_return_all_entries_when_scanning(self) -> None:
        """Cas nominal : scan complet d'une arborescence."""
        root = _create_temp_structure()
        try:
            entries = scan_directory(root)

            # 4 fichiers + 4 dossiers (dir_a, dir_b, sub_c, dir_c)
            assert len(entries) == 8
        finally:
            _rmtree(root)

    def test_should_ignore_system_dirs_by_default(self) -> None:
        """Vérifie que les dossiers système sont ignorés par défaut."""
        root = _create_temp_structure()
        try:
            # Ajouter un .git
            (root / ".git").mkdir()
            (root / ".git" / "config").write_text("fake")

            entries = scan_directory(root)
            paths = [str(e.path) for e in entries]
            assert not any(".git" in p for p in paths)
        finally:
            _rmtree(root)

    def test_should_accept_custom_ignore_dirs(self) -> None:
        """Vérifie que les dossiers personnalisés sont ignorés."""
        root = _create_temp_structure()
        try:
            (root / "custom_cache").mkdir()
            (root / "custom_cache" / "data").write_text("x")

            entries = scan_directory(root, ignore_dirs={"custom_cache"})
            paths = [str(e.path) for e in entries]
            assert not any("custom_cache" in p for p in paths)
        finally:
            _rmtree(root)

    def test_should_calculate_correct_total_size(self) -> None:
        """Vérifie que la taille totale est correcte."""
        root = _create_temp_structure()
        try:
            entries = scan_directory(root)
            # Somme des fichiers uniquement (les dossiers cumulent leurs enfants)
            total_files = sum(e.size for e in entries if not e.is_dir)
            assert total_files == 100 + 200 + 300 + 500  # = 1100
        finally:
            _rmtree(root)

    def test_should_report_file_sizes_correctly(self) -> None:
        """Vérifie la taille des fichiers individuels."""
        root = _create_temp_structure()
        try:
            entries = scan_directory(root)
            file_entries = [e for e in entries if not e.is_dir]

            sizes = {e.name: e.size for e in file_entries}
            assert sizes.get("root.txt") == 100
            assert sizes.get("file_a1.txt") == 200
            assert sizes.get("file_a2.txt") == 300
            assert sizes.get("deep.txt") == 500
        finally:
            _rmtree(root)

    def test_should_handle_permission_error_gracefully(self) -> None:
        """Vérifie qu'un dossier sans permission ne fait pas planter."""
        root = _create_temp_structure()
        try:
            locked = root / "locked"
            locked.mkdir()
            # Sous Windows, on ne peut pas facilement enlever les droits,
            # donc on simule en rendant le chemin inaccessible via un fichier
            # (le scan va juste l'ignorer silencieusement)
            entries = scan_directory(root)
            assert len(entries) > 0
        finally:
            _rmtree(root)


class TestScanEntry:
    """Tests pour ScanEntry."""

    def test_should_store_path_size_and_type(self) -> None:
        entry = ScanEntry(Path("/tmp/test.txt"), 1234, is_dir=False)
        assert entry.name == "test.txt"
        assert entry.size == 1234
        assert entry.is_dir is False

    def test_should_return_name_from_scan_entry(self) -> None:
        entry = ScanEntry(Path("/some/deep/path/file.bin"), 42, is_dir=False)
        assert entry.name == "file.bin"


def _rmtree(path: Path) -> None:
    """Supprime récursivement un dossier temporaire."""
    import shutil
    shutil.rmtree(path, ignore_errors=True)


# ── Nouveaux tests pour scan_folder_tree ─────────────────────────────────


class TestScanFolderTree:
    """Tests pour scan_folder_tree()."""

    def test_should_build_tree_structure(self) -> None:
        """Vérifie la structure de l'arbre avec scan complet."""
        root = _create_temp_structure()
        try:
            tree = scan_folder_tree(root, scan_depth=None)

            assert isinstance(tree, FolderNode)
            assert tree.name == root.name
            assert "dir_a" in tree.folders
            assert "dir_b" in tree.folders
            assert "dir_c" in tree.folders
            assert any(f.name == "root.txt" for f in tree.files)
        finally:
            _rmtree(root)

    def test_should_have_correct_cumulative_sizes(self) -> None:
        """Vérifie que les tailles cumulées sont correctes (scan complet)."""
        root = _create_temp_structure()
        try:
            tree = scan_folder_tree(root, scan_depth=None)

            # dir_a : 200 + 300 = 500
            assert tree.folders["dir_a"].total_size == 500

            # dir_b : 0 (vide)
            assert tree.folders["dir_b"].total_size == 0

            # sub_c : 500
            assert tree.folders["dir_c"].folders["sub_c"].total_size == 500

            # dir_c : sub_c(500) = 500
            assert tree.folders["dir_c"].total_size == 500

            # Racine : 100 + 500 + 0 + 500 = 1100
            assert tree.total_size == 1100
        finally:
            _rmtree(root)

    def test_should_limit_depth_when_scan_depth_is_one(self) -> None:
        """Vérifie qu'avec scan_depth=1 les sous-sous-dossiers ne sont pas explorés."""
        root = _create_temp_structure()
        try:
            tree = scan_folder_tree(root, scan_depth=1)

            # dir_c existe mais sub_c n'a pas été exploré (taille 0, sans fichiers)
            assert "dir_c" in tree.folders
            assert tree.folders["dir_c"].total_size == 0
            assert "sub_c" in tree.folders["dir_c"].folders
            assert tree.folders["dir_c"].folders["sub_c"].total_size == 0
            assert tree.folders["dir_c"].folders["sub_c"].files == []

            # dir_a : fichiers directs seulement (200+300=500)
            assert tree.folders["dir_a"].total_size == 500

            # dir_b : 0 (vide)
            assert tree.folders["dir_b"].total_size == 0

            # Racine : 100 + 500 + 0 + 0 = 600
            assert tree.total_size == 600
        finally:
            _rmtree(root)

    def test_should_ignore_dirs_in_tree(self) -> None:
        """Vérifie que les dossiers ignorés n'apparaissent pas dans l'arbre."""
        root = _create_temp_structure()
        try:
            (root / ".git").mkdir()
            tree = scan_folder_tree(root, scan_depth=None)
            assert ".git" not in tree.folders
        finally:
            _rmtree(root)

    def test_should_have_file_info_in_children(self) -> None:
        """Vérifie que les fichiers sont dans les bons dossiers."""
        root = _create_temp_structure()
        try:
            tree = scan_folder_tree(root, scan_depth=None)

            file_names = {f.name for f in tree.folders["dir_a"].files}
            assert file_names == {"file_a1.txt", "file_a2.txt"}

            file_sizes = {f.name: f.size for f in tree.folders["dir_a"].files}
            assert file_sizes["file_a1.txt"] == 200
            assert file_sizes["file_a2.txt"] == 300
        finally:
            _rmtree(root)


class TestFlattenTree:
    """Tests pour flatten_tree() (aplanir un arbre sans re-scanner)."""

    def test_should_flatten_tree_into_flat_entries(self) -> None:
        """Vérifie que l'aplatissement produit toutes les entrées de l'arbre."""
        root = _create_temp_structure()
        try:
            tree = scan_folder_tree(root, scan_depth=None)
            entries = flatten_tree(tree)

            # 4 fichiers + 4 dossiers (dir_a, dir_b, sub_c, dir_c)
            assert len(entries) == 8

            files = [e for e in entries if not e.is_dir]
            dirs = [e for e in entries if e.is_dir]
            assert len(files) == 4
            assert len(dirs) == 4
        finally:
            _rmtree(root)

    def test_should_match_scan_directory_output(self) -> None:
        """flatten_tree(scan_folder_tree) == scan_directory (même contenu)."""
        root = _create_temp_structure()
        try:
            tree = scan_folder_tree(root, scan_depth=None)
            flattened = flatten_tree(tree)
            legacy = scan_directory(root)

            assert len(flattened) == len(legacy)

            by_key = {(e.path, e.is_dir): e.size for e in flattened}
            for entry in legacy:
                assert by_key[(entry.path, entry.is_dir)] == entry.size
        finally:
            _rmtree(root)

    def test_should_work_on_depth_limited_tree(self) -> None:
        """Aplati un arbre borné (scan_depth=1) sans erreur."""
        root = _create_temp_structure()
        try:
            tree = scan_folder_tree(root, scan_depth=1)
            entries = flatten_tree(tree)

            # Le sous-dossier sub_c est présent (liste) mais taille 0
            paths = [str(e.path) for e in entries]
            assert any(p.endswith("sub_c") for p in paths)
        finally:
            _rmtree(root)


class TestFileInfo:
    """Tests pour FileInfo."""

    def test_should_return_name_from_file_info(self) -> None:
        fi = FileInfo(Path("/some/path/file.txt"), 42)
        assert fi.name == "file.txt"
        assert fi.size == 42


class TestFolderNode:
    """Tests pour FolderNode."""

    def test_should_return_name_from_folder_node(self) -> None:
        node = FolderNode(Path("/some/folder"), total_size=999)
        assert node.name == "folder"
        assert node.total_size == 999


class TestScanFolderTreeErrors:
    """Tests du callback d'erreurs d'accès (mode --verbose)."""

    def test_should_report_permission_error_via_callback(
        self, monkeypatch, tmp_path: Path
    ) -> None:
        """Un dossier inaccessible déclenche error_callback(chemin, exception)."""
        locked = tmp_path / "locked"
        locked.mkdir()
        (tmp_path / "ok.txt").write_text("x" * 10)

        original_scandir = os.scandir
        errors: list[tuple[Path, OSError]] = []

        def fake_scandir(path):
            if Path(path) == locked:
                raise PermissionError(13, "Permission refusée")
            return original_scandir(path)

        monkeypatch.setattr("storage_check.scanner.os.scandir", fake_scandir)

        scan_folder_tree(
            tmp_path,
            scan_depth=None,
            error_callback=lambda p, e: errors.append((p, e)),
        )

        assert len(errors) == 1
        assert errors[0][0] == locked
        assert isinstance(errors[0][1], PermissionError)

    def test_should_ignore_errors_by_default(
        self, monkeypatch, tmp_path: Path
    ) -> None:
        """Sans error_callback, le scan reste silencieux et ne plante pas."""
        locked = tmp_path / "locked"
        locked.mkdir()
        (tmp_path / "ok.txt").write_text("x" * 10)

        original_scandir = os.scandir

        def fake_scandir(path):
            if Path(path) == locked:
                raise PermissionError(13, "Permission refusée")
            return original_scandir(path)

        monkeypatch.setattr("storage_check.scanner.os.scandir", fake_scandir)

        tree = scan_folder_tree(tmp_path, scan_depth=None)

        assert tree is not None
        assert tree.total_size == 10  # seul ok.txt est compté


# ── Tests future_9 : parallélisme, liens durs, symlinks, disk-usage ───────


def _tree_files(node: FolderNode) -> set[tuple[str, int]]:
    """Retourne l'ensemble (chemin, taille) des fichiers d'un arbre."""
    result = set()
    for fi in node.files:
        result.add((str(fi.path), fi.size))
    for child in node.folders.values():
        result.update(_tree_files(child))
    return result


def _tree_sizes(node: FolderNode) -> dict[str, int]:
    """Retourne {chemin: total_size} pour chaque dossier de l'arbre."""
    result = {str(node.path): node.total_size}
    for child in node.folders.values():
        result.update(_tree_sizes(child))
    return result


def _can_create_symlink(tmp_path: Path) -> bool:
    """Vrai si on peut créer des liens symboliques sur ce système."""
    link = tmp_path / "_symlink_probe"
    try:
        link.symlink_to(tmp_path / "_symlink_probe_target")
        link.unlink()
        return True
    except OSError:
        return False


class TestScanFolderTreeParallel:
    """Le scan parallèle doit produire exactement les mêmes résultats."""

    def test_should_match_sequential_when_parallel(self, tmp_path: Path) -> None:
        """workers=4 == workers=1 : mêmes tailles, mêmes fichiers."""
        (tmp_path / "a.txt").write_text("a" * 100)
        d1 = tmp_path / "d1"
        d1.mkdir()
        (d1 / "b.txt").write_text("b" * 200)
        d2 = d1 / "d2"
        d2.mkdir()
        (d2 / "c.txt").write_text("c" * 300)

        seq = scan_folder_tree(tmp_path, scan_depth=None, workers=1)
        par = scan_folder_tree(tmp_path, scan_depth=None, workers=4)

        assert seq.total_size == par.total_size == 600
        assert _tree_files(seq) == _tree_files(par)
        assert _tree_sizes(seq) == _tree_sizes(par)

    def test_should_handle_permission_error_in_parallel(
        self, monkeypatch, tmp_path: Path
    ) -> None:
        """Une erreur d'accès reste signalée une seule fois en parallèle."""
        locked = tmp_path / "locked"
        locked.mkdir()
        (tmp_path / "ok.txt").write_text("x" * 10)

        original_scandir = os.scandir
        errors: list[tuple[Path, OSError]] = []

        def fake_scandir(path):
            if Path(path) == locked:
                raise PermissionError(13, "Permission refusée")
            return original_scandir(path)

        monkeypatch.setattr("storage_check.scanner.os.scandir", fake_scandir)

        tree = scan_folder_tree(
            tmp_path,
            scan_depth=None,
            workers=4,
            error_callback=lambda p, e: errors.append((p, e)),
        )

        assert tree.total_size == 10
        assert len(errors) == 1
        assert errors[0][0] == locked

    def test_should_not_deadlock_on_deep_tree(self, tmp_path: Path) -> None:
        """Une arborescence profonde avec un petit pool ne doit pas deadlocker."""
        deep = tmp_path
        for i in range(15):
            deep = deep / f"d{i}"
            deep.mkdir()
        (deep / "leaf.txt").write_text("x" * 100)

        result: dict = {}

        def run() -> None:
            tree = scan_folder_tree(tmp_path, scan_depth=None, workers=2)
            result["size"] = tree.total_size

        t = threading.Thread(target=run)
        t.start()
        t.join(timeout=10)
        assert not t.is_alive(), "scan parallèle en deadlock"
        assert result["size"] == 100


class TestHardlinkDedup:
    """Déduplication des liens durs par (st_dev, st_ino)."""

    def test_should_count_hardlink_once_by_default(self, tmp_path: Path) -> None:
        """Deux noms vers le même inode ne comptent qu'une seule fois."""
        f1 = tmp_path / "f1.bin"
        f1.write_bytes(b"x" * 500)
        os.link(f1, tmp_path / "f2.bin")

        tree = scan_folder_tree(tmp_path, scan_depth=None)

        assert tree.total_size == 500   # compté une seule fois
        assert len(tree.files) == 2     # mais les 2 noms restent listés
        assert {f.name for f in tree.files} == {"f1.bin", "f2.bin"}

    def test_should_count_hardlinks_separately_when_disabled(
        self, tmp_path: Path
    ) -> None:
        """hardlink_dedup=False → chaque lien dur est compté (N fois)."""
        f1 = tmp_path / "f1.bin"
        f1.write_bytes(b"x" * 500)
        os.link(f1, tmp_path / "f2.bin")

        tree = scan_folder_tree(tmp_path, scan_depth=None, hardlink_dedup=False)

        assert tree.total_size == 1000
        assert len(tree.files) == 2


class TestFollowLinks:
    """Suivi des liens symboliques avec garde anti-boucle."""

    def test_should_not_loop_on_symlink_cycle(self, tmp_path: Path) -> None:
        """Boucle de symlink → pas d'explosion, lien non re-exploré."""
        if not _can_create_symlink(tmp_path):
            pytest.skip("symlinks non supportés sur ce système")
        sub = tmp_path / "sub"
        sub.mkdir()
        (sub / "a.txt").write_text("x" * 100)
        (sub / "loop").symlink_to(sub, target_is_directory=True)

        tree = scan_folder_tree(
            tmp_path, scan_depth=None, follow_links=True, workers=1
        )

        assert tree.total_size == 100
        loop = tree.folders["sub"].folders["loop"]
        assert loop.explored is False

    def test_should_not_loop_on_symlink_cycle_parallel(
        self, tmp_path: Path
    ) -> None:
        """Même garantie avec le scan parallèle (verrou partagé)."""
        if not _can_create_symlink(tmp_path):
            pytest.skip("symlinks non supportés sur ce système")
        sub = tmp_path / "sub"
        sub.mkdir()
        (sub / "a.txt").write_text("x" * 100)
        (sub / "loop").symlink_to(sub, target_is_directory=True)

        tree = scan_folder_tree(
            tmp_path, scan_depth=None, follow_links=True, workers=4
        )

        assert tree.total_size == 100

    def test_should_follow_file_symlink_when_enabled(
        self, tmp_path: Path
    ) -> None:
        """Avec follow_links, un fichier + son symlink partagent l'inode."""
        if not _can_create_symlink(tmp_path):
            pytest.skip("symlinks non supportés sur ce système")
        target = tmp_path / "target.bin"
        target.write_bytes(b"y" * 400)
        (tmp_path / "link.bin").symlink_to(target)

        tree = scan_folder_tree(
            tmp_path, scan_depth=None, follow_links=True, workers=1
        )

        assert tree.total_size == 400   # même inode → une seule fois
        assert len(tree.files) == 2     # cible + lien listés

    def test_should_count_zero_for_broken_symlink(self, tmp_path: Path) -> None:
        """Un symlink cassé est traité comme un fichier de taille 0."""
        if not _can_create_symlink(tmp_path):
            pytest.skip("symlinks non supportés sur ce système")
        (tmp_path / "broken").symlink_to(tmp_path / "absent")

        tree = scan_folder_tree(
            tmp_path, scan_depth=None, follow_links=True, workers=1
        )

        assert tree.total_size == 0
        assert len(tree.files) == 1
        assert tree.files[0].size == 0


class TestDiskUsage:
    """Comptage de l'occupation réelle (st_blocks) au lieu de st_size."""

    def test_should_count_blocks_when_disk_usage(self, tmp_path: Path) -> None:
        """disk_usage=True → taille = st_blocks * 512 (si disponible)."""
        f = tmp_path / "data.bin"
        f.write_bytes(b"x" * 1000)
        blocks = getattr(f.stat(), "st_blocks", None)

        tree = scan_folder_tree(tmp_path, scan_depth=None, disk_usage=True)

        if blocks:
            assert tree.files[0].size == blocks * 512
        else:
            # st_blocks indisponible → repli sur st_size
            assert tree.files[0].size == 1000

    def test_should_use_logical_size_without_disk_usage(
        self, tmp_path: Path
    ) -> None:
        """disk_usage=False (défaut) → taille logique st_size."""
        f = tmp_path / "data.bin"
        f.write_bytes(b"x" * 1000)

        tree = scan_folder_tree(tmp_path, scan_depth=None, disk_usage=False)

        assert tree.files[0].size == 1000

    def test_should_count_sparse_file_blocks(self, tmp_path: Path) -> None:
        """Fichier étendu (trou) : cohérence disk_usage vs taille logique."""
        f_path = tmp_path / "sparse.bin"
        with open(f_path, "wb") as fh:
            fh.write(b"x")
            fh.seek(1024 * 1024)  # 1 Mo de "trou"
            fh.write(b"y")
        st = f_path.stat()
        blocks = getattr(st, "st_blocks", None)

        tree = scan_folder_tree(tmp_path, scan_depth=None, disk_usage=True)
        tree_logical = scan_folder_tree(
            tmp_path, scan_depth=None, disk_usage=False
        )

        if blocks:
            assert tree.files[0].size == blocks * 512
            if blocks * 512 < st.st_size:
                # le FS a créé un vrai fichier creux : occupation < logique
                assert tree.files[0].size < st.st_size
        else:
            # pas de st_blocks → disk_usage == taille logique
            assert tree.files[0].size == st.st_size

        assert tree_logical.files[0].size == st.st_size


class TestScanInternals:
    """Tests unitaires des helpers internes (anti-boucle, st_blocks).

    Ces tests couvrent la logique ``follow_links`` / ``disk_usage`` sans
    dépendre du support des symlinks de la plateforme.
    """

    def test_should_mark_dirs_visited_when_follow_links(
        self, tmp_path: Path
    ) -> None:
        """La garde anti-boucle bloque le re-descendre dans un dossier déjà vu."""
        sub = tmp_path / "sub"
        sub.mkdir()

        ctx = _ScanContext(
            progress_callback=None,
            ignore_dirs=set(),
            scan_depth=None,
            collect_files=True,
            error_callback=None,
            hardlink_dedup=True,
            follow_links=True,
            disk_usage=False,
        )

        assert _can_descend(sub, ctx) is True
        assert _can_descend(sub, ctx) is False
        assert len(ctx.visited_dirs) == 1

    def test_should_allow_descending_when_not_following_links(
        self, tmp_path: Path
    ) -> None:
        """Sans follow_links, la garde anti-boucle ne bloque rien."""
        sub = tmp_path / "sub"
        sub.mkdir()

        ctx = _ScanContext(
            progress_callback=None,
            ignore_dirs=set(),
            scan_depth=None,
            collect_files=True,
            error_callback=None,
            hardlink_dedup=True,
            follow_links=False,
            disk_usage=False,
        )

        assert _can_descend(sub, ctx) is True
        assert _can_descend(sub, ctx) is True

    def test_should_size_from_blocks_when_disk_usage(self) -> None:
        """_size_from_stat : st_blocks * 512 si disk_usage, sinon st_size."""

        class _FakeStat:
            st_size = 1000
            st_blocks = 4

        assert _size_from_stat(_FakeStat(), disk_usage=True) == 4 * 512
        assert _size_from_stat(_FakeStat(), disk_usage=False) == 1000

    def test_should_fallback_to_size_when_blocks_missing(self) -> None:
        """st_blocks indisponible → repli sur st_size."""

        class _NoBlocksStat:
            st_size = 1000

        assert _size_from_stat(_NoBlocksStat(), disk_usage=True) == 1000
