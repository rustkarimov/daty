// frontend/src/components/Schedule/SchedulePage.jsx
import React, { useState, useEffect, useCallback } from 'react';
import ScheduleModal from './ScheduleModal';
import ExtraDayModal from './ExtraDayModal';
import DayOffModal from './DayOffModal';
import GeneralSettingsSection from './GeneralSettingsSection';
import AwaySettingsSection from './AwaySettingsSection';
import SchedulesSection from './SchedulesSection';
import ExtraDaysSection from './ExtraDaysSection';
import DaysOffSection from './DaysOffSection';
import useModal from '../../hooks/useModal';
import {
    loadSchedules,
    loadUpcomingExtraDays,
    loadPastExtraDays,
    loadDaysOff,
    loadVacations,
} from '../../api/schedule';
import styles from './SchedulePage.module.css';

// ============================================================
// ОБНОВЛЕННЫЙ КОМПОНЕНТ СВОРАЧИВАЕМОЙ СЕКЦИИ
// ============================================================
function CollapsibleSection({ title, children, defaultOpen = false, onAdd, isDimmed = false }) {
    const [isOpen, setIsOpen] = useState(defaultOpen);

    return (
        <div className={styles.card} style={{ padding: 0, overflow: 'hidden', marginBottom: '16px' }}>
            <div 
                style={{ 
                    display: 'flex', 
                    alignItems: 'center', 
                    padding: '16px 20px', 
                    minHeight: '60px',
                    cursor: 'pointer',
                    borderBottom: isOpen ? '1px solid var(--gray-200)' : 'none',
                }}
                onClick={() => setIsOpen(!isOpen)}
            >
                <i 
                    className={`fas fa-chevron-right ${isOpen ? 'fa-rotate-90' : ''}`} 
                    style={{ 
                        marginRight: '12px', 
                        fontSize: '0.9rem', 
                        color: isDimmed ? 'var(--gray-300)' : 'var(--gray-500)', 
                        transition: 'transform 0.2s' 
                    }}
                />
                <div style={{ 
                    fontWeight: 700, 
                    fontSize: '1.1rem', 
                    color: isDimmed ? 'var(--gray-400)' : '#1a1a2e', 
                    flex: 1,
                    transition: 'color 0.2s'
                }}>
                    {title}
                </div>
                {onAdd && (
                    <button
                        type="button"
                        onClick={(e) => { e.stopPropagation(); onAdd(); }}
                        style={{
                            width: 28,
                            height: 28,
                            borderRadius: '50%',
                            border: 'none',
                            background: isOpen ? 'var(--primary)' : 'transparent',
                            color: isOpen ? 'white' : 'transparent',
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'center',
                            cursor: isOpen ? 'pointer' : 'default',
                            fontSize: '0.8rem',
                            transition: 'all 0.2s',
                        }}
                        title="Добавить"
                    >
                        <i className="fas fa-plus" />
                    </button>
                )}
            </div>

            {isOpen && (
                <div style={{ padding: '20px' }}>
                    {children}
                </div>
            )}
        </div>
    );
}

