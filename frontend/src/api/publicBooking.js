// API для клиента (публичные запросы к мастеру)
import { request, getJson } from '../utils/api';

export async function loadMasterCategories(identifier) {
    return getJson(`/api/master/${identifier}/categories/`);
}

export async function loadAvailableDates(identifier, totalDuration, page = 1, limit = 30, isAway = null) {
    let url = `/api/${identifier}/dates/?total_duration=${totalDuration}&page=${page}&limit=${limit}`;
    if (isAway !== null) {
        url += `&is_away=${isAway ? 1 : 0}`;
    }
    return getJson(url);
}

export async function loadAvailableSlots(identifier, totalDuration, date, isAway = null) {
    let url = `/api/${identifier}/slots/?total_duration=${totalDuration}&date=${date}`;
    if (isAway !== null) {
        url += `&is_away=${isAway ? 1 : 0}`;
    }
    return getJson(url);
}

export async function createBookings(identifier, data) {
    return request(`/api/${identifier}/book-multiple/`, {
        method: 'POST',
        body: JSON.stringify(data),
    });
}

export async function createSingleBooking(identifier, data) {
    return request(`/api/${identifier}/book/`, {
        method: 'POST',
        body: JSON.stringify(data),
    });
}