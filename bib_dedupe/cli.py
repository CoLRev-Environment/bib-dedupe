#! /usr/bin/env python
"""Command-line interface for :mod:`bib_dedupe`."""
from __future__ import annotations

import argparse
import ast
import os
import shlex
import sys
import typing
from collections.abc import Sequence
from importlib import metadata
from pathlib import Path

import pandas as pd

from bib_dedupe import cluster as _cluster
from bib_dedupe import maybe_cases
from bib_dedupe import verbose_print
from bib_dedupe.bib_dedupe import block
from bib_dedupe.bib_dedupe import match
from bib_dedupe.bib_dedupe import merge
from bib_dedupe.bib_dedupe import prep
from bib_dedupe.constants.colors import END
from bib_dedupe.constants.colors import ORANGE
from bib_dedupe.constants.fields import CLUSTER_ID
from bib_dedupe.constants.fields import DUPLICATE
from bib_dedupe.constants.fields import DUPLICATE_LABEL
from bib_dedupe.constants.fields import ID
from bib_dedupe.constants.fields import MAYBE
from bib_dedupe.constants.fields import NOT_DUPLICATE


class CLIError(Exception):
    """Raised for command-line usage errors."""


# ----------------------------- I/O helpers --------------------------------- #
def _bibliography_io() -> typing.Any:
    """Import the optional bibliography I/O dependency when it is needed."""
    try:
        import bibliography_io
    except ImportError as exc:
        raise CLIError(
            "Bibliographic file I/O requires 'bibliography-io'. "
            "Install it with `pip install 'bib-dedupe[cli]'`."
        ) from exc
    return bibliography_io


def _validated_record_ids(values: pd.Series, *, field: str, path: Path) -> pd.Series:
    """Return normalized IDs after checking for blanks and duplicates."""
    ids = values.astype("string").str.strip()
    missing = ids.isna() | ids.eq("") | ids.str.casefold().eq("nan")
    if missing.any():
        raise CLIError(f"Record ID field {field!r} contains empty values in {path}.")

    duplicates = ids[ids.duplicated(keep=False)]
    if not duplicates.empty:
        duplicate_id = duplicates.iloc[0]
        raise CLIError(
            f"Record ID field {field!r} contains duplicate value {duplicate_id!r} in {path}."
        )
    return ids


def read_records(path: Path, *, id_field: str | None = None) -> pd.DataFrame:
    """Load records and validate their IDs (or use *id_field* as the ID)."""
    bibliography_io = _bibliography_io()
    try:
        records = bibliography_io.load(path)
        if path.suffix.lower() == ".bib":
            structured_fields = {
                "colrev_origin",
                "colrev_masterdata_provenance",
                "colrev_data_provenance",
            }
            raw_records = bibliography_io.load_raw(
                path,
                list_fields={"colrev_origin"},
                mapping_fields=structured_fields - {"colrev_origin"},
            )
            for raw_record in raw_records:
                record_id = raw_record.get("ID")
                if record_id in records:
                    for field in structured_fields:
                        if field in raw_record:
                            records[record_id][field] = raw_record[field]
        records_df = pd.DataFrame.from_dict(records, orient="index")
    except Exception as exc:
        raise CLIError(
            f"Failed to load bibliographic records from {path}: {exc}"
        ) from exc

    field = id_field or "ID"
    if field not in records_df.columns:
        raise CLIError(
            f"ID field {field!r} was not found in records loaded from {path}."
        )
    ids = _validated_record_ids(records_df[field], field=field, path=path)
    records_df["ID"] = ids.astype(str)
    records_df.index = pd.Index(records_df["ID"].to_numpy())

    # Use one canonical "a;b" string per record: this is the format expected by
    # the origin merge function and survives the string casting in merge().
    if "colrev_origin" in records_df.columns:
        records_df["colrev_origin"] = records_df["colrev_origin"].map(
            lambda value: ";".join(parse_colrev_origin(value))
        )

    # Generic normalization omits fields whose values are empty in every row.
    # Manual-review export expects these bibliographic columns to be present.
    for column in maybe_cases.RECORD_FIELDS:
        if column not in records_df.columns:
            records_df[column] = ""

    return records_df


def _ensure_output_path(path: Path) -> Path:
    if path.suffix:
        return path
    return path.with_suffix(".csv")


def parse_colrev_origin(value: typing.Any) -> list[str]:
    """Return a de-duplicated list of origins from a list or a ';'-separated string."""
    if isinstance(value, str):
        value = value.split(";")
    if not isinstance(value, (list, tuple)):
        return []
    origins = (str(origin).strip() for origin in value)
    return list(dict.fromkeys(origin for origin in origins if origin))


