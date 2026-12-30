from ebooks.llm import english, grams, ok, pick


def test_filter():
    assert ok("why is my fridge making the windows startup sound")
    for bad in ("check https://x.co now ok", "hey @bob what is up", "free nudes in bio today",
                "I saw Taylor Swift at the bank", "too short", "<think> </think> I am back again",
                "BREAKING the president has resigned today", "and here is why 2/5"):
        assert not ok(bad), bad


def test_copies_are_caught():
    real = grams("the horse is not ready to talk about the bank")
    assert grams("honestly the horse is not ready to talk") & real
    assert not grams("the horse is ready and the bank is not") & real
    assert grams("Go to bed") == grams("go to bed!")


def test_english():
    assert english("god everyone is such a bad driver except for me")
    assert not english("Il me faut de la ventoline, j'suis pas bien.")


def test_pick_caps_users_and_years():
    rows = [("a", f"this is tweet number {w} for me", 100 + i, "2015-01-01")
            for i, w in enumerate(["one", "two", "three"])]
    rows.append(("b", "this old one is still a good tweet", 5, "2009-01-01"))
    got = pick(rows, per_user=2, per_year=2)
    assert got == ["this is tweet number three for me", "this is tweet number two for me",
                   "this old one is still a good tweet"]
    assert pick(rows + [("c", "This one is typed like a letter to the bank", 500, "2015-01-01")],
                per_user=1, per_year=9, casual=True) == got[:1] + got[2:]


def test_queue(tmp_path, monkeypatch):
    from ebooks import __main__ as cli
    q = tmp_path / "queue.txt"
    monkeypatch.setattr(cli, "QUEUE", q)
    assert cli.queued(3) is None
    q.write_text("one\n\ntwo\n")
    assert (cli.queued(0), cli.queued(3)) == ("one", "two")
