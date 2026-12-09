// ============================================================
// API для страницы «Расписание»
// ============================================================

import { request } from '../utils/api';

// Регулярное расписание
export function loadSchedules(mode = 'home') {
    return request(`/api/schedules/?mode=${mode}`, { method: 'GET' });
}

export function addSchedule(data) {
    return request('/api/schedule/add/', {
        method: 'POST',
        body: JSON.stringify(data), // data уже должен содержать mode
    });
}

export function editSchedule(id, data) {
    return request(`/api/schedule/${id}/edit/`, {
        method: 'POST',
        body: JSON.stringify(data),
    });
}

export function deleteSchedule(id, mode = 'home') {
    return request(`/api/schedule/${id}/delete/`, { 
        method: 'POST',
        body: JSON.stringify({ mode })
    });
}

// Дополнительные дни
export function loadUpcomingExtraDays(mode = 'home') {
    return request(`/api/extra-days/upcoming/?mode=${mode}`, { method: 'GET' });
}

export function loadPastExtraDays(page = 1, limit = 10, mode = 'home') {
    return request(`/api/extra-days/past/?page=${page}&limit=${limit}&mode=${mode}`, { method: 'GET' });
}

export function addExtraDay(data) {
    return request('/api/extra-days/add/', {
        method: 'POST',
        body: JSON.stringify(data),
    });
}

export function deleteExtraDay(id, mode = 'home') {
    return request(`/api/extra-days/${id}/delete/`, { 
        method: 'POST',
        body: JSON.stringify({ mode })
    });
}

export function getExtraDay(id, mode = 'home') {
    return request(`/api/extra-days/${id}/get/?mode=${mode}`, { method: 'GET' });
}

// Выходные
export function loadDaysOff(mode = 'home') {
    return request(`/api/days-off/list/?mode=${mode}`, { method: 'GET' });
}

export function addDayOff(data) {
    return request('/api/days-off/add/', {
        method: 'POST',
        body: JSON.stringify(data),
    });
}

export function deleteDayOff(id, mode = 'home') {
    return request(`/api/days-off/${id}/delete/`, { 
        method: 'POST',
        body: JSON.stringify({ mode })
    });
}


export function updateAwayTravel(data) {
    return request('/api/away-travel/update/', {
        method: 'POST',
        body: JSON.stringify(data),
    });
}

export function updateGeneralSettings(data) {
    return request('/api/settings/general/', {
        method: 'POST',
        body: JSON.stringify(data),
    });
}


// ---------- ОТПУСКА ----------

export function loadVacations() {
    return request('/api/vacations/list/', { method: 'GET' });
}

export function addVacation(data) {
    return request('/api/vacations/add/', {
        method: 'POST',
        body: JSON.stringify(data),
    });
}

export function checkVacationConflicts(data) {
    return request('/api/vacations/check-conflicts/', {
        method: 'POST',
        body: JSON.stringify(data),
    });
}

export function deleteVacation(id) {
    return request(`/api/vacations/${id}/delete/`, { method: 'POST' });
}
