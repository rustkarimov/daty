import React, { useState } from 'react';
import useModal from '../../hooks/useModal';
import useBodyLock from '../../hooks/useBodyLock';
import { updateBlacklistClient, removeFromBlacklist } from '../../api/clients';
import styles from './BlacklistEditModal.module.css';

export default function BlacklistEditModal({ client, onClose, onSaved, onRemoved }) {
    useBodyLock();
    const { showAlert, showConfirm } = useModal();

    const [reason, setReason] = useState(client.reason || '');
    const [saving, setSaving] = useState(false);

    const isDirty = reason.trim() !== (client.reason || '').trim();

    function handleBackdropClick(e) {
        if (e.target === e.currentTarget) onClose();
    }

    async function handleSave() {
        if (!isDirty) return;
        setSaving(true);
        try {
            const data = await updateBlacklistClient(client.id, {
                reason: reason.trim(),
            });
            if (data.success) {
                onSaved({
                    id: client.id,
                    name: data.data.name,
                    phone: data.data.phone,
                    reason: data.data.reason,
                    created_at: data.data.created_at,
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

    async function handleRemove() {
        const ok = await showConfirm(
            `Удалить клиента "${client.name}" из чёрного списка?`,
            { type: 'danger' }
        );
        if (!ok) return;

        try {
            const data = await removeFromBlacklist(client.id);
            if (data.success) {
                onRemoved();
                onClose();
            } else {
                showAlert(data.error || 'Ошибка удаления', 'error');
            }
        } catch (error) {
            console.error('Ошибка:', error);
            showAlert('Ошибка соединения', 'error');
        }
    }

    return (
        <div className={styles.backdrop} onClick={handleBackdropClick}>
            <div className={styles.modal} onClick={e => e.stopPropagation()}>
                <div className={styles.header}>
                    <h5 className={styles.title}>
                        <i className="fas fa-pen" />
                        Редактировать запись в ЧС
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
                    <div className={styles.infoBlock}>
                        <div className={styles.infoRow}>
                            <span className={styles.infoLabel}>Имя</span>
                            <span className={styles.infoValue}>{client.name}</span>
                        </div>
                        <div className={styles.infoRow}>
                            <span className={styles.infoLabel}>Телефон</span>
                            <span className={styles.infoValue}>{client.phone}</span>
                        </div>
                        <div className={styles.infoRow}>
                            <span className={styles.infoLabel}>Дата добавления</span>
                            <span className={styles.infoValue}>{client.created_at}</span>
                        </div>
                    </div>

                    <div className={styles.formField}>
                        <label className={styles.formLabel}>Причина блокировки</label>
                        <textarea
                            className={styles.formTextarea}
                            rows="3"
                            value={reason}
                            onChange={e => setReason(e.target.value)}
                            placeholder="Например: Не пришёл на запись"
                        />
                    </div>
                </div>

                <div className={styles.footer}>
                    <button
                        type="button"
                        className={styles.btnDangerOutline}
                        onClick={handleRemove}
                        disabled={saving}
                    >
                        <i className="fas fa-trash" />
                        Удалить из ЧС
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
    );
}