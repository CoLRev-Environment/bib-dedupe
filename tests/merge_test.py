import pandas as pd

from bib_dedupe.bib_dedupe import merge
from bib_dedupe.constants.fields import AUTHOR
from bib_dedupe.constants.fields import ID
from bib_dedupe.constants.fields import JOURNAL
from bib_dedupe.constants.fields import ORIGIN
from bib_dedupe.constants.fields import PAGES
from bib_dedupe.constants.fields import TITLE
from bib_dedupe.constants.fields import YEAR


def test_merge() -> None:
    """
    This test function verifies the functionality of the merge function.
    It creates a DataFrame with two records, merges them, and then checks
    the values of the merged record to ensure they are as expected.
    """
    records_df = pd.DataFrame(
        {
            ID: ["001", "002"],
            ORIGIN: ["source1", "source2"],
            TITLE: ["title1", "title2"],
            AUTHOR: ["AUTHOR", "author2"],
            YEAR: ["2000", "2001"],
            JOURNAL: ["journal1", "journal2"],
            PAGES: ["1", "11--20"],
        }
    )
    duplicate_id_sets = [["001", "002"]]

    merged_df = merge(
        records_df, duplicate_id_sets=duplicate_id_sets, verbosity_level=2
    )
    assert len(merged_df) == 1
    assert merged_df[ORIGIN].iloc[0] == "source1;source2"
    assert merged_df[TITLE].iloc[0] == "title1"
    assert merged_df[AUTHOR].iloc[0] == "author2"
    assert merged_df[YEAR].iloc[0] == "2001"
    assert merged_df[JOURNAL].iloc[0] == "journal1"
    assert merged_df[PAGES].iloc[0] == "11--20"


def test_merge_respects_explicitly_empty_duplicate_sets() -> None:
    records_df = pd.DataFrame(
        {
            ID: ["001", "002"],
            TITLE: ["First record", "Second record"],
        }
    )

    merged_df = merge(records_df, duplicate_id_sets=[])

    assert len(merged_df) == 2
