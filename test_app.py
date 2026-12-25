"""Runs the whole app against a small stand-in for Letterboxd: python -m unittest"""
import io
import os
import re
import threading
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

os.environ['WORKERS'] = '2'
os.environ['PROXY_URL'] = ''

import app
import export
import parsing
import scraper

FILMS = {  # slug: (year, director, genre)
    'heat': (1995, 'Michael Mann', 'crime'),
    'thief': (1981, 'Michael Mann', 'crime'),
    'late': (2001, 'Claire Denis', 'horror'),
    'odd': (1999, '</script><script>alert(1)</script>', "drama"),
}


def item(slug, rating):
    stars = f'<span class="rating rated-{rating}"></span>' if rating else ''
    return f'<li class="griditem"><div class="react-component" data-item-link="/film/{slug}/"></div>{stars}</li>'


def film_page(year, director, genre):
    name = director.replace('<', '&lt;')
    return (f'<meta property="og:title" content="Film ({year})"><p class="credits">Directed by <a>{name}</a></p>'
            f"<script>window.ramp.custom_tags = [\n '{genre}', \n 'x' ];</script>")


def pager(last):  # the real one skips the middle pages: 1 2 3 … 7
    return ('<li class="paginate-page"><span>1</span></li><li class="paginate-page unseen-pages">…</li>'
            f'<li class="paginate-page"><a>{last}</a></li>')


def make_export(**files):
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w') as archive:
        for name, text in files.items():
            archive.writestr(f'{name}.csv', text)
    data.seek(0)
    return data


PAGES = {
    '/me/films/by/entry-rating/': item('heat', 10) + item('odd', 0) + pager(3),
    '/me/films/by/entry-rating/page/2/': item('thief', 7) + item('gone', 5) + pager(3),
    '/me/films/by/entry-rating/page/3/': item('late', 4) + pager(3),
    '/partly/films/by/entry-rating/': item('heat', 10) + pager(7),
    '/empty/films/by/entry-rating/': '<p>Nothing</p>',
    **{f'/film/{slug}/': film_page(*film) for slug, film in FILMS.items()},
}


class FakeLetterboxd(BaseHTTPRequestHandler):
    def do_GET(self):
        body = PAGES.get(self.path)
        self.send_response(403 if self.path.startswith('/blocked/') else 200 if body else 404)
        self.end_headers()
        self.wfile.write((body or '').encode())

    def log_message(self, *args):
        pass


class AppTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), FakeLetterboxd)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        scraper.BASE_URL = f'http://127.0.0.1:{cls.server.server_port}'
        cls.client = app.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        scraper._drop_pool()

    def post(self, username):
        response = self.client.post('/', data={'userInput': username})
        return response.status_code, response.get_data(as_text=True)

    def test_reads_every_page_and_skips_missing_films(self):
        films, total = scraper.scrape('me')
        self.assertEqual([f['url'].split('/')[-2] for f in films], ['heat', 'odd', 'thief', 'late'])
        self.assertEqual(total, 5)
        self.assertEqual(films[0], {'url': f'{scraper.BASE_URL}/film/heat/', 'rating': 10, 'year': 1995,
                                    'director': 'Michael Mann', 'genre': 'Crime'})

    def test_a_blocked_page_is_an_error_not_partial_stats(self):
        status, page = self.post('partly')
        self.assertEqual(status, 502)
        self.assertIn('Upload your export', page)

    def test_parsing_happens_in_other_processes(self):
        pool = scraper._get_pool()
        self.assertNotEqual(pool.submit(os.getpid).result(), os.getpid())
        with mock.patch.object(pool, 'submit', wraps=pool.submit) as submit:
            scraper.scrape('me')
        used = [call.args[0] for call in submit.call_args_list]
        self.assertEqual((used.count(parsing.parse_list_page), used.count(parsing.parse_film)), (3, 4))

    def test_results_page(self):
        status, page = self.post('me')
        self.assertEqual(status, 200)
        self.assertIn('Michael Mann', page)
        self.assertIn('★ 8.5', page)
        self.assertIn('1990s', page)
        self.assertIn('4 of 5 films', page)

    def test_scraped_text_cannot_add_scripts(self):
        self.assertNotIn('<script>alert', self.post('me')[1])

    def test_unrated_films_are_not_counted_as_zero(self):
        stats = app.analyse(scraper.scrape('me')[0])
        self.assertEqual(sorted(stats['ratings']), [(4, 1), (7, 1), (10, 1)])

    def test_bad_usernames_never_reach_letterboxd(self):
        with mock.patch.object(scraper, 'scrape') as scrape:
            for name in ('', 'a', '../film/heat', 'me/films', 'me?x=1', '<script>', 'x' * 16):
                self.assertEqual(self.post(name)[0], 400, name)
        scrape.assert_not_called()

    def test_problems_are_explained(self):
        for name, message in {'nobody': 'no Letterboxd profile', 'blocked': 'letting us read',
                              'empty': 'have any films'}.items():
            status, page = self.post(name)
            self.assertEqual(status, 502)
            self.assertIn(message, page)

    def test_export(self):
        name, films = export.read_export(make_export(
            profile='Date Joined,Username\n2020-01-01,me\n',
            watched='Date,Name,Year,Letterboxd URI\n,Heat,1995,https://boxd.it/a1\n,Thief,1981,https://boxd.it/b2\n',
            ratings='Date,Name,Year,Letterboxd URI,Rating\n,Heat,1995,https://boxd.it/a1,4.5\n'
                    ',Bad,2000,https://evil.example/x,5\n'))
        self.assertEqual(name, 'me')
        self.assertEqual(films, [{'url': 'https://boxd.it/a1', 'rating': 9}, {'url': 'https://boxd.it/b2', 'rating': 0}])

    def test_uploading_an_export(self):
        films = [{'url': f'{scraper.BASE_URL}/film/heat/', 'rating': 9}]
        with mock.patch.object(app, 'read_export', return_value=('me', films)):
            response = self.client.post('/', data={'export': (io.BytesIO(b'zip'), 'export.zip')})
        self.assertEqual(response.status_code, 200)
        self.assertIn('1 film', response.get_data(as_text=True))

    def test_bad_exports_are_explained(self):
        for upload in (io.BytesIO(b'not a zip'), make_export(notes='hi'),
                       make_export(ratings='Letterboxd URI,Rating\nhttps://boxd.it/a1,lots\n')):
            response = self.client.post('/', data={'export': (upload, 'export.zip')})
            self.assertEqual(response.status_code, 400)
            self.assertIn('exactly as you downloaded it', response.get_data(as_text=True))

    def test_busy(self):
        with mock.patch.object(app, 'slots', threading.BoundedSemaphore(1)) as slots:
            slots.acquire()
            self.assertEqual(self.post('me')[0], 503)

    def test_only_film_links_are_followed(self):
        page = item('heat', 0).replace('/film/heat/', '@evil.example/') + item('heat', 0)
        self.assertEqual([f['path'] for f in parsing.parse_list_page(page)[0]], ['/film/heat/'])

    def test_no_secrets_in_the_code(self):
        for name in ('app.py', 'scraper.py', 'parsing.py', 'export.py', '.env.example'):
            with open(name, encoding='utf8') as f:
                text = f.read()
            self.assertIsNone(re.search(r'://[^\s:/@]+:(?!password@)[^\s@/]+@|[0-9a-f]{32}', text), name)


if __name__ == '__main__':
    unittest.main()
