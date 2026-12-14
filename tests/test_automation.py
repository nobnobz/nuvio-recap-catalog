import copy
import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('automate', ROOT / 'scripts/automate.py')
a = importlib.util.module_from_spec(spec); spec.loader.exec_module(a)
CHANNEL = 'UCNCTxLZ3EKKry-oWgLlsYsw'
SHOW = {'imdbID': 'tt10986410', 'tmdbID': 97546, 'aliases': ['Ted Lasso']}
MOVIE = {'imdbID': 'tt15325794', 'tmdbID': 985939, 'aliases': ['Fall', 'Fall (2022)'], 'releaseYear': 2022}


def item(key='abcdefghijk', title='Ted Lasso Season 3 Recap'):
    return {'id': key, 'snippet': {'title': title, 'description': '', 'channelId': CHANNEL,
                                  'defaultAudioLanguage': 'en-US', 'liveBroadcastContent': 'none'},
            'contentDetails': {'duration': 'PT8M1S'},
            'status': {'privacyStatus': 'public', 'uploadStatus': 'processed', 'embeddable': True}}


class FakeAPI:
    def __init__(self, items=None, pages=None):
        self.items = items if items is not None else [item()]
        self.pages = pages or {'': {'items': [{'contentDetails': {'videoId': v['id']}, 'snippet': v['snippet']} for v in self.items]}}
        self.calls = 0
        self.tokens = []

    def get(self, resource, **params):
        self.calls += 1
        if resource == 'channels':
            return {'items': [{'id': params['id'], 'contentDetails': {'relatedPlaylists': {'uploads': 'uploads'}}}]}
        if resource == 'playlistItems':
            token = params.get('pageToken', '')
            self.tokens.append(token)
            return self.pages[token]
        if resource == 'videos':
            return {'items': [v for v in self.items if v['id'] in params['id'].split(',')]}
        raise AssertionError(resource)


def catalog():
    return {'schemaVersion': 1, 'revision': 4, 'channels': [{'id': CHANNEL, 'name': 'Recaps', 'rank': 10, 'official': False}], 'videos': []}


