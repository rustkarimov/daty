import React, { useState, useEffect } from 'react';
import useModal from '../../hooks/useModal';
import { getService, addService, editService } from '../../api/services';
import styles from './ServiceModal.module.css';
import useBodyLock from '../../hooks/useBodyLock';

export default function ServiceModal({
    mode = 'add',
    serviceId = null,
    initialCategoryId = null,
    categories = [],
    isAwayEnabled = false, // <--- Новый проп
    onClose,
    onSaved,
}) {
    useBodyLock();
    const [loading, setLoading] = useState(mode === 'edit');
    const [saving, setSaving] = useState(false);
    const { showAlert } = useModal();

    // Поля формы
    const [formCategoryId, setFormCategoryId] = useState(
        initialCategoryId ? String(initialCategoryId) : ''
    );
    const [formName, setFormName] = useState('');
    const [formDescription, setFormDescription] = useState('');
    const [formHours, setFormHours] = useState('');
    const [formMinutes, setFormMinutes] = useState('');
    const [formPrice, setFormPrice] = useState('');
    const [formIsActive, setFormIsActive] = useState(true);
    const [formIsAwayAvailable, setFormIsAwayAvailable] = useState(true); // <--- Новый стейт

    // ---------- Загрузка услуги при редактировании ----------
    useEffect(() => {
        if (mode !== 'edit' || !serviceId) return;

        setLoading(true);
        getService(serviceId)
            .then(response => {
                if (!response.success) {
                    showAlert(response.error || 'Ошибка загрузки услуги', 'error');
                    onClose();
                    return;
                }
                const service = response.data;
                setFormCategoryId(service.category_id || '');
                setFormName(service.name || '');
                setFormDescription(service.description || '');
                const dur = parseInt(service.duration, 10) || 0;
                setFormHours(Math.floor(dur / 60));
                setFormMinutes(dur % 60);
                setFormPrice(service.price || '');
                setFormIsActive(service.is_active !== false);
                setFormIsAwayAvailable(service.is_away_available !== false); // <--- Загрузка
                setLoading(false);
            })
            .catch(error => {
                console.error('Ошибка:', error);
                showAlert('Ошибка соединения', 'error');
                onClose();
            });
    }, [mode, serviceId, showAlert, onClose]);

    function handleBackdropClick(e) {
        if (e.target === e.currentTarget) onClose();
    }

    // ---------- Сохранение ----------
    async function handleSave(e) {
        e.preventDefault();

        const name = formName.trim();
        const h = parseInt(formHours, 10) || 0;
        const m = parseInt(formMinutes, 10) || 0;
        const duration = h * 60 + m;
        const price = parseFloat(formPrice);

        if (!name) {
            showAlert('Введите название услуги', 'warning');
            return;
        }
        if (!duration || duration < 5) {
            showAlert('Длительность должна быть не меньше 5 минут', 'warning');
            return;
        }
        if (isNaN(price) || price < 0) {
            showAlert('Введите корректную цену', 'warning');
            return;
        }

        setSaving(true);
        try {
            const payload = {
                name,
                description: formDescription.trim(),
                duration,
                price,
                is_active: formIsActive,
                is_away_available: isAwayEnabled ? formIsAwayAvailable : true, // <--- Сохранение
                category_id: formCategoryId || null,
            };

            const data = mode === 'edit'
                ? await editService(serviceId, payload)
                : await addService(payload);

            if (data.success) {
                onSaved();
                onClose();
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

    const titleIcon = mode === 'edit' ? 'fa-edit' : 'fa-plus';
    const titleText = mode === 'edit' ? 'Редактировать услугу' : 'Добавить услугу';

    return (
        <div className={styles.backdrop} onClick={handleBackdropClick}>
            <div className={styles.modal} onClick={e => e.stopPropagation()}>
                <div className={styles.header}>
                    <h5 className={styles.title}>
                        <i className={`fas ${titleIcon}`} />
                        {titleText}
                    </h5>
                    <button type="button" className={styles.closeBtn} onClick={onClose} aria-label="Закрыть">✕</button>
                </div>

                <div className={styles.body}>
                    {loading ? (
                        <div className={styles.loading}>
                            <div className="spinner-border" style={{ color: 'var(--primary)' }} />
                        </div>
                    ) : (
                        <form id="service-form" onSubmit={handleSave}>
                            {/* Категория */}
                            <div className={styles.formField}>
                                <label className={styles.formLabel}>Категория</label>
                                <select
                                    className={styles.formSelect}
                                    value={formCategoryId}
                                    onChange={e => setFormCategoryId(e.target.value)}
                                >
                                    <option value="">— Без категории —</option>
                                    {categories.map(cat => (
                                        <option key={cat.id} value={cat.id}>
                                            {cat.name}
                                        </option>
                                    ))}
                                </select>
                            </div>

                            {/* Название */}
                            <div className={styles.formField}>
                                <label className={styles.formLabel}>
                                    Название услуги <span className={styles.required}>*</span>
                                </label>
                                <input
                                    type="text"
                                    className={styles.formInput}
                                    value={formName}
                                    onChange={e => setFormName(e.target.value)}
                                    placeholder=""
                                    autoFocus
                                />
                            </div>

                            {/* Описание */}
                            <div className={styles.formField}>
                                <label className={styles.formLabel}>Описание</label>
                                <textarea
                                    className={styles.formTextarea}
                                    value={formDescription}
                                    onChange={e => setFormDescription(e.target.value)}
                                    rows="3"
                                    placeholder="Необязательно"
                                />
                            </div>

                            {/* Длительность + Цена */}
                            <div className={styles.row}>
                                <div className={styles.formField}>
                                    <label className={styles.formLabel}>
                                        Длительность <span className={styles.required}>*</span>
                                    </label>
                                    <div className={styles.durationRow}>
                                        <div className={styles.durationField}>
                                            <input
                                                type="number"
                                                className={styles.formInput}
                                                value={formHours}
                                                onChange={e => setFormHours(e.target.value)}
                                                min="0"
                                                max="23"
                                                step="1"
                                                placeholder="0"
                                            />
                                            <span className={styles.durationUnit}>ч</span>
                                        </div>
                                        <div className={styles.durationField}>
                                            <input
                                                type="number"
                                                className={styles.formInput}
                                                value={formMinutes}
                                                onChange={e => setFormMinutes(e.target.value)}
                                                min="0"
                                                max="59"
                                                step="5"
                                                placeholder="0"
                                            />
                                            <span className={styles.durationUnit}>мин</span>
                                        </div>
                                    </div>
                                </div>
                                <div className={styles.formField}>
                                    <label className={styles.formLabel}>
                                        Цена (₽) <span className={styles.required}>*</span>
                                    </label>
                                    <input
                                        type="number"
                                        className={styles.formInput}
                                        value={formPrice}
                                        onChange={e => setFormPrice(e.target.value)}
                                        min="0"
                                        step="50"
                                        placeholder="1500"
                                    />
                                </div>
                            </div>

                            {/* Чекбоксы */}
                            <div className={styles.checkboxesRow}>
                                <div className={styles.checkboxField}>
                                    <input
                                        type="checkbox"
                                        id="service-active"
                                        className={styles.checkboxInput}
                                        checked={formIsActive}
                                        onChange={e => setFormIsActive(e.target.checked)}
                                    />
                                    <div className={styles.checkboxLabelGroup}>
                                        <label htmlFor="service-active" className={styles.checkboxLabel}>
                                            Активна
                                        </label>
                                        <span className={styles.checkboxHint}>
                                            Видна клиентам
                                        </span>
                                    </div>
                                </div>

                                {/* Показываем, только если включен выездной режим */}
                                {isAwayEnabled && (
                                    <div className={styles.checkboxField}>
                                        <input
                                            type="checkbox"
                                            id="service-away"
                                            className={styles.checkboxInput}
                                            checked={formIsAwayAvailable}
                                            onChange={e => setFormIsAwayAvailable(e.target.checked)}
                                        />
                                        <div className={styles.checkboxLabelGroup}>
                                            <label htmlFor="service-away" className={styles.checkboxLabel}>
                                                Доступна для выезда
                                            </label>
                                            <span className={styles.checkboxHint}>
                                                Можно сделать у клиента
                                            </span>
                                        </div>
                                    </div>
                                )}
                            </div>
                        </form>
                    )}
                </div>

                <div className={styles.footer}>
                    <button type="button" className={styles.btnSecondary} onClick={onClose} disabled={saving}>
                        Отмена
                    </button>
                    <button type="submit" form="service-form" className={styles.btnPrimary} disabled={saving || loading}>
                        {saving ? (
                            <><i className="fas fa-spinner fa-spin" /> Сохранение...</>
                        ) : (
                            'Сохранить'
                        )}
                    </button>
                </div>
            </div>
        </div>
    );
}