export function formatDuration(minutes) {
    const m = parseInt(minutes, 10) || 0;
    if (m <= 0) return '0мин';
    const h = Math.floor(m / 60);
    const rest = m % 60;
    if (h > 0 && rest > 0) return `${h}ч ${rest}мин`;
    if (h > 0) return `${h}ч`;
    return `${rest}мин`;
}