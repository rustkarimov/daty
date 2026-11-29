import React, { useState, useRef, useEffect } from 'react';
import useModal from '../../hooks/useModal';
import { updateProfile, uploadAvatar } from '../../api/profile';
import styles from './ProfilePage.module.css';

// ============================================================
// Поиск адресов через OpenStreetMap (Nominatim)
// ============================================================
let timeoutId = null;

function searchAddress(query, callback) {
    if (timeoutId) clearTimeout(timeoutId);
    
    if (query.length < 3) {
        callback([]);
        return;
    }

    timeoutId = setTimeout(async () => {
        try {
            const response = await fetch(
                `https://nominatim.openstreetmap.org/search?format=json&q=${encodeURIComponent(query)}&addressdetails=1&limit=5&accept-language=ru`,
                {
                    headers: { 'User-Agent': 'DatyApp/1.0 (contact@daty.pro)' }
                }
            );
            const data = await response.json();
            
            const formattedData = data.map(item => {
                const a = item.address || {};
                const parts = [
                    a.state || a.region,
                    a.city || a.town || a.village,
                    a.road,
                    a.house_number ? `д. ${a.house_number}` : null
                ].filter(Boolean);

                return {
                    display_name: parts.join(', '),
                    full_name: item.display_name,
                };
            });

            callback(formattedData);
        } catch (error) {
            console.error('Ошибка поиска адреса:', error);
            callback([]);
        }
    }, 500); // 500мс для быстрого отклика
}
// ============================================================

