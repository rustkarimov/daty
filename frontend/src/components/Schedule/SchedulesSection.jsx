// frontend/src/components/Schedule/SchedulesSection.jsx
import React from 'react';
import SchedulesList from './SchedulesList';
import styles from './SchedulePage.module.css';

export default function SchedulesSection({
    schedules,
    loading,
    onEdit,
    onDataChanged,
    isAwayEnabled,
}) {
    return (
        <div>
            <SchedulesList
                schedules={schedules}
                loading={loading}
                onEdit={onEdit}
                onDataChanged={onDataChanged}
                isAwayEnabled={isAwayEnabled}
            />
        </div>
    );
}