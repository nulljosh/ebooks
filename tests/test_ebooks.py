import json
import random

from ebooks import corpus
from ebooks.markov import Chain


def test_clean_strips_links_mentions_hashtags():
    assert corpus.clean("hey @bob look https://x.co/abc #cool &amp; stuff") == "hey look cool & stuff"


def test_x_archive_skips_retweets(tmp_path):
    f = tmp_path / "tweets.js"
    data = [
        {"tweet": {"full_text": "my own words here."}},
        {"tweet": {"full_text": "RT @someone: not mine"}},
    ]
    f.write_text("window.YTD.tweets.part0 = " + json.dumps(data))
    assert corpus.load(f) == ["my own words here."]


def test_generates_new_sentences_that_fit_a_tweet():
    sents = corpus.load("corpus/sample.txt")
    chain = Chain().train(sents)
    rng = random.Random(42)
    out = [chain.make_sentence(rng=rng) for _ in range(20)]
    out = [o for o in out if o]
    assert out, "should generate something"
    for s in out:
        assert len(s) <= 280
        assert s.lower() not in chain.sentences


def test_save_load_roundtrip(tmp_path):
    chain = Chain().train(["the horse sells ebooks", "the horse is famous"])
    p = tmp_path / "m.json"
    chain.save(p)
    loaded = Chain.load(p)
    assert dict(loaded.model) .keys() == dict(chain.model).keys()
    assert loaded.sentences == chain.sentences