def maybe_cast_literal(value: typing.Any) -> typing.Any:
    """Parse list/dict-ish strings (incl. BibTeX double-braced) into Python objects."""
    if not isinstance(value, str):
        return value

    s = value.strip()

    # Trim a trailing comma (common in .bib exports)
    if s.endswith(","):
        s = s[:-1].strip()

    # Unwrap quotes if the whole thing is quoted: "'[... ]'" or '"{ ... }"'
    if len(s) >= 2 and s[0] in ("'", '"') and s[-1] == s[0]:
        inner = s[1:-1].strip()
        # Only unwrap if the inner looks like a literal container
        if (inner.startswith("[") and inner.endswith("]")) or (
            inner.startswith("{") and inner.endswith("}")
        ):
            s = inner

    # Handle BibTeX-style double braces: {{ ... }}
    if s.startswith("{{") and s.endswith("}}"):
        s = s[1:-1].strip()

    # If it doesn't look like a literal, skip work
    if not (
        (s.startswith("{") and s.endswith("}"))
        or (s.startswith("[") and s.endswith("]"))
    ):
        return value

    # Safely parse Python literal (handles single quotes etc.). Avoid eval().
    try:
        return ast.literal_eval(s)
    except Exception:
        return value


def write_records(df: pd.DataFrame, path: Path) -> None:
    """Persist bibliographic records via bibliography-io based on the suffix."""
    bibliography_io = _bibliography_io()
    output_path = _ensure_output_path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    is_bibtex = output_path.suffix.lower() == ".bib"
    try:
        records: dict[str, dict[str, typing.Any]] = {}
        mapping_fields = {"colrev_masterdata_provenance", "colrev_data_provenance"}
        for record in df.to_dict(orient="records"):
            raw_id = record.get("ID")
            if raw_id is None or (not isinstance(raw_id, str) and pd.isnull(raw_id)):
                raise CLIError("Every output record must have a non-empty ID.")
            rec_id = str(raw_id).strip()
            if not rec_id:
                raise CLIError("Every output record must have a non-empty ID.")
            if rec_id in records:
                raise CLIError(f"Duplicate output record ID: {rec_id}")

            clean_record: dict[str, typing.Any] = {}
            for key, value in record.items():
                if key == "ID":
                    clean_record[key] = rec_id
                    continue
                if key == "colrev_origin":
                    origins = parse_colrev_origin(value)
                    clean_record[key] = origins if is_bibtex else ";".join(origins)
                    continue
                if is_bibtex and key in mapping_fields:
                    value = maybe_cast_literal(value)
                elif not is_bibtex and isinstance(value, (list, dict)):
                    value = str(value)
                if value is None or (isinstance(value, str) and value in {"", "nan"}):
                    continue
                if not isinstance(value, (list, dict)) and pd.isnull(value):
                    continue
                clean_record[key] = value
            records[rec_id] = clean_record

        bibliography_io.write(
            records,
            path=output_path,
            list_fields={"colrev_origin"} if is_bibtex else (),
            mapping_fields=mapping_fields if is_bibtex else (),
        )
    except CLIError:
        raise
    except Exception as exc:
        raise CLIError(
            f"Failed to write bibliographic records to {output_path}: {exc}"
        ) from exc


# ----------------------------- review helpers ------------------------------- #
REVIEW_FILE_SUFFIX = ".borderline_cases.csv"


def _default_review_path(records_path: Path) -> Path:
    """Derive the review-file path from a merged-records path."""
    return records_path.with_name(f"{records_path.stem}{REVIEW_FILE_SUFFIX}")


def _highlight(text: str) -> str:
    """Color *text* orange when printing to a terminal (unless NO_COLOR is set)."""
    if sys.stdout.isatty() and "NO_COLOR" not in os.environ:
        return f"{ORANGE}{text}{END}"
    return text


def _review_instructions(review_path: Path, apply_command: str) -> str:
    return f"""To review the borderline cases:
  1. Open {review_path}.
  2. Each case is two rows with the same cluster_ID, sorted by similarity_score
     (highest first). Compare the records (doi, author, title, year, ENTRYTYPE,
     container_title, volume, number, pages, url, abstract).
  3. For pairs that are the same publication, change duplicate_label from
     'maybe' to 'duplicate'. Leave all other cases unchanged; they stay
     separate records. Do not edit ID or cluster_ID.
  4. Save the file as CSV, then apply the decisions:
       {apply_command}"""


def _require_distinct_paths(**paths: Path) -> None:
    resolved = {path.resolve() for path in paths.values()}
    if len(resolved) != len(paths):
        names = ", ".join(paths)
        raise CLIError(f"The {names} files must use different paths.")