class RuleTests(unittest.TestCase):
    def test_explicit_coverage_only(self):
        for title, expected in [('Ted Lasso RECAP: Season 3', (3, 3)),
                                ('TED LASSO Season 1-3 Recap | Must Watch Before Season 4 | Series Explained', (1, 3)),
                                ('Ted Lasso Season 1 & 2 Recap', (1, 2)),
                                ('Ted Lasso — Season 1 Recap | Apple TV', (1, 1))]:
            with self.subTest(title=title):
                self.assertEqual(a.coverage(title, [SHOW])[1:], expected)
        for title in ['Ted Lasso RECAP before Season 4', 'Ted Lasso Season 1 & 3 Recap',
                      'Ted Lasso Season 2-3 Recap', 'Ted Lasso Season 3 Episode 1 Recap',
                      'Ted Lasso Season 1 Recap | Must Watch Before Season 4',
                      'Ted Lasso Season 3 Recap and predictions', 'Ted Lasso Season 1',
                      'Ted Lasso and Silo Season 1 Recap', 'Ted Lasso Season 0 Recap',
                      'Ted Lasso Season 1 Recap | Season 2 Trailer']:
            with self.subTest(title=title):
                self.assertIsNone(a.coverage(title, [SHOW]))

    def test_full_series_requires_explicit_verified_seasons_and_consistent_description(self):
        show = {**SHOW, 'seasonNumbers': [1, 2, 3]}
        title = 'Ted Lasso Full Series Recap | Season 1-3 Ending Explained'
        self.assertEqual(a.coverage(title, [show], 'Relive seasons 1-3!')[1:], (1, 3))
        self.assertIsNone(a.coverage(title, [SHOW]))
        self.assertIsNone(a.coverage(title, [{**show, 'seasonNumbers': [1, 2]}]))
        for description in ['Seasons 1-3 and the film!', 'Parts 1-3, seasons 1-2 recap',
                            'Prepare you for Ted Lasso season 3.', 'Watch before season 3.',
                            'Recap includes seasons 1-2.']:
            self.assertIsNone(a.coverage(title, [show], description))
        for title in ['Ted Lasso Full Series Recap',
                      'Ted Lasso Full Series Recap | Season 1-3 & Movie Ending Explained',
                      'Ted Lasso Full Series Recap | Season 1 & 3 Ending Explained']:
            self.assertIsNone(a.coverage(title, [show]))

    def test_trailing_hashtags_keep_actual_title_scope(self):
        self.assertEqual(a.coverage('Ted Lasso RECAP: Season 2 #tedlasso #recap', [SHOW])[1:], (2, 2))
        for title in ['Ted Lasso RECAP: Season 2 and Season 3 #recap',
                      'Ted Lasso RECAP: Season 2 #trailer', 'Ted Lasso RECAP: Season 2 #shorts',
                      'Ted Lasso RECAP before Season 3 #recap']:
            self.assertIsNone(a.coverage(title, [SHOW]))

    def test_actor_credit_is_not_a_fan_theory(self):
        title = 'Ted Lasso Season 1 Recap'
        self.assertIsNotNone(a.coverage(title, [SHOW], 'Starring Angel Theory as Kelly, and other actors.'))
        for description in ['Starring Angel Theory as Kelly. Includes theories about next season.',
                            'An Angel Theory about the ending.', 'Includes trailer footage.']:
            self.assertIsNone(a.coverage(title, [SHOW], description))

    def test_amazon_publisher_suffix_still_rejects_mixed_shows(self):
        self.assertIsNotNone(a.coverage('Ted Lasso Season 2 Recap | Must Watch Before Season 3 | Amazon Series Explained', [SHOW]))
        self.assertIsNone(a.coverage('Ted Lasso Season 2 Recap | Amazon Series Explained | GEN V Explained', [SHOW]))

    def test_description_coverage_needs_matching_chapters_and_episode_metadata(self):
        title = 'Ted Lasso RECAP: Full Series before the Final Season'
        description = 'This is the full series recap of seasons 1, 2, and 3, to get you ready for Ted Lasso season 4, the two-part final season.\nSeason 1 0:00\nSeason 2 6:32\nSeason 3 11:27'
        show = {**SHOW, 'seasonNumbers': [1, 2, 3]}
        self.assertEqual(a.coverage(title, [show], description)[1:], (1, 3))
        self.assertIsNone(a.coverage(title, [SHOW], description))
        for invalid in [description.replace('Season 3 11:27', ''),
                        description.replace('1, 2, and 3', '1 and 3'),
                        description.replace('season 4', 'season 3'),
                        description + '\nThis also covers season 4.',
                        description + '\nIncluding the movie.',
                        'Get ready for season 4.\nSeason 1 0:00\nSeason 2 6:32\nSeason 3 11:27']:
            self.assertIsNone(a.coverage(title, [show], invalid))

    def test_safe_publisher_suffixes_and_promotional_context(self):
        for suffix in ['Netflix Series Explained | Must Watch Before Season 2',
                       'Must Watch Before Season 2 | TV Series Explained',
                       'Ted Lasso | HBO Max', 'Apple TV Plus Series Explained',
                       'Must Watch Before TED LASSO Season 2 | Hulu Series Explained']:
            self.assertEqual(a.coverage('Ted Lasso Season 1 Recap | ' + suffix, [SHOW])[1:], (1, 1))
        for suffix in ['Must Watch Before Silo Season 2', 'Must Watch Before Season 3',
                       'Ted Lasso | Silo', 'HBO Series Explained | Season 2 Predictions']:
            self.assertIsNone(a.coverage('Ted Lasso Season 1 Recap | ' + suffix, [SHOW]))
        description = 'Recap of season 1.\n\nAbout HBO Max:\nStream The Big Bang Theory.'
        self.assertIsNotNone(a.coverage('Ted Lasso Season 1 Recap', [SHOW], description))
        self.assertIsNone(a.coverage('Ted Lasso Season 1 Recap', [SHOW], 'Includes theories.\nAbout Max:\nTV shows'))
        promo = 'Watch the recap of seasons 1-3 now: https://example.com/recap\nRecap of season 1.'
        self.assertIsNotNone(a.coverage('Ted Lasso Season 1 Recap', [SHOW], promo))
        self.assertIsNone(a.coverage('Ted Lasso Season 1 Recap', [SHOW], 'Watch our recap of seasons 1-3'))

    def test_ambiguous_identity_and_description_fail_closed(self):
        show = {**SHOW, 'requiredContext': ['Apple TV']}
        self.assertIsNone(a.coverage('Ted Lasso Season 1 Recap', [show]))
        self.assertIsNotNone(a.coverage('Ted Lasso Season 1 Recap', [show], 'An Apple TV series'))
        self.assertIsNone(a.coverage('Ted Lasso Season 1 Recap', [SHOW, SHOW]))
        self.assertIsNone(a.coverage('Ted Lasso Season 1 Recap', [SHOW], 'This covers seasons 1-3'))
        self.assertIsNone(a.coverage('Ted Lasso Season 1 Recap', [SHOW], 'Includes the season 2 trailer'))

    def test_language_identity_and_playability_are_required(self):
        self.assertIsNotNone(a.admissible(item(), CHANNEL, [SHOW], '2026-09-07'))
        for group, key, value in [('snippet', 'defaultAudioLanguage', ''), ('snippet', 'defaultAudioLanguage', 'de'),
                                  ('snippet', 'channelId', 'other'), ('snippet', 'liveBroadcastContent', 'upcoming'),
                                  ('status', 'embeddable', False), ('status', 'privacyStatus', 'private'),
                                  ('status', 'uploadStatus', 'uploaded'), ('contentDetails', 'duration', 'PT30S'),
                                  ('contentDetails', 'regionRestriction', {'blocked': ['AT']}),
                                  ('contentDetails', 'contentRating', {'ytRating': 'ytAgeRestricted'})]:
            video = item(); video[group][key] = value
            with self.subTest(key=key):
                self.assertIsNone(a.admissible(video, CHANNEL, [SHOW], '2026-09-07'))

    def test_series_publisher_and_format_variants_remain_explicit(self):
        for title in ['Ted Lasso | Season 1 Recap | Netflix',
                      'Ted Lasso: Seasons 1 and 2 Recap | Prime Video',
                      'Ted Lasso - Season 1 ULTIMATE RECAP!',
                      'Ted Lasso Season 1 in Minutes | Recap']:
            with self.subTest(title=title):
                self.assertIsNotNone(a.coverage(title, [SHOW]))
        for title in ['Ted Lasso Season 1 Recap | Season 2 Trailer',
                      'Ted Lasso Season 1 Recap | Another Show Explained']:
            with self.subTest(title=title):
                self.assertIsNone(a.coverage(title, [SHOW]))

    def test_single_movie_recaps_have_movie_identity_and_no_season_fields(self):
        for title in ['Fall (2022) in Minutes | Movie Recap',
                      'Fall (2022) in Minutes | Recap',
                      'Fall (2022) - Full Movie Recap | Netflix',
                      'Fall (2022) ULTIMATE RECAP!']:
            with self.subTest(title=title):
                self.assertEqual(a.movie_coverage(title, [MOVIE]), MOVIE)
        self.assertIsNone(a.movie_coverage('EVERY John Wick Film INTENSE Recap before Chapter 4.', [MOVIE]))
        self.assertEqual(a.movie_title_key('John Wick 3 - Parabellum'), a.movie_title_key('John Wick: Chapter 3 - Parabellum'))
        video = item('mnopqrstuvw', 'Fall (2022) in Minutes | Movie Recap')
        video['contentDetails']['duration'] = 'PT8M1S'
        result = a.admissible(video, CHANNEL, [SHOW], '2026-09-07', [MOVIE])
        self.assertEqual(result['mediaType'], 'movie')
        self.assertNotIn('firstSeason', result)
        self.assertNotIn('lastSeason', result)

    def test_linked_playlist_promotions_do_not_turn_one_movie_into_a_collection(self):
        description = ('A recap of Fall (2022).\n\n'
                       'Every Fall Movie Recap: https://example.com/fall-playlist\n\n'
                       'Marvel Phase 5 Recap Playlist: [link]\n\n'
                       'Check out more Movies in Minutes:\nhttps://example.com/more')
        self.assertFalse(a.mixed_movie_format('Fall (2022) in Minutes | Movie Recap', description))
        self.assertEqual(a.movie_coverage('Fall (2022) in Minutes | Movie Recap', [MOVIE], description), MOVIE)
        self.assertTrue(a.mixed_movie_format(
            'Fall (2022) in Minutes | Movie Recap',
            'This video covers every movie in the franchise.'))

    def test_single_movie_synopsis_language_is_not_collection_scope(self):
        synopsis = ('Forget all of the major plot events in the original Fall (2022). '
                    'Just watch this movie recap and you will be caught up.')
        self.assertFalse(a.mixed_movie_format('Fall (2022) in Minutes | Movie Recap', synopsis))
        for description in ['This recap covers every Saw movie so far.',
                            'This video includes all six Toy Story movies.']:
            with self.subTest(description=description):
                self.assertTrue(a.mixed_movie_format('Fall (2022) in Minutes | Movie Recap', description))

    def test_movie_description_year_disambiguates_same_title(self):
        older = {**MOVIE, 'imdbID': 'tt1111111', 'tmdbID': 1111, 'aliases': ['A Quiet Place'], 'releaseYear': 2016}
        newer = {**MOVIE, 'imdbID': 'tt2222222', 'tmdbID': 2222, 'aliases': ['A Quiet Place'], 'releaseYear': 2018}
        description = 'Forget all of the major plot events in the original A Quiet Place (2018).'
        self.assertEqual(a.movie_coverage('A Quiet Place in Minutes | Recap', [older, newer], description), newer)

    def test_sequel_promo_requires_independent_single_movie_scope(self):
        lynch = {**MOVIE, 'imdbID': 'tt0087182', 'tmdbID': 841, 'aliases': ['Dune'], 'releaseYear': 1984}
        villeneuve = {**MOVIE, 'imdbID': 'tt1160419', 'tmdbID': 438631, 'aliases': ['Dune', 'Dune: Part One'],
                      'releaseYear': 2021}
        promo = 'DUNE RECAP: Everything You Need to Know Before Dune 3!'
        for description in ['', "Before watching Dune 3, catch up on Frank Herbert's 10,000-year epic.",
                            'We recap Dune (2021) and Dune: Part Two (2024).',
                            'Dune (1984) is available on Max.']:
            with self.subTest(description=description):
                self.assertIsNone(a.movie_coverage(promo, [lynch], description))
        self.assertEqual(a.movie_coverage('Dune (1984) in Minutes | Movie Recap', [lynch]), lynch)
        self.assertEqual(a.movie_coverage(
            'Dune Recap: Everything You Need to Know Before Dune Part 2!',
            [lynch, villeneuve], 'A recap of Dune (2021).'), villeneuve)
        self.assertEqual(a.movie_coverage(
            'Dune: Part One Recap | Must Watch Before Dune Part Two',
            [villeneuve], 'This video recaps Dune: Part One.'), villeneuve)

        escape = {**MOVIE, 'aliases': ['Escape Room'], 'releaseYear': 2019}
        self.assertEqual(a.movie_coverage(
            'Escape Room (2019) Recap | Everything You Need To Know Before Tournament of Champions Explained',
            [escape], 'This recap video features every AND all deaths from Escape Room (2019) '
                      'as well as dives into the mysterious backstory of the Minos corporation.'), escape)
        self.assertIsNone(a.movie_coverage(
            'Escape Room (2019) Movie Recap | Watch Before Escape Room 2',
            [escape], 'We recap Escape Room (2017).'))
        captain = {**MOVIE, 'aliases': ['Captain America: Brave New World']}
        self.assertIsNone(a.movie_coverage(
            'Captain America: Brave New World RECAP - Everything You Need to Know Before Cap 4!',
            [captain], 'We recap The Winter Soldier, Civil War and The Falcon and the Winter Soldier.'))

    def test_registry_has_unique_exact_identities(self):
        data = json.loads((ROOT / 'catalog.json').read_text())
        series = json.loads((ROOT / 'series.json').read_text())
        a.validate_series(series, data)
        for invalid in [series + [series[0]], [{**series[0], 'tmdbID': 1}]]:
            with self.assertRaises(AssertionError): a.validate_series(invalid, data)


