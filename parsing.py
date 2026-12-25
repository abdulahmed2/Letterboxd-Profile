"""Turns Letterboxd HTML into data. This is the slow, CPU-heavy part (about 0.2s
per film page), so scraper.py runs these functions in a pool of processes.
Keep them at the top level and free of shared state."""
import re

from bs4 import BeautifulSoup


def parse_list_page(html):
    """Returns (films, page count) for one page of someone's film list."""
    soup = BeautifulSoup(html, 'html.parser')
    films = []
    for item in soup.select('li.poster-container') or soup.select('li.griditem'):
        link = item.find('div', class_='react-component')
        path = link.get('data-item-link', '') if link else ''
        if not re.fullmatch(r'/film/[\w-]+/', path):  # only ever follow links to film pages
            continue
        rating = item.find('span', class_='rating')
        rated = re.search(r'\brated-(\d+)\b', ' '.join(rating['class'])) if rating else None
        films.append({'path': path, 'rating': int(rated[1]) if rated else 0})
    pages = soup.select('li.paginate-page')
    last = pages[-1].text.strip() if pages else '1'
    return films, int(last) if last.isdigit() else 1


def parse_film(html):
    """Returns the year, director and genre from a film's page."""
    soup = BeautifulSoup(html, 'html.parser')
    film = {'year': None, 'director': None, 'genre': None}

    title = soup.find('meta', property='og:title')
    year = re.search(r'\((\d{4})\)\s*$', title.get('content', '')) if title else None
    if year:
        film['year'] = int(year[1])

    credits = soup.find('p', class_='credits')
    director = credits.find('a') if credits else None
    if director:
        film['director'] = director.text.strip()

    for script in soup.find_all('script'):
        tags = re.search(r"window\.ramp\.custom_tags\s*=\s*\[\s*'([^']+)'", script.string or '')
        if tags:
            film['genre'] = tags[1].capitalize()
            break
    return film
