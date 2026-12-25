import logging
import re
import threading
from collections import Counter, defaultdict

from dotenv import load_dotenv
from flask import Flask, render_template, request

load_dotenv()  # before scraper, which reads its settings from the environment
import scraper  # noqa: E402
from export import ExportError, read_export  # noqa: E402

logging.basicConfig(level=logging.INFO)

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024

# One request can mean hundreds of downloads, so only a couple run at a time.
slots = threading.BoundedSemaphore(2)


def analyse(films):
    ratings = defaultdict(list)
    for film in films:
        if film['rating']:
            ratings[film['director']].append(film['rating'])

    def average(director):
        return round(sum(ratings[director]) / len(ratings[director]), 2) if ratings[director] else None

    def top(values, n):
        return Counter(v for v in values if v).most_common(n)

    genres = top((f['genre'] for f in films), 5)
    return {
        'directors': [(name, count, average(name)) for name, count in top((f['director'] for f in films), 5)],
        'decades': top((f"{f['year'] // 10 * 10}s" for f in films if f['year']), 3),
        'ratings': top((f['rating'] for f in films), 5),
        'genres': genres + [('Other', len(films) - sum(count for _, count in genres))],
    }


@app.get('/')
def home():
    return render_template('index.html')


@app.post('/')
def results():
    username, films = request.form.get('userInput', '').strip(), None
    upload = request.files.get('export')
    if upload:
        try:
            username, films = read_export(upload.stream)
        except ExportError as e:
            return render_template('index.html', error=str(e)), 400
    elif not username:
        return render_template('index.html', error='Upload your export or enter a username.'), 400
    elif not re.fullmatch(r'[A-Za-z0-9_]{2,15}', username):
        return render_template('index.html', error='Usernames only have letters, numbers and underscores.'), 400
    if not slots.acquire(blocking=False):
        return render_template('index.html', error='Busy with other profiles. Try again in a minute.'), 503
    try:
        films, total = scraper.scrape(username, films)
    except scraper.ProfileError as e:
        return render_template('index.html', error=str(e)), 502
    finally:
        slots.release()
    return render_template('answer.html', user=username, total=total, read=len(films), **analyse(films))


@app.after_request
def security_headers(response):
    response.headers['Content-Security-Policy'] = (
        "default-src 'self'; script-src 'self' https://cdn.jsdelivr.net; "
        "style-src 'self' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
        "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    )
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    return response


if __name__ == '__main__':
    app.run()
