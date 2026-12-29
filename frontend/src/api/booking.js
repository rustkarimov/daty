// API-функции для работы с записями

import { request, getJson } from '../utils/api';

export async function loadMasterCategories(masterSlug) {
    return getJson(`/api/master/${masterSlug}/categories/`);
}

export async function loadAvailableDates(masterSlug, totalDuration, page = 1, limit = 15, isAway = null) {
    let url = `/api/${masterSlug}/dates/?total_duration=${totalDuration}&page=${page}&limit=${limit}`;
    if (isAway !== null) {
        url += `&is_away=${isAway ? 1 : 0}`;
    }
    return getJson(url);
}

export async function loadAvailableSlots(masterSlug, totalDuration, date, isAway = null) {
    let url = `/api/${masterSlug}/slots/?total_duration=${totalDuration}&date=${date}`;
    if (isAway !== null) {
        url += `&is_away=${isAway ? 1 : 0}`;
    }
    return getJson(url);
}

export async function createMultipleBookings(masterSlug, data) {
    return request(`/api/${masterSlug}/book-multiple/`, {
        method: 'POST',
        body: JSON.stringify(data),
    });
}