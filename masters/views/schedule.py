"""
Расписание работы: регулярное, дополнительные дни, выходные.
Единая логика с флагом is_away_day.
"""
import json
from datetime import datetime, date, timedelta
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods

from ..models import (
    Schedule, Break, ExtraWorkingDay, ExtraWorkingDayBreak, DayOff,
    Booking, Vacation,
)
from ..utils.response_utils import api_success, api_error


def get_month_name(month_num):
    months = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня',
              'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря']
    return months[month_num - 1]

def get_weekday_name(date_obj):
    weekdays = ['понедельник', 'вторник', 'среда', 'четверг', 'пятница', 'суббота', 'воскресенье']
    return weekdays[date_obj.weekday()]


# ============================================================
# РЕГУЛЯРНОЕ РАСПИСАНИЕ
# ============================================================

@login_required
def schedule(request):
    """Страница настройки регулярного расписания мастера."""
    master = request.user.master
    schedules = Schedule.objects.filter(master=master).order_by('day_of_week')

    return render(request, 'masters/schedule.html', {
        'master': master,
        'schedules': schedules,
    })


@login_required
def api_get_schedules(request):
    """Возвращает список регулярных расписаний мастера."""
    master = request.user.master
    schedules = Schedule.objects.filter(master=master).order_by('day_of_week')

    data = []
    for s in schedules:
        data.append({
            'id': s.id,
            'day_of_week': s.day_of_week,
            'day_name': s.get_day_of_week_display(),
            'start_time': s.start_time.strftime('%H:%M'),
            'end_time': s.end_time.strftime('%H:%M'),
            'breaks': [{'start': b.start_time.strftime('%H:%M'), 'end': b.end_time.strftime('%H:%M')} for b in s.breaks.all()],
            'is_away_day': s.is_away_day,
        })

    return JsonResponse({'schedules': data})


@login_required
@require_http_methods(["POST"])
def api_add_schedule(request):
    """Создаёт или обновляет регулярное расписание для дня недели."""
    try:
        master = request.user.master
        data = json.loads(request.body)

        schedule_id = data.get('id')
        day_of_week = data.get('day_of_week')
        start_time = data.get('start_time')
        end_time = data.get('end_time')
        breaks = data.get('breaks', [])
        is_away_day = data.get('is_away_day', False)

        if day_of_week is None:
            return api_error('Выберите день недели', status=400)
        if not start_time or not end_time:
            return api_error('Укажите время начала и окончания работы', status=400)
        if start_time >= end_time:
            return api_error('Время начала не может быть позже времени окончания', status=400)

        # Проверяем, есть ли уже расписание на этот день (кроме текущего, если редактируем)
        existing = Schedule.objects.filter(master=master, day_of_week=day_of_week)
        if schedule_id:
            existing = existing.exclude(id=schedule_id)
        if existing.exists():
            return api_error('Расписание для этого дня уже существует', status=409)

        if schedule_id:
            try:
                schedule_obj = Schedule.objects.get(id=schedule_id, master=master)
            except Schedule.DoesNotExist:
                return api_error('Расписание не найдено', status=404)
        else:
            schedule_obj = Schedule(master=master)

        schedule_obj.day_of_week = day_of_week
        schedule_obj.start_time = datetime.strptime(start_time, '%H:%M').time()
        schedule_obj.end_time = datetime.strptime(end_time, '%H:%M').time()
        schedule_obj.is_away_day = is_away_day
        schedule_obj.save()

        # Обновляем перерывы
        schedule_obj.breaks.all().delete()
        for break_data in breaks:
            if break_data.get('start') and break_data.get('end'):
                if break_data['start'] >= break_data['end']:
                    return api_error(f'Перерыв {break_data["start"]}-{break_data["end"]}: неверное время', status=400)
                if break_data['start'] < start_time or break_data['end'] > end_time:
                    return api_error(f'Перерыв {break_data["start"]}-{break_data["end"]} выходит за пределы', status=400)
                
                Break.objects.create(
                    schedule=schedule_obj,
                    start_time=datetime.strptime(break_data['start'], '%H:%M').time(),
                    end_time=datetime.strptime(break_data['end'], '%H:%M').time()
                )

        return api_success({'message': 'Расписание сохранено'})

    except json.JSONDecodeError:
        return api_error('Неверный формат данных', status=400)
    except Exception as e:
        import logging
        logging.getLogger(__name__).exception(f'Ошибка в api_add_schedule: {e}')
        return api_error('Ошибка при сохранении', status=500)


