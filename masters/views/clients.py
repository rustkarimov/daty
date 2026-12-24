"""
Клиенты мастера: статистика, поиск, чёрный список.
"""
import json
import re
from collections import defaultdict
from datetime import date, datetime

from django.shortcuts import render, get_object_or_404
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods
from cryptography.fernet import Fernet, InvalidToken

from ..models import Booking, BlacklistedClient, CancelledBooking
from ..utils.response_utils import api_success, api_error
from ..utils.crypto_utils import (
    decrypt_phone,
    decrypt_phone_normalized,
    format_phone,
    compute_phone_hash,
)

from django.utils import timezone

from django.db.models import Count, Min, Max
from django.db import models


# ============================================================
# ВСПОМОГАТЕЛЬНОЕ
# ============================================================


def _collect_clients(master, only_confirmed=False):
    """
    Собирает список клиентов мастера.
    Оптимизировано: минимум запросов к БД (без N+1).
    """

    key = master.get_encryption_key()

    # Базовый запрос
    qs = Booking.objects.filter(master=master)
    if only_confirmed:
        qs = qs.filter(status='confirmed')

    # 1. Агрегация по phone_hash (один запрос)
    clients_with_hash = list(qs.filter(phone_hash__isnull=False).values('phone_hash').annotate(
        total_visits=Count('id', filter=models.Q(status='confirmed')),
        first_visit=Min('date', filter=models.Q(status='confirmed')),
        last_visit=Max('date', filter=models.Q(status='confirmed')),
    ))

    hashes = [row['phone_hash'] for row in clients_with_hash]

    # 2. Образцы записей (по одной на phone_hash) — один запрос
    #    Берем все записи с нужными полями, сортируем по дате (свежие в начале),
    #    и в Python оставляем первую на каждый хеш.
    samples_qs = qs.filter(phone_hash__in=hashes).order_by('phone_hash', '-date').values(
        'phone_hash', 'encrypted_phone', 'client_name'
    )
    samples = {}
    for row in samples_qs:
        h = row['phone_hash']
        if h not in samples:
            samples[h] = row

    # 3. Уникальные имена по phone_hash — один запрос
    names_qs = qs.filter(phone_hash__in=hashes).values_list('phone_hash', 'client_name').distinct()
    names_by_hash = defaultdict(set)
    for h, name in names_qs:
        names_by_hash[h].add(name)

    # 4. Услуги по phone_hash — один запрос
    services_qs = qs.filter(status='confirmed', phone_hash__isnull=False).values(
        'phone_hash', 'service__name', 'service__category__name'
    ).annotate(count=Count('id'))

    services_by_hash = defaultdict(dict)
    for s in services_qs:
        ph = s['phone_hash']
        cat = s['service__category__name']
        service_name = f"{cat}: {s['service__name']}" if cat else s['service__name']
        services_by_hash[ph][service_name] = s['count']

    # 5. Черный список (один запрос)
    blacklisted_clients = list(BlacklistedClient.objects.filter(master=master))
    blacklisted_phones = {bl.phone for bl in blacklisted_clients}

    # 6. Собираем clients_data для клиентов с хешем
    clients_data = {}
    for row in clients_with_hash:
        h = row['phone_hash']
        sample = samples.get(h)
        if not sample:
            continue
        phone_cleaned = decrypt_phone_normalized(sample['encrypted_phone'], key)
        if not phone_cleaned:
            continue

        clients_data[h] = {
            'names': names_by_hash.get(h, set()),
            'phone': format_phone(phone_cleaned),
            'phone_raw': phone_cleaned,
            'total_visits': row['total_visits'],
            'first_visit': row['first_visit'],
            'last_visit': row['last_visit'],
            'services': services_by_hash.get(h, {}),
            'is_blacklisted': phone_cleaned in blacklisted_phones,
        }

    # 7. Записи без phone_hash (старые данные) — один запрос с select_related
    no_hash_bookings = qs.filter(phone_hash__isnull=True).select_related('service', 'service__category')
    for booking in no_hash_bookings:
        phone_cleaned = decrypt_phone_normalized(booking.encrypted_phone, key)
        if not phone_cleaned:
            continue

        if phone_cleaned not in clients_data:
            clients_data[phone_cleaned] = {
                'names': set(),
                'phone': format_phone(phone_cleaned),
                'phone_raw': phone_cleaned,
                'total_visits': 0,
                'first_visit': None,
                'last_visit': None,
                'services': {},
                'is_blacklisted': phone_cleaned in blacklisted_phones,
            }

        data = clients_data[phone_cleaned]
        data['names'].add(booking.client_name)
        if booking.status == 'confirmed':
            data['total_visits'] += 1
            service_name = booking.service.name
            if booking.service.category:
                service_name = f"{booking.service.category.name}: {service_name}"
            data['services'][service_name] = data['services'].get(service_name, 0) + 1
            if data['first_visit'] is None or booking.date < data['first_visit']:
                data['first_visit'] = booking.date
            if data['last_visit'] is None or booking.date > data['last_visit']:
                data['last_visit'] = booking.date

    # 8. Клиенты из ЧС (даже если нет записей)
    for bl in blacklisted_clients:
        phone_cleaned = bl.phone
        if phone_cleaned not in clients_data:
            clients_data[phone_cleaned] = {
                'names': {bl.name} if bl.name else set(),
                'phone': format_phone(phone_cleaned),
                'phone_raw': phone_cleaned,
                'total_visits': 0,
                'first_visit': None,
                'last_visit': None,
                'services': {},
                'is_blacklisted': True,
            }
        else:
            clients_data[phone_cleaned]['is_blacklisted'] = True
            if bl.name:
                clients_data[phone_cleaned]['names'].add(bl.name)

    # 9. Отменённые записи (история) — один запрос
    cancelled_bookings = CancelledBooking.objects.filter(master=master)
    for cb in cancelled_bookings:
        phone_cleaned = decrypt_phone_normalized(cb.encrypted_phone, key)
        if not phone_cleaned:
            continue

        if phone_cleaned not in clients_data:
            clients_data[phone_cleaned] = {
                'names': {cb.client_name},
                'phone': format_phone(phone_cleaned),
                'phone_raw': phone_cleaned,
                'total_visits': 0,
                'first_visit': None,
                'last_visit': None,
                'services': {},
                'is_blacklisted': False,
            }

    return clients_data, blacklisted_phones


