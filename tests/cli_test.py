"""Integration tests for the bib-dedupe command line interface."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pandas as pd
import pytest

from bib_dedupe.bib_dedupe import load_example_data
from bib_dedupe.cli import parse_colrev_origin
from bib_dedupe.cli import read_records


@contextmanager
def working_directory(path: Path) -> Iterator[None]:
    """Temporarily change the working directory for the duration of a context."""

    previous = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(previous)


def run_cli(tmp_path: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    """Execute the CLI using ``python -m bib_dedupe.cli`` within *tmp_path*."""

    env = os.environ.copy()
    repo_root = Path(__file__).resolve().parents[1]
    env["PYTHONPATH"] = str(repo_root) + os.pathsep + env.get("PYTHONPATH", "")
    cmd = [sys.executable, "-m", "bib_dedupe.cli", *args]
    return subprocess.run(cmd, cwd=tmp_path, env=env, check=True, capture_output=True)


@pytest.fixture()
def example_records(tmp_path: Path) -> Path:
    """Prepare example stroke records for use in CLI tests."""

    repo_root = Path(__file__).resolve().parents[1]
    local_copy = tmp_path / "stroke.csv"
    shutil.copy(
        repo_root
        / "tests"
        / "ldd-full-benchmark"
        / "stroke"
        / "records_pre_merged.csv",
        local_copy,
    )

    with working_directory(tmp_path):
        df = load_example_data("stroke")

    if "container_title" not in df.columns:
        df["container_title"] = df.get("journal", "")
    if "doi" not in df.columns:
        df["doi"] = ""
    if "abstract" not in df.columns:
        df["abstract"] = ""

    records_path = tmp_path / "records.csv"
    df.to_csv(records_path, index=False)
    return records_path


def _assert_origins_cover_input_ids(path: Path, expected: set[str]) -> None:
    """Every record keeps an origin and each input ID is in exactly one record."""
    origins = [
        parse_colrev_origin(value) for value in read_records(path)["colrev_origin"]
    ]
    all_origins = [origin for record in origins for origin in record]
    assert all(origins), f"{path} contains records without colrev_origin"
    assert len(all_origins) == len(set(all_origins)), "origin in several records"
    assert set(all_origins) == expected


def test_quiet_merge_without_review(tmp_path: Path, example_records: Path) -> None:
    merged_path = tmp_path / "merged.csv"

    result = run_cli(
        tmp_path,
        "merge",
        "-i",
        str(example_records),
        "-o",
        str(merged_path),
        "--no-review-borderline-cases",
        "-q",
        "--cpu",
        "2",
    )

    # -q also silences library output from worker processes.
    assert result.stdout.decode() == ""
    assert 0 < len(pd.read_csv(merged_path)) <= len(pd.read_csv(example_records))
    assert not (tmp_path / "merged.borderline_cases.csv").exists()


def test_merge_exports_borderline_cases_then_applies_decisions(
    tmp_path: Path, example_records: Path
) -> None:
    input_ids = set(pd.read_csv(example_records, dtype=str)["ID"])
    merged_path = tmp_path / "merged.bib"
    review_path = tmp_path / "merged.borderline_cases.csv"

    result = run_cli(
        tmp_path, "merge", "-i", str(example_records), "-o", str(merged_path), "-q"
    )

    # The review instructions are printed even with -q; no colors when piped.
    stdout = result.stdout.decode()
    for text in ("duplicate_label", "'duplicate'", "apply-borderline-decisions"):
        assert text in stdout
    assert "\033[" not in stdout

    merged_ids = set(read_records(merged_path)["ID"])
    _assert_origins_cover_input_ids(merged_path, input_ids)
    review_df = pd.read_csv(review_path, keep_default_na=False, dtype=str)
    assert set(review_df["duplicate_label"]) == {"maybe"}
    assert review_df.groupby("cluster_ID").size().eq(2).all()
    assert review_df["ID"].str.startswith("'").all()
    assert {record_id[1:] for record_id in review_df["ID"]} <= merged_ids
    n_cases = review_df["cluster_ID"].nunique()

    def apply(label: str) -> Path:
        output_path = tmp_path / f"merged.{label}.csv"
        review_df.assign(duplicate_label=label).to_csv(review_path, index=False)
        run_cli(
            tmp_path,
            "apply-borderline-decisions",
            "-i",
            str(merged_path),
            "-o",
            str(output_path),
        )
        return output_path

    # An unchanged review file keeps all borderline cases as separate records.
    assert len(read_records(apply("maybe"))) == len(merged_ids)

    duplicate_path = apply("duplicate")
    assert (
        len(merged_ids) - n_cases <= len(read_records(duplicate_path)) < len(merged_ids)
    )
    _assert_origins_cover_input_ids(duplicate_path, input_ids)