export default function ProfilePage({ initialData, masterId }) {
    const [firstName, setFirstName] = useState(initialData.first_name || '');
    const [lastName, setLastName] = useState(initialData.last_name || '');
    const [login, setLogin] = useState(initialData.login || '');
    const [address, setAddress] = useState(initialData.address || '');
    const [bio, setBio] = useState(initialData.bio || '');
    
    const [showPhoneOnPublic, setShowPhoneOnPublic] = useState(initialData.show_phone_on_public || false);

    // Стейты для подсказок адреса
    const [suggestions, setSuggestions] = useState([]);
    const [showSuggestions, setShowSuggestions] = useState(false);
    const [activeSuggestion, setActiveSuggestion] = useState(-1); // Для стрелок и Enter
    const [isSearching, setIsSearching] = useState(false);

    const [avatarUrl, setAvatarUrl] = useState(initialData.avatar_url || null);
    const [uploadingAvatar, setUploadingAvatar] = useState(false);
    const [saving, setSaving] = useState(false);

    const fileInputRef = useRef(null);
    const { showAlert } = useModal();

    const avatarPlaceholder = (firstName?.[0] || initialData.phone?.[0] || 'U').toUpperCase();

    // ---------- Аватар (без изменений) ----------
    function handleAvatarClick() {
        fileInputRef.current?.click();
    }

    async function handleAvatarChange(e) {
        const file = e.target.files?.[0];
        if (!file) return;

        if (!file.type.startsWith('image/')) {
            showAlert('Выберите изображение', 'warning');
            return;
        }

        setUploadingAvatar(true);
        try {
            const img = new Image();
            const objectUrl = URL.createObjectURL(file);
            await new Promise((resolve, reject) => {
                img.onload = resolve;
                img.onerror = reject;
                img.src = objectUrl;
            });

            const canvas = document.createElement('canvas');
            canvas.width = img.width;
            canvas.height = img.height;
            const ctx = canvas.getContext('2d');
            ctx.drawImage(img, 0, 0);
            URL.revokeObjectURL(objectUrl);

            const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', 0.9));
            const newFile = new File([blob], file.name, { type: 'image/jpeg' });

            const data = await uploadAvatar(newFile);
            if (data.success) {
                setAvatarUrl(`${data.avatar_url}?t=${Date.now()}`);
                showAlert('Аватар загружен!', 'success');
            } else {
                showAlert(data.error || 'Ошибка загрузки', 'error');
            }
        } catch (error) {
            console.error('Ошибка:', error);
            showAlert('Ошибка обработки изображения', 'error');
        } finally {
            setUploadingAvatar(false);
            e.target.value = '';
        }
    }

    // ---------- Адрес ----------

    function handleAddressInput(e) {
        const value = e.target.value;
        setAddress(value);
        setShowSuggestions(true);
        setActiveSuggestion(-1);
        
        if (value.length >= 3) {
            setIsSearching(true);
            searchAddress(value, (results) => {
                setSuggestions(results);
                setIsSearching(false);
            });
        } else {
            setSuggestions([]);
            setIsSearching(false);
        }
    }

    function handleSelectAddress(suggestion) {
        setAddress(suggestion.display_name);
        setShowSuggestions(false);
        setSuggestions([]);
        setActiveSuggestion(-1);
    }

    // Обработка клавиш (стрелки вверх/вниз, Enter, Escape)
    function handleKeyDown(e) {
        if (!showSuggestions) return;

        if (e.key === 'ArrowDown') {
            e.preventDefault();
            setActiveSuggestion(prev => Math.min(prev + 1, suggestions.length - 1));
        } else if (e.key === 'ArrowUp') {
            e.preventDefault();
            setActiveSuggestion(prev => Math.max(prev - 1, -1));
        } else if (e.key === 'Enter') {
            // Если есть выделенный элемент — выбираем его
            if (activeSuggestion >= 0 && suggestions[activeSuggestion]) {
                e.preventDefault();
                handleSelectAddress(suggestions[activeSuggestion]);
            }
            // Если ничего не выделено, разрешаем форме отправиться (сохранится то, что введено вручную)
        } else if (e.key === 'Escape') {
            setShowSuggestions(false);
        }
    }

    // ---------- Сохранение профиля ----------

    async function handleSubmit(e) {
        e.preventDefault();

        setSaving(true);
        try {
            const data = await updateProfile({
                first_name: firstName,
                last_name: lastName,
                login: login,
                address: address,
                bio: bio,
                show_phone_on_public: showPhoneOnPublic,
            });

            if (data.success) {
                showAlert('Профиль сохранён', 'success');
                if (data.master?.public_slug) {
                    document.title = `${firstName} ${lastName} - Профиль`;
                }
            } else {
                showAlert(data.error || 'Ошибка сохранения', 'error');
            }
        } catch (error) {
            console.error('Ошибка:', error);
            showAlert('Ошибка соединения', 'error');
        } finally {
            setSaving(false);
        }
    }

    // ---------- Ссылка ----------
    const publicSlug = login || `id${masterId}`;
    const publicUrl = `${window.location.origin}/${publicSlug}/`;

    return (
        <div className={styles.page}>
            <div className={styles.pageHeader}>
                <h2>Профиль</h2>
            </div>

            <div className={styles.card}>
                <div className={styles.cardBody}>
                    {/* Аватар */}
                    <div className={styles.avatarSection}>
                        <div className={styles.avatarPreview}>
                            {avatarUrl ? (
                                <img src={avatarUrl} alt="Аватар" className={styles.avatarImage} />
                            ) : (
                                <div className={styles.avatarPlaceholder}>{avatarPlaceholder}</div>
                            )}
                        </div>

                        <div className={styles.avatarUpload}>
                            <button
                                type="button"
                                className={styles.btnOutline}
                                onClick={handleAvatarClick}
                                disabled={uploadingAvatar}
                            >
                                <i className="fas fa-camera" />
                                {uploadingAvatar ? 'Загрузка...' : 'Загрузить фото'}
                            </button>
                            <input
                                ref={fileInputRef}
                                type="file"
                                accept="image/*"
                                onChange={handleAvatarChange}
                                style={{ display: 'none' }}
                            />
                            <small className={styles.hint}>Поддерживаются любые форматы</small>
                        </div>
                    </div>

                    {/* Форма */}
                    <form onSubmit={handleSubmit}>
                        <div className={styles.formField}>
                            <label className={styles.formLabel}>Телефон</label>
                            <input type="tel" className={styles.formInput} value={initialData.phone || ''} disabled />
                            <small className={styles.hint}>Телефон используется для входа и не может быть изменён</small>

                            <div className={styles.checkboxField}>
                                <input
                                    type="checkbox"
                                    id="show-phone-checkbox"
                                    className={styles.checkboxInput}
                                    checked={showPhoneOnPublic}
                                    onChange={(e) => setShowPhoneOnPublic(e.target.checked)}
                                />
                                <label htmlFor="show-phone-checkbox" className={styles.checkboxLabel}>
                                    Показывать номер телефона на твоей странице?
                                </label>
                            </div>
                        </div>

                        <div className={styles.row}>
                            <div className={styles.formField}>
                                <label className={styles.formLabel}>Имя</label>
                                <input type="text" className={styles.formInput} value={firstName} onChange={e => setFirstName(e.target.value)} />
                            </div>
                            <div className={styles.formField}>
                                <label className={styles.formLabel}>Фамилия</label>
                                <input type="text" className={styles.formInput} value={lastName} onChange={e => setLastName(e.target.value)} />
                            </div>
                        </div>

                        <div className={styles.formField}>
                            <label className={styles.formLabel}>Логин (для именной ссылки)</label>
                            <input
                                type="text"
                                className={styles.formInput}
                                value={login}
                                onChange={e => setLogin(e.target.value.toLowerCase())}
                            />
                            <div className={styles.linkBlock}>
                                <span className={styles.linkLabel}>Твоя ссылка:</span>{' '}
                                <span className={styles.linkText}>{publicUrl}</span>
                            </div>
                            <a href={publicUrl} target="_blank" rel="noopener noreferrer" className={styles.viewAsClient}>
                                <i className="fas fa-external-link-alt" />
                                Как страницу видят клиенты
                            </a>
                        </div>

                        {/* АДРЕС С ПОДСКАЗКАМИ */}
                        <div className={styles.formField}>
                            <label className={styles.formLabel}>Адрес</label>
                            <div className={styles.suggestionsWrapper}>
                                <input
                                    type="text"
                                    className={styles.formInput}
                                    value={address}
                                    onChange={handleAddressInput}
                                    onKeyDown={handleKeyDown}
                                    onFocus={() => setShowSuggestions(true)}
                                    onBlur={() => setTimeout(() => setShowSuggestions(false), 200)}
                                    placeholder="Начните вводить адрес..."
                                    autoComplete="off"
                                />
                                
                                {showSuggestions && (address.length >= 3) && (
                                    <ul className={styles.suggestionsList}>
                                        {isSearching ? (
                                            <li className={styles.suggestionState}>
                                                <i className="fas fa-spinner fa-spin me-2" /> Поиск...
                                            </li>
                                        ) : suggestions.length > 0 ? (
                                            suggestions.map((s, i) => (
                                                <li 
                                                    key={i}
                                                    onMouseDown={() => handleSelectAddress(s)}
                                                    onMouseEnter={() => setActiveSuggestion(i)}
                                                    className={`${styles.suggestionItem} ${activeSuggestion === i ? styles.suggestionItemActive : ''}`}
                                                >
                                                    <i className={`fas fa-map-marker-alt ${styles.suggestionIcon}`} />
                                                    {s.display_name}
                                                </li>
                                            ))
                                        ) : (
                                            <li className={styles.suggestionState}>
                                                Не найдено (можно сохранить введенный текст)
                                            </li>
                                        )}
                                    </ul>
                                )}
                            </div>

                            <small className={styles.hint}>
                                Твой адрес размещается на твоей странице. Заполнять необязательно. 
                                Тогда адрес можно скидывать клиентам через мессенджеры с главной страницы кабинета.
                            </small>
                        </div>

                        <div className={styles.formField}>
                            <label className={styles.formLabel}>О себе</label>
                            <textarea
                                className={styles.formTextarea}
                                rows="4"
                                value={bio}
                                onChange={e => setBio(e.target.value)}
                            />
                        </div>

                        <div className={styles.formActions}>
                            <button type="submit" className={styles.btnPrimary} disabled={saving}>
                                {saving ? 'Сохранение...' : 'Сохранить изменения'}
                            </button>
                        </div>
                    </form>
                </div>
            </div>
        </div>
    );
}