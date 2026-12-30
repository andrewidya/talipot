import sys

import pytest

from talipot.mcp.stdio import _remote_url


def test_stdio_proxy_reads_only_environment(monkeypatch) -> None:
    monkeypatch.setenv("TALIPOT_URL", "https://rag.example.test")
    monkeypatch.setenv("TALIPOT_API_KEY", "tlpt_example")
    assert _remote_url() == "https://rag.example.test/mcp"


def test_stdio_proxy_accepts_an_existing_mcp_endpoint(monkeypatch) -> None:
    monkeypatch.setenv("TALIPOT_URL", "https://rag.example.test/mcp")
    monkeypatch.setenv("TALIPOT_API_KEY", "tlpt_example")
    assert _remote_url() == "https://rag.example.test/mcp"


def test_stdio_proxy_requires_environment(monkeypatch) -> None:
    monkeypatch.delenv("TALIPOT_URL", raising=False)
    monkeypatch.delenv("TALIPOT_API_KEY", raising=False)
    with pytest.raises(RuntimeError):
        _remote_url()


def test_stdio_proxy_does_not_read_command_line_secret(monkeypatch) -> None:
    monkeypatch.setenv("TALIPOT_URL", "https://rag.example.test")
    monkeypatch.setenv("TALIPOT_API_KEY", "tlpt_environment")
    monkeypatch.setattr(sys, "argv", ["stdio", "tlpt_argv_secret"])
    assert _remote_url() == "https://rag.example.test/mcp"


def test_stdio_proxy_rejects_legacy_environment(monkeypatch) -> None:
    monkeypatch.delenv("TALIPOT_URL", raising=False)
    monkeypatch.delenv("TALIPOT_API_KEY", raising=False)
    monkeypatch.setenv("RAG_BRAIN_URL", "https://rag.example.test")
    monkeypatch.setenv("RAG_BRAIN_API_KEY", "rbk_legacy")

    with pytest.raises(RuntimeError, match="TALIPOT_URL"):
        _remote_url()
