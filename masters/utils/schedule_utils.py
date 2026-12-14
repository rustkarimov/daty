"""
Расчёт свободного времени мастера.
Единая логика с флагом is_away_day.
"""
from datetime import datetime, time, timedelta, date
from typing import List

from ..models import (
    Master,
    Schedule,
    DayOff,
    Booking,
    ExtraWorkingDay,
    Vacation,
)


class ScheduleCalculator:
    """Класс для расчёта свободного времени мастера."""

    def __init__(self, master: Master):
        self.master = master

    # ============================================================
    # РАБОЧИЕ ЧАСЫ И ПЕРЕРЫВЫ
    # ============================================================

    def get_working_hours_and_mode_for_date(self, target_date: date):
        """
        Возвращает (start_time, end_time, is_away_day) или None, если день нерабочий.
        Приоритет: Vacation > DayOff > ExtraWorkingDay > Schedule.
        """
        # Отпуск — день нерабочий, независимо от расписания
        if Vacation.objects.filter(
            master=self.master,
            start_date__lte=target_date,
            end_date__gte=target_date,
        ).exists():
            return None

        if DayOff.objects.filter(master=self.master, date=target_date).exists():
            return None

        extra_day = ExtraWorkingDay.objects.filter(
            master=self.master, date=target_date
        ).first()
        
        is_away_enabled = self.master.uses_away_mode

        if extra_day:
            return (extra_day.start_time, extra_day.end_time, extra_day.is_away_day and is_away_enabled)

        day_of_week = target_date.weekday()
        schedule = Schedule.objects.filter(
            master=self.master, day_of_week=day_of_week
        ).first()
        if schedule:
            return (schedule.start_time, schedule.end_time, schedule.is_away_day and is_away_enabled)

        return None

    def get_breaks_for_date(self, target_date: date):
        """Перерывы в минутах от начала дня."""
        def to_min(t: time) -> int:
            return t.hour * 60 + t.minute

        extra_day = ExtraWorkingDay.objects.filter(
            master=self.master, date=target_date
        ).first()
        if extra_day:
            return [
                (to_min(s), to_min(e))
                for s, e in extra_day.breaks.all().values_list('start_time', 'end_time')
            ]

        day_of_week = target_date.weekday()
        schedule = Schedule.objects.filter(
            master=self.master, day_of_week=day_of_week
        ).first()
        if schedule:
            return [
                (to_min(s), to_min(e))
                for s, e in schedule.breaks.all().values_list('start_time', 'end_time')
            ]

        return []


    def is_away_for_date(self, target_date):
        """
        Единый источник правды: день выездной, только если
        мастер вообще умеет выезжать (uses_away_mode = True)
        И конкретный день помечен как выездной (is_away_day = True).
        """
        if not self.master.uses_away_mode:
            return False
        info = self.get_working_hours_and_mode_for_date(target_date)
        return info[2] if info else False

    # ============================================================
    # ЗАНЯТЫЕ СЛОТЫ
    # ============================================================

    def get_booked_slots_for_date(self, target_date: date, is_away_day: bool):
        """
        Занятые интервалы на дату.
        """
        bookings = Booking.objects.filter(
            master=self.master,
            date=target_date,
            status__in=['confirmed', 'pending'],
        ).select_related('service')

        def to_minutes(dt):
            return (dt.date() - target_date).days * 1440 + dt.hour * 60 + dt.minute

        booked_slots = []
        for booking in bookings:
            base_duration = (booking.service.duration if booking.service else 0)
            extra = booking.duration_extra_minutes or 0
            duration = base_duration + extra

            start_dt = datetime.combine(target_date, booking.time)
            start_dt -= timedelta(minutes=booking.buffer_before_minutes or 0)

            end_dt = start_dt + timedelta(minutes=duration)
            end_dt += timedelta(minutes=booking.buffer_after_minutes or 0)

            travel_after = 0
            if is_away_day:
                before = booking.travel_time_before or 0
                travel_after = booking.travel_time_after or 0
                arrival_window = self.master.arrival_window_minutes or 0

                start_dt = start_dt - timedelta(minutes=before)
                end_dt = end_dt + timedelta(minutes=arrival_window + travel_after)
            else:
                end_dt += timedelta(minutes=self.master.home_buffer_between_bookings or 0)

            start_minutes = to_minutes(start_dt)
            if start_minutes < 0:
                start_minutes = 0

            end_minutes = to_minutes(end_dt)

            booked_slots.append((start_minutes, end_minutes, booking.id, travel_after))

        return booked_slots

    # ============================================================
    # ГЕНЕРАЦИЯ СЛОТОВ
    # ============================================================

    def generate_time_slots(
        self,
        target_date: date,
        service_duration: int,
        slot_step: int = 15,
        exclude_booking_id: int = None,
        current_time: time = None,
        original_booking_id: int = None,
        travel_before_override: int = None,
        travel_after_override: int = None,
    ):
        """
        Генерирует свободные слоты.
        """
        working_info = self.get_working_hours_and_mode_for_date(target_date)
        if not working_info:
            return []

        start_work, end_work, is_away_day = working_info

        def time_to_minutes(t: time) -> int:
            return t.hour * 60 + t.minute

        start_minutes = time_to_minutes(start_work)
        end_minutes = time_to_minutes(end_work)

        # ---- Параметры away ----
        arrival_window = 0
        travel_before_new = 0
        travel_after_new = 0
        if is_away_day:
            arrival_window = self.master.arrival_window_minutes or 0
            if arrival_window < 0: arrival_window = 0
            if arrival_window > 120: arrival_window = 120

            if travel_before_override is not None:
                travel_before_new = travel_before_override
            else:
                travel_before_new = self.master.away_travel_time_before_default or 0

            if travel_after_override is not None:
                travel_after_new = travel_after_override
            else:
                travel_after_new = self.master.away_travel_time_after_default or 0

            if arrival_window > 0:
                slot_step = arrival_window
            else:
                slot_step = 15

        # ---- Длительность проверки и отображения ----
        if is_away_day:
            check_duration = arrival_window + service_duration + travel_after_new
        else:
            check_duration = service_duration

        slot_display_duration = arrival_window if is_away_day else service_duration

        # ---- current_time ----
        lead_time_hours = self.master.min_booking_lead_time or 0
        now = datetime.now()

        if target_date == now.date():
            effective_now = current_time if current_time is not None else now.time()
            effective_dt = datetime.combine(target_date, effective_now)

            if lead_time_hours > 0:
                lead_dt = now + timedelta(hours=lead_time_hours)
                effective_dt = max(effective_dt, lead_dt)

            current_minutes = effective_dt.hour * 60 + effective_dt.minute
            current_minutes = ((current_minutes + slot_step - 1) // slot_step) * slot_step
            start_minutes = max(start_minutes, current_minutes)

        elif target_date > now.date():
            if lead_time_hours > 0:
                lead_dt = now + timedelta(hours=lead_time_hours)
                if lead_dt.date() > target_date:
                    return []
                if lead_dt.date() == target_date:
                    current_minutes = lead_dt.hour * 60 + lead_dt.minute
                    current_minutes = ((current_minutes + slot_step - 1) // slot_step) * slot_step
                    start_minutes = max(start_minutes, current_minutes)
        else:
            return []

        # ---- Перерывы ----
        breaks = self.get_breaks_for_date(target_date)

        # ---- Занятые интервалы ----
        booked_slots = []
        for start_min, end_min, booking_id, travel_after_i in self.get_booked_slots_for_date(target_date, is_away_day):
            if exclude_booking_id and booking_id == exclude_booking_id:
                continue
            booked_slots.append((start_min, end_min, travel_after_i, booking_id))

        # ---- Разблокируем исходную запись ----
        if original_booking_id:
            try:
                original_booking = Booking.objects.get(id=original_booking_id, master=self.master)
                original_start = time_to_minutes(original_booking.time)
                base = original_booking.service.duration if original_booking.service else 0
                extra = original_booking.duration_extra_minutes or 0
                original_end = original_start + base + extra
                if is_away_day:
                    original_start -= (original_booking.travel_time_before or 0)
                    original_end += (arrival_window + (original_booking.travel_time_after or 0))

                booked_slots = [
                    (s, e, ta, bid) for (s, e, ta, bid) in booked_slots
                    if not (abs(s - original_start) <= 1 and abs(e - original_end) <= 1)
                ]
            except Booking.DoesNotExist:
                pass

        # ---- busy_minutes ----
        busy_minutes = [False] * (24 * 60)
        for b_start, b_end in breaks:
            for m in range(b_start, min(b_end, 1440)):
                busy_minutes[m] = True
        for b_start, b_end, _, _ in booked_slots:
            for m in range(b_start, min(b_end, 1440)):
                busy_minutes[m] = True

        # ---- Генерация слотов ----
        all_slots = []
        current = start_minutes

        while current + slot_display_duration <= end_minutes:
            slot_start = current
            slot_display_end = current + slot_display_duration

            is_free = True
            conflict_end = None

            check_end = min(slot_start + check_duration, 1440)
            for m in range(slot_start, check_end):
                if busy_minutes[m]:
                    is_free = False
                    m_end = m
                    while m_end < 1440 and busy_minutes[m_end]:
                        m_end += 1
                    conflict_end = m_end
                    break

            if is_free and is_away_day and travel_before_new > 0 and booked_slots:
                for (b_start, b_end, f_i, _) in booked_slots:
                    service_end_i = b_end - f_i
                    min_a = service_end_i + travel_before_new
                    if slot_start < min_a:
                        is_free = False
                        if conflict_end is None or min_a > conflict_end:
                            conflict_end = min_a
                        break

            if is_free:
                start_time_str = f"{slot_start // 60:02d}:{slot_start % 60:02d}"
                end_time_str = f"{slot_display_end // 60:02d}:{slot_display_end % 60:02d}" if is_away_day else ''

                all_slots.append({
                    'start': start_time_str,
                    'end': end_time_str,
                    'start_minutes': slot_start,
                    'end_minutes': slot_display_end,
                    'display': start_time_str,
                    'id': len(all_slots),
                })
                current += slot_step
            else:
                if conflict_end is None:
                    conflict_end = slot_start + slot_step
                current = max(conflict_end, slot_start + 1)
                current = ((current + slot_step - 1) // slot_step) * slot_step

        return all_slots

    def get_available_dates(self, days_ahead: int = 60, min_service_duration: int = 30) -> List[date]:
        available_dates = []
        today = date.today()
        now = datetime.now().time()

        for i in range(days_ahead):
            check_date = today + timedelta(days=i)
            working_info = self.get_working_hours_and_mode_for_date(check_date)
            if not working_info:
                continue

            current_time = now if check_date == today else None
            slots = self.generate_time_slots(check_date, min_service_duration, current_time=current_time)
            if slots:
                available_dates.append(check_date)

        return available_dates
