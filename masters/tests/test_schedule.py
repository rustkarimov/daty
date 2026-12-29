from django.test import TestCase
from datetime import date, time, timedelta
from unittest.mock import patch
from datetime import datetime as real_datetime

from ..models import Booking, Service, Schedule, DayOff, ExtraWorkingDay, Vacation
from ..utils.schedule_utils import ScheduleCalculator
from .factories import (
    create_master,
    create_service,
    create_schedule,
    get_next_monday,
)

import json


class HomeScheduleCalculatorTest(TestCase):
    """Тесты расчёта слотов для домашнего режима"""

    def setUp(self):
        self.master = create_master()
        self.master.uses_away_mode = False
        self.master.home_buffer_between_bookings = 15 # Буфер 15 мин
        self.master.save()
        
        self.service = create_service(self.master, duration=60)
        create_schedule(self.master, days=range(7), start=time(9,0), end=time(18,0))
        self.test_date = get_next_monday()
        self.calc = ScheduleCalculator(self.master)

    def test_empty_day_slots(self):
        """Пустой день: слоты идут с шагом 15"""
        slots = self.calc.generate_time_slots(self.test_date, 60)
        self.assertTrue(len(slots) > 0)
        self.assertEqual(slots[0]['start'], '09:00')
        self.assertEqual(slots[0]['end'], '') # Для дома end = пустая строка
        self.assertEqual(slots[1]['start'], '09:15')

    def test_home_buffer_between_bookings(self):
        """Буфер в домашнем режиме: между записями 15 минут"""
        # Создаём запись на 09:00-10:00
        Booking.objects.create(
            master=self.master, service=self.service,
            client_name='Клиент 1', encrypted_phone=b'fake',
            date=self.test_date, time=time(9, 0),
            status='confirmed'
        )
        slots = self.calc.generate_time_slots(self.test_date, 60)
        
        # Из-за буфера 15 минут, следующий слот не может быть раньше 10:15
        # Первый слот после занятости
        next_slots = [s for s in slots if s['start'] >= '10:00']
        self.assertTrue(len(next_slots) > 0)
        self.assertEqual(next_slots[0]['start'], '10:15')

    def test_booking_on_weekend(self):
        """Выходной день: слотов нет"""
        DayOff.objects.create(master=self.master, date=self.test_date)
        slots = self.calc.generate_time_slots(self.test_date, 60)
        self.assertEqual(len(slots), 0)

    def test_vacation_day(self):
        """Отпуск: слотов нет, даже если есть расписание"""
        # Создаем отпуск, который захватывает тестовую дату
        Vacation.objects.create(
            master=self.master,
            start_date=self.test_date - timedelta(days=1),
            end_date=self.test_date + timedelta(days=1),
        )
        slots = self.calc.generate_time_slots(self.test_date, 60)
        self.assertEqual(len(slots), 0)


class AwayScheduleCalculatorTest(TestCase):
    """Тесты расчёта слотов для выездного режима"""

    def setUp(self):
        self.master = create_master()
        self.master.uses_away_mode = True # Включаем глобальный выезд
        self.master.away_travel_time_before_default = 30
        self.master.away_travel_time_after_default = 30
        self.master.arrival_window_minutes = 30
        self.master.save()
        
        self.service = create_service(self.master, duration=60)
        
        # Для away просто ставим is_away_day=True в обычном расписании
        create_schedule(self.master, days=range(7), start=time(9,0), end=time(18,0))
        Schedule.objects.filter(master=self.master).update(is_away_day=True)
            
        self.test_date = get_next_monday()
        self.calc = ScheduleCalculator(self.master)

    def test_away_empty_day(self):
        """Выездной режим: слот = [A, A+W]"""
        slots = self.calc.generate_time_slots(self.test_date, 60)
        self.assertTrue(len(slots) > 0)
        self.assertEqual(slots[0]['start'], '09:00')
        self.assertEqual(slots[0]['end'], '09:30') # Интервал приезда

    def test_away_absorption(self):
        """Выездной режим: поглощение дорог (мастер не может успеть на 11:30)"""
        # Запись на 09:00 (A=09:00, B=30, W=30, S=60, F=30)
        # Занятость: [08:30, 11:00]
        Booking.objects.create(
            master=self.master, service=self.service,
            client_name='Клиент 1', encrypted_phone=b'fake',
            date=self.test_date, time=time(9, 0),
            status='confirmed', service_mode='away',
            travel_time_before=30, travel_time_after=30
        )
        
        slots = self.calc.generate_time_slots(self.test_date, 60)
        
        # Следующий клиент (B=30) не может приехать раньше 11:00
        # Так как поглощение F_prev(30) и B_new(30) = max(30,30) = 30
        self.assertTrue(len(slots) > 0)
        self.assertEqual(slots[0]['start'], '11:00')

    def test_away_ignored_if_global_disabled(self):
        """Если uses_away_mode=False, is_away_day игнорируется"""
        self.master.uses_away_mode = False
        self.master.save()
        
        slots = self.calc.generate_time_slots(self.test_date, 60)
        self.assertTrue(len(slots) > 0)
        self.assertEqual(slots[0]['end'], '') # Домашний режим, нет интервала

    def test_min_booking_lead_time(self):
        """Ограничитель: слоты не раньше чем через N часов от 'сейчас'"""
        self.master.min_booking_lead_time = 2  # 2 часа
        self.master.save()

        today = date.today()

        # "Замораживаем" время внутри schedule_utils на 10:00
        frozen_now = real_datetime(today.year, today.month, today.day, 10, 0, 0)

        class FrozenDateTime(real_datetime):
            @classmethod
            def now(cls, tz=None):
                return frozen_now

        with patch('masters.utils.schedule_utils.datetime', FrozenDateTime):
            slots = self.calc.generate_time_slots(today, 60)

        self.assertGreater(len(slots), 0, "Слоты не сгенерированы")
        
        def to_mins(t_str):
            h, m = map(int, t_str.split(':'))
            return h * 60 + m

        # "Сейчас" 10:00, лид-тайм 2ч => минимум 12:00
        self.assertGreaterEqual(
            to_mins(slots[0]['start']), to_mins('12:00'),
            f"Первый слот {slots[0]['start']} раньше 12:00 — лид-тайм не соблюдён"
        )

    def test_no_past_slots_today_without_current_time(self):
        """Сегодня, лид-тайм=0, current_time=None — слоты до 'сейчас' не генерируются."""
        today = date.today()

        Schedule.objects.filter(master=self.master).delete()
        create_schedule(self.master, days=[today.weekday()], start=time(9, 0), end=time(18, 0))

        frozen_now = real_datetime(today.year, today.month, today.day, 15, 0, 0)

        class FrozenDateTime(real_datetime):
            @classmethod
            def now(cls, tz=None):
                return frozen_now

        with patch('masters.utils.schedule_utils.datetime', FrozenDateTime):
            slots = self.calc.generate_time_slots(today, 60)

        self.assertGreater(len(slots), 0, "После 15:00 должны быть слоты")
        self.assertGreaterEqual(slots[0]['start'], '15:00')


