"""Fixtures communes aux tests."""

from __future__ import annotations

import pytest
from assemblee_fictive import sources_fictives
from dissidence.extraction import Sources


@pytest.fixture
def sources() -> Sources:
    return sources_fictives()
