import React, { useState, useEffect } from 'react';
import useModal from '../../hooks/useModal';
import useBodyLock from '../../hooks/useBodyLock';
import BlacklistModal from './BlacklistModal';
import { updatePastBooking } from '../../api/clients';
import styles from './PastBookingModal.module.css';

export default function PastBookingModal({ booking, onClose, onSaved }) {
    useBodyLock();
    const { showAlert } = useModal();

    const [clientName, setClientName] = useState(booking.client_name || '');
    const [masterComment, setMasterComment] = useState(booking.master_comment || '');
    const [saving, setSaving] = useState(false);
    const [blacklistModal, setBlacklistModal] = useState(null);

    // Кнопка "Сохранить" активна, только если поля изменились
    const isDirty =
        clientName.trim() !== (booking.client_name || '').trim() ||
        masterComment.trim() !== (booking.master_comment || '').trim();

    function handleBackdropClick(e) {
        if (e.target === e.currentTarget) onClose();
    }

    async function handleSave() {
        if (!isDirty) return;
        const nameTrimmed = clientName.trim();
        if (!nameTrimmed) {
            showAlert('Имя не может быть пустым', 'warning');
            return;
        }

        setSaving(true);
        try {
            const data = await updatePastBooking(booking.id, {
                client_name: nameTrimmed,
                master_comment: masterComment.trim(),
            });
            if (data.success) {
                onSaved({
                    id: booking.id,
                    client_name: data.data.client_name,
                    master_comment: data.data.master_comment,
                });
            } else {
                showAlert(data.error || 'Ошибка сохранения', 'error');
            }
        } catch (error) {
            console.error('Ошибка:', error);
            showAlert('Ошибка соединения', 'error');
        } finally {
            setSaving(false);
        }
    }

    return (
        <>
            <div className={styles.backdrop} onClick={handleBackdropClick}>
                <div className={styles.modal} onClick={e => e.stopPropagation()}>
                    <div className={styles.header}>
                        <h5 className={styles.title}>
                            <i className="fas fa-pen" />
                            Запись от {booking.date}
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
                        {/* Дата, время, телефон, услуга — только отображение */}
                        <div className={styles.infoBlock}>
                            <div className={styles.infoRow}>
                                <span className={styles.infoLabel}>Дата</span>
                                <span className={styles.infoValue}>{booking.date}</span>
                            </div>
                            <div className={styles.infoRow}>
                                <span className={styles.infoLabel}>Время</span>
                                <span className={styles.infoValue}>{booking.time}</span>
                            </div>
                            <div className={styles.infoRow}>
                                <span className={styles.infoLabel}>Телефон</span>
                                <span className={styles.infoValue}>{booking.phone}</span>
                            </div>
                            <div className={styles.infoRow}>
                                <span className={styles.infoLabel}>Услуга</span>
                                <span className={styles.infoValue}>{booking.service_name}</span>
                            </div>
                        </div>

                        {/* Имя — редактируемое */}
                        <div className={styles.formField}>
                            <label className={styles.formLabel}>Имя клиента</label>
                            <input
                                type="text"
                                className={styles.formInput}
                                value={clientName}
                                onChange={e => setClientName(e.target.value)}
                            />
                        </div>

                        {/* Комментарий мастера — редактируемый */}
                        <div className={styles.formField}>
                            <label className={styles.formLabel}>Комментарий мастера</label>
                            <textarea
                                className={styles.formTextarea}
                                rows="3"
                                value={masterComment}
                                onChange={e => setMasterComment(e.target.value)}
                                placeholder="Заметка о записи (не видна клиенту)"
                            />
                        </div>
                    </div>

                    <div className={styles.footer}>
                        <button
                            type="button"
                            className={styles.btnDangerOutline}
                            onClick={() => setBlacklistModal(true)}
                        >
                            <i className="fas fa-ban" />
                            В ЧС
                        </button>
                        <div className={styles.footerRight}>
                            <button
                                type="button"
                                className={styles.btnSecondary}
                                onClick={onClose}
                                disabled={saving}
                            >
                                Отмена
                            </button>
                            <button
                                type="button"
                                className={styles.btnPrimary}
                                onClick={handleSave}
                                disabled={saving || !isDirty}
                            >
                                {saving ? 'Сохранение...' : 'Сохранить'}
                            </button>
                        </div>
                    </div>
                </div>
            </div>

            {blacklistModal && (
                <BlacklistModal
                    onClose={() => setBlacklistModal(false)}
                    onSaved={() => {
                        setBlacklistModal(false);
                        // Запись остаётся в списке прошедших (история)
                    }}
                    initialName={booking.client_name || ''}
                    initialPhone={booking.phone_raw || ''}
                />
            )}
        </>
    );
}