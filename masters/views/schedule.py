"""
Расписание работы: регулярное, дополнительные дни, выходные.
Поддерживает два режима: home (Schedule/ExtraWorkingDay/DayOff)
и away (AwaySchedule/AwayExtraDay/AwayDayOff).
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
    AwaySchedule, AwayExtraDay, AwayDayOff,
    Booking, AwayBreak, AwayExtraDayBreak, Vacation,
)
from ..utils.response_utils import api_success, api_error


# ============================================================
# ХЕЛПЕР: выбор моделей по режиму мастера
# ============================================================

def get_schedule_models(master):
    """Возвращает модели и флаги для текущего режима мастера."""
    if master.uses_away_mode:
        return {
            'Schedule': AwaySchedule,
            'ExtraWorkingDay': AwayExtraDay,
            'DayOff': AwayDayOff,
            'Break': AwayBreak,
            'ExtraWorkingDayBreak': AwayExtraDayBreak,
            'has_breaks': True,        # ← теперь у away тоже есть перерывы
            'has_is_working': True,
        }
    return {
        'Schedule': Schedule,
        'ExtraWorkingDay': ExtraWorkingDay,
        'DayOff': DayOff,
        'Break': Break,
        'ExtraWorkingDayBreak': ExtraWorkingDayBreak,
        'has_breaks': True,
        'has_is_working': False,
    }


# ============================================================
# РЕГУЛЯРНОЕ РАСПИСАНИЕ
# ============================================================

@login_required
def schedule(request):
    """Страница настройки регулярного расписания мастера."""
    master = request.user.master
    models = get_schedule_models(master)
    schedules = models['Schedule'].objects.filter(master=master).order_by('day_of_week')

    return render(request, 'masters/schedule.html', {
        'master': master,
        'schedules': schedules,
        'mode': 'away' if master.uses_away_mode else 'home',
    })


@login_required
def delete_schedule(request, schedule_id):
    """Удаляет регулярное расписание для конкретного дня недели."""
    master = request.user.master
    models = get_schedule_models(master)
    schedule_obj = get_object_or_404(models['Schedule'], id=schedule_id, master=master)
    schedule_obj.delete()
    messages.success(request, 'Расписание удалено')
    return redirect('schedule')


@login_required
def api_get_schedules(request):
    """Возвращает список регулярных расписаний (объединенный)."""
    master = request.user.master
    
    # Загружаем оба списка
    home_schedules = Schedule.objects.filter(master=master)
    away_schedules = AwaySchedule.objects.filter(master=master)

    # Собираем в словарь по дню недели (0-6)
    result = {}
    
    # Сначала добавляем домашние
    for s in home_schedules:
        result[s.day_of_week] = {
            'id': s.id,
            'day_of_week': s.day_of_week,
            'day_name': s.get_day_of_week_display(),
            'start_time': s.start_time.strftime('%H:%M'),
            'end_time': s.end_time.strftime('%H:%M'),
            'breaks': [{'start': b.start_time.strftime('%H:%M'), 'end': b.end_time.strftime('%H:%M')} for b in s.breaks.all()],
            'is_away_day': False,
        }
        
    # Затем выездные (они перезаписывают домашние, если совпадают)
    for s in away_schedules:
        result[s.day_of_week] = {
            'id': s.id,
            'day_of_week': s.day_of_week,
            'day_name': s.get_day_of_week_display(),
            'start_time': s.start_time.strftime('%H:%M'),
            'end_time': s.end_time.strftime('%H:%M'),
            'breaks': [{'start': b.start_time.strftime('%H:%M'), 'end': b.end_time.strftime('%H:%M')} for b in s.breaks.all()],
            'is_away_day': True,
        }

    # Превращаем словарь в список и сортируем
    data = sorted(result.values(), key=lambda x: x['day_of_week'])

    return JsonResponse({'schedules': data})


@login_required
@require_http_methods(["POST"])
def api_add_schedule(request):
    """Создаёт регулярное расписание для дня недели (с перерывами для home)."""
    try:
        master = request.user.master
        models = get_schedule_models(master)
        ScheduleModel = models['Schedule']

        data = json.loads(request.body)

        day_of_week = data.get('day_of_week')
        start_time = data.get('start_time')
        end_time = data.get('end_time')
        breaks = data.get('breaks', [])

        # Валидация обязательных полей
        if day_of_week is None:
            return api_error('Выберите день недели', status=400)
        if not start_time or not end_time:
            return api_error('Укажите время начала и окончания работы', status=400)
        if start_time >= end_time:
            return api_error('Время начала не может быть позже времени окончания', status=400)

        # Проверка на дубликат
        if ScheduleModel.objects.filter(master=master, day_of_week=day_of_week).exists():
            return api_error('Расписание для этого дня уже существует', status=409)

        # Создаем расписание
        schedule_obj = ScheduleModel.objects.create(
            master=master,
            day_of_week=day_of_week,
            start_time=datetime.strptime(start_time, '%H:%M').time(),
            end_time=datetime.strptime(end_time, '%H:%M').time(),
        )

        # Перерывы
        if models['has_breaks']:
            for break_data in breaks:
                if break_data.get('start') and break_data.get('end'):
                    if break_data['start'] >= break_data['end']:
                        return api_error(
                            f'Перерыв {break_data["start"]}-{break_data["end"]}: время начала не может быть позже окончания',
                            status=400
                        )
                    if break_data['start'] < start_time or break_data['end'] > end_time:
                        return api_error(
                            f'Перерыв {break_data["start"]}-{break_data["end"]} выходит за пределы рабочего дня ({start_time}-{end_time})',
                            status=400
                        )
                    models['Break'].objects.create(
                        schedule=schedule_obj,
                        start_time=datetime.strptime(break_data['start'], '%H:%M').time(),
                        end_time=datetime.strptime(break_data['end'], '%H:%M').time()
                    )

        response_schedule = {
            'id': schedule_obj.id,
            'day_of_week': schedule_obj.day_of_week,
            'day_name': schedule_obj.get_day_of_week_display(),
            'start_time': schedule_obj.start_time.strftime('%H:%M'),
            'end_time': schedule_obj.end_time.strftime('%H:%M'),
            'breaks': [],
        }
        if models['has_breaks']:
            response_schedule['breaks'] = [{
                'start': b.start_time.strftime('%H:%M'),
                'end': b.end_time.strftime('%H:%M')
            } for b in schedule_obj.breaks.all()]
        if models['has_is_working']:
            response_schedule['is_working'] = schedule_obj.is_working

        return api_success({'schedule': response_schedule})

    except json.JSONDecodeError:
        return api_error('Неверный формат данных', status=400)
    except ValueError as e:
        return api_error(f'Неверный формат времени: {e}', status=400)
    except Exception as e:
        return api_error('Ошибка при добавлении расписания', status=500)


@login_required
@require_http_methods(["POST"])
def api_edit_schedule(request, schedule_id):
    """Редактирует регулярное расписание (время работы и перерывы для home)."""
    try:
        master = request.user.master
        models = get_schedule_models(master)
        ScheduleModel = models['Schedule']

        try:
            schedule_obj = ScheduleModel.objects.get(id=schedule_id, master=master)
        except ScheduleModel.DoesNotExist:
            return api_error('Расписание не найдено', status=404)

        data = json.loads(request.body)

        start_time = data.get('start_time')
        end_time = data.get('end_time')
        breaks = data.get('breaks', [])

        # Валидация времени
        if start_time and end_time:
            if start_time >= end_time:
                return api_error('Время начала не может быть позже времени окончания', status=400)
            schedule_obj.start_time = datetime.strptime(start_time, '%H:%M').time()
            schedule_obj.end_time = datetime.strptime(end_time, '%H:%M').time()
            schedule_obj.save()
        elif start_time or end_time:
            return api_error('Укажите и начало, и конец работы', status=400)

        work_start = schedule_obj.start_time.strftime('%H:%M')
        work_end = schedule_obj.end_time.strftime('%H:%M')

        # Перерывы — только для home
        if models['has_breaks']:
            # Проверка пересечения перерывов между собой
            for i in range(len(breaks)):
                for j in range(i + 1, len(breaks)):
                    b1 = breaks[i]
                    b2 = breaks[j]
                    if b1.get('start') and b1.get('end') and b2.get('start') and b2.get('end'):
                        b1_start = datetime.strptime(b1['start'], '%H:%M').time()
                        b1_end = datetime.strptime(b1['end'], '%H:%M').time()
                        b2_start = datetime.strptime(b2['start'], '%H:%M').time()
                        b2_end = datetime.strptime(b2['end'], '%H:%M').time()
                        if b1_start < b2_end and b2_start < b1_end:
                            return api_error(
                                f'Перерывы {b1["start"]}-{b1["end"]} и {b2["start"]}-{b2["end"]} пересекаются между собой',
                                status=400
                            )

            for break_data in breaks:
                if break_data.get('start') and break_data.get('end'):
                    if break_data['start'] >= break_data['end']:
                        return api_error(
                            f'Перерыв {break_data["start"]}-{break_data["end"]}: время начала не может быть позже окончания',
                            status=400
                        )
                    if break_data['start'] < work_start or break_data['end'] > work_end:
                        return api_error(
                            f'Перерыв {break_data["start"]}-{break_data["end"]} выходит за пределы рабочего дня ({work_start}-{work_end})',
                            status=400
                        )

            schedule_obj.breaks.all().delete()
            for break_data in breaks:
                if break_data.get('start') and break_data.get('end'):
                    models['Break'].objects.create(
                        schedule=schedule_obj,
                        start_time=datetime.strptime(break_data['start'], '%H:%M').time(),
                        end_time=datetime.strptime(break_data['end'], '%H:%M').time()
                    )

        response_schedule = {
            'id': schedule_obj.id,
            'day_of_week': schedule_obj.day_of_week,
            'day_name': schedule_obj.get_day_of_week_display(),
            'start_time': schedule_obj.start_time.strftime('%H:%M'),
            'end_time': schedule_obj.end_time.strftime('%H:%M'),
            'breaks': [],
        }
        if models['has_breaks']:
            response_schedule['breaks'] = [{
                'start': b.start_time.strftime('%H:%M'),
                'end': b.end_time.strftime('%H:%M')
            } for b in schedule_obj.breaks.all()]
        if models['has_is_working']:
            response_schedule['is_working'] = schedule_obj.is_working

        return api_success({'schedule': response_schedule})

    except json.JSONDecodeError:
        return api_error('Неверный формат данных', status=400)
    except ValueError as e:
        return api_error(f'Неверный формат времени: {e}', status=400)
    except Exception as e:
        return api_error('Ошибка при обновлении расписания', status=500)


@login_required
@require_http_methods(["POST"])
def api_delete_schedule(request, schedule_id):
    """Удаляет регулярное расписание через API (AJAX)."""
    try:
        master = request.user.master
        data = json.loads(request.body) if request.body else {}
        mode = data.get('mode', 'away' if master.uses_away_mode else 'home')
        
        # Пытаемся удалить в выбранном режиме, затем в другом
        deleted = False
        
        if mode == 'away':
            deleted = AwaySchedule.objects.filter(id=schedule_id, master=master).delete()[0] > 0
            if not deleted:
                deleted = Schedule.objects.filter(id=schedule_id, master=master).delete()[0] > 0
        else:
            deleted = Schedule.objects.filter(id=schedule_id, master=master).delete()[0] > 0
            if not deleted:
                deleted = AwaySchedule.objects.filter(id=schedule_id, master=master).delete()[0] > 0
        
        if deleted:
            return api_success({'message': 'Расписание удалено'})
        else:
            return api_error('Расписание не найдено', status=404)
            
    except Exception as e:
        return api_error('Ошибка при удалении расписания', status=500)


# ============================================================
# ДОПОЛНИТЕЛЬНЫЕ РАБОЧИЕ ДНИ
# ============================================================

@login_required
@require_http_methods(["POST"])
def api_add_extra_day(request):
    """Добавляет или обновляет дополнительный рабочий день."""
    try:
        master = request.user.master
        models = get_schedule_models(master)
        ExtraModel = models['ExtraWorkingDay']

        data = json.loads(request.body)

        extra_day_id = data.get('id')  # Если есть ID — это редактирование
        date_str = data.get('date')
        start_time = data.get('start_time')
        end_time = data.get('end_time')
        breaks = data.get('breaks', [])

        if not date_str or not start_time or not end_time:
            return api_error('Заполните все обязательные поля', status=400)

        target_date = datetime.strptime(date_str, '%Y-%m-%d').date()

        # Проверка: если это НОВЫЙ день, он не может быть в прошлом
        if not extra_day_id and target_date < date.today():
            return api_error('Нельзя добавить рабочий день в прошлом', status=400)

        if start_time >= end_time:
            return api_error('Время начала не может быть позже времени окончания', status=400)

        # Проверка перерывов
        if models['has_breaks']:
            for break_data in breaks:
                if break_data.get('start') and break_data.get('end'):
                    if break_data['start'] >= break_data['end']:
                        return api_error(
                            f'Перерыв {break_data["start"]}-{break_data["end"]}: время начала не может быть позже окончания',
                            status=400
                        )
                    if break_data['start'] < start_time or break_data['end'] > end_time:
                        return api_error(
                            f'Перерыв {break_data["start"]}-{break_data["end"]} выходит за пределы рабочего дня ({start_time}-{end_time})',
                            status=400
                        )

            # Проверка пересечения перерывов между собой
            for i in range(len(breaks)):
                for j in range(i + 1, len(breaks)):
                    b1 = breaks[i]
                    b2 = breaks[j]
                    if b1.get('start') and b1.get('end') and b2.get('start') and b2.get('end'):
                        if b1['start'] < b2['end'] and b2['start'] < b1['end']:
                            return api_error(
                                f'Перерывы {b1["start"]}-{b1["end"]} и {b2["start"]}-{b2["end"]} пересекаются между собой',
                                status=400
                            )

        # Проверка пересечения перерывов с существующими записями
        def time_to_minutes(t_str):
            h, m = map(int, t_str.split(':'))
            return h * 60 + m

        existing_bookings = Booking.objects.filter(
            master=master,
            date=target_date,
            status__in=['confirmed', 'pending']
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
                    return api_error(
                        f'Перерыв {break_data["start"]}-{break_data["end"]} пересекается '
                        f'с записью клиента "{booking.client_name}" в {booking.time.strftime("%H:%M")}. '
                        f'Сначала перенесите или отмените запись.',
                        status=409
                    )

        # --- СОХРАНЕНИЕ ---
        if extra_day_id:
            # Обновляем существующий
            try:
                extra_day = ExtraModel.objects.get(id=extra_day_id, master=master)
            except ExtraModel.DoesNotExist:
                return api_error('Доп. день не найден', status=404)

            extra_day.date = target_date
            extra_day.start_time = datetime.strptime(start_time, '%H:%M').time()
            extra_day.end_time = datetime.strptime(end_time, '%H:%M').time()
            extra_day.save()

            # Удаляем старые перерывы и создаем новые
            if models['has_breaks']:
                extra_day.breaks.all().delete()
        else:
            # Создаем новый (и удаляем возможные конфликты)
            ExtraModel.objects.filter(master=master, date=target_date).delete()
            models['DayOff'].objects.filter(master=master, date=target_date).delete()

            extra_day = ExtraModel.objects.create(
                master=master,
                date=target_date,
                start_time=datetime.strptime(start_time, '%H:%M').time(),
                end_time=datetime.strptime(end_time, '%H:%M').time(),
            )

        # Создаем перерывы (общая логика для create и update)
        if models['has_breaks']:
            for break_data in breaks:
                if break_data.get('start') and break_data.get('end'):
                    models['ExtraWorkingDayBreak'].objects.create(
                        extra_day=extra_day,
                        start_time=datetime.strptime(break_data['start'], '%H:%M').time(),
                        end_time=datetime.strptime(break_data['end'], '%H:%M').time()
                    )

        return api_success({'message': 'Дополнительный рабочий день сохранен'})

    except json.JSONDecodeError:
        return api_error('Неверный формат данных', status=400)
    except ValueError as e:
        return api_error(f'Неверный формат даты или времени: {e}', status=400)
    except Exception as e:
        import logging
        logging.getLogger(__name__).exception(f'Ошибка в api_add_extra_day: {e}')
        return api_error('Ошибка при сохранении', status=500)

@login_required
def api_get_extra_day(request, extra_day_id):
    """API: возвращает данные одного доп. дня для редактирования."""
    master = request.user.master
    models = get_schedule_models(master)
    ExtraModel = models['ExtraWorkingDay']
    
    try:
        day = ExtraModel.objects.get(id=extra_day_id, master=master)
        breaks = []
        if models['has_breaks']:
            breaks = [{'start': b.start_time.strftime('%H:%M'), 'end': b.end_time.strftime('%H:%M')} for b in day.breaks.all()]
        
        return api_success({
            'id': day.id,
            'date': day.date.strftime('%Y-%m-%d'),
            'start_time': day.start_time.strftime('%H:%M'),
            'end_time': day.end_time.strftime('%H:%M'),
            'breaks': breaks,
        })
    except ExtraModel.DoesNotExist:
        return api_error('Доп. день не найден', status=404)

@login_required
@require_http_methods(["POST"])
def api_delete_extra_day(request, extra_day_id):
    """Удаляет дополнительный рабочий день по ID."""
    try:
        master = request.user.master
        models = get_schedule_models(master)
        ExtraModel = models['ExtraWorkingDay']

        extra_day = ExtraModel.objects.get(id=extra_day_id, master=master)
        extra_day.delete()
        return api_success({'message': 'Дополнительный рабочий день удален'})
    except ExtraModel.DoesNotExist:
        return api_error('Дополнительный рабочий день не найден', status=404)
    except Exception as e:
        return api_error('Ошибка при удалении', status=500)


@login_required
@require_http_methods(["POST"])
def api_delete_extra_day_by_date(request):
    """Удаляет дополнительный рабочий день по дате."""
    try:
        master = request.user.master
        models = get_schedule_models(master)
        ExtraModel = models['ExtraWorkingDay']

        data = json.loads(request.body)
        date_str = data.get('date')

        if not date_str:
            return api_error('Дата не указана', status=400)

        target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        ExtraModel.objects.filter(master=master, date=target_date).delete()

        return api_success({'message': 'Дополнительный рабочий день удален'})

    except json.JSONDecodeError:
        return api_error('Неверный формат данных', status=400)
    except ValueError as e:
        return api_error(f'Неверный формат даты: {e}', status=400)
    except Exception as e:
        return api_error('Ошибка при удалении дополнительного рабочего дня', status=500)


@login_required
def get_extra_days_upcoming(request):
    """Возвращает список будущих дополнительных рабочих дней."""
    master = request.user.master
    models = get_schedule_models(master)
    ExtraModel = models['ExtraWorkingDay']

    today = date.today()
    extra_days = ExtraModel.objects.filter(
        master=master,
        date__gte=today
    ).order_by('date')

    def get_month_name(month_num):
        months = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня',
                  'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря']
        return months[month_num - 1]

    def get_weekday_name(date_obj):
        weekdays = ['понедельник', 'вторник', 'среда', 'четверг', 'пятница', 'суббота', 'воскресенье']
        return weekdays[date_obj.weekday()]

    data = []
    for day in extra_days:
        date_obj = day.date
        breaks = []
        if models['has_breaks']:
            breaks = [{
                'start': b.start_time.strftime('%H:%M'),
                'end': b.end_time.strftime('%H:%M')
            } for b in day.breaks.all()]

        data.append({
            'id': day.id,
            'date': day.date.strftime('%Y-%m-%d'),
            'date_display': f"{date_obj.day} {get_month_name(date_obj.month)} ({get_weekday_name(date_obj)})",
            'start_time': day.start_time.strftime('%H:%M'),
            'end_time': day.end_time.strftime('%H:%M'),
            'breaks': breaks,
        })

    return JsonResponse({'future_days': data})


@login_required
def get_extra_days_past(request):
    """Возвращает прошедшие дополнительные рабочие дни с пагинацией."""
    master = request.user.master
    models = get_schedule_models(master)
    ExtraModel = models['ExtraWorkingDay']

    page = int(request.GET.get('page', 1))
    limit = int(request.GET.get('limit', 30))
    offset = (page - 1) * limit
    today = date.today()

    extra_days_all = ExtraModel.objects.filter(
        master=master,
        date__lt=today
    ).order_by('-date')

    total = extra_days_all.count()
    has_more = offset + limit < total
    extra_days_page = extra_days_all[offset:offset + limit]

    def get_month_name(month_num):
        months = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня',
                  'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря']
        return months[month_num - 1]

    def get_weekday_name(date_obj):
        weekdays = ['понедельник', 'вторник', 'среда', 'четверг', 'пятница', 'суббота', 'воскресенье']
        return weekdays[date_obj.weekday()]

    data = []
    for day in extra_days_page:
        date_obj = day.date
        breaks = []
        if models['has_breaks']:
            breaks = [{
                'start': b.start_time.strftime('%H:%M'),
                'end': b.end_time.strftime('%H:%M')
            } for b in day.breaks.all()]

        data.append({
            'id': day.id,
            'date': day.date.strftime('%Y-%m-%d'),
            'date_display': f"{date_obj.day} {get_month_name(date_obj.month)} ({get_weekday_name(date_obj)})",
            'start_time': day.start_time.strftime('%H:%M'),
            'end_time': day.end_time.strftime('%H:%M'),
            'breaks': breaks,
        })

    return JsonResponse({
        'past_days': data,
        'total': total,
        'page': page,
        'has_more': has_more
    })


# ============================================================
# ВЫХОДНЫЕ ДНИ
# ============================================================

@login_required
def get_days_off_list(request):
    """Возвращает список будущих выходных дней мастера."""
    master = request.user.master
    models = get_schedule_models(master)
    DayOffModel = models['DayOff']

    today = date.today()
    days_off = DayOffModel.objects.filter(
        master=master,
        date__gte=today
    ).order_by('date')

    def get_month_name(month_num):
        months = [
            'января', 'февраля', 'марта', 'апреля', 'мая', 'июня',
            'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря'
        ]
        return months[month_num - 1]

    def get_weekday_name(date_obj):
        weekdays = ['понедельник', 'вторник', 'среда', 'четверг', 'пятница', 'суббота', 'воскресенье']
        return weekdays[date_obj.weekday()]

    data = [{
        'id': d.id,
        'date': d.date.strftime('%Y-%m-%d'),
        'date_display': f"{d.date.day} {get_month_name(d.date.month)} ({get_weekday_name(d.date)})",
        'reason': d.reason
    } for d in days_off]

    return JsonResponse({'days_off': data})


@login_required
@require_http_methods(["POST"])
def api_add_day_off(request):
    """Добавляет выходной день (проверяет, что день рабочий)."""
    try:
        master = request.user.master
        models = get_schedule_models(master)
        DayOffModel = models['DayOff']
        ScheduleModel = models['Schedule']
        ExtraModel = models['ExtraWorkingDay']

        data = json.loads(request.body)
        date_str = data.get('date')
        reason = data.get('reason', '')

        if not date_str:
            return api_error('Выберите дату', status=400)

        target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        day_of_week = target_date.weekday()

        # Проверяем, является ли день рабочим
        has_schedule = ScheduleModel.objects.filter(master=master, day_of_week=day_of_week).exists()
        has_extra_day = ExtraModel.objects.filter(master=master, date=target_date).exists()

        if not has_schedule and not has_extra_day:
            return api_error(
                '🎉 В этот день ты и так не работаешь! Хорошего отдыха!',
                status=400
            )

        # Проверяем, не является ли дата уже выходным
        if DayOffModel.objects.filter(master=master, date=target_date).exists():
            return api_error('Этот день уже отмечен как выходной', status=409)

        # Проверяем, есть ли на этот день записи
        bookings_on_date = Booking.objects.filter(
            master=master,
            date=target_date,
            status__in=['confirmed', 'pending']
        )
        bookings_count = bookings_on_date.count()

        if bookings_count > 0:
            return api_error(
                f'На этот день есть {bookings_count} '
                f'{_pluralize_bookings(bookings_count)}. '
                f'Сначала перенесите или отмените их.',
                status=409
            )

        DayOffModel.objects.create(
            master=master,
            date=target_date,
            reason=reason
        )

        return api_success({'message': 'Выходной день добавлен'})

    except json.JSONDecodeError:
        return api_error('Неверный формат данных', status=400)
    except ValueError as e:
        return api_error(f'Неверный формат даты: {e}', status=400)
    except Exception as e:
        return api_error('Ошибка при добавлении выходного дня', status=500)


@login_required
@require_http_methods(["POST"])
def api_delete_day_off(request, dayoff_id):
    """Удаляет выходной день по ID."""
    try:
        master = request.user.master
        models = get_schedule_models(master)
        DayOffModel = models['DayOff']

        day_off = DayOffModel.objects.get(id=dayoff_id, master=master)
        day_off.delete()
        return api_success({'message': 'Выходной день удален'})
    except DayOffModel.DoesNotExist:
        return api_error('Выходной день не найден', status=404)
    except Exception as e:
        return api_error('Ошибка при удалении выходного дня', status=500)


@login_required
@require_http_methods(["POST"])
def api_delete_day_off_by_date(request):
    """Удаляет выходной день по дате (для AJAX из модалки дня)."""
    try:
        master = request.user.master
        models = get_schedule_models(master)
        DayOffModel = models['DayOff']

        data = json.loads(request.body)
        date_str = data.get('date')

        if not date_str:
            return api_error('Дата не указана', status=400)

        target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        DayOffModel.objects.filter(master=master, date=target_date).delete()

        return api_success({'message': 'Выходной день удален'})

    except json.JSONDecodeError:
        return api_error('Неверный формат данных', status=400)
    except ValueError as e:
        return api_error(f'Неверный формат даты: {e}', status=400)
    except Exception as e:
        return api_error('Ошибка при удалении выходного дня', status=500)

@login_required
@require_http_methods(["POST"])
def api_update_general_settings(request):
    """Сохраняет общие настройки: ограничитель, буфер, напоминания, выездной режим и дорогу."""
    try:
        master = request.user.master
        data = json.loads(request.body)

        lead_time = data.get('min_booking_lead_time')
        home_buffer = data.get('home_buffer_between_bookings')
        pending_reminder_enabled = data.get('pending_reminder_enabled')
        pending_reminder_hours = data.get('pending_reminder_hours')
        
        uses_away_mode = data.get('uses_away_mode')
        
        # Поля дороги
        away_before = data.get('away_travel_time_before_default')
        away_after = data.get('away_travel_time_after_default')
        arrival = data.get('arrival_window_minutes')

        # --- ОБЩИЕ НАСТРОЙКИ ---
        if lead_time is not None:
            master.min_booking_lead_time = max(0, int(lead_time))
        if home_buffer is not None and not master.uses_away_mode:
            master.home_buffer_between_bookings = max(0, int(home_buffer))
        if pending_reminder_enabled is not None:
            master.pending_reminder_enabled = bool(pending_reminder_enabled)
        if pending_reminder_hours is not None:
            master.pending_reminder_hours = max(1, int(pending_reminder_hours))
            
        # --- ВЫЕЗДНОЙ РЕЖИМ ---
        if uses_away_mode is not None:
            master.uses_away_mode = bool(uses_away_mode)

        # --- НАСТРОЙКИ ДОРОГИ (сохраняем только если режим включен) ---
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
        logging.getLogger(__name__).exception(f'Ошибка сохранения общих настроек: {e}')
        return api_error('Ошибка сохранения', status=500)

@login_required
@require_http_methods(["POST"])
def api_update_away_travel(request):
    """Сохраняет настройки выезда: дорога до/после, интервал прибытия."""
    try:
        master = request.user.master
        if not master.uses_away_mode:
            return api_error('Доступно только в выездном режиме', status=400)

        data = json.loads(request.body)

        before = data.get('away_travel_time_before_default')
        after = data.get('away_travel_time_after_default')
        arrival = data.get('arrival_window_minutes')

        if before is not None:
            try:
                master.away_travel_time_before_default = max(0, int(before))
            except (ValueError, TypeError):
                pass

        if after is not None:
            try:
                master.away_travel_time_after_default = max(0, int(after))
            except (ValueError, TypeError):
                pass

        if arrival is not None:
            try:
                v = int(arrival)
                if v < 0: v = 0
                if v > 120: v = 120
                # Допустимые значения: 0, 15, 30, 45, 60, 100, 120
                allowed = [0, 15, 30, 45, 60, 100, 120]
                if v not in allowed:
                    # округлим к ближайшему
                    v = min(allowed, key=lambda x: abs(x - v))
                master.arrival_window_minutes = v
            except (ValueError, TypeError):
                pass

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
    

def _pluralize_bookings(n):
    """Склонение слова 'запись' по числу."""
    n = abs(n) % 100
    n1 = n % 10
    if 10 < n < 20:
        return 'записей'
    if 1 < n1 < 5:
        return 'записи'
    if n1 == 1:
        return 'запись'
    return 'записей'


# ============================================================
# ОТПУСКА
# ============================================================

@login_required
def get_vacations_list(request):
    """Возвращает список будущих отпусков мастера."""
    master = request.user.master
    today = date.today()

    vacations = Vacation.objects.filter(
        master=master,
        end_date__gte=today,
    ).order_by('start_date')

    def get_month_name(month_num):
        months = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня',
                  'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря']
        return months[month_num - 1]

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
    """Добавляет отпуск (диапазон дат), отменяет записи и рабочие дни."""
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

        # Проверка пересечения с существующими отпусками
        overlapping = Vacation.objects.filter(
            master=master,
            start_date__lte=end_date,
            end_date__gte=start_date,
        )
        if overlapping.exists():
            return api_error('Отпуск пересекается с существующим', status=409)

        models = get_schedule_models(master)
        DayOffModel = models['DayOff']
        ExtraModel = models['ExtraWorkingDay']

        # 1. Отменяем записи в периоде (переносим в CancelledBooking)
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

        # 2. Удаляем доп. рабочие дни в периоде
        ExtraModel.objects.filter(
            master=master,
            date__gte=start_date,
            date__lte=end_date,
        ).delete()

        # 3. Удаляем выходные в периоде (отпуск важнее)
        DayOffModel.objects.filter(
            master=master,
            date__gte=start_date,
            date__lte=end_date,
        ).delete()

        # 4. Создаём отпуск
        vacation = Vacation.objects.create(
            master=master,
            start_date=start_date,
            end_date=end_date,
            reason=reason,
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
    """
    Проверяет конфликты в диапазоне отпуска:
    - рабочие дни (по расписанию или extra_day), которые будут отменены
    - записи (confirmed / pending), которые будут отменены
    """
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

        models = get_schedule_models(master)
        ScheduleModel = models['Schedule']
        ExtraModel = models['ExtraWorkingDay']
        DayOffModel = models['DayOff']

        current = start_date
        working_dates = []
        booking_dates = []
        booking_details = []

        while current <= end_date:
            day_of_week = current.weekday()

            has_schedule = ScheduleModel.objects.filter(
                master=master, day_of_week=day_of_week
            ).exists()
            has_extra = ExtraModel.objects.filter(master=master, date=current).exists()

            is_day_off = DayOffModel.objects.filter(master=master, date=current).exists()
            is_vacation = Vacation.objects.filter(
                master=master,
                start_date__lte=current,
                end_date__gte=current,
            ).exists()

            if (has_schedule or has_extra) and not is_day_off and not is_vacation:
                working_dates.append(current.strftime('%d.%m'))

            bookings = Booking.objects.filter(
                master=master, date=current, status__in=['confirmed', 'pending']
            )
            count = bookings.count()
            if count > 0:
                booking_dates.append(current.strftime('%d.%m'))
                booking_details.append({
                    'date': current.strftime('%d.%m'),
                    'count': count,
                })

            current += timedelta(days=1)

        has_conflicts = bool(working_dates or booking_dates)

        parts = []
        if working_dates:
            parts.append(f"рабочий день — {', '.join(working_dates)}")
        if booking_dates:
            parts.append(f"записи — {', '.join(booking_dates)}")

        if parts:
            message = (
                f"В выбранный период отпуска есть {' и '.join(parts)}. "
                f"Если сохранить отпуск, то записи и рабочие дни отменятся."
            )
        else:
            message = ""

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
    """Удаляет отпуск по ID."""
    try:
        master = request.user.master
        vacation = Vacation.objects.get(id=vacation_id, master=master)
        vacation.delete()
        return api_success({'message': 'Отпуск удален'})
    except Vacation.DoesNotExist:
        return api_error('Отпуск не найден', status=404)
    except Exception:
        return api_error('Ошибка при удалении отпуска', status=500)

