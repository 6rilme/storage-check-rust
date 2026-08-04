"""Tests unitaires pour l'export de rapport."""

from __future__ import annotations

import csv
import tempfile
from pathlib import Path

from storage_check._legacy import ScanEntry
from storage_check.report import export_csv, export_txt


def _sample_entries() -> list[ScanEntry]:
    return [
        ScanEntry(Path("/big/folder"), 5000, is_dir=True),
        ScanEntry(Path("/big/file.bin"), 3000, is_dir=False),
        ScanEntry(Path("/small/file.txt"), 100, is_dir=False),
    ]


class TestExportTxt:
    """Tests pour export_txt()."""

    def test_should_write_report_file(self) -> None:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as f:
            out = Path(f.name)

        try:
            entries = _sample_entries()
            export_txt(entries, out)

            content = out.read_text(encoding="utf-8")
            assert "Rapport storage-check" in content
            assert "4 Ko" in content  # 5000 o → 4 Ko
            assert "big" in content  # le dossier apparaît
            assert "small" in content
        finally:
            out.unlink(missing_ok=True)


class TestExportCsv:
    """Tests pour export_csv()."""

    def test_should_write_csv_file(self) -> None:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".csv", delete=False, encoding="utf-8"
        ) as f:
            out = Path(f.name)

        try:
            entries = _sample_entries()
            export_csv(entries, out)

            content = out.read_text(encoding="utf-8")
            assert content.startswith("path,size,type")
            # Le séparateur de chemin dépend du système (\ sur Windows, / sur Linux)
            assert "folder,5000,dir" in content
            assert "file.bin,3000,file" in content
        finally:
            out.unlink(missing_ok=True)


class TestExportTxtFoldersOnly:
    """Tests pour export_txt() avec folders_only."""

    def test_should_skip_files_when_folders_only_txt(self) -> None:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as f:
            out = Path(f.name)

        try:
            entries = _sample_entries()
            export_txt(entries, out, folders_only=True)

            content = out.read_text(encoding="utf-8")
            assert "4 Ko  [D]    " in content  # le dossier apparaît
            assert "file.bin" not in content  # fichier filtré
            assert "file.txt" not in content  # fichier filtré
        finally:
            out.unlink(missing_ok=True)


class TestExportCsvFoldersOnly:
    """Tests pour export_csv() avec folders_only."""

    def test_should_skip_files_when_folders_only_csv(self) -> None:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".csv", delete=False, encoding="utf-8"
        ) as f:
            out = Path(f.name)

        try:
            entries = _sample_entries()
            export_csv(entries, out, folders_only=True)

            content = out.read_text(encoding="utf-8")
            assert "folder,5000,dir" in content
            assert "file.bin" not in content  # fichier filtré
            assert "file.txt" not in content  # fichier filtré
        finally:
            out.unlink(missing_ok=True)


class TestExportTxtMinSize:
    """Tests pour export_txt() avec min_size."""

    def test_should_filter_small_entries_txt(self) -> None:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as f:
            out = Path(f.name)

        try:
            entries = _sample_entries()
            export_txt(entries, out, min_size=4000)

            content = out.read_text(encoding="utf-8")
            assert "4 Ko  [D]" in content  # 5000 >= 4000
            # 3000 < 4000 → ne devrait pas apparaître
            assert content.count("[D]") == 1
            assert content.count("[F]") == 0
        finally:
            out.unlink(missing_ok=True)


class TestExportCsvMinSize:
    """Tests pour export_csv() avec min_size."""

    def test_should_filter_small_entries_csv(self) -> None:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".csv", delete=False, encoding="utf-8"
        ) as f:
            out = Path(f.name)

        try:
            entries = _sample_entries()
            export_csv(entries, out, min_size=4000)

            content = out.read_text(encoding="utf-8")
            assert "folder,5000,dir" in content   # 5000 >= 4000
            assert "file.bin,3000,file" not in content  # 3000 < 4000
        finally:
            out.unlink(missing_ok=True)


class TestExportCsvEdgeCases:
    """Tests CSV avec des chemins contenant des caractères spéciaux."""

    def test_should_quote_path_with_comma(self) -> None:
        """Un chemin contenant une virgule doit être mis entre guillemets."""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".csv", delete=False, encoding="utf-8"
        ) as f:
            out = Path(f.name)

        try:
            entry = ScanEntry(Path('répertoire,un/vrai nom.csv'), 100, is_dir=False)
            export_csv([entry], out)

            content = out.read_text(encoding="utf-8")
            # str(Path) normalise le séparateur selon l'OS (\ sur Windows, / sur Linux)
            assert f'"{str(entry.path)}"' in content
        finally:
            out.unlink(missing_ok=True)

    def test_should_double_quote_inside_field(self) -> None:
        """Un guillemet dans le chemin doit être doublé (échappement CSV)."""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".csv", delete=False, encoding="utf-8"
        ) as f:
            out = Path(f.name)

        try:
            entry = ScanEntry(Path('répertoire,un/vrai"nom.csv'), 100, is_dir=False)
            export_csv([entry], out)

            content = out.read_text(encoding="utf-8")
            escaped = str(entry.path).replace('"', '""')
            assert f'"{escaped}"' in content
        finally:
            out.unlink(missing_ok=True)

    def test_should_roundtrip_with_csv_reader(self) -> None:
        """Le CSV relu via csv.reader ne perd aucun champ."""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".csv", delete=False, encoding="utf-8"
        ) as f:
            out = Path(f.name)

        try:
            tricky = Path('répertoire,un/vrai"nom.csv')
            entries = [
                ScanEntry(tricky, 100, is_dir=False),
                ScanEntry(Path("/big/folder"), 5000, is_dir=True),
                ScanEntry(Path("/big/file.bin"), 3000, is_dir=False),
            ]
            export_csv(entries, out)

            with open(out, "r", encoding="utf-8", newline="") as f:
                rows = list(csv.reader(f))

            assert rows[0] == ["path", "size", "type"]
            by_path = {row[0]: row for row in rows[1:]}
            assert by_path[str(tricky)] == [str(tricky), "100", "file"]
            assert by_path[str(Path("/big/folder"))] == [
                str(Path("/big/folder")),
                "5000",
                "dir",
            ]
            assert by_path[str(Path("/big/file.bin"))] == [
                str(Path("/big/file.bin")),
                "3000",
                "file",
            ]
        finally:
            out.unlink(missing_ok=True)
