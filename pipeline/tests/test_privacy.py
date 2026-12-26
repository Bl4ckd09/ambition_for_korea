"""Canaries for every model path. No network or model credentials required."""
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from counsel_deid import __main__ as cli, config, pipeline, privacy
from counsel_deid.clients.claude import ClaudeJSON
from counsel_deid.clients.jev import Jev
from counsel_deid.deid import presidio_stage, rewrite, sheet
from counsel_deid.evals import judge, lineup

RAW = "RAW_FAKE_921"
INTAKE = "INTAKE_FAKE_378"
TURNS = [["C", RAW]]
FORM = {"city": INTAKE}
DATA = Path(__file__).resolve().parents[1] / "data"


def sample():
    session = json.loads((DATA / "sessions.json").read_bytes())[0]
    sid = session["id"]
    return (session, json.loads((DATA / "intake.json").read_bytes())[sid],
            json.loads((DATA / "true_personas.json").read_bytes())[sid])


@pytest.mark.parametrize("change", ["turn", "gold", "intake", "persona", "pool", "flag"])
def test_changed_input_cannot_reuse_demo_id(change):
    session, form, persona = sample()
    pool = None
    if change == "turn":
        session["turns"][0][1] = RAW
    elif change == "gold":
        session["gold"]["clinical"][0]["fact"] = RAW
    elif change == "intake":
        form["city"] = INTAKE
    elif change == "persona":
        persona["city"] = INTAKE
    elif change == "pool":
        pool = (FORM,)
    else:
        session.update(synthetic=True, turns=TURNS)
    model, evaluator = Mock(), Mock()
    with pytest.raises(PermissionError) as exc:
        pipeline.run_session(session, form, persona, model, evaluator, config.Settings(), pool)
    assert not model.mock_calls and not evaluator.mock_calls
    assert RAW not in str(exc.value) and INTAKE not in str(exc.value)


def test_standalone_stages_cannot_send_to_injected_clients():
    model, evaluator = Mock(), Mock()
    calls = [
        lambda: pipeline.deidentify({"turns": TURNS}, FORM, model),
        lambda: pipeline.evaluate({"turns": TURNS}, {"original": TURNS}, {}, FORM, evaluator),
        lambda: sheet.build(model, TURNS, FORM, []),
        lambda: rewrite.rewrite(model, TURNS, FORM),
        lambda: judge.window_judge(evaluator, TURNS, []),
        lambda: judge.session_judge(evaluator, TURNS, []),
        lambda: judge.faithfulness(evaluator, TURNS, TURNS),
        lambda: lineup.attack(evaluator, RAW, []),
    ]
    for call in calls:
        with pytest.raises(PermissionError):
            call()
    assert not model.mock_calls and not evaluator.mock_calls


def test_standalone_clients_block_before_transport():
    sdk, opener = Mock(), Mock()
    jev = Jev("fake", opener=opener)
    fallback = judge.ClaudeJudge("fake", client=sdk)
    calls = [
        lambda: ClaudeJSON("fake", client=sdk)(RAW, INTAKE, {}),
        lambda: ClaudeJSON("fake", fallbacks="off", client=sdk)(RAW, INTAKE, {}),
        lambda: fallback.probabilities(FORM, {"q": RAW}),
        lambda: fallback.distribution(FORM, RAW, {"a": INTAKE}),
        lambda: jev.probabilities(FORM, {"q": RAW}),
        lambda: jev.distribution(FORM, RAW, {"a": INTAKE}),
        lambda: jev._post(FORM, {"q": RAW}),
    ]
    for call in calls:
        with pytest.raises(PermissionError):
            call()
    assert not sdk.mock_calls and not opener.mock_calls


@pytest.mark.parametrize("arg", ["sessions", "intake", "personas", "pool"])
def test_cli_checks_all_inputs_before_creating_clients(tmp_path, monkeypatch, arg):
    altered = tmp_path / "altered"
    altered.write_text(json.dumps(FORM))
    model, evaluator = Mock(), Mock()
    monkeypatch.setattr(cli, "ClaudeJSON", model)
    monkeypatch.setattr(cli, "make_judge", evaluator)
    monkeypatch.setattr(config, "load", lambda **kw: config.Settings())
    with pytest.raises(PermissionError):
        cli.main(["run", "--" + arg, str(altered), "--out", str(tmp_path / "output")])
    assert not model.mock_calls and not evaluator.mock_calls


def test_failed_approved_run_closes_access(monkeypatch):
    monkeypatch.setattr(presidio_stage, "deidentify", lambda turns: (turns, []))
    model = Mock(side_effect=RuntimeError("synthetic transport failure"))
    with pytest.raises(RuntimeError, match="synthetic transport failure"):
        pipeline.run_session(*sample(), model, Mock(), config.Settings())
    model.assert_called_once()
    with pytest.raises(PermissionError):
        privacy.require_demo()


@pytest.mark.parametrize("collection", [list, tuple])
def test_explicit_pool_requires_exact_demo_contents(collection):
    from counsel_deid.personas import load_pool
    supplied = collection(load_pool())
    approved = privacy.demo_inputs(*sample(), supplied)[-1]
    assert approved == tuple(supplied)
    assert approved[0] is not supplied[0]
    altered = collection([{**supplied[0], "city": INTAKE}, *supplied[1:]])
    with pytest.raises(PermissionError):
        privacy.demo_inputs(*sample(), altered)


def test_evaluate_uses_verified_default_pool(offline_transport, monkeypatch):
    from conftest import FakeJudge
    from counsel_deid.personas import load_pool
    session, _, persona = sample()
    stages = dict.fromkeys(pipeline.STAGES, session["turns"])
    builds = Mock(wraps=lineup.build)
    monkeypatch.setattr(lineup, "build", builds)
    pipeline.evaluate(session, stages, {}, persona, FakeJudge(), seeds=(1,))
    decoys = builds.call_args.args[1]
    assert decoys == load_pool() and decoys[0] is not load_pool()[0]
    monkeypatch.setitem(privacy._PINS, "nemotron_pool.jsonl.gz", "changed")
    judge_spy = Mock()
    with pytest.raises(PermissionError):
        pipeline.evaluate(session, stages, {}, persona, judge_spy)
    assert not judge_spy.mock_calls