class AwayModeSettingsTest(TestCase):
    """Тесты переключения выездного режима и его настроек."""

    def setUp(self):
        self.master = create_master()
        self.master.uses_away_mode = False
        self.master.save()
        self.client.force_login(self.master.user)

    def test_toggle_away_mode(self):
        """Включение выездного режима."""
        url = '/api/settings/general/'
        response = self.client.post(
            url,
            data=json.dumps({'uses_away_mode': True}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        self.master.refresh_from_db()
        self.assertTrue(self.master.uses_away_mode)


class MidnightScheduleTest(TestCase):
    """
    Тесты расчёта слотов на границе суток.
    Проверяем, что вчерашняя запись не блокирует сегодня.
    """

    def setUp(self):
        self.master = create_master()
        self.master.uses_away_mode = True
        self.master.away_travel_time_before_default = 0
        self.master.away_travel_time_after_default = 0
        self.master.arrival_window_minutes = 0
        self.master.save()

        self.service = create_service(self.master, duration=240)  # 4 часа

        # Расписание на все дни: 00:00–23:59, выездной режим
        create_schedule(self.master, days=range(7), start=time(0, 0), end=time(23, 59))
        Schedule.objects.filter(master=self.master).update(is_away_day=True)

        self.test_date = get_next_monday()
        self.calc = ScheduleCalculator(self.master)

    def test_yesterday_booking_does_not_block_today(self):
        """Бронь вчера 23:00 на 4 часа не должна блокировать сегодня."""
        from datetime import timedelta
        yesterday = self.test_date - timedelta(days=1)

        Booking.objects.create(
            master=self.master, service=self.service,
            client_name='Вчерашний', encrypted_phone=b'fake',
            date=yesterday, time=time(23, 0),
            status='confirmed', service_mode='away',
            travel_time_before=0, travel_time_after=0
        )

        slots = self.calc.generate_time_slots(self.test_date, 60)

        self.assertGreater(len(slots), 0, "Сегодня не должно быть блокировок от вчера")
        self.assertEqual(slots[0]['start'], '00:00')


class ServiceLongerThanDayTest(TestCase):
    """Услуга не влезает в день с перерывом — слотов нет."""

    def setUp(self):
        self.master = create_master()
        self.master.uses_away_mode = False
        self.master.save()
        self.test_date = get_next_monday()
        self.calc = ScheduleCalculator(self.master)

    def test_service_longer_than_day_with_break_no_slots(self):
        """Услуга 10 ч (600 мин) в день 10–19 (9 ч) с перерывом 14–15 → нет слотов."""
        from ..models import Schedule, Break

        Schedule.objects.filter(master=self.master).delete()
        create_schedule(self.master, days=range(7), start=time(10, 0), end=time(19, 0))

        sched = Schedule.objects.filter(master=self.master).first()
        Break.objects.create(schedule=sched, start_time=time(14, 0), end_time=time(15, 0))

        slots = self.calc.generate_time_slots(self.test_date, 600)
        self.assertEqual(len(slots), 0)

    def test_service_after_break_not_fit(self):
        """Услуга 4 ч (240 мин), день 10–19, перерыв 14–15 → слот 15:00 влезает (15:00+240=19:00), 15:30 — нет."""
        from ..models import Schedule, Break

        Schedule.objects.filter(master=self.master).delete()
        create_schedule(self.master, days=range(7), start=time(10, 0), end=time(19, 0))

        sched = Schedule.objects.filter(master=self.master).first()
        Break.objects.create(schedule=sched, start_time=time(14, 0), end_time=time(15, 0))

        slots = self.calc.generate_time_slots(self.test_date, 240)

        # Слот 15:00 должен быть (15:00 + 240 = 19:00, влезает)
        self.assertTrue(any(s['start'] == '15:00' for s in slots))
        # Слот 15:30 не должен (15:30 + 240 = 19:30 > 19:00)
        self.assertFalse(any(s['start'] == '15:30' for s in slots))