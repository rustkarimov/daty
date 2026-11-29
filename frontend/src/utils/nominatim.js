// Простейший debounce, чтобы не спамить запросами
let timeoutId = null;

export function searchAddress(query, callback) {
    if (timeoutId) clearTimeout(timeoutId);
    
    // Nominatim требует минимум 3 символа и паузу между запросами
    if (query.length < 3) {
        callback([]);
        return;
    }

    timeoutId = setTimeout(async () => {
        try {
            // Запрос к открытому API Nominatim
            const response = await fetch(
                `https://nominatim.openstreetmap.org/search?format=json&q=${encodeURIComponent(query)}&addressdetails=1&limit=5&accept-language=ru`,
                {
                    headers: {
                        // Обязательно представиться, иначе могут забанить
                        'User-Agent': 'DatyApp/1.0 (contact@daty.pro)' 
                    }
                }
            );
            const data = await response.json();
            callback(data);
        } catch (error) {
            console.error('Ошибка поиска адреса:', error);
            callback([]);
        }
    }, 500); // Ждем 500мс после последнего нажатия клавиши
}