class AutomationTests(unittest.TestCase):
    def test_monthly_retry_can_resolve_identity_without_video_metadata_change(self):
        class Resolver:
            def __init__(self): self.found = False; self.calls = 0
            def resolve(self, name):
                self.calls += 1
                return SHOW if self.found else None
        resolver = Resolver()
        result, state, _ = a.run(catalog(), {}, [], {}, FakeAPI(), '2026-09-07', resolver)
        resolver.found = True
        result, state, report = a.run(result, state, [], {}, FakeAPI(), '2026-10-07', resolver)
        self.assertEqual(report['added'], ['abcdefghijk'])
        self.assertEqual(resolver.calls, 2)

    def test_unsupported_format_does_not_consume_identity_budget(self):
        class Resolver:
            def resolve(self, name): raise AssertionError('Must reject format first')
        _, _, report = a.run(catalog(), {}, [], {}, FakeAPI([item(title='Unknown Season 1 Recap | Trailer')]), '2026-09-07', Resolver())
        self.assertEqual(report['seriesResolutions'], 0)
        self.assertFalse(report['added'])

    def test_ambiguous_movie_promo_does_not_consume_identity_budget(self):
        class Resolver:
            def resolve_movie(self, name):
                raise AssertionError('Promotional title alone must not trigger a movie lookup')
        video = item(title='DUNE RECAP: Everything You Need to Know Before Dune 3!')
        result, _, report = a.run(catalog(), {}, [], {}, FakeAPI([video]), '2026-09-07', Resolver())
        self.assertEqual(report['movieResolutions'], 0)
        self.assertFalse(report['added'])
        self.assertEqual(result['videos'], [])

    def test_monthly_retry_refreshes_previously_missing_season_number(self):
        class Resolver:
            def __init__(self): self.seasons = [1, 2]
            def season_numbers(self, show): return self.seasons
        resolver = Resolver()
        video = item(title='Ted Lasso Full Series Recap | Season 1-3 Ending Explained')
        result, state, report = a.run(catalog(), {}, [SHOW], {}, FakeAPI([video]), '2026-09-07', resolver)
        self.assertFalse(report['added'])
        resolver.seasons = [1, 2, 3]
        result, state, report = a.run(result, state, [SHOW], {}, FakeAPI([video]), '2026-10-07', resolver)
        self.assertEqual(report['added'], [video['id']])

    def test_description_candidate_resolves_then_verifies_numbering(self):
        class Resolver:
            def resolve(self, name): return SHOW
            def season_numbers(self, show): return [1, 2, 3]
        title = 'Ted Lasso RECAP: Full Series before the Final Season'
        video = item(title=title)
        video['snippet']['description'] = 'This is the full series recap of seasons 1, 2, and 3.\nSeason 1 0:00\nSeason 2 2:00\nSeason 3 4:00'
        result, state, report = a.run(catalog(), {}, [], {}, FakeAPI([video]), '2026-09-07', Resolver())
        self.assertEqual(report['added'], [video['id']])
        self.assertEqual(result['videos'][0]['title'], title)
        self.assertEqual(result['videos'][0]['lastSeason'], 3)
        self.assertEqual(report['seriesResolutions'], 2)

    def test_full_series_uses_and_persists_verified_episode_numbering(self):
        class Resolver:
            def season_numbers(self, show): return [1, 2, 3]
        video = item(title='Ted Lasso Full Series Recap | Season 1-3 Ending Explained')
        result, state, report = a.run(catalog(), {}, [SHOW], {}, FakeAPI([video]), '2026-09-07', Resolver())
        self.assertEqual(report['added'], [video['id']])
        self.assertEqual(state['series'][0]['seasonNumbers'], [1, 2, 3])
        self.assertNotIn('seasonNumbers', SHOW)
        second = item('mnopqrstuvw', 'Ted Lasso Full Series Recap | Season 1-2 Ending Explained')
        result, _, report = a.run(result, state, [SHOW], {}, FakeAPI([video, second]), '2026-09-08', object())
        self.assertEqual(report['added'], [second['id']])

    def test_addition_is_idempotent_and_does_not_mutate_inputs(self):
        original, state = catalog(), {}
        updated, state2, report = a.run(original, state, [SHOW], {}, FakeAPI(), '2026-09-07')
        self.assertEqual(original, catalog()); self.assertEqual(state, {})
        self.assertEqual(updated['revision'], 5)
        self.assertEqual(report['added'], ['abcdefghijk'])
        again, _, report2 = a.run(updated, state2, [SHOW], {}, FakeAPI(), '2026-09-08')
        self.assertEqual(again, updated); self.assertEqual(report2['added'], [])

    def test_decisions_and_manually_disabled_videos_are_not_readded(self):
        result, _, _ = a.run(catalog(), {}, [SHOW], {'abcdefghijk': {}}, FakeAPI(), '2026-09-07')
        self.assertEqual(result, catalog())
        seed = catalog(); seed['videos'] = [a.admissible(item(), CHANNEL, [SHOW], '2026-09-07')]
        seed['videos'][0]['enabled'] = False
        result, _, _ = a.run(seed, {}, [SHOW], {}, FakeAPI(), '2026-09-08')
        self.assertEqual(result, seed)

    def test_archive_checkpoint_does_not_skip_old_pages_or_new_uploads(self):
        pages = {'': {'items': [], 'nextPageToken': '1'}}
        for n in range(1, 7): pages[str(n)] = {'items': [], **({'nextPageToken': str(n + 1)} if n < 6 else {})}
        first = FakeAPI(pages=pages)
        _, state, _ = a.run(catalog(), {}, [SHOW], {}, first, '2026-09-07')
        self.assertEqual(first.tokens, ['', '1', '2', '3', '4'])
        second = FakeAPI(pages=pages)
        _, state, report = a.run(catalog(), state, [SHOW], {}, second, '2026-09-08')
        self.assertEqual(second.tokens, ['', '5', '6']); self.assertTrue(report['archivesComplete'])
        third = FakeAPI(pages=pages)
        a.run(catalog(), state, [SHOW], {}, third, '2026-09-09')
        self.assertEqual(third.tokens, [''])
        fourth = FakeAPI(pages=pages)
        a.run(catalog(), state, [SHOW], {}, fourth, '2027-03-09')
        self.assertEqual(fourth.tokens, ['', '1', '2', '3', '4'])

    def test_withdrawal_requires_three_distinct_days_and_can_recover(self):
        data, state, _ = a.run(catalog(), {}, [SHOW], {}, FakeAPI(), '2026-09-07')
        for day in ['2026-09-08', '2026-09-08', '2026-09-09']:
            data, state, _ = a.run(data, state, [SHOW], {}, FakeAPI(items=[]), day)
            self.assertTrue(data['videos'][0]['enabled'])
        data, state, report = a.run(data, state, [SHOW], {}, FakeAPI(items=[]), '2026-09-10')
        self.assertFalse(data['videos'][0]['enabled']); self.assertEqual(report['withdrawn'], ['abcdefghijk'])
        data, state, report = a.run(data, state, [SHOW], {}, FakeAPI(), '2026-09-11')
        self.assertTrue(data['videos'][0]['enabled']); self.assertEqual(report['restored'], ['abcdefghijk'])

    def test_partial_failure_preserves_catalog_and_checkpoint(self):
        class BrokenAPI(FakeAPI):
            def get(self, resource, **params):
                if resource == 'videos': raise RuntimeError('Quota unavailable')
                return super().get(resource, **params)
        data, state = catalog(), {}
        with self.assertRaises(RuntimeError): a.run(data, state, [SHOW], {}, BrokenAPI(), '2026-09-07')
        self.assertEqual(data, catalog()); self.assertEqual(state, {})

    def test_missing_upload_playlist_is_reported_without_aborting_run(self):
        class MissingUploads(FakeAPI):
            def get(self, resource, **params):
                if resource == 'playlistItems': raise a.PlaylistNotFound()
                return super().get(resource, **params)
        data, state, report = a.run(catalog(), {}, [SHOW], {}, MissingUploads(), '2026-09-07')
        self.assertEqual(data, catalog())
        self.assertEqual(report['channelErrors'], [{'channelID': CHANNEL, 'channelName': 'Recaps',
                                                     'reason': 'uploads_playlist_not_found'}])
        self.assertFalse(report['archivesComplete'])
        self.assertEqual(state['channels'][CHANNEL]['uploadsUnavailableAt'], '2026-09-07')

    def test_unclassifiable_candidates_do_not_increase_revision(self):
        data, _, report = a.run(catalog(), {}, [SHOW], {}, FakeAPI([item(title='Ted Lasso RECAP before Season 4')]), '2026-09-07')
        self.assertEqual(data, catalog()); self.assertEqual(report['skipped'], ['abcdefghijk'])