def _serialize_client(client_key, data, blacklisted_phones):
    """Преобразует данные клиента в формат для JSON."""
    names_list = sorted(data['names'])
    if len(names_list) == 1:
        client_name = names_list[0]
    elif len(names_list) > 1:
        client_name = f"{names_list[0]} (+{len(names_list)-1})"
    else:
        client_name = 'Без имени'

    return {
        'key': client_key,
        'name': client_name,
        'phone': data['phone'],
        'total_visits': data['total_visits'],
        'first_visit': (
            data['first_visit'].strftime('%d.%m.%Y')
            if data['first_visit'] else None
        ),
        'last_visit': (
            data['last_visit'].strftime('%d.%m.%Y')
            if data['last_visit'] else None
        ),
        'services': dict(data['services']),
        'all_names': names_list,
        'is_blacklisted': client_key in blacklisted_phones,
    }


# ============================================================
# СТРАНИЦА (ванильная — оставляем для совместимости)
# ============================================================

@login_required
def clients_statistics(request):
    """Страница статистики клиентов мастера (Django-рендер, старая версия)."""
    master = request.user.master

    clients_data, blacklisted_phones = _collect_clients(master, only_confirmed=False)

    clients_list = [
        _serialize_client(key, data, blacklisted_phones)
        for key, data in clients_data.items()
    ]

    clients_list.sort(key=lambda x: (-x['total_visits'], x['key']))

    page = int(request.GET.get('page', 1))
    limit = 10
    offset = (page - 1) * limit

    total = len(clients_list)
    has_more = offset + limit < total
    clients_page = clients_list[offset:offset + limit]

    blacklisted_clients = BlacklistedClient.objects.filter(master=master).order_by('-created_at')

    total_bookings = Booking.objects.filter(master=master, status='confirmed').count()

    context = {
        'clients': clients_page,
        'total_clients': total,
        'total_bookings': total_bookings,
        'avg_visits_per_client': round(total_bookings / total, 1) if total else 0,
        'master': master,
        'blacklisted_clients': blacklisted_clients,
        'page': page,
        'has_more': has_more,
    }

    return render(request, 'masters/clients_statistics.html', context)