// ============================================================
// ОСНОВНОЙ КОМПОНЕНТ
// ============================================================
export default function SchedulePage({
    masterMode = 'home',
    initialAwayTravelBefore = 30,
    initialAwayTravelAfter = 0,
    initialArrivalWindow = 30,
    initialMinLeadTime = 0,
    initialHomeBuffer = 0,
    initialPendingReminderEnabled = false,
    initialPendingReminderHours = 4,
}) {
    const [schedules, setSchedules] = useState([]);
    const [futureExtraDays, setFutureExtraDays] = useState([]);
    const [pastExtraDays, setPastExtraDays] = useState([]);
    const [pastDaysHasMore, setPastDaysHasMore] = useState(false);
    const [pastDaysPage, setPastDaysPage] = useState(1);
    const [daysOff, setDaysOff] = useState([]);
    const [vacations, setVacations] = useState([]);

    const [loadingSchedules, setLoadingSchedules] = useState(true);
    const [loadingExtra, setLoadingExtra] = useState(true);
    const [loadingDaysOff, setLoadingDaysOff] = useState(true);
    const [loadingVacations, setLoadingVacations] = useState(true);

    const [scheduleModal, setScheduleModal] = useState(null);
    const [extraDayModal, setExtraDayModal] = useState(null);
    const [dayOffModal, setDayOffModal] = useState(false);

    const [isAwayEnabled, setIsAwayEnabled] = useState(masterMode === 'away');

    const { showAlert } = useModal();
    const isAway = masterMode === 'away';

    // Загрузка расписаний (дома + выезд)
    const reloadSchedules = useCallback(() => {
        setLoadingSchedules(true);
        loadSchedules() // Без параметров mode, бэкенд сам отдаст всё
            .then(data => {
                setSchedules(data.schedules || []);
                setLoadingSchedules(false);
            })
            .catch(error => {
                console.error('Ошибка загрузки расписаний:', error);
                setLoadingSchedules(false);
                showAlert('Не удалось загрузить расписания', 'error');
            });
    }, [showAlert]);

    // Загрузка доп. дней (дома + выезд)
    const reloadExtraDays = useCallback(() => {
        setLoadingExtra(true);
        Promise.all([
            loadUpcomingExtraDays('home'), 
            loadUpcomingExtraDays('away'),
            loadPastExtraDays(1, 10, 'home'),
            loadPastExtraDays(1, 10, 'away')
        ])
            .then(([homeUp, awayUp, homePast, awayPast]) => {
                const homeFuture = (homeUp.future_days || []).map(d => ({ ...d, is_away_day: false }));
                const awayFuture = (awayUp.future_days || []).map(d => ({ ...d, is_away_day: true }));
                const homePastDays = (homePast.past_days || []).map(d => ({ ...d, is_away_day: false }));
                const awayPastDays = (awayPast.past_days || []).map(d => ({ ...d, is_away_day: true }));

                setFutureExtraDays([...homeFuture, ...awayFuture].sort((a, b) => new Date(a.date) - new Date(b.date)));
                setPastExtraDays([...homePastDays, ...awayPastDays].sort((a, b) => new Date(b.date) - new Date(a.date)));
                setPastDaysHasMore(homePast.has_more || awayPast.has_more);
                setPastDaysPage(1);
                setLoadingExtra(false);
            })
            .catch(error => {
                console.error('Ошибка загрузки доп. дней:', error);
                setLoadingExtra(false);
            });
    }, []);

    // Загрузка выходных (дома + выезд)
    const reloadDaysOff = useCallback(() => {
        setLoadingDaysOff(true);
        Promise.all([loadDaysOff('home'), loadDaysOff('away')])
            .then(([homeData, awayData]) => {
                const homeDays = (homeData.days_off || []).map(d => ({ ...d, is_away_day: false }));
                const awayDays = (awayData.days_off || []).map(d => ({ ...d, is_away_day: true }));
                setDaysOff([...homeDays, ...awayDays].sort((a, b) => new Date(a.date) - new Date(b.date)));
                setLoadingDaysOff(false);
            })
            .catch(error => {
                console.error('Ошибка загрузки выходных:', error);
                setLoadingDaysOff(false);
            });
    }, []);

    const reloadVacations = useCallback(() => {
        setLoadingVacations(true);
        loadVacations()
            .then(data => {
                setVacations(data.vacations || []);
                setLoadingVacations(false);
            })
            .catch(error => {
                console.error('Ошибка загрузки отпусков:', error);
                setLoadingVacations(false);
            });
    }, []);

    useEffect(() => {
        reloadSchedules();
        reloadExtraDays();
        reloadDaysOff();
        reloadVacations();
    }, [reloadSchedules, reloadExtraDays, reloadDaysOff, reloadVacations]);

    function loadMorePastDays() {
        const nextPage = pastDaysPage + 1;
        Promise.all([
            loadPastExtraDays(nextPage, 10, 'home'),
            loadPastExtraDays(nextPage, 10, 'away')
        ])
            .then(([homePast, awayPast]) => {
                const homePastDays = (homePast.past_days || []).map(d => ({ ...d, is_away_day: false }));
                const awayPastDays = (awayPast.past_days || []).map(d => ({ ...d, is_away_day: true }));
                setPastExtraDays(prev => [...prev, ...homePastDays, ...awayPastDays].sort((a, b) => new Date(b.date) - new Date(a.date)));
                setPastDaysHasMore(homePast.has_more || awayPast.has_more);
                setPastDaysPage(nextPage);
            })
            .catch(error => {
                console.error('Ошибка догрузки прошедших дней:', error);
            });
    }

    return (
        <div className={styles.page}>
            <div className={styles.pageHeader}>
                <h2>Расписание</h2>
            </div>

            {/* 1. Общие настройки */}
            <CollapsibleSection title="Общие настройки" defaultOpen={false}>
                <GeneralSettingsSection
                    isAway={isAway}
                    initialMinLeadTime={initialMinLeadTime}
                    initialHomeBuffer={initialHomeBuffer}
                    onSaved={() => {}}
                />
            </CollapsibleSection>

            {/* 2. Выездной режим */}
            <CollapsibleSection 
                title="Выездной режим" 
                defaultOpen={false}
                isDimmed={!isAwayEnabled}
            >
                <AwaySettingsSection
                    isAway={isAway}
                    initialAwayTravelBefore={initialAwayTravelBefore}
                    initialAwayTravelAfter={initialAwayTravelAfter}
                    initialArrivalWindow={initialArrivalWindow}
                    initialPendingReminderEnabled={initialPendingReminderEnabled}
                    initialPendingReminderHours={initialPendingReminderHours}
                    onModeChange={setIsAwayEnabled}
                    onSaved={() => window.location.reload()}
                />
            </CollapsibleSection>

            {/* 3. Регулярная работа */}
            <CollapsibleSection 
                title="Регулярная работа" 
                defaultOpen={false}
                onAdd={() => setScheduleModal({ mode: 'add' })}
            >
                <SchedulesSection
                    schedules={schedules}
                    loading={loadingSchedules}
                    onEdit={(schedule) => setScheduleModal({ mode: 'edit', schedule })}
                    onDelete={reloadSchedules}
                    onDataChanged={reloadSchedules}
                    isAwayEnabled={isAwayEnabled}
                />
            </CollapsibleSection>

            {/* 4. Дополнительно работаю */}
            <CollapsibleSection 
                title="Дополнительно работаю" 
                defaultOpen={false}
                onAdd={() => setExtraDayModal({ mode: 'add' })}
            >
                <ExtraDaysSection
                    futureDays={futureExtraDays}
                    pastDays={pastExtraDays}
                    pastDaysHasMore={pastDaysHasMore}
                    loading={loadingExtra}
                    onLoadMorePast={loadMorePastDays}
                    onDataChanged={reloadExtraDays}
                    onEditDay={(id, isAwayDay) => setExtraDayModal({ mode: 'edit', id, isAwayDay })}
                />
            </CollapsibleSection>

            {/* 5. Выходные и отпуска */}
            <CollapsibleSection 
                title="Выходные и отпуска" 
                defaultOpen={false}
                onAdd={() => setDayOffModal(true)}
            >
                <DaysOffSection
                    daysOff={daysOff}
                    vacations={vacations}
                    loading={loadingDaysOff}
                    loadingVacations={loadingVacations}
                    onDataChanged={reloadDaysOff}
                    onDataChangedVacations={reloadVacations}
                />
            </CollapsibleSection>

            {/* Модалки */}
            {scheduleModal && (
                <ScheduleModal
                    mode={scheduleModal.mode}
                    schedule={scheduleModal.schedule}
                    isAwayEnabled={isAwayEnabled}
                    onClose={() => setScheduleModal(null)}
                    onSaved={reloadSchedules}
                />
            )}

            {extraDayModal && (
                <ExtraDayModal
                    mode={extraDayModal.mode}
                    extraDayId={extraDayModal.id}
                    isAwayDay={extraDayModal.isAwayDay}
                    schedules={schedules}
                    isAwayEnabled={isAwayEnabled}
                    onClose={() => setExtraDayModal(null)}
                    onSaved={reloadExtraDays}
                />
            )}

            {dayOffModal && (
                <DayOffModal
                    onClose={() => setDayOffModal(false)}
                    onSaved={() => {
                        reloadDaysOff();
                        reloadVacations();
                    }}
                />
            )}
        </div>
    );
}