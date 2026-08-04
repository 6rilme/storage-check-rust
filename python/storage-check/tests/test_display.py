"""Tests unitaires pour l'affichage."""

from __future__ import annotations

from pathlib import Path

from storage_check.display import (
    display_folder_tree,
    display_top_files,
    format_percent,
    format_size,
    make_bar,
    paint,
)
from storage_check.scanner import FileInfo, FolderNode


def _make_tree_node() -> FolderNode:
    """Construit un noeud racine avec 3 fichiers et 1 sous-dossier."""
    root = FolderNode(path=Path("/root"), total_size=600)
    root.files = [
        FileInfo(Path("/root/a.txt"), 100),
        FileInfo(Path("/root/b.txt"), 50),
        FileInfo(Path("/root/c.txt"), 300),
    ]
    sub = FolderNode(path=Path("/root/sub"), total_size=150)
    root.folders = {"sub": sub}
    return root


def _child_lines(output: str) -> list[str]:
    """Extrait les lignes d'enfants (celles avec un préfixe d'arbre)."""
    return [line for line in output.splitlines() if "──" in line]


class TestFormatSize:
    """Tests pour format_size()."""

    def test_should_format_bytes(self) -> None:
        assert format_size(0) == "0.0 o"
        assert format_size(512) == "512.0 o"
        assert format_size(1023) == "1023.0 o"

    def test_should_format_kilobytes(self) -> None:
        assert format_size(1024) == "1.0 Ko"
        assert format_size(2048) == "2.0 Ko"
        assert format_size(1536) == "1.0 Ko"  # division entière

    def test_should_format_megabytes(self) -> None:
        assert format_size(1024 * 1024) == "1.0 Mo"
        assert format_size(5 * 1024 * 1024) == "5.0 Mo"

    def test_should_format_gigabytes(self) -> None:
        assert format_size(1024 * 1024 * 1024) == "1.0 Go"
        assert format_size(10 * 1024 * 1024 * 1024) == "10.0 Go"

    def test_should_format_terabytes(self) -> None:
        assert format_size(1024 * 1024 * 1024 * 1024) == "1.0 To"

    def test_should_format_with_zero_decimals(self) -> None:
        assert format_size(0, decimals=0) == "0 o"
        assert format_size(512, decimals=0) == "512 o"
        assert format_size(1024, decimals=0) == "1 Ko"
        assert format_size(5000, decimals=0) == "4 Ko"
        assert format_size(1024 * 1024, decimals=0) == "1 Mo"

    def test_should_format_with_two_decimals(self) -> None:
        assert format_size(512, decimals=2) == "512.00 o"
        assert format_size(1024, decimals=2) == "1.00 Ko"
        assert format_size(1024 * 1024, decimals=2) == "1.00 Mo"

    def test_should_default_to_one_decimal(self) -> None:
        assert format_size(512) == "512.0 o"
        assert format_size(1024) == "1.0 Ko"


