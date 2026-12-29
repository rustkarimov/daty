import React, { useState, useEffect } from 'react';
import { loadAvailableSlots } from '../../api/publicBooking';
import styles from './TimesStep.module.css';

export default function TimesStep({
    identifier,
    selectedServices,
    selectedDate,
    selectedTime,
    onChange,
    onModeChange,
}) {
    const [slots, setSlots] = useState([]);
    const [loading, setLoading] = useState(true);
    const [fullDuration, setFullDuration] = useState(0);

    const totalDuration = selectedServices.reduce((sum, s) => sum + s.duration, 0);
    const selectedStart = selectedTime?.start || selectedTime;
    const isAwayRequired = selectedServices.some(s => s.is_away_available);

    useEffect(() => {
        if (!selectedDate) return;
        setLoading(true);
        loadAvailableSlots(identifier, totalDuration, selectedDate, isAwayRequired)
            .then(data => {
                setSlots(data.slots || []);
                setFullDuration(data.full_duration || totalDuration);
                setLoading(false);
                if (onModeChange) {
                    onModeChange(data.mode === 'away');
                }
            })
            .catch(error => {
                console.error('Ошибка загрузки слотов:', error);
                setLoading(false);
            });
    }, [identifier, totalDuration, selectedDate, isAwayRequired, onModeChange]);

    function handleSelect(slot) {
        if (onChange) onChange({ start: slot.start, end: slot.end || '' });
    }

    return (
        <div className="card mb-4">
            <div className="card-header bg-white">
                <h5 className="mb-0">
                    Шаг 3: Выберите время
                </h5>
            </div>
            <div className="card-body">
                {loading ? (
                    <div className="text-center py-3">
                        <div className="spinner-border" style={{ color: 'var(--primary)' }} />
                    </div>
                ) : slots.length === 0 ? (
                    <p className="text-muted text-center">Нет свободного времени в этот день</p>
                ) : (
                    <>
                        <div className="row">
                            {slots.map(slot => (
                                <div key={slot.start} className="col-6 col-md-3 mb-3">
                                    <div
                                        className={`${styles.slotCard} ${selectedStart === slot.start ? styles.selected : ''}`}
                                        onClick={() => handleSelect(slot)}
                                    >
                                        {slot.start}{slot.end && slot.end !== slot.start ? `—${slot.end}` : ''}
                                    </div>
                                </div>
                            ))}
                        </div>
                    </>
                )}
            </div>
        </div>
    );
}