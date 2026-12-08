from datetime import date

from django.contrib.auth.models import User
from django.test import TestCase

from .models import Food
from .test_gate0_pricing import FormNestingParser


class LaunchDateTests(TestCase):
    def setUp(self):
        self.user=User.objects.create_superuser('launch-date-editor')
        self.client.force_login(self.user)
        self.food=Food.objects.create(name='Launch date',stage='launch',owner=self.user)
        self.url='/food/%s/'%self.food.pk

    def test_standalone_date_above_checkpoints_saves_and_reloads(self):
        html=self.client.get(self.url).content.decode()
        self.assertIn('Бодитоор нэвтрүүлсэн огноо',html)
        self.assertIn('type="date" name="market_launch_date"',html)
        self.assertLess(html.index('id_market_launch_date'),html.index('id_day7_checked_date'))
        parser=FormNestingParser();parser.feed(html)
        self.assertFalse(parser.nested)
        response=self.client.post(self.url,{'action':'launch_date_save','market_launch_date':'2026-12-08'})
        self.assertEqual(response.status_code,302)
        self.food.refresh_from_db()
        self.assertEqual(self.food.market_launch_date,date(2026,12,8))
        self.assertContains(self.client.get(self.url),'value="2026-12-08"')

    def test_invalid_date_does_not_save_and_blank_clears(self):
        self.food.market_launch_date=date(2026,12,8);self.food.save()
        response=self.client.post(self.url,{'action':'launch_date_save','market_launch_date':'invalid'})
        self.assertEqual(response.status_code,200)
        self.assertIn('market_launch_date',response.context['launch_date_form'].errors)
        self.food.refresh_from_db()
        self.assertEqual(self.food.market_launch_date,date(2026,12,8))
        self.assertEqual(self.client.post(self.url,{'action':'launch_date_save','market_launch_date':''}).status_code,302)
        self.food.refresh_from_db()
        self.assertIsNone(self.food.market_launch_date)

    def test_other_stages_cannot_change_date(self):
        self.food.stage='gate3';self.food.save()
        response=self.client.post(self.url,{'action':'launch_date_save','market_launch_date':'2026-12-08'})
        self.assertEqual(response.status_code,403)
        page=self.client.get(self.url+'?gate=launch')
        self.assertTrue(page.context['launch_date_form'].fields['market_launch_date'].disabled)
        self.food.refresh_from_db()
        self.assertIsNone(self.food.market_launch_date)
