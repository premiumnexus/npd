from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase

from .gate3_typed import Gate3Form
from .models import Food, LaunchCheckpoint


class Gate3LaunchNPSTests(TestCase):
    def setUp(self):
        self.user=User.objects.create_superuser('nps-reviewer')
        self.client.force_login(self.user)
        self.food=Food.objects.create(name='NPS review',stage='gate3',owner=self.user)
        self.url='/food/%s/'%self.food.pk

    def test_three_scores_and_average_appear_after_36_as_readonly_summary(self):
        for day,score in ((7,'-20'),(14,'0'),(30,'80')):
            LaunchCheckpoint.objects.create(development=self.food,day=day,nps_percent=score)
        summary=Gate3Form(food=self.food).launch_nps_summary
        self.assertEqual([row['score'] for row in summary['rows']],[Decimal('-20'),Decimal(0),Decimal(80)])
        self.assertEqual(summary['average'],Decimal(20))
        html=self.client.get(self.url).content.decode()
        section=html.split('<section class="gate3-launch-nps"',1)[1].split('</section>',1)[0]
        self.assertIn('Нэвтрүүлэлтийн шатны NPS оноо',section)
        self.assertIn('data-launch-nps-average>20.00</dd>',section)
        for day,value in ((7,'-20.00'),(14,'0.00'),(30,'80.00')):
            self.assertIn('data-launch-nps-day="%s">%s</dd>'%(day,value),section)
        self.assertLess(html.index('name="customer_comments"'),html.index('id="launch-nps-heading"'))
        self.assertNotIn('<input',section)
        self.assertNotIn('<textarea',section)

    def test_missing_scores_are_excluded_and_zero_counts(self):
        summary=Gate3Form(food=self.food).launch_nps_summary
        self.assertIsNone(summary['average'])
        self.assertEqual(summary['count'],0)
        self.assertContains(self.client.get(self.url),'data-launch-nps-average>—</dd>')
        LaunchCheckpoint.objects.create(development=self.food,day=7,nps_percent=0)
        LaunchCheckpoint.objects.create(development=self.food,day=14,nps_percent=None)
        LaunchCheckpoint.objects.create(development=self.food,day=30,nps_percent=40)
        summary=Gate3Form(food=self.food).launch_nps_summary
        self.assertEqual(summary['count'],2)
        self.assertEqual(summary['average'],Decimal(20))

    def test_summary_uses_latest_launch_scores_and_ignores_posted_values(self):
        row=LaunchCheckpoint.objects.create(development=self.food,day=7,nps_percent=10)
        self.assertContains(self.client.get(self.url),'data-launch-nps-average>10.00</dd>')
        row.nps_percent=50;row.save()
        response=self.client.post(self.url,{'action':'gate3_save','launch_nps_average':'999'})
        self.assertEqual(response.status_code,302)
        self.assertContains(self.client.get(self.url),'data-launch-nps-average>50.00</dd>')
