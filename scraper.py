"""Downloads film pages and hands each page to a pool of processes.

Downloading is mostly waiting, so it's async. Parsing is mostly CPU, so it's
spread over cores. Each page is parsed as soon as it arrives, while the rest
are still downloading."""
import asyncio
import logging
import os
import threading
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool

from curl_cffi.requests import AsyncSession, RequestsError

import parsing

log = logging.getLogger(__name__)

BASE_URL = 'https://letterboxd.com'
PROXY_URL = os.environ.get('PROXY_URL') or None
WORKERS = int(os.environ.get('WORKERS') or min(os.cpu_count() or 1, 8))
MAX_FILMS = int(os.environ.get('MAX_FILMS') or 2000)
DOWNLOADS_AT_ONCE = 8
TRIES = 3
USER_AGENT = 'LetterboxdProfileAnalyzer/1.0'
BLOCKED = "Letterboxd isn't letting us read that profile. Upload your export instead, which always has every film."

_pool = None
_pool_lock = threading.Lock()


class ProfileError(Exception):
    """Something the visitor should be told about."""


def _get_pool():
    # Made on first use, so every gunicorn worker gets its own.
    global _pool
    with _pool_lock:
        if _pool is None:
            _pool = ProcessPoolExecutor(max_workers=WORKERS)
        return _pool


def _drop_pool():
    global _pool
    with _pool_lock:
        if _pool:
            _pool.shutdown(wait=False, cancel_futures=True)
        _pool = None


async def _parse(function, html):
    return await asyncio.get_running_loop().run_in_executor(_get_pool(), function, html)


async def _get(session, url):
    """Returns (status, html). The status is 0 if there was no answer."""
    status = 0
    for attempt in range(TRIES):
        try:
            response = await session.get(url, timeout=20)
            status = response.status_code
            if status == 200:
                return status, response.text
            if status != 429 and status < 500:
                break
        except RequestsError as e:
            log.warning('Download failed (%s)', type(e).__name__)  # the full message can include the proxy login
        await asyncio.sleep(1 + attempt)
    return status, None


async def _list_films(username):
    """Reads the film list from a profile. All of it, or it's an error: some pages alone would give wrong stats."""
    list_url = f'{BASE_URL}/{username}/films/by/entry-rating/'

    async with AsyncSession(impersonate='safari15_5') as session:
        status, html = await _get(session, list_url)
        if status == 404:
            raise ProfileError("There's no Letterboxd profile with that name.")
        if html is None:
            log.warning('Profile page 1 failed with status %s', status)
            raise ProfileError(BLOCKED)
        films, pages = await _parse(parsing.parse_list_page, html)
        for page in range(2, pages + 1):
            if len(films) >= MAX_FILMS:
                break
            await asyncio.sleep(0.5)
            status, html = await _get(session, f'{list_url}page/{page}/')
            more = (await _parse(parsing.parse_list_page, html))[0] if html else []
            if not more:
                log.warning('Profile page %d of %d failed with status %s', page, pages, status)
                raise ProfileError(BLOCKED)
            films += more
    if not films:
        raise ProfileError("That profile doesn't have any films yet.")
    return [{'url': BASE_URL + film['path'], 'rating': film['rating']} for film in films]


async def _add_details(films):
    limit = asyncio.Semaphore(DOWNLOADS_AT_ONCE)
    async with AsyncSession(headers={'User-Agent': USER_AGENT}, proxy=PROXY_URL) as session:
        async def details(film):
            async with limit:
                _, html = await _get(session, film['url'])
            return {**film, **await _parse(parsing.parse_film, html)} if html else None

        results = await asyncio.gather(*(details(film) for film in films))
    found = [film for film in results if film]
    if not found:
        raise ProfileError("Letterboxd isn't sending film pages right now. Try again in a few minutes.")
    log.info('Read %d of %d films with %d processes', len(found), len(films), WORKERS)
    return found


async def _run(username, films):
    films = (films or await _list_films(username))[:MAX_FILMS]
    return await _add_details(films), len(films)


def scrape(username=None, films=None):
    """Takes a username, or films from an export. Returns (films read, films asked for)."""
    try:
        return asyncio.run(_run(username, films))
    except BrokenProcessPool:
        _drop_pool()
        raise ProfileError('Something went wrong while reading the films. Try again.') from None
