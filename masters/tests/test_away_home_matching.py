"""
Тесты соответствия услуги (is_away_available) и дня (is_away_for_date).
"""
import json
from datetime import time, timedelta

from django.test import TestCase

from ..models import Booking, Schedule, Service
from ..utils.schedule_utils import ScheduleCalculator
from .factories import (
    create_master,
    create_service,
    create_schedule,
    get_next_monday,
)


class AwayHomeMatchingTest(TestCase):
    """Тесты: выездная услуга — только выездной день; домашняя — только домашний; смешаны — выездной."""

    def setUp(self):
        self.master = create_master()
        self.master.uses_away_mode = True
        self.master.save()

        # Расписание: понедельник — домашний, вторник — выездной
        Schedule.objects.filter(master=self.master).delete()
        create_schedule(self.master, days=[0], start=time(9, 0), end=time(18, 0))
        Schedule.objects.filter(master=self.master, day_of_week=0).update(is_away_day=False)
        create_schedule(self.master, days=[1], start=time(9, 0), end=time(18, 0))
        Schedule.objects.filter(master=self.master, day_of_week=1).update(is_away_day=True)

        self.home_service = create_service(self.master, name='Домашняя', duration=60, is_away_available=False)
        self.away_service = create_service(self.master, name='Выездная', duration=60, is_away_available=True)

        self.calc = ScheduleCalculator(self.master)

    def _get_next_day(self, weekday):
        """Ближайший день с указанным weekday (0=Пн)."""
        from datetime import date
        today = date.today()
        days_ahead = (weekday - today.weekday()) % 7
        if days_ahead == 0:
            days_ahead = 7
        return today + timedelta(days=days_ahead)

    def test_available_dates_away_only(self):
        """Выездная услуга → только выездные дни."""
        from django.test import Client
        c = Client()
        c.force_login(self.master.user)

        r = c.get(f'/api/{self.master.public_slug}/dates/?total_duration=60&is_away=1')
        data = r.json()
        dates = [d['date'] for d in data.get('dates', [])]

        # Все даты должны быть выездными (вторник)
        self.assertTrue(len(dates) > 0)
        for d in dates:
            from datetime import datetime
            dt = datetime.strptime(d, '%Y-%m-%d').date()
            self.assertTrue(self.calc.is_away_for_date(dt), f"{d} не выездной")

    def test_available_dates_home_only(self):
        """Домашняя услуга → только домашние дни."""
        from django.test import Client
        c = Client()
        c.force_login(self.master.user)

        r = c.get(f'/api/{self.master.public_slug}/dates/?total_duration=60&is_away=0')
        data = r.json()
        dates = [d['date'] for d in data.get('dates', [])]

        self.assertTrue(len(dates) > 0)
        for d in dates:
            from datetime import datetime
            dt = datetime.strptime(d, '%Y-%m-%d').date()
            self.assertFalse(self.calc.is_away_for_date(dt), f"{d} не домашний")

    def test_available_dates_mixed_away(self):
        """Смешаны (выездная + домашняя) → только выездные дни."""
        from django.test import Client
        c = Client()
        c.force_login(self.master.user)

        # is_away=1 (смешаны → выездной)
        r = c.get(f'/api/{self.master.public_slug}/dates/?total_duration=120&is_away=1')
        data = r.json()
        dates = [d['date'] for d in data.get('dates', [])]

        self.assertTrue(len(dates) > 0)
        for d in dates:
            from datetime import datetime
            dt = datetime.strptime(d, '%Y-%m-%d').date()
            self.assertTrue(self.calc.is_away_for_date(dt), f"{d} не выездной")

    def test_available_slots_away_in_home_day_empty(self):
        """Выездная услуга в домашний день → slots: []."""
        from django.test import Client
        c = Client()
        c.force_login(self.master.user)

        home_date = self._get_next_day(0)  # понедельник — домашний
        r = c.get(f'/api/{self.master.public_slug}/slots/?total_duration=60&date={home_date}&is_away=1')
        data = r.json()
        self.assertEqual(data.get('slots', []), [])

    def test_create_booking_away_in_home_day_fails(self):
        """Создание записи: выездная услуга в домашний день → 400."""
        from django.test import Client
        c = Client()
        c.force_login(self.master.user)

        home_date = self._get_next_day(0)
        r = c.post(
            f'/api/{self.master.public_slug}/book/',
            data=json.dumps({
                'service_id': self.away_service.id,
                'client_name': 'Тест',
                'client_phone': '79991112233',
                'date': home_date.strftime('%Y-%m-%d'),
                'time': '10:00',
                'created_by': 'client',
            }),
            content_type='application/json'
        )
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Booking.objects.count(), 0)

    def test_create_booking_home_in_away_day_fails(self):
        """Создание записи: домашняя услуга в выездной день → 400."""
        from django.test import Client
        c = Client()
        c.force_login(self.master.user)

        away_date = self._get_next_day(1)  # вторник — выездной
        r = c.post(
            f'/api/{self.master.public_slug}/book/',
            data=json.dumps({
                'service_id': self.home_service.id,
                'client_name': 'Тест',
                'client_phone': '79991112233',
                'date': away_date.strftime('%Y-%m-%d'),
                'time': '10:00',
                'created_by': 'client',
            }),
            content_type='application/json'
        )
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Booking.objects.count(), 0)

    def test_create_multiple_bookings_mixed_away_day_ok(self):
        """Смешаны (выездная + домашняя), день выездной → 200."""
        from django.test import Client
        c = Client()
        c.force_login(self.master.user)

        away_date = self._get_next_day(1)
        r = c.post(
            f'/api/{self.master.public_slug}/book-multiple/',
            data=json.dumps({
                'services': [self.away_service.id, self.home_service.id],
                'client_name': 'Тест',
                'client_phone': '79991112233',
                'date': away_date.strftime('%Y-%m-%d'),
                'client_address': 'ул. Тестовая, 1',
                'start_time': '10:00',
                'created_by': 'client',
            }),
            content_type='application/json'
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Booking.objects.count(), 2)