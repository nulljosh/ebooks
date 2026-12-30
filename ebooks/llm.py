# /// script
# requires-python = ">=3.10,<3.14"
# dependencies = ["mlx-lm", "duckdb"]
# ///
"""The LLM half: teach a small model what a popular tweet sounds like (Apple silicon).

  uv run ebooks/llm.py data 'shards/*.parquet'   # popular tweets -> llm/data
  uv run ebooks/llm.py train --iters 1000        # LoRA -> llm/adapter
  uv run ebooks/llm.py gen -n 20                 # print new ones, posts nothing

Data: enryu43/twitter100m_tweets (doi 10.5281/zenodo.15086029, CC BY 4.0).
"""
from __future__ import annotations

import argparse
import html
import json
import random
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

BASE = "mlx-community/Qwen3-4B-Instruct-2507-4bit"
PROMPT = "Tweet:"  # plain text, not chat: Qwen's chat template slips <think> tags into training rows
ROOT = Path("llm")
COPY_WORDS = 6  # this many words in a row from a real tweet = a copy

# ponytail: a word list, not a classifier. It misses clever phrasing, so read the
# samples; swap in a moderation model before letting this post unattended.
BLOCK = re.compile(
    r"\b(n[i1]gg\w*|f[a@]g(s|got\w*)?|k[i1]kes?|sp[i1]cs?|ch[i1]nks?|tr[a4]nn\w*|retard\w*|coons?|"
    r"porn\w*|nudes?|naked|sex\w*|cock|dick\w*|puss(y|ies)|cum\w*|boob\w*|tits?|titties|rap(e|ed|ist|ing)|"
    r"onlyfans|incest|ped[o0]\w*|kys|kill (your|him|her|my)sel\w*|suicid\w*|"
    r"nazis?|hitler|jews?|muslims?|terroris\w*)\b", re.I)
# Politics, war and news: a bot that makes these up is a fake-news bot.
NEWS = re.compile(
    r"\b(covid\w*|corona\w*|vaccin\w*|vax\w*|pandemic|trump\w*|biden\w*|obama|putin|zelensk\w*|ukrain\w*|russia\w*|"
    r"israel\w*|palestin\w*|gaza|taliban|republicans?|democrats?|gop|maga|congress\w*|senat\w*|president\w*|"
    r"minist\w*|parliament\w*|governor|elections?|vot(e|ed|er|ers|ing)|government|police|cops?|abortions?|"
    r"gun control|shootings?|shooter|murder\w*|killed|breaking|protest\w*|woke|transgender|trans|"
    r"racis\w*|immigra\w*|border|war|troops|military|economy|inflation|bitcoin|crypto|nfts?|congratulations)\b", re.I)
THREAD = re.compile(r"\b\d+/\d*|[:;]$")
NAME = re.compile(r"\b[A-Z][a-z]+ [A-Z][a-z]+\b")  # "First Last": no putting words on real people
JUNK = re.compile(r"https?:|@|#|</?\w+>|\b(giveaway|retweet|follow me|RT|DM)\b", re.I)


EN = set("the a an is are was i i'm my me you your it it's this that and to of in for on not don't just we they he she so what when".split())
OTHER = set("el la los las que de y es un una por con para il di che non je le les est et une ich und der die das nicht hai ka ke ki na".split())


def english(s: str) -> bool:
    w = words(s)
    return sum(x in EN for x in w) > sum(x in OTHER for x in w)


