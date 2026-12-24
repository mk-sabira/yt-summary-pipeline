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


def run_cli(monkeypatch, *extra):
    fake_gemini(monkeypatch, [GOOD])
    monkeypatch.setattr(main, "get_transcript", lambda v, lang: ("captions", SEGMENTS))
    monkeypatch.setattr("sys.argv", ["main", "https://youtu.be/BrUKZ4ieH2Q", *extra])
    return main.main()


def test_every_run_saves_the_full_result_also_from_the_cache(monkeypatch, tmp_path, capsys):
    path = tmp_path / "output" / "BrUKZ4ieH2Q_en.json"
    for cached in (False, True):
        assert run_cli(monkeypatch) == 0
        saved = json.loads(path.read_text(encoding="utf-8"))
        assert saved["cached"] is cached
        assert saved["transcript"][0]["text"] == SEGMENTS[0].text
        screen = capsys.readouterr()
        assert f"Saved full result: {path}\n" in screen.err
        assert "transcript" not in json.loads(screen.out)


@pytest.mark.parametrize("switch,value", [("SKIP_SOURCES", "captions"), ("ASR_MAX_SECONDS", "180")])
def test_shortened_run_does_not_overwrite_the_full_file(monkeypatch, tmp_path, switch, value):
    run_cli(monkeypatch)
    full = tmp_path / "output" / "BrUKZ4ieH2Q_en.json"
    before = full.read_bytes()
    monkeypatch.setenv(switch, value)
    assert run_cli(monkeypatch) == 0
    assert (tmp_path / "output" / "BrUKZ4ieH2Q_en_partial.json").exists()
    assert full.read_bytes() == before


def test_automatic_saving_failure_only_warns(monkeypatch, tmp_path, capsys):
    (tmp_path / "output").write_text("a file is in the way")
    assert run_cli(monkeypatch) == 0
    screen = capsys.readouterr()
    assert screen.err.count("Warning: could not save") == 1
    assert json.loads(screen.out)["summary"] == "s"


def test_out_replaces_the_automatic_file(monkeypatch, tmp_path):
    assert run_cli(monkeypatch, "--out", str(tmp_path / "mine.json")) == 0
    assert (tmp_path / "mine.json").exists()
    assert not (tmp_path / "output").exists()


def test_out_failure_is_an_error(monkeypatch, tmp_path, capsys):
    assert run_cli(monkeypatch, "--out", str(tmp_path / "missing" / "mine.json")) == 1
    assert "Error: could not save" in capsys.readouterr().err


ENGLISH = [Segment(i, 1, f"line number {i}") for i in range(474)]


def translated(lines):
    """Fake translation answers, in the same batches of 200 that the code sends."""
    return [
        json.dumps([{"i": i, "t": "سطر"} for i in range(min(200, lines - start))])
        for start in range(0, lines, 200)
    ]


def run_arabic(monkeypatch, segments, replies):
    models, _ = fake_gemini(monkeypatch, replies)
    monkeypatch.setattr(main, "get_transcript", lambda v, lang: ("captions (en, manual)", segments))
    return main.run("https://youtu.be/BrUKZ4ieH2Q", "ar"), len(models)


def assert_fully_translated(result):
    assert result["translation_status"] == "translated"
    assert result["translation_models"] == ["main-model"]
    assert len(result["translation"]) == len(result["transcript"]) == 474


def test_translation_is_the_same_fresh_and_from_the_cache(monkeypatch):
    fresh, _ = run_arabic(monkeypatch, ENGLISH, [GOOD, *translated(474)])
    again, calls = run_arabic(monkeypatch, ENGLISH, [])
    assert (fresh["cached"], again["cached"], calls) == (False, True, 0)
    assert_fully_translated(fresh)
    assert_fully_translated(again)


@pytest.mark.parametrize("damage", [
    {"translation_status": "not needed (transcript already in target language)"},
    {"translation_status": "failed: batch invalid"},
    {"translation_status": None},  # saved before translation existed
    {"translation": [{"start": 0, "duration": 1, "text": "سطر"}]},  # incomplete
])
def test_cached_result_without_its_translation_is_recomputed(monkeypatch, damage):
    fresh, _ = run_arabic(monkeypatch, ENGLISH, [GOOD, *translated(474)])
    old = {**fresh, "translation": None, "translation_models": [], **damage}
    if old["translation_status"] is None:
        for field in ("translation_status", "translation", "translation_models"):
            del old[field]
    main.cache.put("BrUKZ4ieH2Q:ar", old)

    result, calls = run_arabic(monkeypatch, ENGLISH, [GOOD, *translated(474)])
    assert result["cached"] is False and calls == 4
    assert_fully_translated(result)
    assert run_arabic(monkeypatch, ENGLISH, [])[0]["cached"] is True  # repaired for next time


def test_cached_arabic_transcript_needs_no_translation(monkeypatch):
    arabic = [Segment(0, 10, "نضرب المصفوفتين الآن معا")]
    run_arabic(monkeypatch, arabic, [GOOD])
    again, calls = run_arabic(monkeypatch, arabic, [])
    assert again["cached"] is True and calls == 0
    assert again["translation_status"].startswith("not needed")
