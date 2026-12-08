// frontend/src/components/Schedule/SchedulesSection.jsx
import React from 'react';
import SchedulesList from './SchedulesList';
import styles from './SchedulePage.module.css';

export default function SchedulesSection({
    schedules,
    loading,
    onEdit,
    onDelete,
    onDataChanged,
}) {
    return (
        <div>
            <SchedulesList
                schedules={schedules}
                loading={loading}
                onEdit={onEdit}
                onDelete={onDelete}
                onDataChanged={onDataChanged}
            />
        </div>
    );
}