"""Tests for bibliography-io based CLI record file handling."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import bibliography_io
import pandas as pd
import pytest

from bib_dedupe.cli import build_parser
from bib_dedupe.cli import CLIError
from bib_dedupe.cli import main
from bib_dedupe.cli import parse_colrev_origin
from bib_dedupe.cli import read_records
from bib_dedupe.cli import write_records


def _sample_records() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "ID": "record-1",
                "ENTRYTYPE": "article",
                "title": "A preserved title",
                "author": "Example, Ada",
                "colrev_origin": "source-a.bib/001; source-b.bib/002",
                "colrev_masterdata_provenance": (
                    "{'title': {'source': 'source-a.bib/001', 'note': 'checked'}}"
                ),
                "custom_metadata": "Keep this field",
            }
        ]
    ).set_index("ID", drop=False)


def test_csv_bibtex_round_trip_preserves_ids_metadata_and_origins(
    tmp_path: Path,
) -> None:
    input_path = tmp_path / "records.csv"
    bibtex_path = tmp_path / "merged.bib"
    output_csv_path = tmp_path / "merged.csv"
    _sample_records().to_csv(input_path, index=False)

    records_df = read_records(input_path)
    assert records_df.loc["record-1", "ID"] == "record-1"
    assert records_df.loc["record-1", "custom_metadata"] == "Keep this field"

    write_records(records_df, bibtex_path)
    raw_records = bibliography_io.load_raw(
        bibtex_path,
        list_fields={"colrev_origin"},
        mapping_fields={"colrev_masterdata_provenance"},
    )
    assert len(raw_records) == 1
    assert raw_records[0]["ID"] == "record-1"
    assert raw_records[0]["custom_metadata"] == "Keep this field"
    assert raw_records[0]["colrev_origin"] == [
        "source-a.bib/001",
        "source-b.bib/002",
    ]
    assert raw_records[0]["colrev_masterdata_provenance"] == {
        "title": {"source": "source-a.bib/001", "note": "checked"}
    }

    bibtex_df = read_records(bibtex_path)
    assert parse_colrev_origin(bibtex_df.loc["record-1", "colrev_origin"]) == [
        "source-a.bib/001",
        "source-b.bib/002",
    ]
    write_records(bibtex_df, output_csv_path)

    csv_df = read_records(output_csv_path)
    assert csv_df.loc["record-1", "ID"] == "record-1"
    assert csv_df.loc["record-1", "custom_metadata"] == "Keep this field"
    assert parse_colrev_origin(csv_df.loc["record-1", "colrev_origin"]) == [
        "source-a.bib/001",
        "source-b.bib/002",
    ]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("id_0001", ["id_0001"]),
        ("id_0001;id_0002", ["id_0001", "id_0002"]),
        ("id_0001; id_0002;", ["id_0001", "id_0002"]),
        (
            "source-a.bib/001; source-b.bib/002",
            ["source-a.bib/001", "source-b.bib/002"],
        ),
        (["a.bib/1", "a.bib/1", " b.bib/2 "], ["a.bib/1", "b.bib/2"]),
        ("", []),
        (None, []),
    ],
)
def test_parse_colrev_origin_keeps_plain_ids_and_colrev_origins(
    value: object, expected: list[str]
) -> None:
    assert parse_colrev_origin(value) == expected


def test_read_records_normalizes_origins_for_bibtex_and_csv(tmp_path: Path) -> None:
    csv_path = tmp_path / "records.csv"
    bibtex_path = tmp_path / "records.bib"
    _sample_records().to_csv(csv_path, index=False)
    write_records(read_records(csv_path), bibtex_path)

    for path in (csv_path, bibtex_path):
        assert (
            read_records(path).loc["record-1", "colrev_origin"]
            == "source-a.bib/001;source-b.bib/002"
        )


def test_read_records_rejects_duplicate_ids(tmp_path: Path) -> None:
    input_path = tmp_path / "duplicate_ids.csv"
    input_path.write_text(
        "ID,title\nrecord-1,First\nrecord-1,Second\n", encoding="utf-8"
    )

    with pytest.raises(CLIError, match="Duplicate record ID"):
        read_records(input_path)


def test_read_records_keeps_library_generated_ids(tmp_path: Path) -> None:
    input_path = tmp_path / "missing_id.csv"
    input_path.write_text("title\nNo identifier\n", encoding="utf-8")

    records_df = read_records(input_path)

    assert records_df["ID"].tolist() == ["000001"]


def test_read_records_can_select_an_alternate_id_field(tmp_path: Path) -> None:
    input_path = tmp_path / "alternate_id.csv"
    input_path.write_text(
        "ID,external_key,title\nrecord-1,source-001,First\nrecord-2,source-002,Second\n",
        encoding="utf-8",
    )

    records_df = read_records(input_path, id_field="external_key")

    assert records_df["ID"].tolist() == ["source-001", "source-002"]
    assert records_df.index.tolist() == ["source-001", "source-002"]


def test_read_records_rejects_duplicate_alternate_ids(tmp_path: Path) -> None:
    input_path = tmp_path / "duplicate_alternate_id.csv"
    input_path.write_text(
        "ID,external_key,title\nrecord-1,same,First\nrecord-2,same,Second\n",
        encoding="utf-8",
    )

    with pytest.raises(CLIError, match="duplicate value 'same'"):
        read_records(input_path, id_field="external_key")


def test_read_records_rejects_blank_alternate_ids(tmp_path: Path) -> None:
    input_path = tmp_path / "blank_alternate_id.csv"
    input_path.write_text(
        "ID,external_key,title\nrecord-1,,First\nrecord-2,source-002,Second\n",
        encoding="utf-8",
    )

    with pytest.raises(CLIError, match="contains empty values"):
        read_records(input_path, id_field="external_key")


def test_missing_normalized_id_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from bib_dedupe import cli

    monkeypatch.setattr(
        cli,
        "_bibliography_io",
        lambda: SimpleNamespace(load=lambda _: {"temporary": {"title": "Example"}}),
    )

    with pytest.raises(CLIError, match="ID field 'ID' was not found"):
        read_records(tmp_path / "records.csv")


def test_quiet_and_verbose_are_mutually_exclusive() -> None:
    parser = build_parser()

    with pytest.raises(SystemExit):
        parser.parse_args(["merge", "-i", "in.csv", "-o", "out.csv", "-q", "-v"])


def test_missing_command_is_a_usage_error() -> None:
    with pytest.raises(SystemExit) as exc_info:
        main([])

    assert exc_info.value.code == 2


@pytest.mark.parametrize(
    ("isatty", "no_color", "colored"),
    [(True, False, True), (True, True, False), (False, False, False)],
)
def test_highlight_colors_only_terminal_output(
    monkeypatch: pytest.MonkeyPatch, isatty: bool, no_color: bool, colored: bool
) -> None:
    from bib_dedupe import cli

    monkeypatch.setattr(cli.sys.stdout, "isatty", lambda: isatty)
    if no_color:
        monkeypatch.setenv("NO_COLOR", "1")
    else:
        monkeypatch.delenv("NO_COLOR", raising=False)

    assert (cli._highlight("text") != "text") is colored


def test_review_file_cannot_be_combined_with_disabled_review(
    capsys: pytest.CaptureFixture[str],
) -> None:
    result = main(
        [
            "merge",
            "-i",
            "records.csv",
            "-o",
            "merged.csv",
            "--no-review-borderline-cases",
            "--review-file",
            "review.csv",
        ]
    )

    assert result == 2
    assert "--no-review-borderline-cases" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("review_file", "existing_name"),
    [
        (None, "merged.borderline_cases.csv"),
        ("custom_review.csv", "custom_review.csv"),
    ],
)
def test_merge_rejects_existing_review_file_before_writing_output(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    review_file: str | None,
    existing_name: str,
) -> None:
    input_path = tmp_path / "records.csv"
    output_path = tmp_path / "merged.csv"
    _sample_records().to_csv(input_path, index=False)
    existing_review = tmp_path / existing_name
    existing_review.write_text("submitted decisions", encoding="utf-8")
    args = ["merge", "-i", str(input_path), "-o", str(output_path)]
    if review_file:
        args += ["--review-file", str(tmp_path / review_file)]

    result = main(args)

    assert result == 2
    assert "Review file already exists" in capsys.readouterr().err
    assert not output_path.exists()
    assert existing_review.read_text(encoding="utf-8") == "submitted decisions"


def test_merge_requires_distinct_review_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    output_path = tmp_path / "merged.csv"

    result = main(
        [
            "merge",
            "-i",
            str(tmp_path / "records.csv"),
            "-o",
            str(output_path),
            "--review-file",
            str(output_path),
        ]
    )

    assert result == 2
    assert "must use different paths" in capsys.readouterr().err


def test_read_records_reports_missing_file(tmp_path: Path) -> None:
    with pytest.raises(CLIError, match="Failed to load bibliographic records"):
        read_records(tmp_path / "missing.csv")


def test_write_records_rejects_non_writable_library_formats(
    tmp_path: Path,
) -> None:
    with pytest.raises(CLIError, match="Writing json is unsupported"):
        write_records(_sample_records(), tmp_path / "records.json")
