import Adw from 'gi://Adw';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Gtk from 'gi://Gtk';
import { ExtensionPreferences } from 'resource:///org/gnome/Shell/Extensions/js/extensions/prefs.js';

function addSwitch(group, settings, title, subtitle, key) {
    const row = new Adw.SwitchRow({ title, subtitle });
    settings.bind(key, row, 'active', Gio.SettingsBindFlags.DEFAULT);
    group.add(row);
    return row;
}

function addSpin(group, settings, title, subtitle, key, min, max, step = 1) {
    const row = new Adw.SpinRow({
        title,
        subtitle,
        adjustment: new Gtk.Adjustment({
            lower: min,
            upper: max,
            step_increment: step,
            value: settings.get_int(key),
        }),
    });
    settings.bind(key, row, 'value', Gio.SettingsBindFlags.DEFAULT);
    group.add(row);
    return row;
}

function addDoubleScale(group, settings, title, subtitle, key, min, max, step = 0.05) {
    const row = new Adw.ActionRow({ title, subtitle });
    const scale = new Gtk.Scale({
        orientation: Gtk.Orientation.HORIZONTAL,
        hexpand: true,
        draw_value: true,
        digits: 2,
        valign: Gtk.Align.CENTER,
    });
    scale.set_size_request(190, -1);
    scale.set_range(min, max);
    scale.set_increments(step, step * 2);
    scale.set_value(settings.get_double(key));
    scale.connect('value-changed', () => {
        settings.set_double(key, Number(scale.get_value().toFixed(2)));
    });
    row.add_suffix(scale);
    group.add(row);
    return row;
}

function addCombo(group, settings, title, subtitle, key, labels, values) {
    const row = new Adw.ComboRow({
        title,
        subtitle,
        model: new Gtk.StringList({ strings: labels }),
    });
    const cur = settings.get_string(key);
    const idx = values.indexOf(cur);
    if (idx >= 0) {
        row.selected = idx;
    } else {
        row.selected = 0;
        settings.set_string(key, values[0]);
    }
    row.connect('notify::selected', () => {
        if (row.selected >= 0 && row.selected < values.length)
            settings.set_string(key, values[row.selected]);
    });
    group.add(row);
    return row;
}

function addEntry(group, settings, title, key, password = false) {
    const row = password
        ? new Adw.PasswordEntryRow({ title })
        : new Adw.EntryRow({ title });
    row.text = settings.get_string(key);
    row.connect('changed', () => settings.set_string(key, row.text));
    group.add(row);
    return row;
}

