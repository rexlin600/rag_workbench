from unittest.mock import patch

import pytest

from foundation.domains.pipeline.schemas.dto.load_config_dto import LoaderConfig


def _make_config(params=None):
    return LoaderConfig(
        id="csv_loader",
        name="CSVLoader",
        file_types=[".csv"],
        params=params or {},
        enable=True,
    )


class TestCSVLoaderFileTypes:
    def test_file_types_include_csv(self):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader
        assert ".csv" in CSVLoader.file_types()


class TestCSVLoaderLoad:
    def test_load_basic_csv_returns_documents(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_text("name,age\nAlice,30\nBob,25\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        docs = loader.load(str(f))

        assert len(docs) >= 2

    def test_load_returns_metadata_with_file_type(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_text("col\nval\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        docs = loader.load(str(f))

        assert docs[0].metadata["file_type"] == "csv"
        assert docs[0].metadata["source"] == str(f)

    def test_load_with_custom_delimiter(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_text("name;age\nAlice;30\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        docs = loader.load(str(f), csv_args={"delimiter": ";"})

        assert len(docs) >= 1

    def test_load_raises_for_nonexistent_file(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        loader = CSVLoader("csv_loader", _make_config())
        with pytest.raises(FileNotFoundError):
            loader.load(str(tmp_path / "no_file.csv"))

    def test_load_raises_for_unsupported_extension(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "data.txt"
        f.write_text("col\nval\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        with pytest.raises(ValueError):
            loader.load(str(f))

    def test_load_raises_when_encoding_not_string(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_text("a\n1\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        with pytest.raises(ValueError, match="encoding"):
            loader.load(str(f), encoding=123)

    def test_load_raises_when_source_column_not_string(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_text("col\nval\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        with pytest.raises(ValueError, match="source_column"):
            loader.load(str(f), source_column=123)

    def test_load_raises_when_metadata_columns_not_list(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_text("col\nval\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        with pytest.raises(ValueError, match="metadata_columns"):
            loader.load(str(f), metadata_columns="col1,col2")

    def test_load_raises_when_csv_args_not_dict(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_text("col\nval\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        with pytest.raises(ValueError, match="csv_args"):
            loader.load(str(f), csv_args="delimiter=,")

    def test_load_raises_when_fieldnames_not_list(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_text("col\nval\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        with pytest.raises(ValueError, match="fieldnames"):
            loader.load(str(f), csv_args={"fieldnames": "col1,col2"})

    def test_load_source_column_with_comma_takes_first(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_text("name,age\nAlice,30\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        docs = loader.load(str(f), source_column="name,age")
        assert len(docs) >= 1

    def test_load_raises_when_source_column_not_in_fieldnames(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_text("Alice,30\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        with pytest.raises(ValueError, match="source_column"):
            loader.load(str(f), source_column="missing_col", csv_args={"fieldnames": ["name", "age"]})

    def test_load_raises_when_metadata_columns_not_in_fieldnames(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_text("Alice,30\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        with pytest.raises(ValueError, match="metadata_columns"):
            loader.load(str(f), metadata_columns=["bad_col"], csv_args={"fieldnames": ["name", "age"]})

    def test_load_empty_fieldnames_list_skips(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_text("name,age\nAlice,30\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        docs = loader.load(str(f), csv_args={"fieldnames": []})
        assert len(docs) >= 1

    def test_load_raises_when_escapechar_not_single_char(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_text("col\nval\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        with pytest.raises(ValueError, match="escapechar"):
            loader.load(str(f), csv_args={"escapechar": "ab"})

    def test_load_with_metadata_columns(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_text("name,age,city\nAlice,30,Beijing\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        docs = loader.load(str(f), metadata_columns=["age"])
        assert len(docs) >= 1

    def test_load_raises_when_metadata_columns_contain_non_string(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_text("col\nval\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        with pytest.raises(ValueError, match="metadata_columns"):
            loader.load(str(f), metadata_columns=[1, 2])

    def test_load_raises_when_fieldnames_contain_non_string(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_text("col\nval\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        with pytest.raises(ValueError, match="fieldnames"):
            loader.load(str(f), csv_args={"fieldnames": [1, 2]})

    def test_load_raises_when_delimiter_not_string(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_text("col\nval\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        with pytest.raises(ValueError, match="delimiter"):
            loader.load(str(f), csv_args={"delimiter": 44})

    def test_load_raises_when_quotechar_not_string(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_text("col\nval\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        with pytest.raises(ValueError, match="quotechar"):
            loader.load(str(f), csv_args={"quotechar": 39})

    def test_load_with_none_delimiter_uses_default(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_text("name,age\nAlice,30\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        docs = loader.load(str(f), csv_args={"delimiter": None})
        assert len(docs) >= 1

    def test_load_with_none_quotechar_uses_default(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_text("name,age\nAlice,30\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        docs = loader.load(str(f), csv_args={"quotechar": None})
        assert len(docs) >= 1

    def test_load_with_valid_escapechar(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_text("name,age\nAlice,30\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        docs = loader.load(str(f), csv_args={"escapechar": "\\"})
        assert len(docs) >= 1

    def test_load_with_none_escapechar_passes(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_text("name,age\nAlice,30\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        docs = loader.load(str(f), csv_args={"escapechar": None})
        assert len(docs) >= 1

    def test_load_with_valid_fieldnames(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_text("Alice,30\nBob,25\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        docs = loader.load(str(f), csv_args={"fieldnames": ["name", "age"]})
        assert len(docs) >= 1

    def test_load_encoding_metadata_in_result(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_text("col\nval\n", encoding="utf-8")

        loader = CSVLoader("csv_loader", _make_config())
        docs = loader.load(str(f))
        assert docs[0].metadata["encoding"] == "utf-8"

    def test_load_encoding_error_triggers_autodetect(self, tmp_path):
        from unittest.mock import MagicMock

        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_bytes("name,age\nAlice,30\n".encode("gbk"))

        loader = CSVLoader("csv_loader", _make_config())
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.csv_loader.LangChainCSVLoader"
        ) as MockLoader:
            utf8_instance = MagicMock()
            utf8_instance.load.side_effect = UnicodeDecodeError("utf-8", b"", 0, 1, "reason")

            gbk_instance = MagicMock()
            fake_doc = MagicMock()
            fake_doc.page_content = "name: Alice"
            fake_doc.metadata = {}
            gbk_instance.load.return_value = [fake_doc]

            MockLoader.side_effect = [utf8_instance, gbk_instance]

            with patch("chardet.detect", return_value={"encoding": "gbk", "confidence": 0.9}):
                docs = loader.load(str(f), encoding="utf-8")

        assert len(docs) >= 1

    def test_load_encoding_error_all_encodings_fail_raises(self, tmp_path):
        from unittest.mock import MagicMock

        from foundation.engine.processing.loader.strategies.langchain.csv_loader import CSVLoader

        f = tmp_path / "test.csv"
        f.write_bytes(b"col\nval\n")

        loader = CSVLoader("csv_loader", _make_config())
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.csv_loader.LangChainCSVLoader"
        ) as MockLoader:
            bad_instance = MagicMock()
            bad_instance.load.side_effect = UnicodeDecodeError("utf-8", b"", 0, 1, "reason")
            MockLoader.return_value = bad_instance

            with patch("chardet.detect", return_value={"encoding": "ascii", "confidence": 0.5}):
                with pytest.raises(RuntimeError):
                    loader.load(str(f), encoding="utf-8")
