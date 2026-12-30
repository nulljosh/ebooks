"""CLI.

  python -m ebooks consume corpus/sample.txt [more files...]   # build model.json
  python -m ebooks gen -n 10                                     # print fake tweets
  python -m ebooks auth                                          # log the bot account in (once)
  python -m ebooks tweet [--dry-run]                             # post one tweet
  python -m ebooks refresh                                       # get a fresh login (used by GitHub Actions)
"""
from __future__ import annotations

import argparse
import os
import secrets
import sys
import time
import webbrowser
from pathlib import Path

from . import corpus, x
from .markov import Chain

MODEL = os.environ.get("EBOOKS_MODEL", "model.json")
QUEUE = Path("queue.txt")  # tweets you approved, one per line (GitHub's runners can't run the LLM)


def queued(run: int) -> str | None:
    # ponytail: wraps after the last line and X rejects repeats, so top the file up before then
    lines = [s for s in QUEUE.read_text().splitlines() if s.strip()] if QUEUE.exists() else []
    return lines[run % len(lines)] if lines else None


def env(name: str) -> str:
    v = os.environ.get(name, "").strip()
    if not v:
        sys.exit(f"Missing {name}. Set it first, e.g.  export {name}=...")
    return v


def cmd_consume(a):
    sentences = []
    for f in a.files:
        got = corpus.load(f)
        print(f"{f}: {len(got)} sentences")
        sentences += got
    Chain(order=a.order).train(sentences).save(a.out)
    print(f"saved {a.out}")


def cmd_gen(a):
    chain = Chain.load(a.model)
    for _ in range(a.n):
        print(chain.make_sentence() or "(couldn't make one — corpus too small?)")


def cmd_auth(a):
    cid, csec = env("X_CLIENT_ID"), env("X_CLIENT_SECRET")
    verifier, challenge = x.pkce_pair()
    state = secrets.token_urlsafe(16)
    url = x.authorize_url(cid, a.redirect, state, challenge)
    print("\n1. Open this link (logged in as your BOT account — use a private window):\n")
    print("   " + url + "\n")
    try:
        webbrowser.open(url)
    except Exception:
        pass
    print("2. Click 'Authorize app'. Your browser will then show a 'can't connect' page. That's expected.")
    redirected = input("3. Copy the whole URL from the address bar and paste it here:\n> ")
    code = x.parse_redirect(redirected, state)
    tok = x.save_tokens(x.exchange_code(cid, csec, code, a.redirect, verifier))
    print(f"\n✓ Logged in. Saved {x.TOKENS} and {x.REFRESH_OUT}.")
    if "tweet.write" not in tok.get("scope", "tweet.write"):
        print("! This login can't post. Set your app to 'Read and write' and run auth again.")


def fresh_access_token() -> str:
    tok = x.load_tokens()
    if tok and tok.get("expires_at", 0) > time.time():
        return tok["access_token"]
    rt = os.environ.get("X_REFRESH_TOKEN") or (tok or {}).get("refresh_token")
    if not rt:
        sys.exit("Not logged in. Run `python -m ebooks auth` first.")
    tok = x.save_tokens(x.refresh(env("X_CLIENT_ID"), env("X_CLIENT_SECRET"), rt))
    return tok["access_token"]


def cmd_refresh(a):
    rt = os.environ.get("X_REFRESH_TOKEN") or (x.load_tokens() or {}).get("refresh_token")
    if not rt:
        sys.exit("No refresh token. Run `python -m ebooks auth` first.")
    x.save_tokens(x.refresh(env("X_CLIENT_ID"), env("X_CLIENT_SECRET"), rt))
    print(f"✓ Refreshed. New refresh token written to {x.REFRESH_OUT}.")


def cmd_tweet(a):
    text = queued(int(os.environ.get("GITHUB_RUN_NUMBER", 0))) or Chain.load(a.model).make_sentence()
    if not text:
        sys.exit("no sentence generated")
    if a.dry_run:
        print(f"[dry run] {text}")
        return
    try:
        resp = x.post_tweet(fresh_access_token(), text)
    except x.XError as e:
        sys.exit(str(e))
    print(f"posted {resp['data']['id']}: {text}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="ebooks")
    sub = p.add_subparsers(required=True)

    c = sub.add_parser("consume", help="build a model from corpus files")
    c.add_argument("files", nargs="+")
    c.add_argument("--order", type=int, default=2)
    c.add_argument("--out", default=MODEL)
    c.set_defaults(func=cmd_consume)

    g = sub.add_parser("gen", help="print generated tweets")
    g.add_argument("-n", type=int, default=5)
    g.add_argument("--model", default=MODEL)
    g.set_defaults(func=cmd_gen)

    au = sub.add_parser("auth", help="log the bot account in via OAuth 2.0")
    au.add_argument("--redirect", default=x.DEFAULT_REDIRECT,
                    help="must exactly match the Callback URI in your X app settings")
    au.set_defaults(func=cmd_auth)

    r = sub.add_parser("refresh", help="swap the refresh token for a new one")
    r.set_defaults(func=cmd_refresh)

    t = sub.add_parser("tweet", help="post one generated tweet to X")
    t.add_argument("--dry-run", action="store_true")
    t.add_argument("--model", default=MODEL)
    t.set_defaults(func=cmd_tweet)

    a = p.parse_args(argv)
    try:
        a.func(a)
    except x.XError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