@login_required
@require_http_methods(["POST"])
def api_delete_schedule(request, schedule_id):
    """Удаляет регулярное расписание."""
    try:
        master = request.user.master
        Schedule.objects.filter(id=schedule_id, master=master).delete()
        return api_success({'message': 'Расписание удалено'})
    except Exception as e:
        return api_error('Ошибка при удалении', status=500)


# ============================================================
# ДОПОЛНИТЕЛЬНЫЕ РАБОЧИЕ ДНИ
# ============================================================

@login_required
def get_extra_days_upcoming(request):
    """Возвращает список будущих дополнительных рабочих дней."""
    master = request.user.master
    today = date.today()

    extra_days = ExtraWorkingDay.objects.filter(master=master, date__gte=today).order_by('date')
    data = []
    for day in extra_days:
        data.append({
            'id': day.id,
            'date': day.date.strftime('%Y-%m-%d'),
            'date_display': f"{day.date.day} {get_month_name(day.date.month)} ({get_weekday_name(day.date)})",
            'start_time': day.start_time.strftime('%H:%M'),
            'end_time': day.end_time.strftime('%H:%M'),
            'breaks': [{'start': b.start_time.strftime('%H:%M'), 'end': b.end_time.strftime('%H:%M')} for b in day.breaks.all()],
            'is_away_day': day.is_away_day,
        })

    return JsonResponse({'future_days': data})


@login_required
def get_extra_days_past(request):
    """Возвращает прошедшие дополнительные рабочие дни."""
    master = request.user.master
    today = date.today()
    page = int(request.GET.get('page', 1))
    limit = int(request.GET.get('limit', 30))
    offset = (page - 1) * limit

    extra_days_all = ExtraWorkingDay.objects.filter(master=master, date__lt=today).order_by('-date')
    total = extra_days_all.count()
    has_more = offset + limit < total
    extra_days_page = extra_days_all[offset:offset + limit]

    data = []
    for day in extra_days_page:
        data.append({
            'id': day.id,
            'date': day.date.strftime('%Y-%m-%d'),
            'date_display': f"{day.date.day} {get_month_name(day.date.month)} ({get_weekday_name(day.date)})",
            'start_time': day.start_time.strftime('%H:%M'),
            'end_time': day.end_time.strftime('%H:%M'),
            'is_away_day': day.is_away_day,
        })

    return JsonResponse({
        'past_days': data,
        'total': total,
        'page': page,
        'has_more': has_more
    })


@login_required
def api_get_extra_day(request, extra_day_id):
    """API: возвращает данные одного доп. дня для редактирования."""
    master = request.user.master
    try:
        day = ExtraWorkingDay.objects.get(id=extra_day_id, master=master)
        breaks = [{'start': b.start_time.strftime('%H:%M'), 'end': b.end_time.strftime('%H:%M')} for b in day.breaks.all()]
        
        return api_success({
            'id': day.id,
            'date': day.date.strftime('%Y-%m-%d'),
            'start_time': day.start_time.strftime('%H:%M'),
            'end_time': day.end_time.strftime('%H:%M'),
            'breaks': breaks,
            'is_away_day': day.is_away_day,
        })
    except ExtraWorkingDay.DoesNotExist:
        return api_error('Доп. день не найден', status=404)