class IdentityResolutionTests(unittest.TestCase):
    def test_new_series_is_resolved_once_and_persisted(self):
        class Resolver:
            calls = 0
            def resolve(self, name):
                self.calls += 1
                return {'imdbID': 'tt999999', 'tmdbID': 1234, 'aliases': [name]}
        resolver = Resolver()
        api = FakeAPI([item(title='New Show Season 1 Recap')])
        updated, state, report = a.run(catalog(), {}, [SHOW], {}, api, '2026-09-07', resolver)
        self.assertEqual(updated['videos'][0]['imdbID'], 'tt999999')
        self.assertEqual(resolver.calls, 1); self.assertEqual(len(state['series']), 1)
        a.run(updated, state, [SHOW], {}, FakeAPI([item(title='New Show Season 1 Recap')]), '2026-09-08', resolver)
        self.assertEqual(resolver.calls, 1)

    def test_ambiguous_series_are_skipped_and_network_failures_queued(self):
        class Ambiguous:
            def resolve(self, name): return None
        class Offline:
            def resolve(self, name): raise RuntimeError('Unavailable')
        for resolver, count in [(Ambiguous(), 0), (Offline(), 1)]:
            data, state, report = a.run(catalog(), {}, [SHOW], {}, FakeAPI([item(title='New Show Season 1 Recap')]), '2026-09-07', resolver)
            self.assertEqual(data, catalog())
            self.assertEqual(len(state['pending']), count)

    def test_cinemeta_requires_unique_exact_match_and_confirmed_detail_ids(self):
        class Resolver(a.Cinemeta):
            results = [{'id': 'tt999999', 'name': 'New Show', 'type': 'series'}]
            meta = {'imdb_id': 'tt999999', 'name': 'New Show', 'type': 'series', 'moviedb_id': 123}
            def get(self, path): return {'metas': self.results} if path.startswith('catalog/') else {'meta': self.meta}
        resolver = Resolver()
        self.assertEqual(resolver.resolve('New Show')['tmdbID'], 123)
        resolver.results = Resolver.results + [{'id': 'tt888888', 'name': 'New Show', 'type': 'series'}]
        self.assertIsNone(resolver.resolve('New Show'))
        resolver.results = Resolver.results
        resolver.meta = {**Resolver.meta, 'imdb_id': 'tt111111'}
        self.assertIsNone(resolver.resolve('New Show'))

    def test_cinemeta_movie_resolution_supports_years_and_number_words(self):
        class Resolver(a.Cinemeta):
            results = [{'id': 'tt15239678', 'name': 'Dune: Part Two', 'type': 'movie', 'releaseInfo': '2024'}]
            meta = {'imdb_id': 'tt15239678', 'name': 'Dune: Part Two', 'type': 'movie', 'moviedb_id': 693134, 'releaseInfo': '2024'}
            def get(self, path): return {'metas': self.results} if path.startswith('catalog/') else {'meta': self.meta}
        resolver = Resolver()
        result = resolver.resolve_movie('Dune: Part 2')
        self.assertEqual(result['tmdbID'], 693134)
        self.assertIn('Dune: Part Two', result['aliases'])
        resolver.results = Resolver.results + [{'id': 'tt888888', 'name': 'Dune: Part Two', 'type': 'movie', 'releaseInfo': '1984'}]
        self.assertIsNone(resolver.resolve_movie('Dune: Part 2'))

    def test_context_movie_resolution_uses_related_description_year_and_alias(self):
        class Resolver(a.Cinemeta):
            results = [
                {'id': 'tt0892769', 'name': 'How to Train Your Dragon', 'type': 'movie', 'releaseInfo': '2010'},
                {'id': 'tt26743210', 'name': 'How to Train Your Dragon', 'type': 'movie', 'releaseInfo': '2025'},
            ]
            meta = {'imdb_id': 'tt0892769', 'name': 'How to Train Your Dragon', 'type': 'movie',
                    'moviedb_id': 10191, 'releaseInfo': '2010'}
            def get(self, path): return {'metas': self.results} if path.startswith('catalog/') else {'meta': self.meta}
        resolver = Resolver()
        result = a.resolve_movie_with_context(
            resolver, 'How to Train Your Dragon',
            'Forget all of the major plot events in the original HOW TO TRAIN YOUR DRAGON (2010).')
        self.assertEqual(result['imdbID'], 'tt0892769')
        self.assertIn('How to Train Your Dragon', result['aliases'])

    def test_new_movie_is_resolved_once_and_persisted(self):
        class Resolver:
            calls = 0
            def resolve_movie(self, name):
                self.calls += 1
                return {**MOVIE, 'aliases': [name, 'Fall']}
        resolver = Resolver()
        video = item('mnopqrstuvw', 'Fall (2022) in Minutes | Movie Recap')
        updated, state, report = a.run(catalog(), {}, [SHOW], {}, FakeAPI([video]), '2026-09-07', resolver, [])
        self.assertEqual(updated['videos'][0]['mediaType'], 'movie')
        self.assertEqual(resolver.calls, 1)
        self.assertEqual(len(state['movies']), 1)
        a.run(updated, state, [SHOW], {}, FakeAPI([video]), '2026-09-08', resolver, [])
        self.assertEqual(resolver.calls, 1)

    def test_expired_archive_cursor_recovers_without_losing_head(self):
        class Expired(FakeAPI):
            def get(self, resource, **params):
                if params.get('pageToken') == 'expired': raise a.InvalidPageToken()
                return super().get(resource, **params)
        api = Expired(pages={'': {'items': [], 'nextPageToken': 'fresh'}})
        _, state, _ = a.run(catalog(), {'channels': {CHANNEL: {'nextPageToken': 'expired'}}}, [SHOW], {}, api, '2026-09-07')
        self.assertEqual(state['channels'][CHANNEL]['nextPageToken'], 'fresh')

    def test_remapped_identity_cannot_publish(self):
        class Wrong:
            def resolve(self, name): return {**SHOW, 'aliases': [name]}
        data, _, _ = a.run(catalog(), {}, [SHOW], {}, FakeAPI([item(title='New Show Season 1 Recap')]), '2026-09-07', Wrong())
        self.assertEqual(data, catalog())

