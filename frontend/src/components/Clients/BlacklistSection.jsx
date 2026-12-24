import React, { useState } from 'react';
import useModal from '../../hooks/useModal';
import { removeFromBlacklist } from '../../api/clients';
import BlacklistEditModal from './BlacklistEditModal';
import styles from './BlacklistSection.module.css';

export default function BlacklistSection({
    blacklist,
    loading,
    onAddClick,
    onDataChanged,
    onClientsChanged,
}) {
    const { showAlert, showConfirm } = useModal();
    const [editClient, setEditClient] = useState(null);

    async function handleRemove(client) {
        const ok = await showConfirm(
            `Удалить клиента "${client.name}" из чёрного списка?`,
            { type: 'danger' }
        );
        if (!ok) return;

        try {
            const data = await removeFromBlacklist(client.id);
            if (data.success) {
                onDataChanged();
                if (onClientsChanged) onClientsChanged();
            } else {
                showAlert(data.error || 'Ошибка удаления', 'error');
            }
        } catch (error) {
            console.error('Ошибка:', error);
            showAlert('Ошибка соединения', 'error');
        }
    }

    function handleEditSaved(updated) {
        setEditClient(null);
        onDataChanged();
    }

    function handleEditRemoved() {
        setEditClient(null);
        onDataChanged();
        if (onClientsChanged) onClientsChanged();
    }

    return (
        <div className={styles.card}>
            <div className={styles.cardHeader}>
                <h5 className={styles.cardTitle}>Чёрный список</h5>
            </div>

            <div className={styles.cardBody}>
                {loading ? (
                    <div className={styles.loading}>
                        <div className="spinner-border" style={{ color: 'var(--primary)' }} />
                    </div>
                ) : blacklist.length === 0 ? (
                    <div className={styles.emptyState}>Чёрный список пуст</div>
                ) : (
                    <>
                        {/* ДЕСКТОП: таблица */}
                        <div className={styles.tableWrapper}>
                            <table className={styles.table}>
                                <thead>
                                    <tr>
                                        <th>Имя</th>
                                        <th>Телефон</th>
                                        <th>Причина</th>
                                        <th>Дата добавления</th>
                                        <th>Действия</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {blacklist.map(client => (
                                        <tr key={client.id}>
                                            <td>{client.name}</td>
                                            <td>{client.phone}</td>
                                            <td>{client.reason || '—'}</td>
                                            <td>{client.created_at}</td>
                                            <td>
                                                <div className={styles.actionIcons}>
                                                    <button
                                                        type="button"
                                                        className={styles.iconBtn}
                                                        onClick={() => setEditClient(client)}
                                                        title="Редактировать"
                                                    >
                                                        <i className="fas fa-pen" />
                                                    </button>
                                                    <button
                                                        type="button"
                                                        className={`${styles.iconBtn} ${styles.iconBtnDanger}`}
                                                        onClick={() => handleRemove(client)}
                                                        title="Удалить из чёрного списка"
                                                    >
                                                        <i className="fas fa-trash" />
                                                    </button>
                                                </div>
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>

                        {/* МОБИЛЬНЫЙ: строки */}
                        <div className={styles.mobileList}>
                            {blacklist.map(client => (
                                <div key={client.id} className={styles.mobileCard}>
                                    <span className={styles.mobileName}>{client.name}</span>
                                    <span className={styles.mobilePhone}>{client.phone}</span>
                                    <div className={styles.mobileActions}>
                                        <button
                                            type="button"
                                            className={styles.iconBtn}
                                            onClick={() => setEditClient(client)}
                                            title="Редактировать"
                                        >
                                            <i className="fas fa-pen" />
                                        </button>
                                        <button
                                            type="button"
                                            className={`${styles.iconBtn} ${styles.iconBtnDanger}`}
                                            onClick={() => handleRemove(client)}
                                            title="Удалить"
                                        >
                                            <i className="fas fa-trash" />
                                        </button>
                                    </div>
                                </div>
                            ))}
                        </div>
                    </>
                )}

                <div className={styles.addButtonWrapper}>
                    <button
                        type="button"
                        className={styles.btnAddBottom}
                        onClick={onAddClick}
                    >
                        <i className="fas fa-plus" />
                        Добавить
                    </button>
                </div>
            </div>

            {editClient && (
                <BlacklistEditModal
                    client={editClient}
                    onClose={() => setEditClient(null)}
                    onSaved={handleEditSaved}
                    onRemoved={handleEditRemoved}
                />
            )}
        </div>
    );
}