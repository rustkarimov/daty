import React, { useState, useRef } from 'react';
import ServicesStep from './ServicesStep';
import DatesStep from './DatesStep';
import TimesStep from './TimesStep';
import ClientFormStep from './ClientFormStep';
import ConfirmationStep from './ConfirmationStep';
import ClientAuthModal from './ClientAuthModal';
import styles from './MasterPage.module.css';
import BookingSummary from '../Dashboard/Calendar/BookingSummary';

export default function MasterPage({
    identifier,
    masterMode,
    masterAddress,
    travelTime,
}) {
    const [selectedServices, setSelectedServices] = useState([]);
    const [selectedDate, setSelectedDate] = useState(null);
    const [selectedTime, setSelectedTime] = useState(null);  // { start, end }
    const [confirmedBooking, setConfirmedBooking] = useState(null);
    const [authModalOpen, setAuthModalOpen] = useState(false);

    const [isAwayDay, setIsAwayDay] = useState(false);

    // Рефы для автоскролла
    const timesRef = useRef(null);
    const summaryRef = useRef(null);

    const isAway = masterMode === 'away';

    function handleReset() {
        setSelectedServices([]);
        setSelectedDate(null);
        setSelectedTime(null);
        setConfirmedBooking(null);
        setIsAwayDay(false);
    }

    function handleServicesChange(services) {
        setSelectedServices(services);
        setSelectedDate(null);
        setSelectedTime(null);
    }

    function handleDateChange(d) {
        setSelectedDate(d);
        setSelectedTime(null);

        // Скролл к блоку времени (с задержкой, чтобы React успел отрендерить)
        setTimeout(() => {
            if (timesRef.current) {
                const y = timesRef.current.getBoundingClientRect().top + window.pageYOffset - 80;
                window.scrollTo({ top: y, behavior: 'smooth' });
            }
        }, 300);
    }

    function handleTimeChange(t) {
        // t = { start, end }
        setSelectedTime(t);

        // Скролл к сводке (с задержкой, чтобы React успел отрендерить)
        setTimeout(() => {
            if (summaryRef.current) {
                const y = summaryRef.current.getBoundingClientRect().top + window.pageYOffset - 80;
                window.scrollTo({ top: y, behavior: 'smooth' });
            }
        }, 300);
    }

    function handleBookingSuccess(result) {
        setConfirmedBooking(result);
    }

    const showDates = selectedServices.length > 0;
    const showTimes = showDates && selectedDate !== null;
    const showForm = showTimes && selectedTime !== null;

    return (
        <div className={styles.page}>
            <div className={styles.headerActions}>
                <button
                    type="button"
                    className="btn btn-outline-pink"
                    onClick={() => setAuthModalOpen(true)}
                >
                    Изменить мои записи
                </button>
            </div>

            {!confirmedBooking && (
                <>
                    <ServicesStep
                        identifier={identifier}
                        selectedServices={selectedServices}
                        onChange={handleServicesChange}
                    />

                    {showDates && (
                        <DatesStep
                            identifier={identifier}
                            selectedServices={selectedServices}
                            selectedDate={selectedDate}
                            onChange={handleDateChange}
                        />
                    )}

                    {showTimes && (
                        <div ref={timesRef}>
                            <TimesStep
                                identifier={identifier}
                                selectedServices={selectedServices}
                                selectedDate={selectedDate}
                                selectedTime={selectedTime}
                                onChange={handleTimeChange}
                                onModeChange={setIsAwayDay}
                            />
                        </div>
                    )}

                    {showForm && (
                        <div ref={summaryRef}>
                            <div className="card mb-4">
                                <div className="card-body">
                                    <BookingSummary
                                        services={selectedServices}
                                        date={selectedDate}
                                        time={selectedTime?.start}
                                        slotEnd={selectedTime?.end}
                                        totalDuration={selectedServices.reduce((s, x) => s + x.duration, 0)}
                                        totalPrice={selectedServices.reduce((s, x) => s + x.price, 0)}
                                    />
                                </div>
                            </div>
                        </div>
                    )}

                    {showForm && (
                        <ClientFormStep
                            identifier={identifier}
                            selectedServices={selectedServices}
                            selectedDate={selectedDate}
                            selectedTime={selectedTime}
                            isAway={isAwayDay}
                            onSuccess={handleBookingSuccess}
                        />
                    )}
                </>
            )}

            {confirmedBooking && (
                <ConfirmationStep
                    result={confirmedBooking}
                    isAway={confirmedBooking.is_away}
                    selectedServices={selectedServices}
                    selectedDate={selectedDate}
                    selectedTime={selectedTime}
                    clientAddress={confirmedBooking.clientAddress}
                    onReset={handleReset}
                />
            )}

            {authModalOpen && (
                <ClientAuthModal
                    identifier={identifier}
                    onClose={() => setAuthModalOpen(false)}
                />
            )}
        </div>
    );
}