@login_required
@require_http_methods(["POST"])
def api_add_extra_day(request):
    """Добавляет или обновляет дополнительный рабочий день."""
    try:
        master = request.user.master
        data = json.loads(request.body)

        extra_day_id = data.get('id')
        date_str = data.get('date')
        start_time = data.get('start_time')
        end_time = data.get('end_time')
        breaks = data.get('breaks', [])
        if 'is_away_day' in data:
            is_away_day = bool(data.get('is_away_day'))
        elif extra_day_id:
            # редактирование — сохранить текущее значение
            existing = ExtraWorkingDay.objects.filter(id=extra_day_id, master=master).first()
            is_away_day = existing.is_away_day if existing else False
        else:
            is_away_day = False

        if not date_str or not start_time or not end_time:
            return api_error('Заполните все обязательные поля', status=400)

        target_date = datetime.strptime(date_str, '%Y-%m-%d').date()

        if not extra_day_id and target_date < date.today():
            return api_error('Нельзя добавить рабочий день в прошлом', status=400)

        if start_time >= end_time:
            return api_error('Время начала не может быть позже времени окончания', status=400)

        # Проверка перерывов
        for break_data in breaks:
            if break_data.get('start') and break_data.get('end'):
                if break_data['start'] >= break_data['end']:
                    return api_error(f'Перерыв {break_data["start"]}-{break_data["end"]}: неверное время', status=400)
                if break_data['start'] < start_time or break_data['end'] > end_time:
                    return api_error(f'Перерыв выходит за пределы', status=400)

        def time_to_minutes(t_str):
            h, m = map(int, t_str.split(':'))
            return h * 60 + m

        existing_bookings = Booking.objects.filter(
            master=master, date=target_date, status__in=['confirmed', 'pending']
        ).select_related('service')

        for break_data in breaks:
            if not break_data.get('start') or not break_data.get('end'):
                continue
            b_start = time_to_minutes(break_data['start'])
            b_end = time_to_minutes(break_data['end'])
            for booking in existing_bookings:
                booking_start = time_to_minutes(booking.time.strftime('%H:%M'))
                booking_end = booking_start + booking.total_duration_minutes
                if b_start < booking_end and booking_start < b_end:
                    return api_error(f'Перерыв пересекается с записью', status=409)

        if extra_day_id:
            try:
                extra_day = ExtraWorkingDay.objects.get(id=extra_day_id, master=master)
            except ExtraWorkingDay.DoesNotExist:
                return api_error('Доп. день не найден', status=404)
        else:
            ExtraWorkingDay.objects.filter(master=master, date=target_date).delete()
            DayOff.objects.filter(master=master, date=target_date).delete()
            extra_day = ExtraWorkingDay(master=master)

        extra_day.date = target_date
        extra_day.start_time = datetime.strptime(start_time, '%H:%M').time()
        extra_day.end_time = datetime.strptime(end_time, '%H:%M').time()
        extra_day.is_away_day = is_away_day
        extra_day.save()

        extra_day.breaks.all().delete()
        for break_data in breaks:
            if break_data.get('start') and break_data.get('end'):
                ExtraWorkingDayBreak.objects.create(
                    extra_day=extra_day,
                    start_time=datetime.strptime(break_data['start'], '%H:%M').time(),
                    end_time=datetime.strptime(break_data['end'], '%H:%M').time()
                )

        return api_success({'message': 'Дополнительный рабочий день сохранен'})

    except json.JSONDecodeError:
        return api_error('Неверный формат данных', status=400)
    except Exception as e:
        import logging
        logging.getLogger(__name__).exception(f'Ошибка в api_add_extra_day: {e}')
        return api_error('Ошибка при сохранении', status=500)


@login_required
@require_http_methods(["POST"])
def api_delete_extra_day(request, extra_day_id):
    """Удаляет дополнительный рабочий день."""
    try:
        master = request.user.master
        ExtraWorkingDay.objects.filter(id=extra_day_id, master=master).delete()
        return api_success({'message': 'Дополнительный рабочий день удален'})
    except Exception as e:
        return api_error('Ошибка при удалении', status=500)


@login_required
@require_http_methods(["POST"])
def api_delete_extra_day_by_date(request):
    """Удаляет дополнительный рабочий день по дате."""
    try:
        master = request.user.master
        data = json.loads(request.body)
        date_str = data.get('date')
        if not date_str:
            return api_error('Дата не указана', status=400)

        target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        ExtraWorkingDay.objects.filter(master=master, date=target_date).delete()

        return api_success({'message': 'Дополнительный рабочий день удален'})

    except json.JSONDecodeError:
        return api_error('Неверный формат данных', status=400)
    except Exception as e:
        return api_error('Ошибка при удалении', status=500)


# ============================================================
# ВЫХОДНЫЕ ДНИ
# ============================================================

@login_required
def get_days_off_list(request):
    """Возвращает список будущих выходных дней."""
    master = request.user.master
    today = date.today()

    days_off = DayOff.objects.filter(master=master, date__gte=today).order_by('date')
    data = [{
        'id': d.id,
        'date': d.date.strftime('%Y-%m-%d'),
        'date_display': f"{d.date.day} {get_month_name(d.date.month)} ({get_weekday_name(d.date)})",
        'reason': d.reason,
        'is_away_day': d.is_away_day,
    } for d in days_off]

    return JsonResponse({'days_off': data})


