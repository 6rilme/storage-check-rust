"""Tests pour le point d'entrée CLI."""

from __future__ import annotations

import os
from pathlib import Path

from storage_check._legacy import ScanEntry
from storage_check.cli import (
    _build_ignore_dirs,
    _configure_output_encoding,
    _parse_min_size,
    _resolve_color,
    _resolve_path,
    build_parser,
    main,
)
from storage_check.scanner import FileInfo, FolderNode


def _fake_root(path: Path) -> FolderNode:
    """Crée un FolderNode factice minimal (non vide) pour les tests."""
    return FolderNode(
        path=path,
        total_size=100,
        files=[FileInfo(path / "a.txt", 100)],
        folders={},
    )


class TestBuildParser:
    """Tests pour build_parser()."""

    def test_should_accept_path_argument(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--path", "C:\\"])
        assert args.path == Path("C:\\")

    def test_should_default_to_cwd(self) -> None:
        parser = build_parser()
        args = parser.parse_args([])
        assert args.path == Path.cwd()

    def test_should_accept_depth(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--depth", "3"])
        assert args.depth == 3

    def test_should_default_depth_to_one(self) -> None:
        parser = build_parser()
        args = parser.parse_args([])
        assert args.depth == 1

    def test_should_accept_drill(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--drill", "Users"])
        assert args.drill == "Users"

    def test_should_default_drill_to_none(self) -> None:
        parser = build_parser()
        args = parser.parse_args([])
        assert args.drill is None

    def test_should_accept_top(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--top", "50"])
        assert args.top == 50

    def test_should_accept_export_txt(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--export-txt", "report.txt"])
        assert args.export_txt == Path("report.txt")

    def test_should_accept_export_csv(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--export-csv", "report.csv"])
        assert args.export_csv == Path("report.csv")

    def test_should_accept_folders_only(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--folders-only"])
        assert args.folders_only is True

    def test_should_default_folders_only_to_false(self) -> None:
        parser = build_parser()
        args = parser.parse_args([])
        assert args.folders_only is False

    def test_should_accept_folders_only_shorthand(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["-f"])
        assert args.folders_only is True

    def test_should_accept_min_size(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--min-size", "10Mo"])
        assert args.min_size == "10Mo"

    def test_should_default_min_size_to_none(self) -> None:
        parser = build_parser()
        args = parser.parse_args([])
        assert args.min_size is None

    def test_should_accept_verbose(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--verbose"])
        assert args.verbose is True

    def test_should_default_verbose_to_false(self) -> None:
        parser = build_parser()
        args = parser.parse_args([])
        assert args.verbose is False

    def test_should_accept_top_files(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--top-files", "5"])
        assert args.top_files == 5

    def test_should_default_top_files_to_zero(self) -> None:
        parser = build_parser()
        args = parser.parse_args([])
        assert args.top_files == 0

    def test_should_accept_sort(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--sort", "name"])
        assert args.sort == "name"

    def test_should_default_sort_to_size(self) -> None:
        parser = build_parser()
        args = parser.parse_args([])
        assert args.sort == "size"

    def test_should_accept_asc(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--asc"])
        assert args.asc is True

    def test_should_default_asc_to_false(self) -> None:
        parser = build_parser()
        args = parser.parse_args([])
        assert args.asc is False

    def test_should_accept_color(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--color", "always"])
        assert args.color == "always"

    def test_should_default_color_to_auto(self) -> None:
        parser = build_parser()
        args = parser.parse_args([])
        assert args.color == "auto"

    def test_should_accept_no_color_alias(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--no-color"])
        assert args.color == "never"


class TestMainSingleScan:
    """Tests anti-régression : un seul parcours disque, même avec export."""

    def test_should_scan_once_when_exporting(
        self, monkeypatch, tmp_path: Path
    ) -> None:
        """L'export ne doit pas déclencher un second scan (pas de double scan)."""
        call_count = {"n": 0}

        def fake_scan(path: Path, **kwargs) -> FolderNode:
            call_count["n"] += 1
            return _fake_root(path)

        monkeypatch.setattr("storage_check.cli.scan_folder_tree", fake_scan)
        monkeypatch.setattr("storage_check.cli.flatten_tree", lambda r: [])
        monkeypatch.setattr("storage_check.cli.export_txt", lambda *a, **k: None)
        monkeypatch.setattr("storage_check.cli.export_csv", lambda *a, **k: None)

        rc = main(
            [
                "--path",
                str(tmp_path),
                "--export-txt",
                str(tmp_path / "out.txt"),
                "--export-csv",
                str(tmp_path / "out.csv"),
            ]
        )

        assert rc == 0
        assert call_count["n"] == 1

    def test_should_scan_full_depth_when_exporting(
        self, monkeypatch, tmp_path: Path
    ) -> None:
        """Avec export, le scan unique couvre toute la profondeur."""
        captured: dict = {}

        def fake_scan(path: Path, **kwargs) -> FolderNode:
            captured.update(kwargs)
            return _fake_root(path)

        monkeypatch.setattr("storage_check.cli.scan_folder_tree", fake_scan)
        monkeypatch.setattr("storage_check.cli.flatten_tree", lambda r: [])
        monkeypatch.setattr("storage_check.cli.export_txt", lambda *a, **k: None)

        main(["--path", str(tmp_path), "--depth", "2", "--export-txt", "out.txt"])

        assert captured["scan_depth"] is None

    def test_should_scan_bounded_depth_without_export(
        self, monkeypatch, tmp_path: Path
    ) -> None:
        """Sans export, le scan reste borné par --depth (perf)."""
        captured: dict = {}

        def fake_scan(path: Path, **kwargs) -> FolderNode:
            captured.update(kwargs)
            return _fake_root(path)

        monkeypatch.setattr("storage_check.cli.scan_folder_tree", fake_scan)

        main(["--path", str(tmp_path), "--depth", "3"])

        assert captured["scan_depth"] == 3

    def test_should_share_tree_between_txt_and_csv_exports(
        self, monkeypatch, tmp_path: Path
    ) -> None:
        """TXT et CSV reçoivent les mêmes entrées (arbre aplati partagé)."""
        received: dict = {}

        def fake_scan(path: Path, **kwargs) -> FolderNode:
            return _fake_root(path)

        def fake_export_txt(entries, out, **kwargs) -> None:
            received["txt"] = entries

        def fake_export_csv(entries, out, **kwargs) -> None:
            received["csv"] = entries

        shared_entries = [ScanEntry(Path("/x"), 10, is_dir=True)]

        monkeypatch.setattr("storage_check.cli.scan_folder_tree", fake_scan)
        monkeypatch.setattr(
            "storage_check.cli.flatten_tree", lambda r: shared_entries
        )
        monkeypatch.setattr("storage_check.cli.export_txt", fake_export_txt)
        monkeypatch.setattr("storage_check.cli.export_csv", fake_export_csv)

        rc = main(
            [
                "--path",
                str(tmp_path),
                "--export-txt",
                "out.txt",
                "--export-csv",
                "out.csv",
            ]
        )

        assert rc == 0
        assert received["txt"] is shared_entries
        assert received["csv"] is shared_entries

    def test_should_scan_full_depth_when_top_files(
        self, monkeypatch, tmp_path: Path
    ) -> None:
        """Avec --top-files, le scan unique couvre toute la profondeur."""
        captured: dict = {}

        def fake_scan(path: Path, **kwargs) -> FolderNode:
            captured.update(kwargs)
            return _fake_root(path)

        monkeypatch.setattr("storage_check.cli.scan_folder_tree", fake_scan)
        monkeypatch.setattr(
            "storage_check.cli.display_top_files", lambda *a, **k: None
        )

        main(["--path", str(tmp_path), "--top-files", "5"])

        assert captured["scan_depth"] is None

    def test_should_not_rescan_for_top_files(
        self, monkeypatch, tmp_path: Path
    ) -> None:
        """--top-files ne déclenche pas de second scan (arbre réutilisé)."""
        call_count = {"n": 0}

        def fake_scan(path: Path, **kwargs) -> FolderNode:
            call_count["n"] += 1
            return _fake_root(path)

        monkeypatch.setattr("storage_check.cli.scan_folder_tree", fake_scan)
        monkeypatch.setattr(
            "storage_check.cli.display_top_files", lambda *a, **k: None
        )

        rc = main(["--path", str(tmp_path), "--top-files", "3"])

        assert rc == 0
        assert call_count["n"] == 1


class TestMainDrill:
    """Tests du drill : re-scan ciblé si la cible est hors de la profondeur."""

    def test_should_not_rescan_when_drill_in_tree(
        self, monkeypatch, tmp_path: Path, capsys
    ) -> None:
        """Cible déjà explorée dans l'arbre → pas de re-scan."""
        calls = {"n": 0}

        def fake_scan(path: Path, **kwargs) -> FolderNode:
            calls["n"] += 1
            users = FolderNode(
                path=tmp_path / "Users", total_size=50, explored=True
            )
            return FolderNode(
                path=path, total_size=50, files=[], folders={"Users": users}
            )

        monkeypatch.setattr("storage_check.cli.scan_folder_tree", fake_scan)

        rc = main(["--path", str(tmp_path), "--depth", "1", "--drill", "Users"])

        out = capsys.readouterr().out
        assert rc == 0
        assert calls["n"] == 1
        assert "Zoom sur" in out

    def test_should_rescan_when_drill_not_in_tree(
        self, monkeypatch, tmp_path: Path, capsys
    ) -> None:
        """Cible absente de l'arbre (hors profondeur) → re-scan ciblé."""
        calls = {"n": 0}

        def fake_scan(path: Path, **kwargs) -> FolderNode:
            calls["n"] += 1
            if calls["n"] == 1:
                return FolderNode(
                    path=path,
                    total_size=10,
                    files=[FileInfo(path / "f.txt", 10)],
                )
            return FolderNode(
                path=path,
                total_size=500,
                files=[FileInfo(path / "deep.bin", 500)],
            )

        monkeypatch.setattr("storage_check.cli.scan_folder_tree", fake_scan)

        target = tmp_path / "deep"
        target.mkdir()
        (target / "deep.bin").write_text("x" * 500)

        rc = main(["--path", str(tmp_path), "--depth", "1", "--drill", "deep"])

        out = capsys.readouterr().out
        assert rc == 0
        assert calls["n"] == 2
        assert "Zoom sur" in out
        assert "re-scan" in out

    def test_should_rescan_when_drill_target_unexplored(
        self, monkeypatch, tmp_path: Path
    ) -> None:
        """Noeud présent dans l'arbre mais non exploré → re-scan ciblé."""
        calls = {"n": 0}

        def fake_scan(path: Path, **kwargs) -> FolderNode:
            calls["n"] += 1
            if calls["n"] == 1:
                child = FolderNode(
                    path=tmp_path / "Users", total_size=0, explored=False
                )
                return FolderNode(path=path, total_size=0, folders={"Users": child})
            return FolderNode(
                path=path, total_size=42, files=[FileInfo(path / "x.bin", 42)]
            )

        monkeypatch.setattr("storage_check.cli.scan_folder_tree", fake_scan)

        users = tmp_path / "Users"
        users.mkdir()

        rc = main(["--path", str(tmp_path), "--depth", "1", "--drill", "Users"])

        assert rc == 0
        assert calls["n"] == 2

    def test_should_fail_cleanly_when_drill_missing(
        self, monkeypatch, tmp_path: Path, capsys
    ) -> None:
        """Cible inexistante → erreur propre, code retour 1, pas de re-scan."""
        calls = {"n": 0}

        def fake_scan(path: Path, **kwargs) -> FolderNode:
            calls["n"] += 1
            return FolderNode(
                path=path, total_size=10, files=[FileInfo(path / "f.txt", 10)]
            )

        monkeypatch.setattr("storage_check.cli.scan_folder_tree", fake_scan)

        rc = main(["--path", str(tmp_path), "--depth", "1", "--drill", "ghost"])

        err = capsys.readouterr().err
        assert rc == 1
        assert "introuvable" in err
        assert calls["n"] == 1


def _create_scan_tree(tmp_path: Path) -> None:
    """Crée une petite arborescence pour les tests end-to-end réels."""
    (tmp_path / "root.txt").write_text("a" * 100)
    (tmp_path / "big.bin").write_text("b" * 5000)
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "deep.txt").write_text("c" * 300)


class TestMainEndToEnd:
    """Tests end-to-end de main() avec un vrai scan (capsys + tmp_path)."""

    def test_should_scan_and_display_tree(
        self, tmp_path: Path, capsys
    ) -> None:
        _create_scan_tree(tmp_path)
        rc = main(["--path", str(tmp_path), "--depth", "1"])
        out = capsys.readouterr().out
        assert rc == 0
        assert "Total scanné" in out
        assert "big.bin" in out
        assert "root.txt" in out
        assert "[D]" in out

    def test_should_hide_files_with_folders_only(
        self, tmp_path: Path, capsys
    ) -> None:
        _create_scan_tree(tmp_path)
        rc = main(["--path", str(tmp_path), "--depth", "1", "--folders-only"])
        out = capsys.readouterr().out
        assert rc == 0
        assert "[F]" not in out
        assert "sub" in out

    def test_should_filter_with_min_size(
        self, tmp_path: Path, capsys
    ) -> None:
        _create_scan_tree(tmp_path)
        rc = main(["--path", str(tmp_path), "--depth", "1", "--min-size", "1Ko"])
        out = capsys.readouterr().out
        assert rc == 0
        assert "big.bin" in out        # 5000 o ≥ 1Ko
        assert "root.txt" not in out   # 100 o < 1Ko
        assert "sub" not in out        # 300 o < 1Ko

    def test_should_show_percentage_and_bar(self, tmp_path: Path, capsys) -> None:
        _create_scan_tree(tmp_path)
        rc = main(["--path", str(tmp_path), "--depth", "1"])
        out = capsys.readouterr().out
        assert rc == 0
        assert "Pct." in out
        assert "%" in out
        assert "█" in out

    def test_should_produce_no_ansi_with_no_color(
        self, tmp_path: Path, capsys
    ) -> None:
        _create_scan_tree(tmp_path)
        rc = main(["--path", str(tmp_path), "--depth", "1", "--no-color"])
        out = capsys.readouterr().out
        assert rc == 0
        assert "\033[" not in out

    def test_should_display_top_files(self, tmp_path: Path, capsys) -> None:
        _create_scan_tree(tmp_path)
        rc = main(
            [
                "--path",
                str(tmp_path),
                "--depth",
                "0",
                "--top-files",
                "2",
                "--no-color",
            ]
        )
        out = capsys.readouterr().out
        assert rc == 0
        assert "big.bin" in out    # 5000 o
        assert "deep.txt" in out   # 300 o
        assert "root.txt" not in out  # 100 o — hors top 2

    def test_should_sort_tree_by_name_asc(self, tmp_path: Path, capsys) -> None:
        _create_scan_tree(tmp_path)
        rc = main(
            ["--path", str(tmp_path), "--depth", "1", "--sort", "name", "--asc"]
        )
        out = capsys.readouterr().out
        assert rc == 0
        # par nom : big.bin < root.txt < sub
        assert out.index("big.bin") < out.index("root.txt") < out.index("sub")

    def test_should_limit_display_with_top(
        self, tmp_path: Path, capsys
    ) -> None:
        _create_scan_tree(tmp_path)
        rc = main(["--path", str(tmp_path), "--depth", "1", "--top", "1"])
        out = capsys.readouterr().out
        assert rc == 0
        assert "big.bin" in out
        assert "2 entrée(s) masquée(s)" in out

    def test_should_export_txt(self, tmp_path: Path, capsys) -> None:
        _create_scan_tree(tmp_path)
        out_txt = tmp_path / "out.txt"
        rc = main(["--path", str(tmp_path), "--export-txt", str(out_txt)])
        capsys.readouterr()
        assert rc == 0
        assert out_txt.exists()
        assert "big.bin" in out_txt.read_text(encoding="utf-8")

    def test_should_export_csv(self, tmp_path: Path, capsys) -> None:
        _create_scan_tree(tmp_path)
        out_csv = tmp_path / "out.csv"
        rc = main(["--path", str(tmp_path), "--export-csv", str(out_csv)])
        capsys.readouterr()
        assert rc == 0
        assert out_csv.exists()
        content = out_csv.read_text(encoding="utf-8")
        assert "path,size,type" in content
        assert "big.bin" in content

    def test_should_fail_when_path_missing(
        self, tmp_path: Path, capsys
    ) -> None:
        rc = main(["--path", str(tmp_path / "nope")])
        err = capsys.readouterr().err
        assert rc == 1
        assert "n'existe pas" in err

    def test_should_fail_when_path_is_file(
        self, tmp_path: Path, capsys
    ) -> None:
        f = tmp_path / "afile.txt"
        f.write_text("x")
        rc = main(["--path", str(f)])
        err = capsys.readouterr().err
        assert rc == 1
        assert "n'est pas un dossier" in err


class TestMainVerbose:
    """Tests du mode --verbose : signalement des entrées inaccessibles."""

    def test_should_report_permission_errors_with_verbose(
        self, monkeypatch, tmp_path: Path, capsys
    ) -> None:
        """Avec --verbose, les dossiers inaccessibles sont signalés sur stderr."""
        locked = tmp_path / "locked"
        locked.mkdir()
        (tmp_path / "ok.txt").write_text("x" * 10)

        original_scandir = os.scandir

        def fake_scandir(path):
            if Path(path) == locked:
                raise PermissionError(13, "Permission refusée")
            return original_scandir(path)

        monkeypatch.setattr("storage_check.scanner.os.scandir", fake_scandir)

        rc = main(["--path", str(tmp_path), "--verbose"])

        err = capsys.readouterr().err
        assert rc == 0
        assert "Accès refusé" in err
        assert "locked" in err
        assert "inaccessible" in err  # bilan en fin de scan

    def test_should_be_silent_without_verbose(
        self, monkeypatch, tmp_path: Path, capsys
    ) -> None:
        """Sans --verbose, les erreurs d'accès restent silencieuses."""
        locked = tmp_path / "locked"
        locked.mkdir()
        (tmp_path / "ok.txt").write_text("x" * 10)

        original_scandir = os.scandir

        def fake_scandir(path):
            if Path(path) == locked:
                raise PermissionError(13, "Permission refusée")
            return original_scandir(path)

        monkeypatch.setattr("storage_check.scanner.os.scandir", fake_scandir)

        rc = main(["--path", str(tmp_path)])

        err = capsys.readouterr().err
        assert rc == 0
        assert "Accès refusé" not in err
        assert "inaccessible" not in err


class TestOutputEncoding:
    """Tests pour _configure_output_encoding()."""

    def test_should_reconfigure_stdout_and_stderr_to_utf8(
        self, monkeypatch
    ) -> None:
        calls: list[dict] = []

        class FakeStream:
            def reconfigure(self, **kwargs) -> None:
                calls.append(kwargs)

        monkeypatch.setattr("storage_check.cli.sys.stdout", FakeStream())
        monkeypatch.setattr("storage_check.cli.sys.stderr", FakeStream())

        _configure_output_encoding()

        assert len(calls) == 2
        assert all(c.get("encoding") == "utf-8" for c in calls)

    def test_should_ignore_streams_without_reconfigure(
        self, monkeypatch
    ) -> None:
        class PlainStream:
            pass

        monkeypatch.setattr("storage_check.cli.sys.stdout", PlainStream())
        monkeypatch.setattr("storage_check.cli.sys.stderr", PlainStream())

        # Ne doit pas lever d'exception
        _configure_output_encoding()


class TestResolveColor:
    """Tests pour _resolve_color()."""

    def test_should_force_colors_always(self) -> None:
        assert _resolve_color("always") is True

    def test_should_force_no_colors_never(self) -> None:
        assert _resolve_color("never") is False

    def test_should_enable_colors_on_tty(self, monkeypatch) -> None:
        class FakeTTY:
            def isatty(self) -> bool:
                return True

        monkeypatch.setattr("storage_check.cli.sys.stdout", FakeTTY())
        assert _resolve_color("auto") is True

    def test_should_disable_colors_without_tty(self, monkeypatch) -> None:
        class FakeNoTTY:
            def isatty(self) -> bool:
                return False

        monkeypatch.setattr("storage_check.cli.sys.stdout", FakeNoTTY())
        assert _resolve_color("auto") is False


class TestExtractedFunctions:
    """Tests unitaires des fonctions métier extraites de main()."""

    def test_should_resolve_valid_path(self, tmp_path: Path) -> None:
        path, err = _resolve_path(tmp_path)
        assert err is None
        assert path == tmp_path.resolve()

    def test_should_reject_missing_path(self, tmp_path: Path, capsys) -> None:
        path, err = _resolve_path(tmp_path / "nope")
        assert err == 1
        assert "n'existe pas" in capsys.readouterr().err

    def test_should_reject_file_path(self, tmp_path: Path, capsys) -> None:
        f = tmp_path / "f.txt"
        f.write_text("x")
        path, err = _resolve_path(f)
        assert err == 1
        assert "n'est pas un dossier" in capsys.readouterr().err

    def test_should_build_ignore_dirs_from_defaults(self) -> None:
        ignore = _build_ignore_dirs(None)
        assert ".git" in ignore
        assert "__pycache__" in ignore
        assert ".vibecoding" in ignore

    def test_should_add_extra_ignore_dirs(self) -> None:
        ignore = _build_ignore_dirs(["cache", "tmp"])
        assert "cache" in ignore
        assert "tmp" in ignore
        assert ".git" in ignore

    def test_should_parse_valid_min_size(self) -> None:
        min_size, err = _parse_min_size("10Mo")
        assert err is None
        assert min_size == 10 * 1024 * 1024

    def test_should_reject_invalid_min_size(self, capsys) -> None:
        size, err = _parse_min_size("abc")
        assert err == 1
        assert size == 0
        assert "Erreur" in capsys.readouterr().err

    def test_should_parse_none_min_size(self) -> None:
        size, err = _parse_min_size(None)
        assert err is None
        assert size == 0


class TestNewScanOptionsParser:
    """Tests du parser pour les options de scan (future_9)."""

    def test_should_accept_workers(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--workers", "8"])
        assert args.workers == 8

    def test_should_default_workers_to_none(self) -> None:
        parser = build_parser()
        args = parser.parse_args([])
        assert args.workers is None

    def test_should_accept_no_hardlink_dedup(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--no-hardlink-dedup"])
        assert args.hardlink_dedup is False

    def test_should_default_hardlink_dedup_to_true(self) -> None:
        parser = build_parser()
        args = parser.parse_args([])
        assert args.hardlink_dedup is True

    def test_should_accept_follow_links(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--follow-links"])
        assert args.follow_links is True

    def test_should_default_follow_links_to_false(self) -> None:
        parser = build_parser()
        args = parser.parse_args([])
        assert args.follow_links is False

    def test_should_accept_disk_usage(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--disk-usage"])
        assert args.disk_usage is True

    def test_should_default_disk_usage_to_false(self) -> None:
        parser = build_parser()
        args = parser.parse_args([])
        assert args.disk_usage is False


class TestMainScanOptionsForwarding:
    """Les options de scan sont bien transmises à scan_folder_tree."""

    def test_should_forward_all_scan_options(
        self, monkeypatch, tmp_path: Path
    ) -> None:
        captured: dict = {}

        def fake_scan(path: Path, **kwargs) -> FolderNode:
            captured.update(kwargs)
            return _fake_root(path)

        monkeypatch.setattr("storage_check.cli.scan_folder_tree", fake_scan)

        rc = main(
            [
                "--path",
                str(tmp_path),
                "--workers",
                "6",
                "--no-hardlink-dedup",
                "--follow-links",
                "--disk-usage",
            ]
        )

        assert rc == 0
        assert captured["workers"] == 6
        assert captured["hardlink_dedup"] is False
        assert captured["follow_links"] is True
        assert captured["disk_usage"] is True

    def test_should_forward_defaults_without_options(
        self, monkeypatch, tmp_path: Path
    ) -> None:
        captured: dict = {}

        def fake_scan(path: Path, **kwargs) -> FolderNode:
            captured.update(kwargs)
            return _fake_root(path)

        monkeypatch.setattr("storage_check.cli.scan_folder_tree", fake_scan)

        rc = main(["--path", str(tmp_path)])

        assert rc == 0
        assert captured["workers"] is None
        assert captured["hardlink_dedup"] is True
        assert captured["follow_links"] is False
        assert captured["disk_usage"] is False


class TestMainEndToEndFollowLinks:
    """End-to-end : le CLI suit les symlinks sans boucle infinie."""

    def test_should_scan_follow_links_without_loop(
        self, tmp_path: Path, capsys
    ) -> None:
        # probe : symlinks supportés ?
        try:
            probe = tmp_path / "_probe"
            probe.symlink_to(tmp_path / "_target")
            probe.unlink()
        except OSError:
            return  # on ne teste que si les symlinks sont supportés

        sub = tmp_path / "sub"
        sub.mkdir()
        (sub / "a.txt").write_text("x" * 100)
        (sub / "loop").symlink_to(sub, target_is_directory=True)

        rc = main(
            [
                "--path",
                str(tmp_path),
                "--depth",
                "0",
                "--follow-links",
                "--no-color",
            ]
        )
        out = capsys.readouterr().out

        assert rc == 0
        assert "Total scanné" in out
        assert "100 o" in out or "100" in out
