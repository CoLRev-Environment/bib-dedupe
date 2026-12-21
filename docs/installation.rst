Installation
====================================

This guide provides instructions for installing the `bib-dedupe` library on different platforms, including Windows, MacOS, and Linux. Follow the steps for your operating system.

Installing Python
----------------------------

**Windows:** Open Command Prompt and check the installed version with
``python --version``. Install Python 3.10 or newer from
https://python.org/downloads if needed. During installation, enable the option
to add Python to your ``PATH``.

**MacOS:** Open Terminal and check the installed version with
``python --version``. Install Python 3.10 or newer if needed, for example by
using the official Python installer or Miniconda.

**Linux:** Check the installed version with ``python3 --version``. Use your
distribution's package manager to install Python 3.10 or newer if needed. For
example, on Ubuntu or Debian:

.. code-block:: bash

   sudo apt update
   sudo apt install python3 python3-pip

Installing pip
--------------

`pip` is automatically installed with Python versions 3.4 and above when using the official Python installer for Windows and MacOS, and through package managers for Linux distributions. If you need to manually install or upgrade `pip`, you can do so by running:

.. code-block:: bash

   python3 -m ensurepip --upgrade

Installing bib-dedupe
---------------------

With Python 3.10+ and `pip` installed, install the package for your use case:

1. Open the Command Prompt (Windows) or Terminal (MacOS/Linux).
2. For the Python API, install `bib-dedupe` using pip:

.. code-block:: bash

   pip install bib-dedupe

For command-line use, including BibTeX/CSV file I/O, install the ``cli`` extra:

.. code-block:: bash

   pip install 'bib-dedupe[cli]'

Starting bib-dedupe
-------------------

After installation, you can start using `bib-dedupe` in a Python script, Jupyter notebook, or another Python package. To use `bib-dedupe` in a Python script, you can create a new file (e.g., `deduplication.py`) with the following content:

.. code-block:: python

   import pandas as pd
   from bib_dedupe.bib_dedupe import merge

   # Load your bibliographic dataset into a pandas DataFrame
   records_df = pd.read_csv("records.csv")

   # Get the merged_df
   merged_df = merge(records_df)

   merged_df.to_csv("merged_records.csv", index=False)


Replace `records.csv` with the path to your bibliographic dataset. Run the script using the following command:

.. code-block:: bash

   python deduplication.py
