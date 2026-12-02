import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from gazetteamend.desk import GazetteDesk
from gazetteamend.map_cards import retrieval as engine
from gazetteamend.map_cards import service as map_cards
from gazetteamend.map_cards.contracts import FolioCard
from gazetteamend.map_locator import service as locator
from gazetteamend.retraction_registry import service as retractions
from gazetteamend.schema import CatalogueFigure, FolioInquiry, ShelfReview


def card(ref, *, label, group, districts, location_code, folio, quality,
         keywords=(), field=None, starts=0, ends=None):
    return {
        'ref': ref, 'label': label, 'group': group, 'field': field or label,
        'keywords': list(keywords), 'starts': starts, 'ends': ends, 'quality': quality,
        'location_code': location_code, 'districts': list(districts), 'folio': folio,
    }


def inquiry(query='东埠渡埠图', at=100, **facts):
    raw = {'query': query, 'at': at, 'actor': 'operator', 'scope': 'desk', 'limit': 5, 'facts': facts}
    return FolioInquiry.parse(raw)


class IndependentClueLaneTests(TestCase):
    def setUp(self):
        self.hot = card('hot-card', label='东埠渡埠图', group='north', districts=['west'],
                        location_code='west-place', folio='west-f', quality=0.95)
        # The colder page shares only the migrated alias and belongs to the requested jurisdiction.
        self.cold = card('cold-card', label='河街旧渡口图', group='south', districts=['east'],
                         location_code='east-place', folio='east-f', quality=0.4,
                         keywords=['东埠渡埠图'])

    def frame(self, **facts):
        frame = ShelfReview(inquiry(**facts))
        map_cards.evaluate(frame, [self.hot, self.cold])
        return frame

    def test_district_lane_collects_only_clue_matches(self):
        frame = self.frame(district='east')
        visible = {row.ref: row for row in (FolioCard.parse(self.hot), FolioCard.parse(self.cold))}
        lane = engine.district_lane(frame, visible)
        self.assertEqual(lane, ('cold-card',))

    def test_clue_corroborated_place_outranks_popular_foreign_page(self):
        ranked = self.frame(district='east')
        self.assertIn(engine.CLUE_LABEL,
                      ranked.located_figures['cold-card'].folio_details['recall'])
        self.assertNotIn(engine.CLUE_LABEL,
                         ranked.located_figures['hot-card'].folio_details['recall'])
        order = [entry.ref for entry in ranked.ordered()]
        self.assertLess(order.index('cold-card'), order.index('hot-card'))

    def test_without_clue_the_hot_page_keeps_its_lead(self):
        ranked = self.frame()
        order = [entry.ref for entry in ranked.ordered()]
        self.assertLess(order.index('hot-card'), order.index('cold-card'))


class PendingReviewGateTests(TestCase):
    def figure(self, ref, location_code, districts=('east',), folio='shared-folio'):
        return CatalogueFigure(ref, '同名旧地', 'group',
                               {'location_code': location_code, 'districts': list(districts),
                                'folio': folio}).vote('match', 2.0)

    def test_two_unresolved_places_hold_all_links(self):
        frame = ShelfReview(inquiry())
        frame.located_figures = {
            'one': self.figure('one', 'place-a'),
            'two': self.figure('two', 'place-b'),
        }
        locator.evaluate(frame, [])
        self.assertEqual(frame.shelf_links, [])
        self.assertEqual(frame.shelf_trace['decision'], 'locate-folio_pending_review')
        self.assertEqual(frame.shelf_exclusions['attribution_pending_review'], 2)
        self.assertEqual(frame.shelf_trace['pending_review']['places'], ['place-a', 'place-b'])

    def test_district_clue_resolves_the_ambiguity(self):
        frame = ShelfReview(inquiry(district='east'))
        frame.located_figures = {
            'one': self.figure('one', 'place-a'),
            'two': self.figure('two', 'place-b'),
        }
        locator.evaluate(frame, [])
        self.assertEqual(frame.shelf_trace['decision'], 'locate-folio_ready')
        self.assertEqual({row['ref'] for row in frame.shelf_links}, {'one', 'two'})

    def test_single_place_is_never_held(self):
        frame = ShelfReview(inquiry())
        frame.located_figures = {'one': self.figure('one', 'place-a')}
        locator.evaluate(frame, [])
        self.assertEqual(frame.shelf_trace['decision'], 'locate-folio_ready')
        self.assertEqual([row['ref'] for row in frame.shelf_links], ['one'])