# ============================================================
# API: СПИСОК КЛИЕНТОВ
# ============================================================

@login_required
def get_clients_statistics_api(request):
    """API: возвращает статистику клиентов с пагинацией (JSON)."""
    master = request.user.master

    clients_data, blacklisted_phones = _collect_clients(master, only_confirmed=False)

    clients_list = [
        _serialize_client(key, data, blacklisted_phones)
        for key, data in clients_data.items()
    ]

    clients_list.sort(key=lambda x: (-x['total_visits'], x['key']))

    page = int(request.GET.get('page', 1))
    limit = int(request.GET.get('limit', 10))
    offset = (page - 1) * limit

    total = len(clients_list)
    has_more = offset + limit < total
    clients_page = clients_list[offset:offset + limit]

    # Считаем total_bookings и avg_visits
    total_bookings = Booking.objects.filter(master=master, status='confirmed').count()
    avg_visits = round(total_bookings / total, 1) if total else 0

    return JsonResponse({
        'clients': clients_page,
        'total': total,
        'total_bookings': total_bookings,
        'avg_visits': avg_visits,
        'page': page,
        'has_more': has_more,
    })


# ============================================================
# API: ПОИСК КЛИЕНТОВ
# ============================================================

@login_required
def search_clients_api(request):
    """API: поиск клиентов по имени или телефону."""
    master = request.user.master
    query = request.GET.get('q', '').strip()

    if not query:
        return JsonResponse({'clients': [], 'total': 0})

    clients_data, blacklisted_phones = _collect_clients(master, only_confirmed=False)

    # Нормализуем запрос:
    # - search_term — для поиска по имени
    # - search_digits — только цифры, для поиска по телефону
    search_term = query.lower()
    search_digits = re.sub(r'\D', '', query)

    # Варианты цифр для поиска в phone_raw (там номер в формате '79991234567'):
    digits_variants = set()
    if search_digits:
        digits_variants.add(search_digits)

        # Если начинается с 8 — добавим вариант с 7 (старый формат)
        if search_digits.startswith('8'):
            digits_variants.add('7' + search_digits[1:])

        # Если 10 цифр (без ведущей 7/8) — добавим 7 в начало
        if len(search_digits) == 10:
            digits_variants.add('7' + search_digits)

        # Если 11 цифр, начинается с 8 — заменим 8 на 7
        if len(search_digits) == 11 and search_digits.startswith('8'):
            digits_variants.add('7' + search_digits[1:])

    results = []

    for client_key, data in clients_data.items():
        names_list = sorted(data['names'])
        all_names_str = ' '.join(names_list).lower()
        phone_raw = data['phone_raw']

        # Проверяем по имени
        name_match = search_term in all_names_str

        # Проверяем по телефону: хотя бы один из вариантов цифр должен быть в phone_raw
        phone_match = False
        if search_digits:
            for variant in digits_variants:
                if variant and variant in phone_raw:
                    phone_match = True
                    break

        if name_match or phone_match:
            results.append(_serialize_client(client_key, data, blacklisted_phones))

    results.sort(key=lambda x: x['total_visits'], reverse=True)
    results = results[:50]

    return JsonResponse({
        'clients': results,
        'total': len(results),
        'query': query,
    })


# ============================================================
# API: РАСШИФРОВКА ТЕЛЕФОНА
# ============================================================

