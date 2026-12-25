# Letterboxd Profile Analyzer

Upload your Letterboxd export and see your top directors, decades, ratings and genres.

Built with Python, Flask, Beautiful Soup and Tailwind CSS.

## How it works

1. `export.py` reads your films and ratings from the .zip that Letterboxd gives you under Settings > Data. Then `scraper.py` downloads each film's page asynchronously, eight at a time.
2. Each page goes to a pool of processes as soon as it arrives, and `parsing.py` pulls out the year, director and genre.
3. `app.py` adds everything up and shows the results.

Reading one film page takes about 0.2 seconds of CPU time, so most of the work after downloading is parsing. On a 16-thread PC, 80 film pages took 14 seconds with one process and 1.7 seconds with eight. That was measured against a local server, so it leaves out Letterboxd's own download time.

## Run it

    python -m venv .venv
    .venv\Scripts\activate          # macOS and Linux: source .venv/bin/activate
    pip install -r requirements.txt
    python app.py

Settings are optional and go in a `.env` file. Copy `.env.example` to start one. Never commit `.env`.

    python -m unittest              # tests, which don't contact Letterboxd
    npm install && npm run css      # rebuild the stylesheet after changing the pages

On a Linux server: `gunicorn app:app --timeout 300`

## Limits

- You can enter a username instead, but Letterboxd often blocks automated visits to profiles. If any page of the profile is blocked, the app says so and doesn't show partial stats.
- It reads up to 2,000 films per profile, starting with the highest rated.