class RetractionInvalidationTests(TestCase):
    def test_deny_invalidates_the_attribution_it_backed(self):
        frame = ShelfReview(inquiry())
        frame.located_figures['option'] = CatalogueFigure('option', 'candidate', 'north', {}).vote('match', 1.0)
        notice = {'ref': 'ban', 'starts': 0, 'target': 'option', 'mode': 'deny', 'why': 'printing_error'}
        retractions.evaluate(frame, [notice])
        self.assertNotIn('option', frame.located_figures)
        self.assertEqual(frame.shelf_exclusions['folio_retracted'], 1)
        invalidated = frame.shelf_trace['invalidated_attributions']
        self.assertEqual([item['ref'] for item in invalidated], ['option'])
        self.assertEqual(invalidated[0]['why'], 'printing_error')

    def test_expired_notice_does_not_invalidate(self):
        frame = ShelfReview(inquiry())
        frame.located_figures['option'] = CatalogueFigure('option', 'candidate', 'north', {}).vote('match', 1.0)
        notice = {'ref': 'ban', 'starts': 0, 'ends': 100, 'target': 'option',
                  'mode': 'deny', 'why': 'printing_error'}
        retractions.evaluate(frame, [notice])
        self.assertIn('option', frame.located_figures)
        self.assertNotIn('invalidated_attributions', frame.shelf_trace)


class DeskEndToEndTests(TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.desk = GazetteDesk(Path(self.directory.name) / 'desk.sqlite')

    def publish(self, command, expected, operations, withdrawals=None):
        release = {'command': command, 'expected': expected, 'reason': 'regression',
                   'operations': operations}
        if withdrawals is not None:
            release['withdrawals'] = withdrawals
        return self.desk.publish(release)

    def test_renamed_place_is_found_through_glossary_expansion(self):
        glossary = [{'ref': 'rename', 'form': '新东埠', 'expansions': ['旧河街'],
                     'scope': 'desk', 'priority': 4, 'starts': 0}]
        listings = [card('renamed-page', label='旧河街渡口图', group='south', districts=['east'],
                         location_code='east-place', folio='east-f', quality=0.7,
                         keywords=['旧河街'])]
        self.publish('seed', 0, {'placename_normalizer': glossary, 'map_cards': listings})
        found = self.desk.lookup({'query': '新东埠 渡口', 'at': 100})
        self.assertEqual([row['ref'] for row in found['result']], ['renamed-page'])

        missing = self.desk.lookup({'query': '新东埠 渡口', 'at': 100,
                                    'scope': 'unregistered-desk'})
        self.assertEqual(missing['result'], [])

    def test_jurisdiction_clue_delivers_only_the_confirmed_place(self):
        listings = [
            card('right', label='东埠渡埠图', group='south', districts=['east'],
                 location_code='east-place', folio='east-f', quality=0.4),
            card('wrong', label='东埠渡埠图', group='north', districts=['west'],
                 location_code='west-place', folio='west-f', quality=0.95),
        ]
        boundary = [{'ref': 'desk-policy', 'starts': 0, 'weight': 0.55,
                     'offers': ['east', 'west'], 'requires': ['east'], 'unknown': False}]
        self.publish('seed', 0, {'map_cards': listings, 'district_boundaries': boundary})
        answer = self.desk.lookup({'query': '东埠渡埠图', 'at': 100, 'facts': {'district': 'east'}})
        self.assertEqual([row['ref'] for row in answer['result']], ['right'])

    def test_withdrawn_card_and_its_group_disappear(self):
        listings = [
            card('held', label='东埠渡埠图', group='north', districts=['east'],
                 location_code='place-a', folio='f-a', quality=0.8),
            card('mate', label='东埠渡埠图', group='north', districts=['east'],
                 location_code='place-b', folio='f-b', quality=0.8),
        ]
        self.publish('seed', 0, {'map_cards': listings})
        self.publish('withdraw-one', 1, {}, withdrawals={'held': True})
        after_card = self.desk.lookup({'query': '东埠渡埠图', 'at': 100})
        self.assertEqual([row['ref'] for row in after_card['result']], ['mate'])

        group_ban = [{'ref': 'group-ban', 'starts': 0, 'target': 'group:north',
                      'mode': 'deny', 'why': 'printing_error'}]
        self.publish('withdraw-group', 2, {'retraction_registry': group_ban})
        after_group = self.desk.lookup({'query': '东埠渡埠图', 'at': 100})
        self.assertEqual(after_group['result'], [])
        self.assertEqual(after_group['reasons'].get('folio_retracted'), 1)
        self.assertEqual(
            [item['ref'] for item in after_group['context']['invalidated_attributions']],
            ['mate'])

    def test_ambiguous_name_without_clues_returns_pending_review(self):
        listings = [
            card('place-a-page', label='东埠渡埠图', group='g1', districts=['east'],
                 location_code='place-a', folio='f-a', quality=0.8),
            card('place-b-page', label='东埠渡埠图', group='g2', districts=['east'],
                 location_code='place-b', folio='f-b', quality=0.8),
        ]
        self.publish('seed', 0, {'map_cards': listings})
        held = self.desk.lookup({'query': '东埠渡埠图', 'at': 100})
        self.assertEqual(held['result'], [])
        self.assertEqual(held['context']['decision'], 'locate-folio_pending_review')
        self.assertEqual(held['reasons'].get('attribution_pending_review'), 2)

        resolved = self.desk.lookup({'query': '东埠渡埠图', 'at': 100,
                                     'facts': {'district': 'east'}})
        self.assertEqual(resolved['context']['decision'], 'locate-folio_ready')
        self.assertTrue(resolved['result'])
