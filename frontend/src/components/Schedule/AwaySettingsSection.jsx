import React, { useState } from 'react';
import useModal from '../../hooks/useModal';
import { updateGeneralSettings } from '../../api/schedule';
import styles from './SchedulePage.module.css';

export default function AwaySettingsSection({
    isAway,
    initialAwayTravelBefore = 0,
    initialAwayTravelAfter = 0,
    initialArrivalWindow = 30,
    initialPendingReminderEnabled = false,
    initialPendingReminderHours = 4,
    onModeChange,
    onSaved = null,
}) {
    const [awayTravelBefore, setAwayTravelBefore] = useState(initialAwayTravelBefore);
    const [awayTravelAfter, setAwayTravelAfter] = useState(initialAwayTravelAfter);
    const [arrivalWindow, setArrivalWindow] = useState(initialArrivalWindow);
    const [pendingReminderEnabled, setPendingReminderEnabled] = useState(initialPendingReminderEnabled);
    const [pendingReminderHours, setPendingReminderHours] = useState(initialPendingReminderHours);
    
    const [usesAway, setUsesAway] = useState(isAway);
    const [saving, setSaving] = useState(false);

    const { showAlert } = useModal();

    function handleToggleAway(e) {
        const val = e.target.checked;
        setUsesAway(val);
        if (onModeChange) onModeChange(val);
    }

    async function handleSave() {
        setSaving(true);
        try {
            const data = await updateGeneralSettings({
                pending_reminder_enabled: pendingReminderEnabled,
                pending_reminder_hours: parseInt(pendingReminderHours) || 4,
                uses_away_mode: usesAway,
                away_travel_time_before_default: usesAway ? (parseInt(awayTravelBefore) || 0) : 0,
                away_travel_time_after_default: usesAway ? (parseInt(awayTravelAfter) || 0) : 0,
                arrival_window_minutes: usesAway ? (parseInt(arrivalWindow) || 0) : 0,
            });

            if (!data.success) {
                showAlert(data.error || 'Ошибка сохранения', 'error');
                setSaving(false);
                return;
            }

            if (usesAway !== isAway) {
                window.location.reload();
            } else {
                showAlert('Настройки сохранены', 'success');
                if (onSaved) onSaved();
            }
            
        } catch (error) {
            console.error('Ошибка:', error);
            showAlert('Ошибка соединения', 'error');
        } finally {
            setSaving(false);
        }
    }

    return (
        <div>
            {/* 1. Главный тумблер (всегда активен) */}
            <div style={{
                background: usesAway ? '#f0f9ff' : '#f9fafb',
                border: `1px solid ${usesAway ? '#bae6fd' : '#e5e7eb'}`,
                borderRadius: '12px',
                padding: '16px',
                marginBottom: '24px',
                transition: 'all 0.2s'
            }}>
                <label style={{ display: 'flex', alignItems: 'center', cursor: 'pointer', margin: 0 }}>
                    <input
                        type="checkbox"
                        checked={usesAway}
                        onChange={handleToggleAway}
                        style={{ width: '20px', height: '20px', marginRight: '12px', cursor: 'pointer' }}
                    />
                    <div>
                        <div style={{ fontWeight: 600, color: '#1a1a2e', fontSize: '1rem' }}>
                            Использую выездной режим
                        </div>
                        <div style={{ fontSize: '0.85rem', color: '#6b7280' }}>
                            Включите, если выезжаете к клиентам.
                        </div>
                    </div>
                </label>
            </div>

            {/* 2. Заблокированная часть с настройками (без кнопки) */}
            <div style={{ 
                opacity: usesAway ? 1 : 0.4, 
                pointerEvents: usesAway ? 'auto' : 'none',
                transition: 'opacity 0.2s'
            }}>
                <div className={styles.travelTimeBlock}>
                    <div className={styles.travelTimeRow}>
                        <div className={styles.travelTimeField}>
                            <label className={styles.travelTimeLabel}>
                                <i className="fas fa-car me-1" />
                                Время на дорогу до клиента (мин)
                            </label>
                            <input
                                type="number"
                                className={styles.travelTimeInput}
                                min="0"
                                step="5"
                                value={awayTravelBefore}
                                onChange={e => setAwayTravelBefore(e.target.value)}
                                placeholder="0"
                            />
                        </div>
                    </div>

                    <div className={styles.travelTimeRow}>
                        <div className={styles.travelTimeField}>
                            <label className={styles.travelTimeLabel}>
                                <i className="fas fa-undo me-1" />
                                Время на дорогу после клиента (мин)
                            </label>
                            <input
                                type="number"
                                className={styles.travelTimeInput}
                                min="0"
                                step="5"
                                value={awayTravelAfter}
                                onChange={e => setAwayTravelAfter(e.target.value)}
                                placeholder="0"
                            />
                        </div>
                    </div>

                    <div className={styles.travelTimeRow}>
                        <div className={styles.travelTimeField}>
                            <label className={styles.travelTimeLabel}>
                                <i className="fas fa-clock me-1" />
                                Интервал прибытия (мин)
                            </label>
                            <select
                                className={styles.travelTimeSelect}
                                value={arrivalWindow}
                                onChange={e => setArrivalWindow(e.target.value)}
                            >
                                <option value="0">0 (точное время)</option>
                                <option value="15">15 минут</option>
                                <option value="30">30 минут</option>
                                <option value="45">45 минут</option>
                                <option value="60">60 минут</option>
                                <option value="100">100 минут</option>
                                <option value="120">120 минут</option>
                            </select>
                        </div>
                    </div>

                    <div className={styles.travelTimeRow}>
                        <div className={styles.travelTimeField}>
                            <label className={styles.travelTimeLabel}>
                                <i className="fas fa-bell me-1" />
                                Напоминать о неподтверждённых заявках
                            </label>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                                <input
                                    type="checkbox"
                                    checked={pendingReminderEnabled}
                                    onChange={e => setPendingReminderEnabled(e.target.checked)}
                                />
                                <span style={{ fontSize: '0.9rem', color: 'var(--gray-700)' }}>
                                    {pendingReminderEnabled ? 'Включено' : 'Отключено'}
                                </span>
                            </div>
                        </div>
                    </div>

                    {pendingReminderEnabled && (
                        <div className={styles.travelTimeRow}>
                            <div className={styles.travelTimeField}>
                                <label className={styles.travelTimeLabel}>
                                    Через сколько часов напоминать
                                </label>
                                <input
                                    type="number"
                                    className={styles.travelTimeInput}
                                    min="1"
                                    step="1"
                                    value={pendingReminderHours}
                                    onChange={e => setPendingReminderHours(e.target.value)}
                                    placeholder="4"
                                />
                            </div>
                        </div>
                    )}
                </div>
            </div>

            {/* 3. Кнопка сохранения ВНЕ заблокированного блока */}
            <div style={{ marginTop: '16px' }}>
                <button
                    type="button"
                    className={styles.btnPrimary}
                    onClick={handleSave}
                    disabled={saving}
                >
                    {saving ? (
                        <><i className="fas fa-spinner fa-spin" /> Сохранение...</>
                    ) : (
                        <><i className="fas fa-save" /> Сохранить настройки</>
                    )}
                </button>
            </div>
        </div>
    );
}