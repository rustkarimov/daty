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
from django.db.models.functions import Coalesce
from django.db import models


# ============================================================
# ВСПОМОГАТЕЛЬНОЕ
# ============================================================


def _collect_clients(master, only_confirmed=False):
    """
    Собирает список клиентов мастера.
    Оптимизировано: агрегация происходит на стороне БД (SQL GROUP BY).
    """

    key = master.get_encryption_key()

    # Базовый запрос
    qs = Booking.objects.filter(master=master)
    if only_confirmed:
        qs = qs.filter(status='confirmed')

    # Группируем по phone_hash. 
    # Но есть нюанс: старые записи могут быть без phone_hash. Их мы вынесем в отдельный список.
    clients_with_hash = qs.filter(phone_hash__isnull=False).values('phone_hash').annotate(
        total_visits=Count('id', filter=models.Q(status='confirmed')),
        first_visit=Min('date', filter=models.Q(status='confirmed')),
        last_visit=Max('date', filter=models.Q(status='confirmed')),
    )

    clients_data = {}
    blacklisted_phones = set(BlacklistedClient.objects.filter(master=master).values_list('phone', flat=True))

    # 1. Обрабатываем клиентов с хешем (основная масса)
    for row in clients_with_hash:
        phone_hash = row['phone_hash']
        
        # Достаем одну запись, чтобы расшифровать телефон и получить имя
        # (берем последнюю запись этого клиента)
        sample_booking = qs.filter(phone_hash=phone_hash).order_by('-date').first()
        if not sample_booking:
            continue

        phone_cleaned = decrypt_phone_normalized(sample_booking.encrypted_phone, key)
        if not phone_cleaned:
            continue

        # Получаем имена (уникальные)
        names = list(qs.filter(phone_hash=phone_hash).values_list('client_name', flat=True).distinct())
        
        clients_data[phone_hash] = {
            'names': set(names),
            'phone': format_phone(phone_cleaned),
            'phone_raw': phone_cleaned,
            'total_visits': row['total_visits'],
            'first_visit': row['first_visit'],
            'last_visit': row['last_visit'],
            'services': {}, # Заполним ниже
            'is_blacklisted': phone_cleaned in blacklisted_phones or phone_hash in [compute_phone_hash(p, key) for p in blacklisted_phones]
        }

    # 2. Считаем услуги для этих клиентов (отдельным запросом, чтобы не дублировать JOIN)
    services_qs = qs.filter(status='confirmed', phone_hash__isnull=False).values(
        'phone_hash', 'service__name', 'service__category__name'
    ).annotate(count=Count('id'))

    for s in services_qs:
        ph = s['phone_hash']
        if ph in clients_data:
            cat = s['service__category__name']
            service_name = f"{cat}: {s['service__name']}" if cat else s['service__name']
            clients_data[ph]['services'][service_name] = s['count']

    # 3. Обрабатываем записи без phone_hash (старые данные)
    no_hash_bookings = qs.filter(phone_hash__isnull=True)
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

    # 4. Добавляем клиентов из ЧС (даже если они удалены из записей)
    for bl in BlacklistedClient.objects.filter(master=master):

        phone_cleaned = bl.phone
        
        # Проверяем, есть ли уже этот клиент в нашем словаре (по номеру телефона)
        # Мы используем номер как ключ, чтобы точно сопоставить с теми, кто есть в Booking
        if phone_cleaned not in clients_data:
            # Если нет — создаем для него карточку с нуля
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
            # Если он уже есть (были записи), просто помечаем его как ЧС и добавляем имя
            clients_data[phone_cleaned]['is_blacklisted'] = True
            if bl.name:
                clients_data[phone_cleaned]['names'].add(bl.name)

    # ДОБАВЛЯЕМ: Собираем клиентов из отмененных записей (в т.ч. из ЧС)
    cancelled_bookings = CancelledBooking.objects.filter(master=master)
    for cb in cancelled_bookings:
        phone_cleaned = decrypt_phone_normalized(cb.encrypted_phone, key)
        if not phone_cleaned:
            continue
            
        client_key = phone_cleaned # или cb.phone_hash, если он там есть
        
        if client_key not in clients_data:
            clients_data[client_key] = {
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
    else:
        client_name = f"{names_list[0]} (+{len(names_list)-1})"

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

        # 2. Если будущих записей не было — создаем фантомную, чтобы клиент остался в истории
        if cancelled_count == 0:
            # Проверяем, есть ли уже хоть какая-то история (вдруг он был в ЧС раньше)
            has_history = CancelledBooking.objects.filter(master=master, phone_hash=phone_hash).exists() if phone_hash else False
            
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