import React, { useState, useEffect, useCallback } from 'react';
import useModal from '../../hooks/useModal';
import BlacklistModal from './BlacklistModal';
import PastBookingModal from './PastBookingModal';
import { loadPastBookings } from '../../api/clients';
import styles from './PastBookingsSection.module.css';

export default function PastBookingsSection() {
    const [open, setOpen] = useState(false);
    const [bookings, setBookings] = useState([]);
    const [total, setTotal] = useState(0);
    const [page, setPage] = useState(1);
    const [hasMore, setHasMore] = useState(false);
    const [loading, setLoading] = useState(false);
    const [loadingMore, setLoadingMore] = useState(false);
    const [modalBooking, setModalBooking] = useState(null);

    const { showAlert } = useModal();

    const reload = useCallback(() => {
        setLoading(true);
        loadPastBookings(1, 10)
            .then(data => {
                setBookings(data.bookings || []);
                setTotal(data.total || 0);
                setHasMore(!!data.has_more);
                setPage(1);
                setLoading(false);
            })
            .catch(error => {
                console.error('Ошибка загрузки прошедших записей:', error);
                setLoading(false);
            });
    }, []);

    useEffect(() => {
        if (open && bookings.length === 0) {
            reload();
        }
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [open]);

    function loadMore() {
        const nextPage = page + 1;
        setLoadingMore(true);
        loadPastBookings(nextPage, 10)
            .then(data => {
                setBookings(prev => [...prev, ...(data.bookings || [])]);
                setHasMore(!!data.has_more);
                setPage(nextPage);
                setLoadingMore(false);
            })
            .catch(error => {
                console.error('Ошибка догрузки:', error);
                setLoadingMore(false);
            });
    }

    function handleBookingSaved(updated) {
        setBookings(prev => prev.map(b =>
            b.id === updated.id
                ? { ...b, client_name: updated.client_name, master_comment: updated.master_comment }
                : b
        ));
        setModalBooking(null);
    }

    return (
        <div className={styles.card}>
            <div className={styles.cardHeader} onClick={() => setOpen(!open)}>
                <h5 className={styles.cardTitle}>
                    <i className="fas fa-history" />
                    Прошедшие записи
                </h5>
                <i className={`fas fa-chevron-${open ? 'up' : 'down'} ${styles.chevron}`} />
            </div>

            {open && (
                <div className={styles.cardBody}>
                    {loading ? (
                        <div className={styles.loading}>
                            <div className="spinner-border" style={{ color: 'var(--primary)' }} />
                        </div>
                    ) : bookings.length === 0 ? (
                        <div className={styles.emptyState}>Прошедших записей нет</div>
                    ) : (
                        <>
                            {/* Десктоп: таблица */}
                            <div className={styles.tableWrapper}>
                                <table className={styles.table}>
                                    <thead>
                                        <tr>
                                            <th>Дата</th>
                                            <th>Время</th>
                                            <th>Телефон</th>
                                            <th>Имя</th>
                                            <th>Действия</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {bookings.map(b => (
                                            <tr key={b.id}>
                                                <td>{b.date}</td>
                                                <td>{b.time}</td>
                                                <td>{b.phone}</td>
                                                <td>{b.client_name}</td>
                                                <td>
                                                    <button
                                                        type="button"
                                                        className={styles.iconBtn}
                                                        onClick={() => setModalBooking(b)}
                                                        title="Редактировать"
                                                    >
                                                        <i className="fas fa-pen" />
                                                    </button>
                                                </td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>

                            {/* Мобильный: строки */}
                                                       
                            <div className={styles.mobileList}>
                                {bookings.map(b => (
                                    <div
                                        key={b.id}
                                        className={styles.mobileCard}
                                        onClick={() => setModalBooking(b)}
                                    >
                                        <span className={styles.mobileDate}>{b.date}</span>
                                        <span className={styles.mobileName}>{b.client_name}</span>
                                        <span className={styles.mobilePhone}>{b.phone}</span>
                                        <button
                                            type="button"
                                            className={styles.iconBtn}
                                            onClick={(e) => { e.stopPropagation(); setModalBooking(b); }}
                                            title="Редактировать"
                                        >
                                            <i className="fas fa-pen" />
                                        </button>
                                    </div>
                                ))}
                            </div>

                            {hasMore && (
                                <div className={styles.loadMoreWrapper}>
                                    <button
                                        type="button"
                                        className={styles.btnOutline}
                                        onClick={loadMore}
                                        disabled={loadingMore}
                                    >
                                        {loadingMore ? (
                                            <>
                                                <i className="fas fa-spinner fa-spin" />
                                                Загрузка...
                                            </>
                                        ) : (
                                            <>
                                                <i className="fas fa-chevron-down" />
                                                Загрузить ещё
                                            </>
                                        )}
                                    </button>
                                </div>
                            )}
                        </>
                    )}
                </div>
            )}

            {modalBooking && (
                <PastBookingModal
                    booking={modalBooking}
                    onClose={() => setModalBooking(null)}
                    onSaved={handleBookingSaved}
                />
            )}
        </div>
    );
}