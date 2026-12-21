#! /usr/bin/env python
"""BibDedupe utility"""
from __future__ import annotations

import os
import pprint


class VerbosePrint:
    """A class to handle verbose printing with different verbosity levels."""

    def __init__(self, verbosity_level: int):
        """Initialize the VerbosePrint class with a specific verbosity level."""
        self.verbosity_level = verbosity_level
        self.p_printer = pprint.PrettyPrinter(indent=4, width=140, compact=False)

    def print(self, message: str = "", *, level: int = 1) -> None:
        """Print a message if the specified level is less than or equal to the current verbosity level."""
        if level <= self.verbosity_level:
            print(message)

    def pretty_print(self, input_dict: dict) -> None:
        """Pretty print a dictionary."""
        self.p_printer.pprint(input_dict)


def init_worker_verbosity(verbosity_level: int) -> None:
    """Process-pool initializer: apply the parent's verbosity level in a worker.

    Workers started with "spawn" or "forkserver" re-import bib_dedupe and would
    otherwise fall back to the default verbosity level.
    """
    from bib_dedupe import verbose_print  # pylint: disable=import-outside-toplevel

    verbose_print.verbosity_level = verbosity_level


def determine_cpu_count(requested_cpu: int, record_count: int) -> int:
    """
    Determines the number of CPUs to use based on the requested CPU count and the number of records.

    Args:
        requested_cpu: The requested CPU count (-1 for all available CPUs).
        record_count: The number of records (or pairs) to process.

    Returns:
        The number of CPUs to use.
    """
    if requested_cpu == -1:
        cpu_count = os.cpu_count() or 1
    else:
        cpu_count = requested_cpu

    # For small datasets, use a single CPU
    if record_count < 100:
        cpu_count = 1

    return cpu_count
