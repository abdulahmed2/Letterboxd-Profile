"""Reads the .zip Letterboxd gives members from Settings > Data > Export your data."""
import csv
import io
import re
import zipfile

MAX_FILE = 20 * 1024 * 1024  # unzipped, so a tiny zip can't fill the memory
FILM_LINK = re.compile(r'https://(boxd\.it/\w+|letterboxd\.com/film/[\w-]+/)')


class ExportError(Exception):
    """Something the visitor should be told about."""


def _rows(archive, name):
    try:
        with archive.open(name) as f:
            data = f.read(MAX_FILE + 1)
    except KeyError:
        return []
    if len(data) > MAX_FILE:
        raise ExportError('That export is too big to read.')
    return list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'))))


def read_export(file):
    """Returns (username, films). Ratings are out of 10, like the ones on profile pages."""
    try:
        with zipfile.ZipFile(file) as archive:
            watched, rated, profile = (_rows(archive, f'{name}.csv') for name in ('watched', 'ratings', 'profile'))
        films = {}
        for row in watched + rated:
            link = row.get('Letterboxd URI') or ''
            if FILM_LINK.fullmatch(link):
                films[link] = {'url': link, 'rating': round(float(row.get('Rating') or 0) * 2)}
    except (zipfile.BadZipFile, UnicodeDecodeError, ValueError, csv.Error, RuntimeError, NotImplementedError):
        raise ExportError("That isn't a Letterboxd export. Upload the .zip exactly as you downloaded it.") from None
    if not films:
        raise ExportError("There are no films in that file. Upload the .zip exactly as you downloaded it.")
    return (profile[0].get('Username') if profile else None) or 'Your', list(films.values())