def _read_borderline_decisions(
    review_path: Path, record_ids: set[str]
) -> tuple[list[list[str]], int, int]:
    """Validate a review file and return the duplicate ID sets to merge.

    A case is merged if any of its rows is labeled 'duplicate'; all other cases
    stay separate. Also returns the numbers of merged cases and of all cases.
    """
    try:
        review_df = pd.read_csv(review_path, dtype=str, keep_default_na=False)
    except Exception as exc:
        raise CLIError(f"Failed to read review file {review_path}: {exc}") from exc

    missing_columns = {ID, CLUSTER_ID, DUPLICATE_LABEL} - set(review_df.columns)
    if missing_columns:
        raise CLIError(
            f"Review file {review_path} is missing required columns: "
            f"{', '.join(sorted(missing_columns))}."
        )

    duplicate_pairs = []
    n_cases = 0
    for cluster_id, case in review_df.groupby(CLUSTER_ID, sort=False):
        n_cases += 1
        ids = maybe_cases.strip_id_prefix(case[ID]).tolist()
        if len(ids) != 2:
            raise CLIError(
                f"Review case {cluster_id!r} must contain exactly two record rows."
            )
        unknown_ids = [record_id for record_id in ids if record_id not in record_ids]
        if unknown_ids:
            hint = ""
            if all(record_id.isdigit() for record_id in unknown_ids):
                hint = (
                    " A spreadsheet may have converted the IDs to numbers; keep "
                    f"the leading {maybe_cases.ID_PREFIX!r} in the ID column."
                )
            raise CLIError(
                f"Review case {cluster_id!r} refers to record(s) "
                f"{', '.join(unknown_ids)} that are not in the input file.{hint}"
            )
        labels = set(case[DUPLICATE_LABEL].str.strip().str.casefold())
        invalid_labels = labels - {DUPLICATE, NOT_DUPLICATE, MAYBE, ""}
        if invalid_labels:
            raise CLIError(
                f"Review case {cluster_id!r} has an invalid duplicate_label "
                f"{sorted(invalid_labels)[0]!r}; use {DUPLICATE!r} to merge the pair."
            )
        if {DUPLICATE, NOT_DUPLICATE} <= labels:
            raise CLIError(
                f"Review case {cluster_id!r} is labeled both {DUPLICATE!r} and "
                f"{NOT_DUPLICATE!r}."
            )
        if DUPLICATE in labels:
            duplicate_pairs.append(set(ids))

    # Merge transitively: a~b and b~c become one record.
    components: list[set[str]] = []
    for pair in duplicate_pairs:
        linked = [component for component in components if component & pair]
        components = [component for component in components if not component & pair]
        components.append(pair.union(*linked))
    duplicate_id_sets = [sorted(component) for component in components]
    return duplicate_id_sets, len(duplicate_pairs), n_cases


# ----------------------------- commands ------------------------------------- #
def run_merge(args: argparse.Namespace) -> int:
    review_enabled = args.review_borderline_cases
    if args.review_file and not review_enabled:
        raise CLIError(
            "--review-file cannot be combined with --no-review-borderline-cases."
        )

    input_path = Path(args.input)
    output_path = _ensure_output_path(Path(args.output))
    review_path: Path | None = None
    if review_enabled:
        review_path = (
            Path(args.review_file)
            if args.review_file
            else _default_review_path(output_path)
        )
        _require_distinct_paths(
            input=input_path, output=output_path, review=review_path
        )
        if review_path.exists():
            raise CLIError(
                f"Review file already exists: {review_path}. Existing reviews are "
                "never overwritten. Delete it, choose another path with "
                "--review-file, or use --no-review-borderline-cases."
            )

    records_df = read_records(input_path, id_field=args.id_field)

    prep_df = prep(records_df, cpu=args.cpu)
    pairs_df = block(prep_df, cpu=args.cpu)
    matched_df = match(pairs_df, cpu=args.cpu)
    # Borderline cases are treated as non-duplicates until they are reviewed.
    duplicate_id_sets = _cluster.get_connected_components(matched_df)

    merged_df = merge(
        records_df,
        duplicate_id_sets=duplicate_id_sets,
        origin_column="colrev_origin",
    )
    write_records(merged_df, output_path)

    if review_path is not None:
        n_cases = maybe_cases.export_maybe(
            matched_df, records_df, output_path=review_path
        )
        if n_cases:
            command = [
                "bib-dedupe",
                "apply-borderline-decisions",
                "-i",
                str(output_path),
                "-o",
                str(output_path.with_stem(f"{output_path.stem}.reviewed")),
            ]
            if args.review_file:
                command += ["--review-file", str(review_path)]
            print(
                f"Borderline cases: {n_cases} pairs exported to {review_path}\n"
                f"(kept as separate records in {output_path}).\n"
            )
            print(_highlight(_review_instructions(review_path, shlex.join(command))))
        else:
            print("No borderline cases found; no review file was created.")

    if args.stats:
        label_counts = matched_df[DUPLICATE_LABEL].value_counts()
        stats_lines = [
            f"Input records: {len(records_df)}",
            f"Output records: {len(merged_df)}",
            f"Blocked pairs: {len(pairs_df)}",
            f"Confirmed matches: {int(label_counts.get(DUPLICATE, 0))}",
            f"Borderline matches: {int(label_counts.get(MAYBE, 0))}",
        ]
        print(" | ".join(stats_lines))

    return 0


