import socket

import pytest


@pytest.fixture(autouse=True)
def offline_and_isolated(monkeypatch, tmp_path):
    """No test may open a network connection, use real prices/switches, or touch the real cache."""

    def refuse(*args, **kwargs):
        raise AssertionError("a test tried to use the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.setattr("src.cache.DB_PATH", str(tmp_path / "test_cache.db"))
    monkeypatch.setattr("src.main.OUTPUT_DIR", str(tmp_path / "output"))
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    monkeypatch.setenv("SUPADATA_API_KEY", "fake-key")
    monkeypatch.setenv("GEMINI_MODEL", "main-model")
    monkeypatch.setenv("GEMINI_FALLBACK_MODEL", "backup-model")
    monkeypatch.setenv("LLM_PRICE_IN_PER_M", "1")
    monkeypatch.setenv("LLM_PRICE_OUT_PER_M", "10")
    monkeypatch.setenv("LLM_FALLBACK_PRICE_IN_PER_M", "0.5")
    monkeypatch.setenv("LLM_FALLBACK_PRICE_OUT_PER_M", "5")
    monkeypatch.setenv("ASR_PRICE_PER_MIN", "0.01")
    monkeypatch.delenv("SKIP_SOURCES", raising=False)
    monkeypatch.delenv("ASR_MAX_SECONDS", raising=False)