class InitialArchiveTests(unittest.TestCase):
    def test_manual_archive_batch_expands_within_existing_budget(self):
        from unittest.mock import patch
        pages = {'': {'items': [], 'nextPageToken': '1'}}
        for n in range(1, 25):
            pages[str(n)] = {'items': [], 'nextPageToken': str(n + 1)}
        api = FakeAPI(pages=pages)
        with patch.object(a, 'ARCHIVE_PAGES', 20):
            _, state, _ = a.run(catalog(), {}, [SHOW], {}, api, '2026-09-07')
        self.assertEqual(len(api.tokens), 21)
        self.assertEqual(state['channels'][CHANNEL]['nextPageToken'], '21')
        self.assertLess(api.calls, a.MAX_CALLS)


if __name__ == '__main__': unittest.main()

class RetryScheduleTests(unittest.TestCase):
    def test_six_calendar_months_clamps_month_end(self):
        self.assertEqual(a.six_months_after('2026-08-31'), '2027-02-28')
        self.assertEqual(a.six_months_after('2023-08-31'), '2024-02-29')
        self.assertEqual(a.six_months_after('2026-09-07'), '2027-03-07')

    def test_monthly_does_not_restart_archive(self):
        pages = {'': {'items': [], 'nextPageToken': 'old'}}
        api = FakeAPI(items=[], pages=pages)
        state = {'channels': {CHANNEL: {'completedAt': '2026-09-07', 'nextPageToken': None}}}
        a.run(catalog(), state, [SHOW], {}, api, '2026-10-08')
        self.assertEqual(api.tokens, [''])

    def test_rejected_video_is_not_requeried_daily_but_monthly_checks_metadata(self):
        video = item(); video['snippet'].pop('defaultAudioLanguage')
        data, state, report = a.run(catalog(), {}, [SHOW], {}, FakeAPI([video]), '2026-09-07')
        self.assertEqual(report['rejectionsByReason'], {'audio_language_missing': 1})
        data, state, report = a.run(data, state, [SHOW], {}, FakeAPI([video]), '2026-09-08')
        self.assertEqual(report['candidatesChecked'], 0)
        data, state, report = a.run(data, state, [SHOW], {}, FakeAPI([video]), '2026-10-07')
        self.assertEqual(report['unchangedRechecks'], 1)
        # The same ID becomes eligible when the uploader adds language metadata.
        data, state, report = a.run(data, state, [SHOW], {}, FakeAPI(), '2026-11-06')
        self.assertEqual(report['added'], ['abcdefghijk'])
        self.assertFalse(state['rejected'])

    def test_rule_change_rechecks_old_ids_outside_recent_uploads(self):
        from unittest.mock import patch
        video = item(); video['snippet'].pop('defaultAudioLanguage')
        data, state, _ = a.run(catalog(), {}, [SHOW], {}, FakeAPI([video]), '2026-09-07')
        api = FakeAPI([item()], pages={'': {'items': []}})
        with patch.object(a, 'POLICY_VERSION', 999):
            data, _, report = a.run(data, state, [SHOW], {}, api, '2026-09-08')
        self.assertEqual(report['added'], ['abcdefghijk'])

    def test_legacy_rejection_metadata_unavailable_is_retained(self):
        seed = {'rejected': {'abcdefghijk': {'channelID': None, 'reason': 'legacy'}}}
        _, state, report = a.run(catalog(), seed, [SHOW], {}, FakeAPI(items=[]), '2026-09-07')
        self.assertEqual(report['rejectionsByReason'], {'metadata_unavailable': 1})
