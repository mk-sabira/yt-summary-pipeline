"""Retries, model fallback, timeouts, and the cost of rejected answers."""
import json
from types import SimpleNamespace

import httpx2
import pytest
from google.genai import errors

from src import llm, main, translate
from src.metrics import Usage
from src.summarize import summarize
from src.transcript.base import LLMUnavailable, Segment

SEGMENTS = [Segment(0, 10, "we multiply the two matrices now")]
GOOD = json.dumps({"summary": "s", "key_points": [{"time": "00:00", "text": "p"}]})


def fake_gemini(monkeypatch, replies):
    """Each reply is an exception or a text. Every answer uses 1000 input and 100 output tokens
    (60 visible + 40 thinking). Returns the list of models called and the client options."""
    models, options, replies = [], {}, list(replies)

    def generate_content(model, contents, config):
        models.append(model)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        meta = SimpleNamespace(
            prompt_token_count=1000, candidates_token_count=60, thoughts_token_count=40
        )
        return SimpleNamespace(text=reply, usage_metadata=meta)

    def client(**kw):
        options.update(kw)
        return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))

    monkeypatch.setattr(llm.genai, "Client", client)
    return models, options


def busy():
    return errors.ServerError(503, {"error": {"message": "busy"}})


def test_503_three_times_switches_model_and_uses_its_price(monkeypatch):
    models, _ = fake_gemini(monkeypatch, [busy(), busy(), busy(), "ok"])
    usage = Usage()
    assert llm.ask("p", usage) == "ok"
    assert models == ["main-model"] * 3 + ["backup-model"]
    assert usage.models == ["backup-model"]
    assert usage.cost == pytest.approx(1000 / 1e6 * 0.5 + 100 / 1e6 * 5)


def test_missing_fallback_price_uses_main_price(monkeypatch):
    monkeypatch.delenv("LLM_FALLBACK_PRICE_IN_PER_M")
    usage = Usage()
    usage.add("backup-model", 1000, 100)
    assert usage.cost == pytest.approx(0.002)


def test_timeout_is_set_and_switches_model_without_waiting_again(monkeypatch):
    models, options = fake_gemini(monkeypatch, [httpx2.ReadTimeout("slow"), "ok"])
    llm.ask("p", Usage())
    assert models == ["main-model", "backup-model"]
    assert options["http_options"].timeout == llm.TIMEOUT_SECONDS * 1000


def test_lost_connection_gives_a_clean_error(monkeypatch):
    fake_gemini(monkeypatch, [httpx2.ConnectError("down")] * 6)
    with pytest.raises(LLMUnavailable):
        llm.ask("p", Usage())


def test_rejected_answer_is_counted(monkeypatch):
    fake_gemini(monkeypatch, ["not json", GOOD])
    usage = Usage()
    assert summarize(SEGMENTS, "en", usage)["summary"] == "s"
    assert (usage.tokens_in, usage.tokens_out) == (2000, 200)


def test_tokens_survive_when_the_step_fails(monkeypatch):
    fake_gemini(monkeypatch, ["not json", "not json"])
    usage = Usage()
    with pytest.raises(ValueError):
        summarize(SEGMENTS, "en", usage)
    assert usage.tokens_in == 2000


def test_translation_with_missing_lines_is_rejected_then_counted(monkeypatch):
    fake_gemini(monkeypatch, ["[]", '[{"i": 0, "t": "نص"}]'])
    usage = Usage()
    assert translate.translate_segments(SEGMENTS, "ar", usage)[0].text == "نص"
    assert usage.tokens_in == 2000


def run_main(monkeypatch, source="captions (en, manual)", replies=(GOOD,)):
    fake_gemini(monkeypatch, replies)
    monkeypatch.setattr(main, "get_transcript", lambda v, lang: (source, SEGMENTS))
    return main.run("https://youtu.be/BrUKZ4ieH2Q", "en")


def test_output_names_the_model_and_a_repeat_comes_from_the_cache(monkeypatch):
    first = run_main(monkeypatch)
    assert first["summary_model"] == "main-model"
    assert first["translation_models"] == []
    assert first["metrics"]["cost_usd"] == pytest.approx(0.002)
    assert run_main(monkeypatch, replies=[])["cached"] is True


def test_speech_recognition_cost_is_added(monkeypatch):
    out = run_main(monkeypatch, source="speech_recognition (x)")
    assert out["metrics"]["asr_cost_usd"] == pytest.approx(10 / 60 * 0.01, abs=1e-6)


def test_failed_translation_is_still_counted(monkeypatch):
    fake_gemini(monkeypatch, [GOOD, "bad", "bad"])
    monkeypatch.setattr(main, "get_transcript", lambda v, lang: ("captions", SEGMENTS))
    out = main.run("https://youtu.be/BrUKZ4ieH2Q", "ar")
    assert out["translation_status"].startswith("failed")
    assert out["metrics"]["tokens_in"] == 3000


def test_shortened_test_runs_never_reach_the_cache(monkeypatch):
    monkeypatch.setenv("ASR_MAX_SECONDS", "180")
    run_main(monkeypatch)
    monkeypatch.delenv("ASR_MAX_SECONDS")
    assert run_main(monkeypatch)["cached"] is False


def test_out_saves_the_full_result_also_from_the_cache(monkeypatch, tmp_path, capsys):
    fake_gemini(monkeypatch, [GOOD, '[{"i": 0, "t": "نضرب المصفوفتين"}]'])
    monkeypatch.setattr(main, "get_transcript", lambda v, lang: ("captions", SEGMENTS))
    args = ["main", "https://youtu.be/BrUKZ4ieH2Q", "--lang", "ar"]

    for cached in (False, True):
        path = tmp_path / f"cached_{cached}.json"
        monkeypatch.setattr("sys.argv", args + ["--out", str(path)])
        assert main.main() == 0
        screen = capsys.readouterr()
        text = path.read_text(encoding="utf-8")
        saved = json.loads(text)
        assert saved["cached"] is cached
        assert saved["transcript"] == [
            {"start": 0, "duration": 10, "text": "we multiply the two matrices now"}
        ]
        assert saved["translation"] == [{"start": 0, "duration": 10, "text": "نضرب المصفوفتين"}]
        assert "نضرب" in text  # readable Arabic, not \\u escapes
        assert str(path) in screen.err
        assert "transcript" not in json.loads(screen.out)  # screen output is unchanged
