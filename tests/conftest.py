"""What more than one test file uses."""

import pytest

from lhb import new


@pytest.fixture
def root(tmp_path):
    """A folder with one source language and nothing else."""
    new.language(tmp_path, "en", "English", "English", "eng", "Latn")
    return tmp_path