@login_required
@require_http_methods(["POST"])
def api_add_day_off(request):
    """Добавляет выходной день."""
    try:
        master = request.user.master
        data = json.loads(request.body)

        date_str = data.get('date')
        reason = data.get('reason', '')
        is_away_day = data.get('is_away_day', False)

        if not date_str:
            return api_error('Выберите дату', status=400)

        target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        day_of_week = target_date.weekday()

        has_schedule = Schedule.objects.filter(master=master, day_of_week=day_of_week).exists()
        has_extra_day = ExtraWorkingDay.objects.filter(master=master, date=target_date).exists()

        if not has_schedule and not has_extra_day:
            return api_error('В этот день ты и так не работаешь!', status=400)

        if DayOff.objects.filter(master=master, date=target_date).exists():
            return api_error('Этот день уже отмечен как выходной', status=409)

        bookings_count = Booking.objects.filter(
            master=master, date=target_date, status__in=['confirmed', 'pending']
        ).count()

        if bookings_count > 0:
            return api_error(f'На этот день есть {bookings_count} записей. Сначала перенесите их.', status=409)

        DayOff.objects.create(
            master=master,
            date=target_date,
            reason=reason,
            is_away_day=is_away_day
        )
        return api_success({'message': 'Выходной день добавлен'})

    except json.JSONDecodeError:
        return api_error('Неверный формат данных', status=400)
    except Exception as e:
        return api_error('Ошибка при добавлении выходного дня', status=500)


@login_required
@require_http_methods(["POST"])
def api_delete_day_off(request, dayoff_id):
    """Удаляет выходной день по ID."""
    try:
        master = request.user.master
        DayOff.objects.filter(id=dayoff_id, master=master).delete()
        return api_success({'message': 'Выходной день удален'})
    except Exception as e:
        return api_error('Ошибка при удалении', status=500)


@login_required
@require_http_methods(["POST"])
def api_delete_day_off_by_date(request):
    """Удаляет выходной день по дате."""
    try:
        master = request.user.master
        data = json.loads(request.body)
        date_str = data.get('date')
        if not date_str:
            return api_error('Дата не указана', status=400)

        target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        DayOff.objects.filter(master=master, date=target_date).delete()

        return api_success({'message': 'Выходной день удален'})

    except json.JSONDecodeError:
        return api_error('Неверный формат данных', status=400)
    except Exception as e:
        return api_error('Ошибка при удалении', status=500)


# ============================================================
# ОБЩИЕ НАСТРОЙКИ (без изменений)
# ============================================================

@login_required
@require_http_methods(["POST"])
def api_update_general_settings(request):
    """Сохраняет общие настройки."""
    try:
        master = request.user.master
        data = json.loads(request.body)

        lead_time = data.get('min_booking_lead_time')
        home_buffer = data.get('home_buffer_between_bookings')
        pending_reminder_enabled = data.get('pending_reminder_enabled')
        pending_reminder_hours = data.get('pending_reminder_hours')
        uses_away_mode = data.get('uses_away_mode')
        
        away_before = data.get('away_travel_time_before_default')
        away_after = data.get('away_travel_time_after_default')
        arrival = data.get('arrival_window_minutes')

        if lead_time is not None:
            master.min_booking_lead_time = max(0, int(lead_time))
        if home_buffer is not None:
            master.home_buffer_between_bookings = max(0, int(home_buffer))
        if pending_reminder_enabled is not None:
            master.pending_reminder_enabled = bool(pending_reminder_enabled)
        if pending_reminder_hours is not None:
            master.pending_reminder_hours = max(1, int(pending_reminder_hours))
            
        # --- ЛОГИКА ВЫКЛЮЧЕНИЯ ВЫЕЗДНОГО РЕЖИМА ---
        if uses_away_mode is not None:
            was_away = master.uses_away_mode
            master.uses_away_mode = bool(uses_away_mode)
            
            # Если режим был выключен, сбрасываем все выездные дни в базе
            if was_away and not master.uses_away_mode:
                Schedule.objects.filter(master=master, is_away_day=True).update(is_away_day=False)
                ExtraWorkingDay.objects.filter(master=master, is_away_day=True).update(is_away_day=False)
                DayOff.objects.filter(master=master, is_away_day=True).update(is_away_day=False)
            # -------------------------------------------

        if master.uses_away_mode:
            if away_before is not None:
                master.away_travel_time_before_default = max(0, int(away_before))
            if away_after is not None:
                master.away_travel_time_after_default = max(0, int(away_after))
            if arrival is not None:
                v = int(arrival)
                if v < 0: v = 0
                if v > 120: v = 120
                allowed = [0, 15, 30, 45, 60, 100, 120]
                if v not in allowed:
                    v = min(allowed, key=lambda x: abs(x - v))
                master.arrival_window_minutes = v

        master.save()

        return api_success({
            'min_booking_lead_time': master.min_booking_lead_time,
            'home_buffer_between_bookings': master.home_buffer_between_bookings,
            'pending_reminder_enabled': master.pending_reminder_enabled,
            'pending_reminder_hours': master.pending_reminder_hours,
            'uses_away_mode': master.uses_away_mode,
            'away_travel_time_before_default': master.away_travel_time_before_default,
            'away_travel_time_after_default': master.away_travel_time_after_default,
            'arrival_window_minutes': master.arrival_window_minutes,
        })
    except json.JSONDecodeError:
        return api_error('Неверный формат данных', status=400)
    except Exception as e:
        import logging
        logging.getLogger(__name__).exception(f'Ошибка сохранения настроек: {e}')
        return api_error('Ошибка сохранения', status=500)


