"""零依赖 .env 加载器单测。"""
import os

from world_engine.config.dotenv import load_dotenv


def test_load_dotenv_parses_and_skips_comments(tmp_path, monkeypatch):
    monkeypatch.delenv("WE_TEST_A", raising=False)
    monkeypatch.delenv("WE_TEST_B", raising=False)
    p = tmp_path / ".env"
    p.write_text(
        "# 注释行\n\nWE_TEST_A=hello\nWE_TEST_B = \"with spaces\"\nbad_line_no_eq\n",
        encoding="utf-8",
    )
    assert load_dotenv(p) is True
    assert os.environ["WE_TEST_A"] == "hello"
    assert os.environ["WE_TEST_B"] == "with spaces"  # 引号被剥、两侧空白去除


def test_load_dotenv_does_not_override_existing(tmp_path, monkeypatch):
    monkeypatch.setenv("WE_TEST_C", "real")
    p = tmp_path / ".env"
    p.write_text("WE_TEST_C=fromfile\n", encoding="utf-8")
    load_dotenv(p)  # 默认不覆盖
    assert os.environ["WE_TEST_C"] == "real"
    load_dotenv(p, override=True)  # 显式覆盖
    assert os.environ["WE_TEST_C"] == "fromfile"


def test_load_dotenv_missing_file_is_noop(tmp_path):
    assert load_dotenv(tmp_path / "nope.env") is False
