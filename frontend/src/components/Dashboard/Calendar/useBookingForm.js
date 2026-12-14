// frontend/src/components/Dashboard/Calendar/useBookingForm.js
import { useState, useEffect, useCallback } from 'react';
import {
    loadMasterCategories,
    loadAvailableDates,
    createMultipleBookings,
} from '../../../api/booking';
import { createBookings, createSingleBooking } from '../../../api/publicBooking';
import { loadBookingForEdit, updateBooking, loadDayStatus } from '../../../api/day';
import { phoneMask } from '../../../utils/phoneMask';
import useModal from '../../../hooks/useModal';

const MAX_SERVICES_ADD = 3;

export default function useBookingForm({
    mode = 'add',
    masterSlug,
    masterMode = 'home',
    bookingId = null,
    defaultDate = '',
    defaultTime = '',
    // Для edit:
    initialStatus = 'confirmed',
    initialServiceId = null,
    initialServiceMode = null,
    // Для client: уже выбранные услуги / дата / время
    initialServices = null,
    initialDate = '',
    initialTime = '',
    onSaved = null,
}) {
    const isEdit = mode === 'edit';
    const isClient = mode === 'client';

    // Режим: для edit берём из initialServiceMode, иначе — из masterMode
    const baseMode = isEdit && initialServiceMode ? initialServiceMode : masterMode;

    const maxServices = isEdit ? 1 : MAX_SERVICES_ADD;

    const { showAlert } = useModal();

    // ---- Данные ----
    const [categories, setCategories] = useState([]);
    const [uncategorized, setUncategorized] = useState([]);

    // ---- Выбранные услуги ----
    const [selectedServices, setSelectedServices] = useState(initialServices || []);
    const [selectedService, setSelectedService] = useState(null);

    // ---- Дата / время ----
    const [availableDates, setAvailableDates] = useState([]);
    const [availableSlots, setAvailableSlots] = useState([]);
    const [selectedDate, setSelectedDate] = useState(initialDate || defaultDate || '');
    const [selectedTime, setSelectedTime] = useState(initialTime || defaultTime || '');
    const [selectedSlotEnd, setSelectedSlotEnd] = useState('');

    // ---- Динамический режим дня (Дома / Выезд) ----
    // Для edit: берем из initialServiceMode. Для add/client: по умолчанию режим мастера.
    const [isAway, setIsAway] = useState(baseMode === 'away');

    // ---- Пагинация дат ----
    const [datesPage, setDatesPage] = useState(1);
    const [hasMoreDates, setHasMoreDates] = useState(false);
    const [loadingMoreDates, setLoadingMoreDates] = useState(false);

    // ---- Клиент ----
    const [clientName, setClientName] = useState('');
    const [clientPhone, setClientPhone] = useState('');
    const [clientAddress, setClientAddress] = useState('');
    const [comment, setComment] = useState('');

    // ---- Away ----
    const [travelBefore, setTravelBefore] = useState(0);
    const [travelAfter, setTravelAfter] = useState(0);
    const [durationExtra, setDurationExtra] = useState(0);

    // ---- Статусы загрузки ----
    const [loading, setLoading] = useState(true);
    const [loadingDates, setLoadingDates] = useState(false);
    const [loadingSlots, setLoadingSlots] = useState(false);
    const [saving, setSaving] = useState(false);

    // ---- Нормализация выбранных услуг ----
    const servicesArray = isEdit
        ? (selectedService ? [selectedService] : [])
        : selectedServices;

    const totalDuration = servicesArray.reduce((sum, s) => sum + (s.duration || 0), 0);
    const totalPrice = servicesArray.reduce((sum, s) => sum + (s.price || 0), 0);

    // ---- Загрузка категорий ----
    useEffect(() => {
        loadMasterCategories(masterSlug)
            .then(data => {
                setCategories(data.categories || []);
                setUncategorized(data.uncategorized || []);
                setLoading(false);
            })
            .catch(error => {
                console.error('Ошибка загрузки услуг:', error);
                setLoading(false);
            });
    }, [masterSlug]);

    // ---- Загрузка дефолтов мастера (away: travel_before/after) ----
    useEffect(() => {
        if (!isAway || isEdit || isClient) return;
        const d = defaultDate || new Date().toISOString().split('T')[0];
        loadDayStatus(d)
            .then(data => {
                setTravelBefore(data.away_travel_time_before_default || 0);
                setTravelAfter(data.away_travel_time_after_default || 0);
            })
            .catch(error => {
                console.error('Ошибка загрузки дефолтов мастера:', error);
            });
    }, [isAway, isEdit, isClient, defaultDate]);

    // ---- Загрузка записи для edit ----
    useEffect(() => {
        if (!isEdit || !bookingId) return;

        loadBookingForEdit(bookingId)
            .then(data => {
                setSelectedDate(data.date);
                setSelectedTime(data.time);
                setClientName(data.client_name || '');
                setClientPhone(data.client_phone ? phoneMask(data.client_phone) : '');
                setClientAddress(data.client_address || '');
                setTravelBefore(data.travel_time_before || 0);
                setTravelAfter(data.travel_time_after || 0);
                setDurationExtra(data.duration_extra_minutes || 0);
                setComment(data.comment || '');
            })
            .catch(error => {
                console.error('Ошибка загрузки записи:', error);
                showAlert('Не удалось загрузить запись', 'error');
            });
    }, [isEdit, bookingId, showAlert]);

    // ---- Для edit: найти выбранную услугу по initialServiceId ----
    useEffect(() => {
        if (!isEdit || selectedService) return;
        if (!initialServiceId) return;
        if (categories.length === 0 && uncategorized.length === 0) return;

        const allServices = [
            ...categories.flatMap(c => c.services.map(s => ({ ...s, category_name: c.name }))),
            ...uncategorized.map(s => ({ ...s, category_name: null })),
        ];
        const found = allServices.find(s => s.id === initialServiceId);
        if (found) {
            setSelectedService(found);
        }
    }, [isEdit, selectedService, initialServiceId, categories, uncategorized]);

    // ---- Загрузка дат (первая страница, с пагинацией) ----
    useEffect(() => {
        if (servicesArray.length === 0) {
            setAvailableDates([]);
            setAvailableSlots([]);
            setDatesPage(1);
            setHasMoreDates(false);
            return;
        }
        if (!totalDuration) return;

        setLoadingDates(true);
        setDatesPage(1);

        const limit = window.innerWidth >= 768 ? 16 : 15;

        loadAvailableDates(masterSlug, totalDuration, 1, limit)
            .then(data => {
                setAvailableDates(data.dates || []);
                setHasMoreDates(!!data.has_more);
                setLoadingDates(false);
            })
            .catch(error => {
                console.error('Ошибка загрузки дат:', error);
                setLoadingDates(false);
            });
    }, [servicesArray.length, totalDuration, masterSlug]);

    // ---- Догрузка дат ----
    const loadMoreDates = useCallback(async () => {
        if (loadingMoreDates || !hasMoreDates) return;

        setLoadingMoreDates(true);
        const nextPage = datesPage + 1;
        const limit = window.innerWidth >= 768 ? 16 : 15;

        try {
            const data = await loadAvailableDates(masterSlug, totalDuration, nextPage, limit);
            setAvailableDates(prev => [...prev, ...(data.dates || [])]);
            setHasMoreDates(!!data.has_more);
            setDatesPage(nextPage);
        } catch (error) {
            console.error('Ошибка догрузки дат:', error);
        } finally {
            setLoadingMoreDates(false);
        }
    }, [masterSlug, totalDuration, datesPage, hasMoreDates, loadingMoreDates]);

    // ---- Загрузка слотов ----
    useEffect(() => {
        if (servicesArray.length === 0 || !selectedDate) {
            setAvailableSlots([]);
            return;
        }
        if (!totalDuration) return;

        setLoadingSlots(true);
        const params = new URLSearchParams({
            total_duration: String(totalDuration),
            date: selectedDate,
        });
        if (isEdit && bookingId) {
            params.set('exclude_booking_id', String(bookingId));
            params.set('original_booking_id', String(bookingId));
        }

        fetch(`/api/${masterSlug}/slots/?${params.toString()}`)
            .then(r => r.json())
            .then(data => {
                setAvailableSlots(data.slots || []);
                setLoadingSlots(false);
            })
            .catch(error => {
                console.error('Ошибка загрузки слотов:', error);
                setLoadingSlots(false);
            });
    }, [selectedDate, servicesArray.length, totalDuration, masterSlug, isEdit, bookingId]);

    // ---- Действия ----

    const toggleService = useCallback((service) => {
        if (isEdit) {
            setSelectedService(prev => prev?.id === service.id ? null : service);
            return;
        }
        setSelectedServices(prev => {
            const exists = prev.find(s => s.id === service.id);
            if (exists) {
                return prev.filter(s => s.id !== service.id);
            }
            if (prev.length >= maxServices) {
                showAlert(`Можно выбрать не более ${maxServices} услуг`, 'warning');
                return prev;
            }
            return [...prev, service];
        });
    }, [isEdit, maxServices, showAlert]);

    const selectService = useCallback((service) => {
        setSelectedService(service);
    }, []);

    // --- ВЫБОР ДАТЫ (с проверкой режима дня) ---
    const selectDate = useCallback(async (date) => {
        setSelectedDate(date);
        setSelectedTime('');
        setSelectedSlotEnd('');

        // Запрашиваем статус дня у бэкенда, чтобы понять: дома или выезд
        if (!isEdit) {
            try {
                const status = await loadDayStatus(date);
                setIsAway(status.is_away_day || false);

                // Если выездной день, подтягиваем дефолтные настройки дороги
                if (status.is_away_day) {
                    setTravelBefore(status.away_travel_time_before_default || 0);
                    setTravelAfter(status.away_travel_time_after_default || 0);
                }
            } catch (error) {
                console.error('Ошибка загрузки статуса дня:', error);
                // Если ошибка — оставляем текущий режим
            }
        }
    }, [isEdit]);

    const selectTime = useCallback((slot) => {
        setSelectedTime(slot.start);
        setSelectedSlotEnd(slot.end || '');
    }, []);

    const reset = useCallback(() => {
        setSelectedServices([]);
        setSelectedService(null);
        setSelectedDate(defaultDate || '');
        setSelectedTime(defaultTime || '');
        setSelectedSlotEnd('');
        setClientName('');
        setClientPhone('');
        setClientAddress('');
        setComment('');
        setTravelBefore(isAway ? travelBefore : 0);
        setTravelAfter(isAway ? travelAfter : 0);
        setDurationExtra(0);
    }, [defaultDate, defaultTime, isAway, travelBefore, travelAfter]);

    // ---- Сохранение ----

    const save = useCallback(async () => {
        if (servicesArray.length === 0) {
            showAlert('Выберите услугу', 'warning');
            return null;
        }
        if (!selectedDate) {
            showAlert('Выберите дату', 'warning');
            return null;
        }
        if (!selectedTime) {
            showAlert('Выберите время', 'warning');
            return null;
        }
        if (!clientName.trim()) {
            showAlert('Введите имя клиента', 'warning');
            return null;
        }
        const phoneCleaned = clientPhone.replace(/\D/g, '');
        if (phoneCleaned.length !== 11) {
            showAlert('Телефон должен содержать 11 цифр', 'warning');
            return null;
        }
        if (isAway && !clientAddress.trim()) {
            showAlert('Укажите адрес клиента', 'warning');
            return null;
        }

        setSaving(true);
        try {
            if (isEdit) {
                const data = await updateBooking(bookingId, {
                    service_id: selectedService.id,
                    client_name: clientName.trim(),
                    client_phone: phoneCleaned,
                    date: selectedDate,
                    time: selectedTime,
                    comment: comment.trim(),
                    status: initialStatus,
                    client_address: isAway ? clientAddress.trim() : '',
                    travel_time_before: parseInt(travelBefore) || 0,
                    travel_time_after: parseInt(travelAfter) || 0,
                    duration_extra_minutes: parseInt(durationExtra) || 0,
                });
                if (data.success) {
                    if (data.data && data.data.warning) {
                        showAlert(data.data.warning, 'warning');
                    }
                    if (onSaved) onSaved();
                    return data;
                } else {
                    showAlert(data.error || 'Ошибка сохранения', 'error');
                    return null;
                }
            }

            if (isClient) {
                let data;

                if (selectedServices.length === 1) {
                    // Одна услуга → create_booking (service_id + time)
                    data = await createSingleBooking(masterSlug, {
                        service_id: selectedServices[0].id,
                        client_name: clientName.trim(),
                        client_phone: phoneCleaned,
                        date: selectedDate,
                        time: selectedTime,
                        client_address: isAway ? clientAddress.trim() : '',
                        comment: comment.trim(),
                        created_by: 'client',
                    });
                } else {
                    // Несколько услуг → create_multiple_bookings (services + start_time)
                    data = await createBookings(masterSlug, {
                        services: selectedServices.map(s => s.id),
                        client_name: clientName.trim(),
                        client_phone: phoneCleaned,
                        date: selectedDate,
                        start_time: selectedTime,
                        client_address: isAway ? clientAddress.trim() : '',
                        comment: comment.trim(),
                        created_by: 'client',
                    });
                }

                if (data.success) {
                    if (onSaved) onSaved();
                    return data;
                } else {
                    showAlert(data.error || 'Ошибка создания записи', 'error');
                    return null;
                }
            }

            const data = await createMultipleBookings(masterSlug, {
                services: selectedServices.map(s => s.id),
                client_name: clientName.trim(),
                client_phone: phoneCleaned,
                date: selectedDate,
                start_time: selectedTime,
                client_address: isAway ? clientAddress.trim() : '',
                comment: comment.trim(),
                created_by: 'master',
                travel_time_before: isAway ? (parseInt(travelBefore) || 0) : 0,
                travel_time_after: isAway ? (parseInt(travelAfter) || 0) : 0,
                duration_extra_minutes: parseInt(durationExtra) || 0,
            });
            if (data.success) {
                if (onSaved) onSaved();
                return data;
            } else {
                showAlert(data.error || 'Ошибка создания записи', 'error');
                return null;
            }
        } catch (error) {
            console.error('Ошибка:', error);
            showAlert('Ошибка соединения', 'error');
            return null;
        } finally {
            setSaving(false);
        }
    }, [
        servicesArray, selectedDate, selectedTime, clientName, clientPhone,
        isAway, clientAddress, isEdit, isClient, bookingId, selectedService,
        masterSlug, selectedServices, comment, travelBefore, travelAfter,
        durationExtra, showAlert, onSaved, initialStatus,
    ]);

    return {
        // Данные
        categories,
        uncategorized,
        loading,
        loadingDates,
        loadingSlots,
        saving,
        setIsAway,

        // Услуги
        selectedServices,
        selectedService,
        servicesArray,
        toggleService,
        selectService,
        totalDuration,
        totalPrice,

        // Дата / время
        availableDates,
        availableSlots,
        selectedDate,
        selectedTime,
        selectedSlotEnd,
        selectDate,
        selectTime,

        // Пагинация дат
        hasMoreDates,
        loadMoreDates,
        loadingMoreDates,

        // Клиент
        clientName,
        clientPhone,
        clientAddress,
        comment,
        setClientName,
        setClientPhone,
        setClientAddress,
        setComment,

        // Away
        travelBefore,
        travelAfter,
        durationExtra,
        setTravelBefore,
        setTravelAfter,
        setDurationExtra,

        // Действия
        reset,
        save,

        // Флаги
        isAway,
        isEdit,
        isClient,
    };
}