@login_required
@require_http_methods(["POST"])
def api_update_away_travel(request):
    try:
        master = request.user.master
        if not master.uses_away_mode:
            return api_error('Доступно только в выездном режиме', status=400)

        data = json.loads(request.body)
        before = data.get('away_travel_time_before_default')
        after = data.get('away_travel_time_after_default')
        arrival = data.get('arrival_window_minutes')

        if before is not None:
            master.away_travel_time_before_default = max(0, int(before))
        if after is not None:
            master.away_travel_time_after_default = max(0, int(after))
        if arrival is not None:
            v = int(arrival)
            if v < 0: v = 0
            if v > 120: v = 120
            allowed = [0, 15, 30, 45, 60, 100, 120]
            if v not in allowed:
                v = min(allowed, key=lambda x: abs(x - v))
            master.arrival_window_minutes = v

        master.save()

        return api_success({
            'away_travel_time_before_default': master.away_travel_time_before_default,
            'away_travel_time_after_default': master.away_travel_time_after_default,
            'arrival_window_minutes': master.arrival_window_minutes,
        })
    except json.JSONDecodeError:
        return api_error('Неверный формат данных', status=400)
    except Exception as e:
        return api_error('Ошибка сохранения', status=500)


# ============================================================
# ОТПУСКА
# ============================================================

@login_required
def get_vacations_list(request):
    master = request.user.master
    today = date.today()

    vacations = Vacation.objects.filter(master=master, end_date__gte=today).order_by('start_date')
    data = []
    for v in vacations:
        data.append({
            'id': v.id,
            'start_date': v.start_date.strftime('%Y-%m-%d'),
            'end_date': v.end_date.strftime('%Y-%m-%d'),
            'start_display': f"{v.start_date.day} {get_month_name(v.start_date.month)}",
            'end_display': f"{v.end_date.day} {get_month_name(v.end_date.month)}",
            'days_count': v.days_count,
            'reason': v.reason or '',
        })

    return JsonResponse({'vacations': data})


