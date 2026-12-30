import React, { useState, useEffect } from 'react';
import BreaksEditor from './BreaksEditor';
import EditBookingModal from './EditBookingModal';
import AddBookingModal from './AddBookingModal';
import Timeline from './Timeline';
import useModal from '../../../hooks/useModal';
import { request } from '../../../utils/api';
import { loadDayStatus, loadBookingsByDate, makeDayOff, makeDayWorking, deleteBooking } from '../../../api/day';
import styles from './DayModal.module.css';
import useBodyLock from '../../../hooks/useBodyLock';

const MONTH_NAMES = [
    'января', 'февраля', 'марта', 'апреля', 'мая', 'июня',
    'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря'
];

const WEEKDAY_NAMES = [
    'воскресенье', 'понедельник', 'вторник', 'среда',
    'четверг', 'пятница', 'суббота'
];

export default function DayModal({ dateStr, masterSlug, masterMode = 'home', onClose, onDataChanged }) {
    useBodyLock();
    const [dayData, setDayData] = useState(null);
    const [bookings, setBookings] = useState([]);
    const [breaks, setBreaks] = useState([]);
    const [loading, setLoading] = useState(true);
    const [editingBookingId, setEditingBookingId] = useState(null);
    const [showAddBooking, setShowAddBooking] = useState(false);
    const [addBookingTime, setAddBookingTime] = useState(null);
    const [editingHours, setEditingHours] = useState(false);
    const [editHours, setEditHours] = useState({ start: '', end: '' });
    const { showAlert, showConfirm } = useModal();

    const dateObj = new Date(dateStr);
    const dateTitle = `${dateObj.getDate()} ${MONTH_NAMES[dateObj.getMonth()]} (${WEEKDAY_NAMES[dateObj.getDay()]})`;

    useEffect(() => {
        setLoading(true);
        Promise.all([loadDayStatus(dateStr), loadBookingsByDate(dateStr)])
            .then(([status, bookingsData]) => {
                setDayData(status);
                setBookings(bookingsData.bookings || []);
                setBreaks(status.breaks || []);
                setLoading(false);
            })
            .catch(error => {
                console.error('Ошибка загрузки дня:', error);
                setLoading(false);
            });
    }, [dateStr]);

    function handleBackdropClick(e) {
        if (e.target === e.currentTarget) onClose();
    }

    async function handleMakeDayOff() {
        const ok = await showConfirm('Сделать этот день выходным?');
        if (!ok) return;
        makeDayOff(dateStr)
            .then(data => {
                if (data.success) {
                    if (onDataChanged) onDataChanged('День сделан выходным');
                    onClose();
                } else {
                    showAlert(data.error || 'Ошибка', 'error');
                }
            })
            .catch(error => {
                console.error('Ошибка:', error);
                showAlert('Ошибка соединения', 'error');
            });
    }

    async function handleMakeDayWorking() {
        const ok = await showConfirm('Сделать этот день рабочим? Будут установлены часы 09:00-18:00.');
        if (!ok) return;
        makeDayWorking(dateStr)
            .then(data => {
                if (data.success) {
                    if (onDataChanged) onDataChanged('День сделан рабочим');
                    onClose();
                } else {
                    showAlert(data.error || 'Ошибка', 'error');
                }
            })
            .catch(error => {
                console.error('Ошибка:', error);
                showAlert('Ошибка соединения', 'error');
            });
    }

    async function saveBreaks(newBreaks) {
        const workStart = dayData?.extra_start || dayData?.schedule_start || '09:00';
        const workEnd = dayData?.extra_end || dayData?.schedule_end || '18:00';

        try {
            const data = await request('/api/extra-days/add/', {
                method: 'POST',
                body: JSON.stringify({
                    date: dateStr,
                    start_time: workStart,
                    end_time: workEnd,
                    breaks: newBreaks.filter(b => b.start && b.end),
                    is_away_day: dayData?.is_away_day || false,
                }),
            });
            if (!data.success) {
                showAlert(data.error || 'Ошибка сохранения', 'error');
            } else {
                setBreaks(newBreaks.filter(b => b.start && b.end));
                if (onDataChanged) onDataChanged();
            }
        } catch (error) {
            console.error('Ошибка:', error);
            showAlert('Ошибка соединения', 'error');
        }
    }

    async function handleDeleteBooking(bookingId, clientName, time) {
        const ok = await showConfirm(
            `Удалить запись клиента "${clientName}" на ${time}?`,
            { type: 'danger' }
        );
        if (!ok) return;

        try {
            const data = await deleteBooking(bookingId);
            if (data.success) {
                const bookingsData = await loadBookingsByDate(dateStr);
                setBookings(bookingsData.bookings || []);
                if (onDataChanged) onDataChanged('Запись удалена');
            } else {
                showAlert(data.error || 'Ошибка удаления', 'error');
            }
        } catch (error) {
            console.error('Ошибка:', error);
            showAlert('Ошибка соединения', 'error');
        }
    }

    function handleEditBooking(bookingId) {
        setEditingBookingId(bookingId);
    }

    function handleCloseEditModal() {
        setEditingBookingId(null);
    }

    async function handleSavedEdit() {
        try {
            // Просто обновляем данные внутри модалки, НЕ вызываем onDataChanged
            const bookingsData = await loadBookingsByDate(dateStr);
            setBookings(bookingsData.bookings || []);
        } catch (error) {
            console.error('Ошибка перезагрузки записей:', error);
        }
    }

    async function handleUpdateBooking(bookingId, payload) {
        try {
            const booking = bookings.find(b => b.id === bookingId);
            if (!booking) return;

            const data = await request(`/api/booking/${bookingId}/update/`, {
                method: 'POST',
                body: JSON.stringify({
                    service_id: booking.service_id,
                    client_name: booking.client_name,
                    client_phone: booking.phone_raw || booking.phone,
                    date: dateStr,
                    time: booking.time,
                    comment: booking.comment || '',
                    status: booking.status,
                    client_address: booking.client_address || '',
                    travel_time_before: booking.travel_before,
                    travel_time_after: booking.travel_after,
                    duration_extra_minutes: booking.duration_extra_minutes,
                    ...payload,
                }),
            });

            if (data.success) {
                // НЕ вызываем loadBookingsByDate и НЕ вызываем onDataChanged, 
                // чтобы не было перерендера и закрытия модалки.
                // Просто молча сохраняем в БД.
                // (Если нужно обновить дашборд сзади, это произойдет при закрытии модалки)
            } else {
                showAlert(data.error || 'Ошибка обновления', 'error');
            }
        } catch (error) {
            console.error('Ошибка:', error);
            showAlert('Ошибка соединения', 'error');
        }
    }

    function handleOpenAddBooking(time) {
        setAddBookingTime(time || null);
        setShowAddBooking(true);
    }

    function handleCloseAddBooking() {
        setShowAddBooking(false);
        setAddBookingTime(null);
    }

    async function handleBookingCreated() {
        try {
            const bookingsData = await loadBookingsByDate(dateStr);
            setBookings(bookingsData.bookings || []);
            if (onDataChanged) onDataChanged();
        } catch (error) {
            console.error('Ошибка перезагрузки записей:', error);
        }
    }

    function startEditingHours() {
        const start = dayData?.extra_start || dayData?.schedule_start || '09:00';
        const end = dayData?.extra_end || dayData?.schedule_end || '18:00';
        setEditHours({ start, end });
        setEditingHours(true);
    }

    function cancelEditingHours() {
        setEditingHours(false);
    }

    async function saveHours() {
        if (!editHours.start || !editHours.end) {
            showAlert('Заполните начало и конец работы', 'warning');
            return;
        }
        if (editHours.start >= editHours.end) {
            showAlert('Начало не может быть позже окончания', 'warning');
            return;
        }

        try {
            const data = await request('/api/extra-days/add/', {
                method: 'POST',
                body: JSON.stringify({
                    date: dateStr,
                    start_time: editHours.start,
                    end_time: editHours.end,
                    breaks: breaks.filter(b => b.start && b.end),
                    is_away_day: dayData?.is_away_day || false,
                }),
            });
            if (!data.success) {
                showAlert(data.error || 'Ошибка сохранения', 'error');
            } else {
                setEditingHours(false);
                const status = await loadDayStatus(dateStr);
                setDayData(status);
                setBreaks(status.breaks || []);
                if (onDataChanged) onDataChanged();
            }
        } catch (error) {
            console.error('Ошибка:', error);
            showAlert('Ошибка соединения', 'error');
        }
    }

    const isVacation = dayData?.is_vacation || false;
    const isDayOff = dayData?.is_day_off
        || isVacation
        || !(dayData?.has_schedule || dayData?.is_extra);

    return (
        <>
            <div className={styles.backdrop} onClick={handleBackdropClick}>
                <div className={styles.modal} onClick={e => e.stopPropagation()}>
                    <div className={styles.header}>
                        <h5 className={styles.title}>
                            <i className="far fa-calendar-alt" style={{ color: 'var(--primary)' }} />
                            {dateTitle}
                        </h5>
                        <button
                            type="button"
                            className={styles.closeBtn}
                            onClick={onClose}
                            aria-label="Закрыть"
                        >
                            ✕
                        </button>
                    </div>

                    <div className={styles.body}>
                        {loading ? (
                            <div className={styles.loading}>
                                <div className="spinner-border" style={{ color: '#4053d3' }} />
                            </div>
                        ) : (
                            <>
                                {/* Инфо о дне: часы работы / выходной / отпуск */}
                                <div className={styles.dayInfo}>
                                    {dayData?.is_vacation ? (
                                        <div className={styles.dayInfoOff} style={{ color: '#1e40af' }}>
                                            <i className="fas fa-plane" />
                                            Отпуск
                                        </div>
                                    ) : isDayOff ? (
                                        <div className={styles.dayInfoOff}>
                                            <i className="fas fa-bed" />
                                            Выходной день
                                        </div>
                                    ) : (
                                        <div className={styles.dayInfoWork}>
                                            <div className={styles.dayInfoLabel}>
                                                <strong>Работаю:</strong>
                                            </div>
                                            <div className={styles.dayInfoValue}>
                                                {editingHours ? (
                                                    <>
                                                        <input
                                                            type="time"
                                                            className={styles.hoursInput}
                                                            value={editHours.start}
                                                            onChange={e => setEditHours({ ...editHours, start: e.target.value })}
                                                        />
                                                        <span className={styles.hoursSeparator}>—</span>
                                                        <input
                                                            type="time"
                                                            className={styles.hoursInput}
                                                            value={editHours.end}
                                                            onChange={e => setEditHours({ ...editHours, end: e.target.value })}
                                                        />
                                                        <button type="button" className={`${styles.iconBtn} ${styles.iconBtnSuccess}`} onClick={saveHours} title="Сохранить">
                                                            <i className="fas fa-check" />
                                                        </button>
                                                        <button type="button" className={`${styles.iconBtn} ${styles.iconBtnSecondary}`} onClick={cancelEditingHours} title="Отмена">
                                                            <i className="fas fa-times" />
                                                        </button>
                                                    </>
                                                ) : (
                                                    <>
                                                        {dayData?.extra_start || dayData?.schedule_start} -{' '}
                                                        {dayData?.extra_end || dayData?.schedule_end}
                                                        <button type="button" className={styles.iconBtn} onClick={startEditingHours}>
                                                            <i className="fas fa-edit" />
                                                        </button>
                                                    </>
                                                )}
                                            </div>
                                        </div>
                                    )}
                                </div>

                                {!isDayOff && !isVacation && (
                                    <div className={styles.breaksBlock}>
                                        <BreaksEditor
                                            breaks={breaks}
                                            onChange={saveBreaks}
                                            minTime={dayData?.extra_start || dayData?.schedule_start}
                                            maxTime={dayData?.extra_end || dayData?.schedule_end}
                                        />
                                    </div>
                                )}

                                <div className={styles.actions}>
                                    {isVacation ? (
                                        <div className={styles.dayInfoOff} style={{ color: '#1e40af' }}>
                                            <i className="fas fa-plane" />
                                            В отпуске — действия недоступны
                                        </div>
                                    ) : isDayOff ? (
                                        <button type="button" className={styles.btnSuccess} onClick={handleMakeDayWorking}>
                                            <i className="fas fa-calendar-check" />
                                            Сделать рабочим днём
                                        </button>
                                    ) : (
                                        <>
                                            <button type="button" className={styles.btnSoftBlue} onClick={handleMakeDayOff}>
                                                <i className="fas fa-calendar-times" />
                                                Сделать выходным
                                            </button>
                                            <button type="button" className={styles.btnPink} onClick={() => handleOpenAddBooking(null)}>
                                                Добавить запись
                                            </button>
                                        </>
                                    )}
                                </div>

                                <hr className={styles.divider} />

                                {/* Заголовок графика */}
                                <h6 className={styles.bookingsTitle}>
                                    <i className="fas fa-stream" />
                                    График дня
                                </h6>

                                {/* Timeline */}

                                {isVacation && (
                                    <p className={styles.emptyState}>
                                        Отпуск. Записи на этот день недоступны.
                                    </p>
                                )}

                                {!isDayOff && !isVacation && (
                                    <Timeline
                                        dateStr={dateStr}
                                        dayData={dayData}
                                        bookings={bookings}
                                        onEditBooking={handleEditBooking}
                                        onEmptyClick={(time) => handleOpenAddBooking(time)}
                                        onUpdateBooking={handleUpdateBooking}
                                        showAlert={showAlert}
                                    />
                                )}

                                {!isDayOff && !isVacation && bookings.length === 0 && (
                                    <p className={styles.emptyState}>
                                        Есть {bookings.length} записей на этот день. Сделайте день рабочим, чтобы увидеть график.
                                    </p>
                                )}

                                {!isDayOff && bookings.length === 0 && (
                                    <p className={styles.emptyState}>
                                        Нет записей. Нажмите на свободное время в графике, чтобы добавить.
                                    </p>
                                )}
                            </>
                        )}
                    </div>

                    <div className={styles.footer}>
                        <button type="button" className={styles.btnSecondary} onClick={onClose}>
                            Закрыть
                        </button>
                    </div>
                </div>
            </div>

            {editingBookingId && (
                <EditBookingModal
                    bookingId={editingBookingId}
                    masterSlug={masterSlug}
                    onClose={handleCloseEditModal}
                    onSaved={handleSavedEdit}
                />
            )}

            {showAddBooking && (
                <AddBookingModal
                    masterSlug={masterSlug}
                    masterMode={masterMode}
                    defaultDate={dateStr}
                    defaultTime={addBookingTime}
                    onClose={handleCloseAddBooking}
                    onCreated={handleBookingCreated}
                    allowCreateAnother={false}
                />
            )}
        </>
    );
}