class TestDisplayFolderTree:
    """Tests pour display_folder_tree() : tri et limite top_n."""

    def test_should_display_root_line(self, capsys) -> None:
        display_folder_tree(_make_tree_node(), depth=1, top_n=0)
        out = capsys.readouterr().out
        assert "root" in out
        assert "[D]" in out

    def test_should_sort_children_by_size_desc(self, capsys) -> None:
        display_folder_tree(_make_tree_node(), depth=1, top_n=0)
        out = capsys.readouterr().out

        lines = _child_lines(out)
        assert len(lines) == 4
        assert "c.txt" in lines[0]  # 300 octets
        assert "sub" in lines[1]    # 150 octets
        assert "a.txt" in lines[2]  # 100 octets
        assert "b.txt" in lines[3]  # 50 octets

    def test_should_limit_children_to_top_n(self, capsys) -> None:
        display_folder_tree(_make_tree_node(), depth=1, top_n=2)
        out = capsys.readouterr().out

        lines = _child_lines(out)
        assert len(lines) == 2
        assert "c.txt" in lines[0]
        assert "sub" in lines[1]

    def test_should_show_hidden_note_when_truncated(self, capsys) -> None:
        display_folder_tree(_make_tree_node(), depth=1, top_n=2)
        out = capsys.readouterr().out
        assert "2 entrée(s) masquée(s)" in out

    def test_should_not_limit_when_top_n_is_zero(self, capsys) -> None:
        display_folder_tree(_make_tree_node(), depth=1, top_n=0)
        out = capsys.readouterr().out
        assert len(_child_lines(out)) == 4

    def test_should_not_show_note_when_no_truncation(self, capsys) -> None:
        display_folder_tree(_make_tree_node(), depth=1, top_n=0)
        out = capsys.readouterr().out
        assert "masquée(s)" not in out

    def test_should_hide_files_when_folders_only(self, capsys) -> None:
        display_folder_tree(_make_tree_node(), depth=1, top_n=0, folders_only=True)
        out = capsys.readouterr().out
        assert "[F]" not in out
        assert "sub" in out
        assert "c.txt" not in out

    def test_should_filter_children_by_min_size(self, capsys) -> None:
        display_folder_tree(_make_tree_node(), depth=1, top_n=0, min_size=200)
        out = capsys.readouterr().out
        # c.txt (300) passe ; sub (150), a.txt (100), b.txt (50) masqués
        assert "c.txt" in out
        assert "sub" not in out
        assert "a.txt" not in out
        assert "b.txt" not in out


class TestFormatPercent:
    """Tests pour format_percent()."""

    def test_should_compute_basic_percentage(self) -> None:
        assert format_percent(300, 600) == "50.0%"

    def test_should_compute_full_percentage(self) -> None:
        assert format_percent(600, 600) == "100.0%"

    def test_should_return_zero_for_null_part(self) -> None:
        assert format_percent(0, 600) == "0.0%"

    def test_should_avoid_division_by_zero(self) -> None:
        assert format_percent(100, 0) == "0.0%"

    def test_should_respect_decimals(self) -> None:
        assert format_percent(150, 600, decimals=2) == "25.00%"

    def test_should_sum_child_percentages_to_100(self) -> None:
        node = _make_tree_node()
        sizes = [c.size for c in node.files]
        sizes += [c.total_size for c in node.folders.values()]
        total = sum(float(format_percent(s, node.total_size).rstrip("%")) for s in sizes)
        assert abs(total - 100.0) < 0.5


class TestMakeBar:
    """Tests pour make_bar()."""

    def test_should_fill_full_bar(self) -> None:
        assert make_bar(1.0) == "█" * 10

    def test_should_empty_bar(self) -> None:
        assert make_bar(0.0) == "░" * 10

    def test_should_fill_half_bar(self) -> None:
        assert make_bar(0.5) == "█████░░░░░"

    def test_should_clamp_negative_ratio(self) -> None:
        assert make_bar(-0.5) == "░" * 10

    def test_should_clamp_ratio_above_one(self) -> None:
        assert make_bar(1.5) == "█" * 10

    def test_should_respect_custom_width(self) -> None:
        assert make_bar(0.5, width=5) == "██░░░"


class TestPaint:
    """Tests pour paint() : couleurs ANSI activables/désactivables."""

    def test_should_return_plain_text_when_disabled(self) -> None:
        assert paint("abc", "red", False) == "abc"

    def test_should_wrap_in_ansi_when_enabled(self) -> None:
        assert paint("abc", "red", True) == "\033[31mabc\033[0m"

    def test_should_return_plain_text_for_none_color(self) -> None:
        assert paint("abc", None, True) == "abc"