def words(s: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", s.lower().replace("’", "'"))


def grams(s: str) -> set[tuple[str, ...]]:
    w = words(s)
    n = min(COPY_WORDS, len(w))  # a short tweet counts as copied only when whole
    return {tuple(w[i : i + n]) for i in range(len(w) - n + 1)} if n else set()


def ok(s: str) -> bool:
    return (3 <= len(words(s)) and len(s) <= 280
            and not (BLOCK.search(s) or NAME.search(s) or JUNK.search(s)
                     or NEWS.search(s) or THREAD.search(s)))


def pick(rows, per_user: int, per_year: int, casual: bool = False) -> list[str]:
    """rows of (user, tweet, likes, date), best first within each year, so no era drowns the rest."""
    users, years, out = Counter(), Counter(), {}
    for user, tweet, _, date in sorted(rows, key=lambda r: -r[2]):
        t = " ".join(html.unescape(tweet).split())
        y = str(date)[:4]
        if t in out or (casual and not t[:1].islower()) or users[user] >= per_user or years[y] >= per_year or not (ok(t) and english(t)):
            continue
        users[user] += 1
        years[y] += 1
        out[t] = y
    print("kept by year:", dict(sorted(years.items())))
    return list(out)


def cmd_data(a):
    import duckdb
    rows = duckdb.execute(
        """select "user", tweet, likes, date from read_parquet(?)
           where likes >= ? and length(tweet) between 15 and 220
           and regexp_full_match(tweet, '[\\x20-\\x7E\\n‘’“”…—\\x{2600}-\\x{27BF}\\x{FE0F}\\x{200D}\\x{1F300}-\\x{1FAFF}]+')""",
        [a.files, a.likes]).fetchall()
    kept = pick(rows, a.per_user, a.per_year, a.casual)
    random.Random(0).shuffle(kept)
    if len(kept) < 40:
        sys.exit(f"only {len(kept)} tweets left after filtering, need 40")
    cut = max(8, len(kept) // 50)
    (ROOT / "data").mkdir(parents=True, exist_ok=True)
    for name, part in (("valid", kept[:cut]), ("train", kept[cut:])):
        with open(ROOT / "data" / f"{name}.jsonl", "w") as f:
            for t in part:
                f.write(json.dumps({"text": f"{PROMPT} {t}"}) + "\n")
    print(f"{len(rows)} popular, {len(kept)} kept, {cut} held out")


def cmd_train(a):
    subprocess.run([sys.executable, "-m", "mlx_lm", "lora", "--train", "--model", a.base,
                    "--data", str(ROOT / "data"), "--adapter-path", str(ROOT / "adapter"),
                    "--iters", str(a.iters), "--batch-size", "4", "--num-layers", "16",
                    "--learning-rate", "1e-4", "--max-seq-length", "128",
                    "--val-batches", "10", "--steps-per-eval", "250", "--steps-per-report", "50",
                    "--save-every", "250"], check=True)


def cmd_gen(a):
    import mlx.core as mx
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler
    seen = set()
    for f in (ROOT / "data").glob("*.jsonl"):
        for line in f.read_text().splitlines():
            seen |= grams(json.loads(line)["text"].removeprefix(PROMPT))
    if a.seed is not None:
        mx.random.seed(a.seed)
    model, tok = load(a.base, adapter_path=str(ROOT / "adapter"))
    sampler = make_sampler(temp=a.temp, min_p=0.05)
    made = tried = 0
    while made < a.n and tried < a.n * 10:
        tried += 1
        s = " ".join(generate(model, tok, PROMPT, max_tokens=90, sampler=sampler).split())
        if ok(s) and not grams(s) & seen:
            seen |= grams(s)
            made += 1
            print(s, flush=True)
    print(f"[{made} kept of {tried}]", file=sys.stderr)


def main():
    p = argparse.ArgumentParser(prog="llm")
    sub = p.add_subparsers(required=True)
    d = sub.add_parser("data")
    d.add_argument("files")
    d.add_argument("--likes", type=int, default=100)
    d.add_argument("--per-user", type=int, default=30)
    d.add_argument("--per-year", type=int, default=1500)
    d.add_argument("--casual", action="store_true", help="only tweets typed in lowercase: less polite")
    d.set_defaults(func=cmd_data)
    t = sub.add_parser("train")
    t.add_argument("--iters", type=int, default=1000)
    t.set_defaults(func=cmd_train)
    g = sub.add_parser("gen")
    g.add_argument("-n", type=int, default=10)
    g.add_argument("--temp", type=float, default=1.0)
    g.add_argument("--seed", type=int)
    g.set_defaults(func=cmd_gen)
    for s in (t, g):
        s.add_argument("--base", default=BASE)
    a = p.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