@login_required
def get_decrypted_phone(request, booking_id):
    """API: возвращает расшифрованный телефон клиента по ID записи."""
    try:
        booking = Booking.objects.get(id=booking_id, master=request.user.master)
        key = request.user.master.get_encryption_key()

        if not key:
            return api_error('Ключ шифрования не найден', status=400)

        decrypted = decrypt_phone(booking.encrypted_phone, key)
        phone_cleaned = re.sub(r'\D', '', decrypted)
        return api_success({'phone': format_phone(phone_cleaned)})

    except Booking.DoesNotExist:
        return api_error('Запись не найдена', status=404)
    except Exception:
        return api_error('Ошибка при расшифровке', status=500)


# ============================================================
# ЧЁРНЫЙ СПИСОК
# ============================================================

@login_required
@require_http_methods(["POST"])
def api_blacklist_add(request):
    """Добавляет клиента в чёрный список и отменяет его будущие записи."""
    try:
        master = request.user.master
        data = json.loads(request.body)

        phone = data.get('phone')
        name = data.get('name', '')
        reason = data.get('reason', '')

        phone_cleaned = re.sub(r'\D', '', phone)

        if not phone_cleaned or len(phone_cleaned) != 11:
            return api_error('Неверный формат номера', status=400)

        key = master.get_encryption_key()
        from ..utils.crypto_utils import compute_phone_hash, encrypt_phone
        phone_hash = compute_phone_hash(phone_cleaned, key)

        obj, created = BlacklistedClient.objects.update_or_create(
            master=master,
            phone=phone_cleaned,
            defaults={'name': name, 'reason': reason},
        )

        # 1. Ищем будущие записи этого клиента
        today = date.today()
        cancelled_count = 0

        if phone_hash:
            future_bookings = Booking.objects.filter(
                master=master,
                date__gte=today,
                status='confirmed',
                phone_hash=phone_hash,
            )

            for booking in future_bookings:
                booking_group_id = booking.group_id
                CancelledBooking.objects.create(
                    master=master,
                    service=booking.service,
                    client_name=booking.client_name,
                    encrypted_phone=bytes(booking.encrypted_phone),
                    phone_hash=phone_hash,
                    client_comment=booking.client_comment,
                    date=booking.date,
                    time=booking.time,
                    cancelled_by='blacklist',
                    reason=f'Клиент добавлен в ЧС: {reason}',
                    original_booking_id=booking.id,
                )
                booking.delete()
                cancelled_count += 1

                # Пересчитываем группу, если запись была частью составной
                if booking_group_id:
                    remaining = Booking.objects.filter(
                        master=master, group_id=booking_group_id
                    )
                    if remaining.count() <= 1:
                        remaining.update(group_id=None)

        # 2. Если будущих записей не было — создаем фантомную, чтобы клиент остался в истории
        if cancelled_count == 0:
            has_history = (
                CancelledBooking.objects.filter(master=master, phone_hash=phone_hash).exists()
                if phone_hash else False
            )

            if not has_history:
                CancelledBooking.objects.create(
                    master=master,
                    client_name=name or 'Клиент из ЧС',
                    encrypted_phone=encrypt_phone(phone_cleaned, key),
                    phone_hash=phone_hash,
                    date=today,
                    time=datetime.now().time(),
                    cancelled_by='blacklist',
                    reason=f'Добавлен в ЧС: {reason}',
                )

        return api_success({
            'created': created,
            'cancelled_count': cancelled_count,
            'client': {
                'id': obj.id,
                'phone': obj.phone,
                'name': obj.name,
                'reason': obj.reason,
                'created_at': timezone.localtime(obj.created_at).strftime('%d.%m.%Y %H:%M'),
            },
        })

    except json.JSONDecodeError:
        return api_error('Неверный формат данных', status=400)
    except Exception as e:
        import logging
        logging.getLogger(__name__).exception(f'Ошибка добавления в ЧС: {e}')
        return api_error('Ошибка при добавлении в черный список', status=500)


@login_required
@require_http_methods(["POST"])
def api_blacklist_delete(request, client_id):
    """Удаляет клиента из чёрного списка."""
    try:
        client = BlacklistedClient.objects.get(id=client_id, master=request.user.master)
        client.delete()
        return api_success({'message': 'Клиент удален из черного списка'})
    except BlacklistedClient.DoesNotExist:
        return api_error('Клиент не найден', status=404)
    except Exception:
        return api_error('Ошибка при удалении из черного списка', status=500)