def run_apply_borderline_decisions(args: argparse.Namespace) -> int:
    input_path = Path(args.input)
    output_path = _ensure_output_path(Path(args.output))
    review_path = (
        Path(args.review_file) if args.review_file else _default_review_path(input_path)
    )
    _require_distinct_paths(input=input_path, output=output_path, review=review_path)
    if not review_path.is_file():
        raise CLIError(f"Review file not found: {review_path}")

    records_df = read_records(input_path)
    duplicate_id_sets, n_merged, n_cases = _read_borderline_decisions(
        review_path, set(records_df[ID])
    )
    merged_df = merge(
        records_df,
        duplicate_id_sets=duplicate_id_sets,
        origin_column="colrev_origin",
    )
    write_records(merged_df, output_path)

    print(
        f"Merged {n_merged} of {n_cases} borderline cases: {len(records_df)} -> "
        f"{len(merged_df)} records written to {output_path}."
    )
    return 0


def run_version(_: argparse.Namespace) -> int:
    try:
        dist_version = metadata.version("bib-dedupe")
    except metadata.PackageNotFoundError:
        dist_version = "unknown"
    print(dist_version)
    return 0


# ----------------------------- CLI wiring ----------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bib-dedupe",
        description="Deduplicate bibliographic records from the command line.",
    )

    common_parser = argparse.ArgumentParser(add_help=False)
    verbosity_group = common_parser.add_mutually_exclusive_group()
    verbosity_group.add_argument(
        "-q", "--quiet", action="store_true", help="Silence progress output."
    )
    verbosity_group.add_argument(
        "-v", "--verbose", action="store_true", help="Print detailed progress output."
    )

    cpu_parser = argparse.ArgumentParser(add_help=False)
    cpu_parser.add_argument(
        "--cpu",
        type=int,
        default=-1,
        help="Number of CPUs to use (default: -1 for auto).",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    merge_parser = subparsers.add_parser(
        "merge",
        parents=[common_parser, cpu_parser],
        help="Run the full deduplication workflow and write merged records.",
    )
    merge_parser.add_argument(
        "--id-field", help="Use this normalized input field as the record ID."
    )
    merge_parser.add_argument(
        "-i", "--input", required=True, help="Input records file path."
    )
    merge_parser.add_argument(
        "-o", "--output", required=True, help="Output file path for merged records."
    )
    merge_parser.add_argument(
        "--stats", action="store_true", help="Print a short statistics summary."
    )
    merge_parser.add_argument(
        "--review-borderline-cases",
        action=argparse.BooleanOptionalAction,
        default=True,
        help=(
            "Export borderline cases (kept as separate records) to a review file "
            "(default: enabled)."
        ),
    )
    merge_parser.add_argument(
        "--review-file",
        help=(
            "CSV path for exported borderline cases (default: "
            f"<output stem>{REVIEW_FILE_SUFFIX} next to the output). "
            "Must not exist yet."
        ),
    )
    merge_parser.set_defaults(func=run_merge)

    apply_parser = subparsers.add_parser(
        "apply-borderline-decisions",
        parents=[common_parser],
        help="Apply reviewed borderline decisions to the output of merge.",
    )
    apply_parser.add_argument(
        "-i",
        "--input",
        required=True,
        help="Merged records file written by the merge command (keep its IDs).",
    )
    apply_parser.add_argument(
        "-o", "--output", required=True, help="Output file path for merged records."
    )
    apply_parser.add_argument(
        "--review-file",
        help=(
            "Completed review CSV (default: "
            f"<input stem>{REVIEW_FILE_SUFFIX} next to the input)."
        ),
    )
    apply_parser.set_defaults(func=run_apply_borderline_decisions)

    version_parser = subparsers.add_parser(
        "version", help="Print the installed bib-dedupe version."
    )
    version_parser.set_defaults(func=run_version)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if getattr(args, "quiet", False):
        verbose_print.verbosity_level = 0
    elif getattr(args, "verbose", False):
        verbose_print.verbosity_level = 2

    try:
        return args.func(args)
    except CLIError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # pragma: no cover - safeguard for unexpected failures
        print(f"Unexpected error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover - manual execution
    sys.exit(main())
