"""
Test configuration and fixtures for lite_data_hub tests.
All tests use mocks — no real DB / GPU / vector store connections required.
"""
import os
import tempfile

import pytest


@pytest.fixture
def tmp_txt_file():
    """Create a temporary text file for loader tests."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write("Hello world.\nThis is a test document for lite_data_hub.")
        path = f.name
    yield path
    os.unlink(path)


@pytest.fixture
def tmp_json_file():
    """Create a temporary JSON file for loader tests."""
    import json
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump({"text": "JSON document content", "title": "Test"}, f)
        path = f.name
    yield path
    os.unlink(path)


@pytest.fixture
def tmp_csv_file():
    """Create a temporary CSV file for loader tests."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, encoding="utf-8") as f:
        f.write("name,value\nfoo,1\nbar,2\n")
        path = f.name
    yield path
    os.unlink(path)


@pytest.fixture
def simple_documents():
    """Return a list of simple Document objects for chunk tests."""
    from lite_data_hub.models import Document
    return [
        Document(content="This is the first sentence. This is the second sentence.", metadata={}),
        Document(content="Another document with more content here.", metadata={}),
    ]
