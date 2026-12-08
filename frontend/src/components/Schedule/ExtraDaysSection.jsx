import React from 'react';
import ExtraDaysList from './ExtraDaysList';
import styles from './SchedulePage.module.css';

export default function ExtraDaysSection({
    futureDays,
    pastDays,
    pastDaysHasMore,
    loading,
    onLoadMorePast,
    onDataChanged,
    onEditDay,
}) {
    return (
        <div>
            <ExtraDaysList
                futureDays={futureDays}
                pastDays={pastDays}
                pastDaysHasMore={pastDaysHasMore}
                loading={loading}
                onLoadMorePast={onLoadMorePast}
                onDataChanged={onDataChanged}
                onEditDay={onEditDay}
            />
        </div>
    );
}