Command-line interface
======================

The CLI provides an end-to-end deduplication workflow through the
:command:`bib-dedupe merge` command. Install the optional command-line I/O
dependency with:

.. code-block:: bash

   pip install 'bib-dedupe[cli]'

Deduplicate and export borderline cases
---------------------------------------

``merge`` runs the full workflow and writes the merged records. Borderline
cases (uncertain matches) are kept as separate records and, by default,
exported to a review CSV next to the output, named after it:

.. code-block:: bash

   bib-dedupe merge -i records.bib -o merged.bib
   # writes merged.bib and merged.borderline_cases.csv

Use ``--review-file PATH`` to choose another location for the review CSV. If
there are no borderline cases, no review file is created. To skip the review
file entirely, switch the export off:

.. code-block:: bash

   bib-dedupe merge -i records.bib -o merged.bib --no-review-borderline-cases

Existing review files are never overwritten: if the review file already
exists, ``merge`` stops before writing any output. Delete the file, choose
another path with ``--review-file``, or use ``--no-review-borderline-cases``.

Apply borderline decisions
--------------------------

``merge`` prints step-by-step review instructions (highlighted in the terminal).
The review CSV contains two rows per case with the same ``cluster_ID``, sorted
by ``similarity_score`` (highest first). For pairs that are the same
publication, change ``duplicate_label`` from ``maybe`` to ``duplicate`` (one row
per case is enough) and leave all other cases unchanged.
Keep the ``ID`` and ``cluster_ID`` values unchanged. The IDs refer to the
records in the merged output and start with ``'`` so that spreadsheets keep
them as text (for example, ``'001609`` instead of ``1609``).
The file shows the review columns (``duplicate_label``, ``cluster_ID``,
``similarity_score``, ``ID``) followed by ``doi``, ``author``, ``title``,
``year``, ``ENTRYTYPE``, ``container_title`` (or the journal/booktitle),
``volume``, ``number``, ``pages``, ``url``, and ``abstract``; fields that are
empty for all cases are left out. Then apply the decisions to that output:

.. code-block:: bash

   bib-dedupe apply-borderline-decisions -i merged.bib -o merged.reviewed.bib

The review file defaults to ``<input stem>.borderline_cases.csv`` next to the
input (``merged.borderline_cases.csv`` above); pass ``--review-file PATH`` if
you exported it elsewhere. Pairs marked ``duplicate`` are merged (transitively,
so a~b and b~c become one record); all other pairs stay separate. You may also
label pairs ``not_duplicate`` to record that decision.

The command validates the review before writing anything: labels must be
``maybe``, ``duplicate``, ``not_duplicate``, or empty, a case cannot be labeled
both ``duplicate`` and ``not_duplicate``, and the reviewed records must exist
in the input. Use BibTeX or CSV output for this workflow, because formats
such as RIS or ENL may not preserve record IDs.

Input and output formats
------------------------

Bibliographic records are loaded and written with `bibliography-io`_. Supported
record inputs include BibTeX (``.bib``), RIS, CSV, ENL, NBIB, and JSON. Excel
input requires the ``bibliography-io[excel]`` extra; Markdown reference-list
input requires the ``bibliography-io[markdown]`` extra and a running GROBID
service. Record output is supported in BibTeX, RIS, CSV, ENL (``.enl``),
Markdown tables, and Excel (``.xlsx`` with the Excel extra). JSON and NBIB are
input-only formats. BibTeX output preserves ``colrev_origin`` as a list. RIS and
ENL can omit fields their formats cannot represent; use BibTeX or CSV when
preserving arbitrary metadata and provenance is required.

Record IDs come from the normalized records returned by bibliography-io, which
generates sequential IDs for inputs without them. IDs must be non-empty and
unique. On ``merge``, use ``--id-field FIELD`` to select a different normalized
field as the ID.

Commands and options
--------------------

``merge``
   Run the complete deduplication workflow, write merged records, and export
   borderline cases for review. Options: ``--stats`` for a summary,
   ``--review-file PATH`` to choose the review CSV,
   ``--no-review-borderline-cases`` to skip the export, ``--id-field FIELD``,
   and ``--cpu N`` to limit the number of CPUs (default ``-1``: all available;
   small inputs always run on a single CPU).

``apply-borderline-decisions``
   Apply the decisions from a completed review CSV to the merged output of
   ``merge`` (``-i``) and write the result (``-o``). Option:
   ``--review-file PATH``.

``version``
   Print the installed BibDedupe package version.

Common options
--------------

* ``-q/--quiet`` silences progress output; ``-v/--verbose`` prints detailed
  progress output. The two flags are mutually exclusive.

Error handling and exit codes
-----------------------------

Usage issues, invalid review files, and missing optional dependencies produce
helpful error messages and exit with status code ``2``. Unexpected runtime
failures exit with status ``1`` after printing the exception message.

.. _bibliography-io: https://github.com/CoLRev-Environment/bibliography-io
