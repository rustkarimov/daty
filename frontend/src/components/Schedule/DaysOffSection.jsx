// frontend/src/components/Schedule/DaysOffSection.jsx
import React from 'react';
import DaysOffList from './DaysOffList';
import VacationList from './VacationList';
import styles from './SchedulePage.module.css';

export default function DaysOffSection({
    daysOff,
    vacations,
    loading,
    loadingVacations,
    onDataChanged,
    onDataChangedVacations,
    currentMode,
}) {
    return (
        <div>
            <DaysOffList
                daysOff={daysOff}
                loading={loading}
                onDataChanged={onDataChanged}
                currentMode={currentMode}
            />

            <div style={{ marginTop: 24 }}>
                <div style={{
                    fontSize: '0.85rem',
                    fontWeight: 600,
                    color: 'var(--gray-700)',
                    marginBottom: 12,
                }}>
                    <i className="fas fa-plane me-1" style={{ color: 'var(--primary)' }} />
                    Отпуска
                </div>
                <VacationList
                    vacations={vacations}
                    loading={loadingVacations}
                    onDataChanged={onDataChangedVacations}
                />
            </div>
        </div>
    );
}