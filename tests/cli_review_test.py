"""Tests for borderline-case review files and apply-borderline-decisions."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from bib_dedupe.cli import _read_borderline_decisions
from bib_dedupe.cli import CLIError
from bib_dedupe.cli import main
from bib_dedupe.maybe_cases import export_maybe
from bib_dedupe.maybe_cases import import_maybe

RECORD_IDS = {"record-a", "record-b", "record-c", "record-d"}


def _write_review(
    path: Path,
    decisions: list[str] | None = None,
    *,
    ids: list[str] | None = None,
) -> None:
    pd.DataFrame(
        {
            "ID": ids or ["record-a", "record-b", "record-c", "record-d"],
            "cluster_ID": [0, 0, 1, 1],
            "duplicate_label": decisions
            or ["duplicate", "duplicate", "not_duplicate", "not_duplicate"],
        }
    ).to_csv(path, index=False)


def test_read_decisions_returns_duplicate_sets(tmp_path: Path) -> None:
    review_path = tmp_path / "review.csv"
    _write_review(review_path)

    assert _read_borderline_decisions(review_path, RECORD_IDS) == (
        [["record-a", "record-b"]],
        1,
        2,
    )


@pytest.mark.parametrize(
    "decisions",
    [
        ["duplicate", "maybe", "maybe", "maybe"],
        ["", "duplicate", "", ""],
    ],
)
def test_one_duplicate_row_merges_and_unchanged_cases_stay_separate(
    tmp_path: Path, decisions: list[str]
) -> None:
    review_path = tmp_path / "review.csv"
    _write_review(review_path, decisions)

    duplicate_id_sets, n_merged, n_cases = _read_borderline_decisions(
        review_path, RECORD_IDS
    )

    assert duplicate_id_sets == [["record-a", "record-b"]]
    assert (n_merged, n_cases) == (1, 2)


def test_read_decisions_merges_transitive_duplicates(tmp_path: Path) -> None:
    review_path = tmp_path / "review.csv"
    _write_review(
        review_path,
        ["duplicate"] * 4,
        ids=["record-a", "record-b", "record-b", "record-c"],
    )

    duplicate_id_sets, _, _ = _read_borderline_decisions(review_path, RECORD_IDS)

    assert duplicate_id_sets == [["record-a", "record-b", "record-c"]]


def test_read_decisions_strips_id_prefix(tmp_path: Path) -> None:
    review_path = tmp_path / "review.csv"
    _write_review(
        review_path, ids=["'record-a", " 'record-b ", "'record-c", "record-d"]
    )

    duplicate_id_sets, _, _ = _read_borderline_decisions(review_path, RECORD_IDS)

    assert duplicate_id_sets == [["record-a", "record-b"]]


def test_read_decisions_hints_at_numeric_ids(tmp_path: Path) -> None:
    review_path = tmp_path / "review.csv"
    _write_review(review_path, ids=["1609", "1610", "'001611", "'001612"])

    with pytest.raises(CLIError, match="converted the IDs to numbers"):
        _read_borderline_decisions(review_path, {"001609", "001610", "001611"})


def test_import_maybe_keeps_zero_padded_ids(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    pd.DataFrame(
        {
            "ID": ["'001609", "'001610"],
            "cluster_ID": [0, 0],
            "duplicate_label": ["duplicate", "duplicate"],
        }
    ).to_csv("maybe_cases.csv", index=False)
    matched_df = pd.DataFrame(
        {"ID_1": ["001609"], "ID_2": ["001610"], "duplicate_label": ["maybe"]}
    )

    assert import_maybe(matched_df)["duplicate_label"].tolist() == ["duplicate"]


def test_read_decisions_rejects_unknown_ids(tmp_path: Path) -> None:
    review_path = tmp_path / "review.csv"
    _write_review(review_path, ids=["record-a", "record-x", "record-c", "record-d"])

    with pytest.raises(CLIError, match="record-x"):
        _read_borderline_decisions(review_path, RECORD_IDS)


@pytest.mark.parametrize(
    ("decisions", "error"),
    [
        (["dupliate", "maybe", "maybe", "maybe"], "invalid duplicate_label"),
        (["duplicate", "not_duplicate", "maybe", "maybe"], "labeled both"),
    ],
)
def test_read_decisions_rejects_invalid_or_contradictory_labels(
    tmp_path: Path, decisions: list[str], error: str
) -> None:
    review_path = tmp_path / "review.csv"
    _write_review(review_path, decisions)

    with pytest.raises(CLIError, match=error):
        _read_borderline_decisions(review_path, RECORD_IDS)


def test_export_maybe_uses_retained_ids_and_collapses_merged_pairs(
    tmp_path: Path,
) -> None:
    records_df = pd.DataFrame(
        {
            column: [""] * 4
            for column in [
                "container_title",
                "year",
                "volume",
                "number",
                "pages",
                "doi",
                "abstract",
            ]
        }
        | {"ID": ["a", "b", "c", "d"], "author": ["Doe, J"] * 4, "title": ["T"] * 4}
    )
    # a and b are duplicates, so merge() keeps a.
    matched_df = pd.DataFrame(
        {
            "ID_1": ["a", "b", "a", "c", "d"],
            "ID_2": ["b", "c", "c", "b", "a"],
            "duplicate_label": ["duplicate", "maybe", "maybe", "maybe", "maybe"],
            "search_set_1": [""] * 5,
            "search_set_2": [""] * 5,
        }
    )
    review_path = tmp_path / "review.csv"
    review_path.write_text("previous review", encoding="utf-8")

    export_maybe(matched_df, records_df, output_path=review_path)

    review_df = pd.read_csv(review_path, dtype=str, keep_default_na=False)
    assert review_df["ID"].str.startswith("'").all()
    cases = {
        tuple(sorted(record_id[1:] for record_id in case["ID"]))
        for _, case in review_df.groupby("cluster_ID")
    }
    # (b, c), (a, c), and (c, b) collapse to one case on the retained record a.
    assert cases == {("a", "c"), ("a", "d")}
    backups = list(tmp_path.glob("review_*.csv"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == "previous review"


def test_export_maybe_writes_essential_fields_in_review_order(
    tmp_path: Path,
) -> None:
    records_df = pd.DataFrame(
        {
            "ID": ["a", "b"],
            "ENTRYTYPE": ["article", "inproceedings"],
            "author": ["Doe, J"] * 2,
            "title": ["T"] * 2,
            "year": ["2020"] * 2,
            "container_title": ["", ""],
            "journal": ["Journal A", ""],
            "booktitle": ["", "Conference B"],
            "doi": ["10.1/x", ""],
            "url": ["", ""],
            "abstract": ["Text", ""],
            "issn": ["1234-5678", ""],
            "colrev_origin": ["a.bib/1", "b.bib/2"],
        }
    )
    matched_df = pd.DataFrame(
        {
            "ID_1": ["a"],
            "ID_2": ["b"],
            "duplicate_label": ["maybe"],
            "search_set_1": [""],
            "search_set_2": [""],
        }
    )
    review_path = tmp_path / "review.csv"

    export_maybe(matched_df, records_df, output_path=review_path)

    review_df = pd.read_csv(review_path, dtype=str, keep_default_na=False)
    # url is empty for all records, issn/journal/booktitle/colrev_origin are not shown.
    assert list(review_df.columns) == [
        "duplicate_label",
        "cluster_ID",
        "similarity_score",
        "ID",
        "doi",
        "author",
        "title",
        "year",
        "ENTRYTYPE",
        "container_title",
        "abstract",
    ]
    assert review_df["container_title"].tolist() == ["Journal A", "Conference B"]


def test_apply_borderline_decisions_end_to_end(tmp_path: Path) -> None:
    merged_path = tmp_path / "merged.csv"
    pd.DataFrame(
        {
            "ID": ["record-a", "record-b", "record-c", "record-d"],
            "ENTRYTYPE": ["article"] * 4,
            "title": ["Same title", "Same title", "Other", "Another"],
            "author": ["Doe, Jane"] * 4,
        }
    ).to_csv(merged_path, index=False)
    _write_review(tmp_path / "merged.borderline_cases.csv")
    output_path = tmp_path / "reviewed.csv"

    result = main(
        ["apply-borderline-decisions", "-i", str(merged_path), "-o", str(output_path)]
    )

    assert result == 0
    output_df = pd.read_csv(output_path, dtype=str, keep_default_na=False)
    assert sorted(output_df["ID"]) == ["record-a", "record-c", "record-d"]