@login_required
@require_http_methods(["POST"])
def api_add_vacation(request):
    try:
        master = request.user.master
        data = json.loads(request.body)

        start_date_str = data.get('start_date')
        end_date_str = data.get('end_date')
        reason = data.get('reason', '')

        if not start_date_str or not end_date_str:
            return api_error('Укажите начало и конец отпуска', status=400)

        try:
            start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
            end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
        except ValueError as e:
            return api_error(f'Неверный формат даты: {e}', status=400)

        if end_date < start_date:
            return api_error('Дата окончания не может быть раньше начала', status=400)

        if start_date < date.today():
            return api_error('Нельзя добавить отпуск в прошлом', status=400)

        overlapping = Vacation.objects.filter(
            master=master, start_date__lte=end_date, end_date__gte=start_date,
        )
        if overlapping.exists():
            return api_error('Отпуск пересекается с существующим', status=409)

        from ..models import CancelledBooking

        current = start_date
        cancelled_count = 0
        while current <= end_date:
            bookings = Booking.objects.filter(
                master=master, date=current, status__in=['confirmed', 'pending']
            )
            for b in bookings:
                CancelledBooking.objects.create(
                    master=master,
                    service=b.service,
                    client_name=b.client_name,
                    encrypted_phone=bytes(b.encrypted_phone),
                    client_comment=b.client_comment,
                    date=b.date,
                    time=b.time,
                    cancelled_by='master',
                    reason=f'Отпуск с {start_date.strftime("%d.%m")} по {end_date.strftime("%d.%m")}',
                    original_booking_id=b.id,
                )
                b.delete()
                cancelled_count += 1
            current += timedelta(days=1)

        ExtraWorkingDay.objects.filter(master=master, date__gte=start_date, date__lte=end_date).delete()
        DayOff.objects.filter(master=master, date__gte=start_date, date__lte=end_date).delete()

        vacation = Vacation.objects.create(
            master=master, start_date=start_date, end_date=end_date, reason=reason,
        )

        message = f'Отпуск добавлен: {vacation.days_count} дн.'
        if cancelled_count > 0:
            message += f'. Отменено записей: {cancelled_count}.'

        return api_success({
            'message': message,
            'vacation': {
                'id': vacation.id,
                'start_date': vacation.start_date.strftime('%Y-%m-%d'),
                'end_date': vacation.end_date.strftime('%Y-%m-%d'),
                'days_count': vacation.days_count,
                'reason': vacation.reason or '',
            },
            'cancelled_count': cancelled_count,
        })

    except json.JSONDecodeError:
        return api_error('Неверный формат данных', status=400)
    except Exception as e:
        import logging
        logging.getLogger(__name__).exception(f'Ошибка в api_add_vacation: {e}')
        return api_error('Ошибка при добавлении отпуска', status=500)


@login_required
@require_http_methods(["POST"])
def api_check_vacation_conflicts(request):
    try:
        master = request.user.master
        data = json.loads(request.body)

        start_date_str = data.get('start_date')
        end_date_str = data.get('end_date')

        if not start_date_str or not end_date_str:
            return api_error('Укажите начало и конец отпуска', status=400)

        try:
            start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
            end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
        except ValueError as e:
            return api_error(f'Неверный формат даты: {e}', status=400)

        if end_date < start_date:
            return api_error('Дата окончания не может быть раньше начала', status=400)

        current = start_date
        working_dates = []
        booking_dates = []
        booking_details = []

        while current <= end_date:
            day_of_week = current.weekday()

            has_schedule = Schedule.objects.filter(master=master, day_of_week=day_of_week).exists()
            has_extra_day = ExtraWorkingDay.objects.filter(master=master, date=current).exists()
            is_day_off = DayOff.objects.filter(master=master, date=current).exists()
            is_vacation = Vacation.objects.filter(master=master, start_date__lte=current, end_date__gte=current).exists()

            if (has_schedule or has_extra_day) and not is_day_off and not is_vacation:
                working_dates.append(current.strftime('%d.%m'))

            bookings = Booking.objects.filter(
                master=master, date=current, status__in=['confirmed', 'pending']
            )
            count = bookings.count()
            if count > 0:
                booking_dates.append(current.strftime('%d.%m'))
                booking_details.append({'date': current.strftime('%d.%m'), 'count': count})

            current += timedelta(days=1)

        has_conflicts = bool(working_dates or booking_dates)

        parts = []
        if working_dates:
            parts.append(f"рабочий день — {', '.join(working_dates)}")
        if booking_dates:
            parts.append(f"записи — {', '.join(booking_dates)}")

        message = f"В выбранный период отпуска есть {' и '.join(parts)}. Если сохранить отпуск, то записи и рабочие дни отменятся." if parts else ""

        return api_success({
            'has_conflicts': has_conflicts,
            'working_dates': working_dates,
            'booking_dates': booking_dates,
            'booking_details': booking_details,
            'message': message,
        })

    except json.JSONDecodeError:
        return api_error('Неверный формат данных', status=400)
    except Exception as e:
        return api_error('Ошибка проверки', status=500)


@login_required
@require_http_methods(["POST"])
def api_delete_vacation(request, vacation_id):
    try:
        master = request.user.master
        vacation = Vacation.objects.get(id=vacation_id, master=master)
        vacation.delete()
        return api_success({'message': 'Отпуск удален'})
    except Vacation.DoesNotExist:
        return api_error('Отпуск не найден', status=404)
    except Exception:
        return api_error('Ошибка при удалении отпуска', status=500)