import json
import time
import urllib.parse

import pytest

from ebooks import __main__ as cli
from ebooks import x


def test_pkce_matches_rfc7636_example():
    assert x.challenge_for("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk") == \
        "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


def test_authorize_url_has_scopes_and_s256():
    q = urllib.parse.parse_qs(urllib.parse.urlparse(
        x.authorize_url("cid", x.DEFAULT_REDIRECT, "st", "ch")).query)
    assert q["scope"] == [x.SCOPES]
    assert q["code_challenge_method"] == ["S256"]
    assert q["redirect_uri"] == [x.DEFAULT_REDIRECT]


def test_parse_redirect_checks_state():
    assert x.parse_redirect("http://127.0.0.1:8765/callback?state=s&code=abc", "s") == "abc"
    with pytest.raises(SystemExit):
        x.parse_redirect("http://127.0.0.1:8765/callback?state=evil&code=abc", "s")


@pytest.fixture
def fake_x(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(x, "TOKENS", tmp_path / ".tokens.json")
    monkeypatch.setattr(x, "REFRESH_OUT", tmp_path / ".refresh_token")
    monkeypatch.setenv("X_CLIENT_ID", "cid")
    monkeypatch.setenv("X_CLIENT_SECRET", "sec")
    calls = []

    def fake_request(url, data, headers):
        calls.append((url, data, headers))
        if url == x.TOKEN_URL:
            n = sum(1 for c in calls if c[0] == x.TOKEN_URL)
            return {"access_token": f"at{n}", "refresh_token": f"rt{n}", "expires_in": 7200,
                    "scope": x.SCOPES}
        return {"data": {"id": "123", "text": json.loads(data)["text"]}}

    monkeypatch.setattr(x, "_request", fake_request)
    return calls


def test_refresh_rotates_and_writes_new_token(fake_x, monkeypatch):
    monkeypatch.setenv("X_REFRESH_TOKEN", "old")
    cli.main(["refresh"])
    sent = urllib.parse.parse_qs(fake_x[0][1].decode())
    assert sent["refresh_token"] == ["old"]
    assert fake_x[0][2]["Authorization"].startswith("Basic ")
    assert x.REFRESH_OUT.read_text() == "rt1"


def test_tweet_refreshes_when_expired_then_posts(fake_x, monkeypatch, capsys):
    Chain = cli.Chain
    Chain().train(["the horse sells ebooks online", "the bot sells ebooks badly"]).save("model.json")
    x.TOKENS.write_text(json.dumps({"access_token": "stale", "refresh_token": "r0",
                                    "expires_at": time.time() - 10}))
    monkeypatch.setattr(Chain, "make_sentence", lambda self, **k: "the bot sells ebooks online")
    cli.main(["tweet"])
    assert fake_x[0][0] == x.TOKEN_URL
    assert fake_x[1][0] == x.TWEET_URL and fake_x[1][2]["Authorization"] == "Bearer at1"
    assert "posted 123" in capsys.readouterr().out


def test_403_gives_permission_hint():
    assert "Read and write" in str(x.XError(403, '{"title":"Forbidden"}'))


def test_auth_flow_exchanges_pasted_code(fake_x, monkeypatch, capsys):
    real = cli.secrets.token_urlsafe
    monkeypatch.setattr(cli.secrets, "token_urlsafe", lambda n=16: "STATE" if n == 16 else real(n))
    monkeypatch.setattr(cli.webbrowser, "open", lambda url: None)
    monkeypatch.setattr("builtins.input", lambda prompt="": x.DEFAULT_REDIRECT + "?state=STATE&code=CODE")
    cli.main(["auth"])
    form = urllib.parse.parse_qs(fake_x[0][1].decode())
    assert form["grant_type"] == ["authorization_code"] and form["code"] == ["CODE"]
    assert len(form["code_verifier"][0]) >= 43
    assert json.loads(x.TOKENS.read_text())["access_token"] == "at1"
    assert "Logged in" in capsys.readouterr().out