@login_required
@require_http_methods(["POST"])
def api_blacklist_update(request, client_id):
    """Обновляет причину (и имя) клиента в чёрном списке."""
    try:
        client = BlacklistedClient.objects.get(id=client_id, master=request.user.master)
    except BlacklistedClient.DoesNotExist:
        return api_error('Клиент не найден', status=404)

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return api_error('Неверный формат данных', status=400)

    reason = data.get('reason')
    name = data.get('name')

    if name is not None:
        client.name = name.strip()
    if reason is not None:
        client.reason = reason.strip()

    client.save(update_fields=['name', 'reason'])

    return api_success({
        'id': client.id,
        'name': client.name,
        'phone': client.phone,
        'reason': client.reason,
        'created_at': timezone.localtime(client.created_at).strftime('%d.%m.%Y %H:%M'),
    })

@login_required
def api_get_blacklist(request):
    """
    Возвращает список клиентов в чёрном списке.
    GET /api/blacklist/list/
    """
    master = request.user.master
    clients = BlacklistedClient.objects.filter(master=master).order_by('-created_at')

    data = [{
        'id': c.id,
        'phone': c.phone,
        'name': c.name or 'Без имени',
        'reason': c.reason or '',
        'created_at': timezone.localtime(c.created_at).strftime('%d.%m.%Y %H:%M'),
    } for c in clients]

    return JsonResponse({'blacklist': data})


@login_required
def get_past_bookings(request):
    """
    API: список прошедших записей мастера (пагинация, свежие сверху).
    GET /api/bookings/past/?page=1&limit=10
    """
    master = request.user.master
    page = int(request.GET.get('page', 1))
    limit = int(request.GET.get('limit', 10))
    offset = (page - 1) * limit

    today = date.today()

    qs = Booking.objects.filter(
        master=master,
        date__lt=today,
        status__in=['confirmed', 'completed'],
    ).select_related('service', 'service__category').order_by('-date', '-time')

    total = qs.count()
    has_more = offset + limit < total
    page_items = qs[offset:offset + limit]

    key = master.get_encryption_key()

    data = []
    for booking in page_items:
        phone = decrypt_phone(booking.encrypted_phone, key)
        phone_cleaned = re.sub(r'\D', '', phone)

        service_name = booking.service.name
        if booking.service.category:
            service_name = f"{booking.service.category.name}: {service_name}"

        data.append({
            'id': booking.id,
            'date': booking.date.strftime('%d.%m.%y'),
            'date_iso': booking.date.strftime('%Y-%m-%d'),
            'time': booking.time.strftime('%H:%M'),
            'client_name': booking.client_name,
            'phone': format_phone(phone_cleaned),
            'phone_raw': phone_cleaned,
            'service_name': service_name,
            'client_comment': booking.client_comment or '',
            'master_comment': booking.master_comment or '',
            'status': booking.status,
        })

    return JsonResponse({
        'bookings': data,
        'total': total,
        'page': page,
        'has_more': has_more,
    })

@login_required
@require_http_methods(["POST"])
def api_update_past_booking(request, booking_id):
    """
    API: обновляет имя клиента и комментарий мастера для прошедшей записи.
    POST /api/booking/<id>/update-past/
    Body: JSON { client_name, master_comment }
    """
    try:
        booking = Booking.objects.get(id=booking_id, master=request.user.master)
    except Booking.DoesNotExist:
        return api_error('Запись не найдена', status=404)

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return api_error('Неверный формат данных', status=400)

    client_name = data.get('client_name')
    master_comment = data.get('master_comment')

    if client_name is not None:
        client_name = client_name.strip()
        if not client_name:
            return api_error('Имя не может быть пустым', status=400)
        booking.client_name = client_name

    if master_comment is not None:
        booking.master_comment = master_comment.strip()

    booking.save(update_fields=['client_name', 'master_comment'])

    return api_success({
        'id': booking.id,
        'client_name': booking.client_name,
        'master_comment': booking.master_comment,
    })