"""Shared test data: the sample models and videos that SLEAP publishes."""

import hashlib
import tarfile
import urllib.request
from pathlib import Path

import pytest

SAMPLES_URL = (
    "https://files.pythonhosted.org/packages/d0/40/"
    "b98fe51f176ded8ed99c1c58eeb4b74e9834fcd1f01e6a257f075860109f/sleap_nn-0.3.5.tar.gz"
)
SAMPLES_SHA256 = "558fccae75ebbec5848e82ff3ac744cfa8d226ee9449d3f46df13a36fb70c46d"


@pytest.fixture(scope="session")
def sleap_samples(request: pytest.FixtureRequest) -> Path:
    """Folder with SLEAP's sample data, downloaded once and kept in pytest's cache."""
    cache = request.config.cache.mkdir("sleap-samples")
    archive = cache / "sleap_nn-0.3.5.tar.gz"
    if not archive.exists():
        with urllib.request.urlopen(SAMPLES_URL, timeout=60) as response:
            content = response.read()
        assert hashlib.sha256(content).hexdigest() == SAMPLES_SHA256, "Unexpected download"
        archive.write_bytes(content)

    assets = cache / "sleap_nn-0.3.5" / "tests" / "assets"
    if not assets.exists():
        with tarfile.open(archive) as tar:
            tar.extractall(cache, filter="data")
    return assets
