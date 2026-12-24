import sys

import pytest

from app.mcp.stdio import _remote_url


def test_stdio_proxy_reads_only_environment(monkeypatch) -> None:
    monkeypatch.setenv("RAG_BRAIN_URL", "https://rag.example.test")
    monkeypatch.setenv("RAG_BRAIN_API_KEY", "rbk_example")
    assert _remote_url() == "https://rag.example.test/mcp"


def test_stdio_proxy_accepts_an_existing_mcp_endpoint(monkeypatch) -> None:
    monkeypatch.setenv("RAG_BRAIN_URL", "https://rag.example.test/mcp")
    monkeypatch.setenv("RAG_BRAIN_API_KEY", "rbk_example")
    assert _remote_url() == "https://rag.example.test/mcp"


def test_stdio_proxy_requires_environment(monkeypatch) -> None:
    monkeypatch.delenv("RAG_BRAIN_URL", raising=False)
    monkeypatch.delenv("RAG_BRAIN_API_KEY", raising=False)
    with pytest.raises(RuntimeError):
        _remote_url()


def test_stdio_proxy_does_not_read_command_line_secret(monkeypatch) -> None:
    monkeypatch.setenv("RAG_BRAIN_URL", "https://rag.example.test")
    monkeypatch.setenv("RAG_BRAIN_API_KEY", "rbk_environment")
    monkeypatch.setattr(sys, "argv", ["stdio", "rbk_argv_secret"])
    assert _remote_url() == "https://rag.example.test/mcp"