class TestDisplayTreeIndicators:
    """Tests des indicateurs d'arbre : pourcentage, barre, tri, couleurs."""

    def test_should_show_percentage_and_bar(self, capsys) -> None:
        display_folder_tree(_make_tree_node(), depth=1, top_n=0)
        out = capsys.readouterr().out
        assert "100.0%" in out  # racine 600/600
        assert "50.0%" in out   # c.txt 300/600
        assert "█" in out
        assert "░" in out

    def test_should_sort_children_by_name_desc(self, capsys) -> None:
        display_folder_tree(_make_tree_node(), depth=1, top_n=0, sort_by="name")
        out = capsys.readouterr().out
        lines = _child_lines(out)
        assert "sub" in lines[0]
        assert "c.txt" in lines[1]
        assert "b.txt" in lines[2]
        assert "a.txt" in lines[3]

    def test_should_sort_children_by_name_asc(self, capsys) -> None:
        display_folder_tree(
            _make_tree_node(), depth=1, top_n=0, sort_by="name", ascending=True
        )
        out = capsys.readouterr().out
        lines = _child_lines(out)
        assert "a.txt" in lines[0]
        assert "b.txt" in lines[1]
        assert "c.txt" in lines[2]
        assert "sub" in lines[3]

    def test_should_sort_children_by_size_asc(self, capsys) -> None:
        display_folder_tree(_make_tree_node(), depth=1, top_n=0, ascending=True)
        out = capsys.readouterr().out
        lines = _child_lines(out)
        assert "b.txt" in lines[0]  # 50
        assert "a.txt" in lines[1]  # 100
        assert "sub" in lines[2]    # 150
        assert "c.txt" in lines[3]  # 300

    def test_should_emit_no_ansi_when_color_disabled(self, capsys) -> None:
        display_folder_tree(_make_tree_node(), depth=1, top_n=0, color=False)
        out = capsys.readouterr().out
        assert "\033[" not in out

    def test_should_emit_ansi_when_color_enabled(self, capsys) -> None:
        display_folder_tree(_make_tree_node(), depth=1, top_n=0, color=True)
        out = capsys.readouterr().out
        assert "\033[" in out


def _make_deep_tree() -> FolderNode:
    """Arbre avec des fichiers à plusieurs profondeurs."""
    root = FolderNode(path=Path("/root"), total_size=900)
    root.files = [FileInfo(Path("/root/small.txt"), 100)]
    sub = FolderNode(path=Path("/root/sub"), total_size=800)
    sub.files = [
        FileInfo(Path("/root/sub/big.bin"), 500),
        FileInfo(Path("/root/sub/mid.txt"), 200),
        FileInfo(Path("/root/sub/tiny.txt"), 100),
    ]
    root.folders = {"sub": sub}
    return root


class TestDisplayTopFiles:
    """Tests pour display_top_files()."""

    def test_should_list_files_across_depths(self, capsys) -> None:
        display_top_files(_make_deep_tree(), top_n=10)
        out = capsys.readouterr().out
        assert "big.bin" in out
        assert "mid.txt" in out
        assert "small.txt" in out
        assert "tiny.txt" in out

    def test_should_order_by_size_desc(self, capsys) -> None:
        display_top_files(_make_deep_tree(), top_n=10)
        out = capsys.readouterr().out
        assert out.index("big.bin") < out.index("mid.txt")
        assert out.index("mid.txt") < out.index("small.txt")

    def test_should_limit_to_top_n(self, capsys) -> None:
        display_top_files(_make_deep_tree(), top_n=2)
        out = capsys.readouterr().out
        assert "big.bin" in out
        assert "mid.txt" in out
        assert "small.txt" not in out

    def test_should_filter_by_min_size(self, capsys) -> None:
        display_top_files(_make_deep_tree(), top_n=10, min_size=200)
        out = capsys.readouterr().out
        assert "big.bin" in out
        assert "mid.txt" in out
        assert "small.txt" not in out
        assert "tiny.txt" not in out

    def test_should_sort_by_name_asc(self, capsys) -> None:
        display_top_files(
            _make_deep_tree(), top_n=10, sort_by="name", ascending=True
        )
        out = capsys.readouterr().out
        assert (
            out.index("big.bin")
            < out.index("mid.txt")
            < out.index("small.txt")
            < out.index("tiny.txt")
        )

    def test_should_show_message_when_no_files(self, capsys) -> None:
        empty = FolderNode(path=Path("/e"), total_size=0)
        display_top_files(empty, top_n=10)
        out = capsys.readouterr().out
        assert "Aucun fichier" in out

    def test_should_emit_no_ansi_when_color_disabled(self, capsys) -> None:
        display_top_files(_make_deep_tree(), top_n=10, color=False)
        out = capsys.readouterr().out
        assert "\033[" not in out
