# ebooks

Make a bot that reads your old tweets and posts new, slightly broken ones in your voice.
A 2026 rebuild of my 2014 post [Your Own @Horse_ebooks](https://medium.com/@nulljosh/your-own-horse-ebooks-84e9b87c5af6). Watch the [video](https://www.youtube.com/watch?v=fUFqx_87x_E).

```
$ python -m ebooks gen -n 3
The best time is never.
I pushed to main and now I am not procrastinating, I am suspicious.
Every app is a message from the past.
```

- **Needs:** Python 3.10+ and nothing else (no `pip install`)
- **Costs:** about $2.70/month in X API fees (6 posts a day × ~$0.015). GitHub runs it for free.
- **Time:** about 15 minutes, plus however long X takes to email your archive

## How it works

It's a **Markov chain**, the same idea as your phone's next-word suggestions. For every two words in a row in your tweets, it writes down which word came next. To make a new tweet it starts at the beginning and rolls dice to pick each next word. Mixing pieces of different tweets gives you sentences you never wrote. There's no AI model involved, just counting. See `ebooks/markov.py` (~80 lines).

## The LLM version

The chain only shuffles your own words. `ebooks/llm.py` instead fine-tunes a small model (Qwen3 4B) on popular public tweets from 2006 to 2023, so it sounds like Twitter and not like anyone in particular. It needs an Apple silicon Mac with 16 GB.

```
uv run ebooks/llm.py data --casual 'shards/*.parquet'   # --casual: lowercase tweets only, less polite
uv run ebooks/llm.py train
uv run ebooks/llm.py gen -n 40
```

Tweets come from [twitter100m_tweets](https://huggingface.co/datasets/enryu43/twitter100m_tweets) ([Zenodo](https://doi.org/10.5281/zenodo.15086029), CC BY 4.0). Download some of its parquet files into `shards/`. Links, @mentions, slurs, sex, news, politics and full names are filtered out, and a new tweet is dropped if it repeats 6 words in a row from one it trained on. The filter is a word list, so read what it writes. Put the lines you like in `queue.txt`, one per line, and `tweet` posts those instead of the chain.

## Setup

### 1. Get the code
```
git clone https://github.com/nulljosh/ebooks
cd ebooks
```

### 2. Try it with the sample text
```
python -m ebooks consume corpus/sample.txt
python -m ebooks gen -n 5
```

### 3. Get your tweets
On X go to **Settings and privacy → Your account → Download an archive of your data**. X emails you when it's ready, which can take a day. Unzip it and copy `data/tweets.js` into the `corpus/` folder.

### 4. Train it on you
```
python -m ebooks consume corpus/tweets.js
python -m ebooks gen -n 10
```
Retweets are skipped. Links, @mentions and # signs are removed.

### 5. Make an X app
1. Make a second X account for the bot and turn on X's Automated label for it.
2. Go to **console.x.com** (any account works, e.g. your main one) → **Apps → Create App**.
3. Open the app → **User authentication settings → Set up**:
   - App permissions: **Read and write**
   - Type of app: **Web App, Automated App or Bot**
   - Callback URI: `http://127.0.0.1:8765/callback`
   - Website URL: anything, e.g. your GitHub profile
4. Under **Keys and tokens**, copy the **OAuth 2.0 Client ID** and **Client Secret**.
5. **Billing → Credits**: add $5. That lasts months.

### 6. Log the bot in and send a test tweet
```
export X_CLIENT_ID=...
export X_CLIENT_SECRET=...
python -m ebooks auth
```
A browser window opens. **Log in as the bot account** (a private window helps) and click **Authorize app**. The browser will then show a "can't connect" page. That's expected: copy the whole URL from the address bar and paste it into the terminal.
```
python -m ebooks tweet --dry-run   # shows a tweet, posts nothing
python -m ebooks tweet             # posts for real (~1.5¢)
```

### 7. Put it on autopilot
1. Push this folder to a new GitHub repo (private is fine). Include `model.json`, which is the bot's brain.
2. Create a token so the workflow can save its login: GitHub → Settings → Developer settings → **Fine-grained tokens** → only this repo → Repository permissions → **Secrets: Read and write**. Use the longest expiry.
3. In the repo go to **Settings → Secrets and variables → Actions** and add:

   | Name | Value |
   |---|---|
   | `X_CLIENT_ID` | from step 5 |
   | `X_CLIENT_SECRET` | from step 5 |
   | `X_REFRESH_TOKEN` | contents of `.refresh_token` |
   | `GH_PAT` | the token you just made |

4. Delete `.tokens.json` and `.refresh_token` locally so only GitHub uses that login.
5. Go to **Actions → tweet → Run workflow**. After that it posts every 4 hours.

**Why `GH_PAT`?** X refresh tokens only work once. Every run gets a new one, and the workflow saves it back into `X_REFRESH_TOKEN`.

## Troubleshooting

| Error | Fix |
|---|---|
| `403` | App isn't **Read and write**. Fix it, then run `auth` again. |
| `400 invalid_request` on refresh | That refresh token was already used, e.g. you ran the bot locally *and* on GitHub. Run `auth` again and update `X_REFRESH_TOKEN`. |
| `402` | Out of credits: console.x.com → Billing |
| "can't connect" page after Authorize | Expected. Copy the URL from the address bar. |
| X rejects the callback URL | Use `https://example.com/callback` in the app settings and run `auth --redirect https://example.com/callback` |
| Workflow fails at "Save new refresh token" | `GH_PAT` is missing, expired, or lacks Secrets write. Then run `auth` again (that run burned the old token). |

## What changed since 2014

| 2014 | 2026 | Why |
|---|---|---|
| `twitter_ebooks` Ruby gem | ~80 lines of Python | gem unmaintained |
| Leaked Tweetbot keys + OAuth 1.0a | Your own app + OAuth 2.0 | X retires OAuth 1.0a on Jan 31, 2027 |
| Free Twitter API | X pay-per-use (~$0.015/post, $0.20 with a link) | free tier closed Feb 2026 |
| Heroku worker | GitHub Actions cron | Heroku free tier ended Nov 2022 |

## Tests
```
pip install pytest && python -m pytest -q
```