export default class AntigravityAvatarPreferences extends ExtensionPreferences {
    fillPreferencesWindow(window) {
        const settings = this.getSettings();
        window.set_title('Antigravity Desktop Avatar');
        window.set_default_size(740, 780);

        // ============================================================
        // PAGE 1: Behavior & Display
        // ============================================================
        const pageBehavior = new Adw.PreferencesPage({
            title: 'Поведение',
            icon_name: 'preferences-desktop-display-symbolic',
        });

        const visualGroup = new Adw.PreferencesGroup({
            title: 'Аватар — Жидкий металл и Цвет',
            description: '4-цветный градиент встроен прямо в GLSL-шейдер жидкого металла (0 расхождения при физике ножек).',
        });
        addSpin(visualGroup, settings, 'Размер аватара (px)', 'Высота маскота на экране', 'avatar-size', 48, 180, 4);
        addSwitch(visualGroup, settings, 'Жидкометаллический аватар (BMS)', 'Блюр + преломление + хром строго по силуэту арки и гнущихся ножек', 'liquid-metal-avatar');
        addCombo(
            visualGroup, settings, 'Цветовая тема аватара', 'Встроенный градиент внутри слоя жидкого металла',
            'avatar-color-theme',
            ['Antigravity (4 цвета)', 'Чистый хром / ртуть', 'Кибер-неон', 'Изумрудный', 'Закатное золото'],
            ['antigravity', 'chrome', 'cyber', 'emerald', 'sunset']
        );
        addDoubleScale(visualGroup, settings, 'Насыщенность цвета (прозрачность)', 'Ниже = более прозрачное стекло, выше = сочнее цвет', 'avatar-opacity', 0.10, 1.0, 0.05);
        addSpin(visualGroup, settings, 'Радиус блюра аватара', 'Сила размытия фона сквозь фигуру аватара', 'avatar-blur-radius', 0, 40, 2);
        addDoubleScale(visualGroup, settings, 'Сила жидкого металла', 'Преломление, хроматика и хромовые блики', 'avatar-metal-strength', 0.0, 2.0, 0.10);
        addDoubleScale(visualGroup, settings, 'Яркость контура / аутлайна', 'Светящаяся кромка по силуэту аватара', 'avatar-rim-glow', 0.0, 1.5, 0.05);
        addSwitch(visualGroup, settings, 'Поверх всех окон', 'Всегда держать аватар в верхнем слое', 'always-on-top');
        addSwitch(visualGroup, settings, 'Показывать поверх фулскрина', 'Отображать сам аватар поверх полноэкранных игр и видео', 'show-in-fullscreen');
        addSwitch(visualGroup, settings, '🎮 Игровой режим (ручной)', 'Полностью останавливает шейдеры, анимацию и выгружает модели из VRAM/RAM (0% GPU/CPU)', 'game-mode');
        addSwitch(visualGroup, settings, 'Авто-игровой режим в фулскрине', 'Автоматически усыплять аватара и освобождать VRAM при запуске полноэкранных игр', 'game-mode-auto-fullscreen');
        addCombo(
            visualGroup, settings, 'Сервис для включения конкретных песен', 'Куда открывать поиск по команде «включи песню ...»',
            'music-player-preference',
            ['Spotify', 'YouTube Music', 'YouTube'],
            ['spotify', 'ytmusic', 'youtube']
        );
        pageBehavior.add(visualGroup);

        const popupGlassGroup = new Adw.PreferencesGroup({
            title: 'Попапы и Облачка — Liquid Glass',
            description: 'Единый чистый слой жидкого стекла (без наложения двойного блюра) с полной настройкой вида.',
        });
        addSwitch(popupGlassGroup, settings, 'Liquid Glass на попапах (BMS)', 'Включить эффект жидкого стекла на облачках мыслей и быстром вводе', 'liquid-glass-popups');
        addCombo(
            popupGlassGroup, settings, 'Оттенок стекла попапов', 'Базовый тинт подложки',
            'popup-tint-style',
            ['Тёмное стекло', 'Светлое стекло', 'Полночный синий', 'Фиолетовый неон', 'Кристально чистое'],
            ['dark', 'light', 'midnight', 'purple', 'clear']
        );
        addSpin(popupGlassGroup, settings, 'Радиус блюра попапов', 'Сила размытия за облачками', 'popup-blur-radius', 0, 48, 2);
        addDoubleScale(popupGlassGroup, settings, 'Сила преломления стекла', 'Искажение краёв Liquid Glass', 'popup-refraction', 0.0, 1.5, 0.05);
        addDoubleScale(popupGlassGroup, settings, 'Прозрачность тинта фона', 'Плотность цвета подложки попапа', 'popup-bg-opacity', 0.0, 0.95, 0.05);
        addSpin(popupGlassGroup, settings, 'Скругление углов (px)', 'Радиус скругления облачек', 'popup-border-radius', 4, 32, 2);
        addSpin(popupGlassGroup, settings, 'Толщина бордера (px)', 'Толщина обводки попапа', 'popup-border-width', 0, 4, 1);
        addDoubleScale(popupGlassGroup, settings, 'Прозрачность бордера', 'Яркость аутлайна облачка', 'popup-border-opacity', 0.0, 1.0, 0.05);
        pageBehavior.add(popupGlassGroup);

        const physicsGroup = new Adw.PreferencesGroup({
            title: 'Физика и Автономность (0 токенов)',
            description: 'Живое поведение, физика ножек при перетаскивании и реакции на систему.',
        });
        addSwitch(physicsGroup, settings, 'Автономные движения', 'Плавное парение, дыхание и перелёты', 'enable-autonomous-motion');
        addSwitch(physicsGroup, settings, 'Сидеть на активном окне', 'Садиться на верхнюю рамку открытого окна', 'enable-window-perch');
        addSwitch(physicsGroup, settings, 'Прятаться за край экрана', 'Выглядывать одним глазом из-за края монитора', 'enable-edge-peek');
        addSwitch(physicsGroup, settings, 'Качаться под музыку (MPRIS)', 'Надевать наушники и качать головой под Spotify/плеер', 'enable-mpris-vibe');
        addSwitch(physicsGroup, settings, 'Ночной режим', 'Зевать в ночном колпаке глубокой ночью', 'enable-night-mode');
        pageBehavior.add(physicsGroup);

        const keysGroup = new Adw.PreferencesGroup({
            title: 'Горячие клавиши',
            description: 'По умолчанию голос запускается по Правым Ctrl + Alt + Пробел.',
        });
        addSwitch(keysGroup, settings, 'Голос по Правым Ctrl + Alt + Пробел', 'Ловит строго правые Control_R + Alt_R + Space', 'voice-use-right-ctrl-alt-space');

        const voiceKeyRow = new Adw.EntryRow({ title: 'Запасной хоткей голоса (если тумблер выше выкл)' });
        voiceKeyRow.text = (settings.get_strv('hotkey-voice')[0] || '<Control><Alt>space');
        voiceKeyRow.connect('changed', () => {
            if (voiceKeyRow.text.trim())
                settings.set_strv('hotkey-voice', [voiceKeyRow.text.trim()]);
        });
        keysGroup.add(voiceKeyRow);

        const toggleKeyRow = new Adw.EntryRow({ title: 'Хоткей Показать / Спрятать' });
        toggleKeyRow.text = (settings.get_strv('hotkey-toggle')[0] || '<Super><Shift>a');
        toggleKeyRow.connect('changed', () => {
            if (toggleKeyRow.text.trim())
                settings.set_strv('hotkey-toggle', [toggleKeyRow.text.trim()]);
        });
        keysGroup.add(toggleKeyRow);
        pageBehavior.add(keysGroup);
        window.add(pageBehavior);

        // ============================================================
        // PAGE 2: AI & Token Economy
        // ============================================================
        const pageAi = new Adw.PreferencesPage({
            title: 'ИИ и Токены',
            icon_name: 'system-run-symbolic',
        });

        const apiGroup = new Adw.PreferencesGroup({
            title: 'Лёгкий мозг аватара',
            description: 'По умолчанию используется Gemini Flash-Lite по прямому API (или фолбэк на agy CLI).',
        });
        addCombo(
            apiGroup, settings, 'Провайдер ИИ', 'Через что отвечает карманный мозг',
            'ai-provider',
            ['Gemini API (Flash-Lite)', 'OpenAI-совместимый API', 'Antigravity CLI (agy --effort low)'],
            ['gemini-api', 'openai-compat', 'agy-cli']
        );
        addEntry(apiGroup, settings, 'API-ключ (Gemini / OpenAI-compat)', 'api-key', true);
        addEntry(apiGroup, settings, 'Модель (например gemini-2.5-flash-lite)', 'ai-model', false);
        addEntry(apiGroup, settings, 'Кастомный Base URL (необязательно)', 'api-base-url', false);
        pageAi.add(apiGroup);

        const ecoGroup = new Adw.PreferencesGroup({
            title: 'Экономия токенов и Выполнение команд',
        });
        addSwitch(ecoGroup, settings, 'Локальный 0-токенный роутер', 'Окна, воркспейсы, музыка, мемы, «да/нет» и прошлый чат — за 0 токенов', 'enable-local-router');
        addSwitch(ecoGroup, settings, 'Работа с файлами и командами через agy', 'Разрешить аватару делегировать задачи с файлами/командами в agy CLI', 'allow-agy-commands');
        addSpin(ecoGroup, settings, 'Макс. токенов ответа', 'Жёсткий потолок генерации на одну реплику', 'max-output-tokens', 32, 300, 10);
        addSpin(ecoGroup, settings, 'Окно недавних реплик', 'Сколько последних сообщений слать вместе со сжатым резюме', 'history-window', 2, 12, 1);
        addSpin(ecoGroup, settings, 'Макс. длина облачка (символов)', 'Обрезка слишком длинных мыслей на экране', 'bubble-max-chars', 60, 320, 10);
        pageAi.add(ecoGroup);
        window.add(pageAi);

        // ============================================================
        // PAGE 3: Speech (STT / TTS) & Compute (CPU / GPU / Auto)
        // ============================================================
        const pageVoice = new Adw.PreferencesPage({
            title: 'Голос и GPU',
            icon_name: 'audio-input-microphone-symbolic',
        });

        const computeGroup = new Adw.PreferencesGroup({
            title: 'Вычисления (CPU / GPU)',
            description: 'Выбор устройства для faster-whisper, Piper TTS и локальной 0-токенной обработки.',
        });
        addCombo(
            computeGroup, settings, 'Устройство вычислений', 'Auto использует RTX 3060 только от сети и если активна dGPU в supergfxctl',
            'compute-device',
            ['Auto (GPU от сети / CPU на батарее)', 'CPU (экономия батареи, Ryzen 9 int8)', 'GPU (NVIDIA CUDA)'],
            ['auto', 'cpu', 'gpu']
        );
        pageVoice.add(computeGroup);

        const sttGroup = new Adw.PreferencesGroup({
            title: 'Слух (STT)',
            description: 'faster-whisper работает локально (0 токенов), а Gemini API STT — в облаке (0 МБ VRAM/RAM, ~120 токенов за фразу на Free Tier).',
        });
        addCombo(
            sttGroup, settings, 'Движок распознавания речи (STT)', 'Выбор между локальным Whisper и облачным Gemini Flash-Lite',
            'stt-engine',
            ['faster-whisper (локально, 0 токенов)', 'Gemini API STT (облако, 0 VRAM/RAM, Free Tier)'],
            ['faster-whisper', 'gemini-api']
        );
        addCombo(
            sttGroup, settings, 'Размер модели Whisper (для локального режима)', 'base — оптимально для CPU, small/medium — ещё точнее на GPU',
            'stt-model',
            ['tiny (мгновенно)', 'base (рекомендуется)', 'small (точнее)', 'medium (для GPU)'],
            ['tiny', 'base', 'small', 'medium']
        );
        addCombo(
            sttGroup, settings, 'Язык распознавания', 'Фиксация русского языка ускоряет распознавание',
            'stt-language',
            ['Русский (ru)', 'Английский (en)', 'Автоопределение (auto)'],
            ['ru', 'en', 'auto']
        );
        addSpin(sttGroup, settings, 'Выгрузка из ОЗУ/VRAM (мин)', 'Освобождать память при простое (0 = не выгружать)', 'stt-unload-minutes', 0, 60, 1);
        pageVoice.add(sttGroup);

        const ttsGroup = new Adw.PreferencesGroup({
            title: 'Голос (TTS)',
        });
        addCombo(
            ttsGroup, settings, 'Когда говорить вслух', 'Режим озвучки мыслей аватара',
            'tts-mode',
            ['Только в ответ на голос', 'Всегда озвучивать мысли', 'Выкл (только текст)'],
            ['voice-only', 'always', 'off']
        );
        addCombo(
            ttsGroup, settings, 'Движок TTS', 'Gemini Flash-Lite TTS (Free Tier) и edge-tts дают максимально живой голос',
            'tts-engine',
            ['Gemini Flash-Lite TTS (Google API, Free Tier)', 'edge-tts (Microsoft Neural, без ключа)', 'Piper (100% офлайн)', 'spd-say (системный)'],
            ['gemini-tts', 'edge-tts', 'piper', 'spd-say']
        );
        addCombo(
            ttsGroup, settings, 'Модель Gemini TTS', 'Используется при выборе Gemini Flash-Lite TTS',
            'gemini-tts-model',
            ['gemini-3.8-flash-lite-tts (рекомендуется)', 'gemini-3.1-flash-tts-preview'],
            ['gemini-3.8-flash-lite-tts', 'gemini-3.1-flash-tts-preview']
        );
        addCombo(
            ttsGroup, settings, 'Голос Gemini TTS', 'Предустановленный живой голос Google Gemini',
            'gemini-tts-voice',
            ['Puck (бодрый мужской)', 'Charon (глубокий мужской)', 'Kore (чистый женский)', 'Fenrir (энергичный мужской)', 'Aoede (мягкий женский)'],
            ['Puck', 'Charon', 'Kore', 'Fenrir', 'Aoede']
        );
        addCombo(
            ttsGroup, settings, 'Нейросетевой голос (edge-tts)', 'Живые голоса Microsoft Neural (без робо-голоса spd-say)',
            'tts-voice',
            [
                'Дмитрий (ru-RU-DmitryNeural — мужской)',
                'Светлана (ru-RU-SvetlanaNeural — женский)',
                'Дария (ru-RU-DariyaNeural — мягкий женский)',
                'Guy (en-US-GuyNeural — английский)',
                'Aria (en-US-AriaNeural — английский)',
            ],
            [
                'ru-RU-DmitryNeural',
                'ru-RU-SvetlanaNeural',
                'ru-RU-DariyaNeural',
                'en-US-GuyNeural',
                'en-US-AriaNeural',
            ]
        );
        addDoubleScale(ttsGroup, settings, 'Скорость речи', 'Множитель темпа голоса', 'tts-rate', 0.6, 1.8, 0.05);
        addDoubleScale(ttsGroup, settings, 'Громкость голоса', 'Громкость воспроизведения TTS', 'tts-volume', 0.0, 1.0, 0.05);
        pageVoice.add(ttsGroup);
        window.add(pageVoice);

        // ============================================================
        // PAGE 4: Memes & Personality
        // ============================================================
        const pageMemes = new Adw.PreferencesPage({
            title: 'Мемы',
            icon_name: 'face-laugh-symbolic',
        });

        const personaGroup = new Adw.PreferencesGroup({
            title: 'Характер и Режим цензуры',
        });
        addCombo(
            personaGroup, settings, 'Характер аватара', 'Стиль коротких ответов ИИ',
            'personality-preset',
            ['Мемный бро (рекомендуется)', 'Дружелюбный помощник', 'Саркастичный сеньор', 'Свой промпт'],
            ['meme-bro', 'friendly', 'sarcastic-senior', 'custom']
        );
        addEntry(personaGroup, settings, 'Кастомный короткий промпт (для режима «Свой промпт»)', 'custom-system-prompt', false);
        addCombo(
            personaGroup, settings, 'Лексика базы мемов', 'Классические матерные мемы можно мягко адаптировать или оставить в оригинале',
            'meme-profanity-mode',
            ['Адаптированный (без мата)', 'Классический оригинал (18+)'],
            ['clean', 'raw']
        );
        pageMemes.add(personaGroup);

        const memeTriggersGroup = new Adw.PreferencesGroup({
            title: 'Контекстные и Idle-мемы (0 токенов)',
            description: 'Автоматические классические мемы на события системы, погоду, обои, окна, тряску и простой.',
        });
        addSwitch(memeTriggersGroup, settings, 'Включить мем-реакции', 'Главный тумблер мем-директора', 'memes-enabled');
        addSwitch(memeTriggersGroup, settings, 'Работать при полноэкранном режиме', 'Показывать мемы поверх полноэкранных игр и видео', 'memes-in-fullscreen');
        addSwitch(memeTriggersGroup, settings, 'Мемы на ошибки и краши', '«Это фиаско, братан», «Давай по новой Миша», Пепе и др.', 'memes-on-errors');
        addSwitch(memeTriggersGroup, settings, 'Мемы при долгом ожидании (>15с)', 'Ждун и шутки про долгую сборку', 'memes-on-wait');
        addSwitch(memeTriggersGroup, settings, 'Мемы при успехе / фиксе', '«Это база», Deal With It, Гачи-победа', 'memes-on-success');
        addSwitch(memeTriggersGroup, settings, 'Реакция на смену обоев', 'Мгновенный коммент при смене обоев рабочего стола', 'memes-on-wallpaper');
        addSwitch(memeTriggersGroup, settings, 'Реакция на открытие окон', 'Комментирует запуск браузера, игр, терминала, Telegram и IDE', 'memes-on-window-open');
        addSwitch(memeTriggersGroup, settings, 'Реакция на погоду (раз в час)', 'Дождь, снег, мороз или жара через бесплатный wttr.in (0 токенов)', 'memes-on-weather');
        addEntry(memeTriggersGroup, settings, 'Город для погоды (пусто = авто по IP)', 'weather-city', false);
        addSwitch(memeTriggersGroup, settings, 'Рандомные мемы в простое', 'Сам периодически кидает контекстные или случайные мемы', 'memes-idle-enabled');
        addSpin(memeTriggersGroup, settings, 'Интервал idle-мемов (минут)', 'Среднее время между случайными мемами в простое', 'memes-idle-interval-min', 2, 120, 1);
        addSwitch(memeTriggersGroup, settings, 'Звуковые эффекты мемов (SFX)', 'Короткие звуки при мем-реакциях', 'memes-sfx-enabled');
        addDoubleScale(memeTriggersGroup, settings, 'Громкость SFX', 'Громкость мем-звуков', 'memes-sfx-volume', 0.0, 1.0, 0.05);

        const openMemesRow = new Adw.ActionRow({
            title: 'Папка своих мемов и звуков',
            subtitle: '~/.local/share/antigravity-avatar/memes/ (PNG, GIF, WAV, MP3, custom_memes.json)',
        });
        const openBtn = new Gtk.Button({ label: 'Открыть папку', valign: Gtk.Align.CENTER });
        openBtn.connect('clicked', () => {
            const dir = `${GLib.get_home_dir()}/.local/share/antigravity-avatar/memes`;
            GLib.mkdir_with_parents(dir, 0o755);
            Gio.AppInfo.launch_default_for_uri(`file://${dir}`, null);
        });
        openMemesRow.add_suffix(openBtn);
        memeTriggersGroup.add(openMemesRow);
        pageMemes.add(memeTriggersGroup);
        window.add(pageMemes);

        // ============================================================
        // PAGE 5: Memory & Interactive Permissions
        // ============================================================
        const pageMem = new Adw.PreferencesPage({
            title: 'Память и Права',
            icon_name: 'security-high-symbolic',
        });

        const permGroup = new Adw.PreferencesGroup({
            title: 'Запросы разрешений в облачке мыслей',
            description: 'Хук PreToolUse может спрашивать подтверждение прямо через аватар поверх любого окна.',
        });
        addCombo(
            permGroup, settings, 'Режим перехвата разрешений', 'Как аватар реагирует на вызов инструментов в Antigravity',
            'permission-bubble-mode',
            ['Только рискованные команды (рекомендуется)', 'Все вызовы инструментов', 'Только уведомление без перехвата', 'Выкл'],
            ['risky', 'all', 'notify-only', 'off']
        );
        addSpin(permGroup, settings, 'Таймаут облачка (сек)', 'Через сколько секунд передать запрос в обычное окно Antigravity', 'permission-timeout-sec', 5, 90, 5);
        pageMem.add(permGroup);

        const memGroup = new Adw.PreferencesGroup({
            title: 'Отдельная память и прошлые чаты',
        });
        addSwitch(memGroup, settings, 'Авто-запоминание фактов', 'Сохранять важные факты о тебе в локальную SQLite-базу', 'memory-auto-extract');
        addCombo(
            memGroup, settings, 'Какой Antigravity открывать', 'При команде «давай продолжим прошлый чат»',
            'preferred-agy-surface',
            ['Antigravity App (2.0)', 'Antigravity IDE', 'Antigravity CLI (agy)'],
            ['app', 'ide', 'cli']
        );

        const dataRow = new Adw.ActionRow({
            title: 'База данных памяти (SQLite)',
            subtitle: '~/.local/share/antigravity-avatar/memory.db',
        });
        const openDataBtn = new Gtk.Button({ label: 'Открыть папку данных', valign: Gtk.Align.CENTER });
        openDataBtn.connect('clicked', () => {
            const dir = `${GLib.get_home_dir()}/.local/share/antigravity-avatar`;
            GLib.mkdir_with_parents(dir, 0o755);
            Gio.AppInfo.launch_default_for_uri(`file://${dir}`, null);
        });
        dataRow.add_suffix(openDataBtn);
        memGroup.add(dataRow);
        pageMem.add(memGroup);
        window.add(pageMem);
    }
}
