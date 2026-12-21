# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/)
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0).

<!--
## Unreleased

### Added

### Changed

### Removed

### Fixed
-->

## 0.12.0 - 2026-12-21

### Added

- Command-line interface, installed with `pip install "bib-dedupe[cli]"` (reads and writes files through `bibliography-io>=0.6.0`):
  - `bib-dedupe merge` runs the full deduplication workflow on a bibliographic file and exports borderline cases to `<output stem>.borderline_cases.csv` for manual review.
  - `bib-dedupe apply-borderline-decisions` applies the reviewed decisions (`duplicate` or `not_duplicate`) to the merged output.
  - `bib-dedupe version` prints the installed version.
- Prep: repair misaligned volume, number, and pages fields in database exports (e.g., issue or year stored in the volume field, month labels, "(no pagination)"), and drop titles that only repeat the journal name.
- Prep: handle LaTeX and Unicode in titles.
- Prep: parse author lists in the "F. Lastname; F. Lastname" format.
- Match: new condition for early-view vs. final versions of articles; two conference papers (`inproceedings`) with different years are not matched.
- `export_maybe()` accepts an `output_path`, and `merge()` accepts an `origin_column`.

### Changed

- `export_maybe()` writes only the review columns and key bibliographic fields, and prefixes IDs with `'` so that spreadsheets keep them as text (`import_maybe()` strips the prefix).
- `merge()` with an empty `duplicate_id_sets` list no longer runs the deduplication workflow; only `None` (the default) does.
- Match: similarity conditions require the compared fields to be non-empty in both records; the journal/conference safeguard and abstract similarity were updated.

### Removed

- The `with-data` extra (`asreview`, `asreview-datatools`).
- The previous `bib-dedupe debug` command.

### Fixed

- Title similarity: operator precedence in the prefix condition ([#57](https://github.com/CoLRev-Environment/bib-dedupe/issues/57)).
- `block()` uses the requested number of CPUs and keeps the verbosity level in worker processes.

## 0.11.0 - 2025-11-21

- Extract evaluation to separate repository (to be published soon)
- Blocking: cleanup to ensure consistent use of ID_1 and ID_2
- Refactoring to prevent FutureWarnings by pandas
- Extend match conditions for records with missing fields (e.g., based on GROBID extraction)
- Drop records with empty titles in block instead of prep to prevent subtle errors
- Prevents same-source merges in connected components

## 0.10.0 - 2024-11-05

- Fix and silence pandas Future warnings
- Fix linter messages
- Extend evaluation table

## 0.9.0 - 2024-10-21

- Updates of dependencies and Python version
- Updates of evaluations
- Add Buhos to evaluation
- Fix: preventing same-source merges (in connected components)

## 0.8.0 - 2024-05-20

- Release for JOSS

## 0.7.6 - 2024-05-16

- prep: check ID unique after ensuring that ID exists

## 0.7.5 - 2024-05-07

- Require Python>=3.9
- Evaluation: Replace notebook with Python script
- Fix #25 (inconsistent behavior when `numexpr` is installed)

## 0.7.4 - 2024-04-29

- Add [ASySD](https://github.com/camaradesuk/ASySD) to the evaluation
- Update docs for evaluation
- Prevent SettingWithCopyWarning in maybe_cases and zero-division in precision

## 0.7.3 - 2024-04-16

- Load example datasets on demand to avoid large package size (potentially causes errors during installation [1](https://github.com/CoLRev-Environment/colrev/actions/runs/8711093539/job/23894441546))

## 0.7.2 - 2024-04-12

- block: prevent type/FutureWarning

## 0.7.1 - 2024-04-12

- Docs: add setup and installation instructions.
- Include example data (`load_example_data`)
- Implement version without multiprocessing (parallel computation)
- Docs: build from latest version (not PyPI release)

## 0.7.0 - 2024-01-22

- Performance improvements
- Codebase refactoring
- Documentation updated

## 0.6.0 - 2024-01-04

- Replaced methods with functions
- Refactoring and performance improvements

## 0.5.0 - 2023-12-13

- Fix return value in match()

## 0.4.0 - 2023-12-13

- Add dependencies

## 0.3.0 - 2023-12-13

- Include clustering

## 0.2.0 - 2023-12-13

- Extended matching conditions and preparation
- Updated data structure

## 0.1.0 - 2023-11-12

- Initial release.
