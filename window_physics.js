import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

export class WindowPhysics {
    constructor(settings, avatarActor, callbacks) {
        this._settings = settings;
        this._avatar = avatarActor;
        this._cb = callbacks || {};

        this._signals = [];
        this._mprisTimerId = 0;
        this._mprisPlaying = false;
        this._suspended = false;
        this._activeWindowTitle = '';
        this._activeWindowClass = '';
        this._inFullscreen = false;

        this._connectWindowSignals();
        this._startMprisMonitor();
    }

    _connectWindowSignals() {
        const focusId = global.display.connect('notify::focus-window', () => {
            this._onFocusWindowChanged();
        });
        this._signals.push({ obj: global.display, id: focusId });

        const fsId = global.display.connect('in-fullscreen-changed', () => {
            this._updateFullscreenState();
        });
        this._signals.push({ obj: global.display, id: fsId });

        const createdId = global.display.connect('window-created', (_display, win) => {
            if (!win || win.get_window_type?.() !== Meta.WindowType.NORMAL)
                return;
            GLib.timeout_add(GLib.PRIORITY_LOW, 650, () => {
                try {
                    const title = win.get_title?.() || '';
                    const cls = win.get_wm_class?.() || '';
                    if (title === '__ag_avatar_drop__' || cls.toLowerCase().includes('dropcatcher'))
                        return GLib.SOURCE_REMOVE;
                    if (title || cls)
                        this._cb.onWindowOpened?.({ title, wm_class: cls });
                } catch (_e) {
                    // ignore
                }
                return GLib.SOURCE_REMOVE;
            });
        });
        this._signals.push({ obj: global.display, id: createdId });

        this._onFocusWindowChanged();
        this._updateFullscreenState();
    }

    _updateFullscreenState() {
        const monitor = Main.layoutManager.primaryMonitor;
        this._inFullscreen = Boolean(monitor && monitor.inFullscreen);
        this._cb.onContextChanged?.(this.getDesktopState());
    }

    _onFocusWindowChanged() {
        const win = global.display.focus_window;
        if (!win) {
            this._activeWindowTitle = '';
            this._activeWindowClass = '';
            return;
        }
        this._activeWindowTitle = win.get_title() || '';
        this._activeWindowClass = win.get_wm_class() || '';
        this._cb.onContextChanged?.(this.getDesktopState());

        if (this._avatar.isVisible() &&
            !this._avatar.isPeeking() &&
            this._settings.get_boolean('enable-window-perch') &&
            this._settings.get_boolean('enable-autonomous-motion')) {
            this.perchOnWindow(win);
        }
    }

    perchOnActiveWindow() {
        const win = global.display.focus_window;
        if (win)
            this.perchOnWindow(win);
    }

    perchOnWindow(win) {
        if (!win || win.is_fullscreen?.())
            return false;
        const title = win.get_title?.() || '';
        const cls = (win.get_wm_class?.() || '').toLowerCase();
        if (title === '__ag_avatar_drop__' || cls.includes('dropcatcher'))
            return false;
        const rect = win.get_frame_rect?.();
        if (!rect || rect.width < 180 || rect.height < 120)
            return false;

        const size = this._settings.get_int('avatar-size');
        const targetX = rect.x + rect.width - size * 0.9 - 32;
        const targetY = Math.max(40, rect.y - size * 0.38);
        this._avatar.moveTo(targetX, targetY);
        return true;
    }

    _findWindow(query) {
        const needle = (query || '').trim().toLowerCase();
        if (!needle)
            return global.display.focus_window || null;
        for (const actor of global.get_window_actors()) {
            const win = actor.meta_window;
            if (!win)
                continue;
            const title = (win.get_title() || '').toLowerCase();
            const cls = (win.get_wm_class() || '').toLowerCase();
            if (title.includes(needle) || cls.includes(needle))
                return win;
        }
        return null;
    }

    focusWindowByQuery(query) {
        const win = this._findWindow(query);
        if (!win)
            return false;
        Main.activateWindow(win);
        return true;
    }

    manageWindow(action, query) {
        const win = this._findWindow(query);
        if (!win)
            return false;
        const act = (action || 'focus').toLowerCase();
        if (act === 'focus') {
            Main.activateWindow(win);
            return true;
        }
        if (act === 'minimize') {
            win.minimize();
            return true;
        }
        if (act === 'maximize') {
            win.maximize(Meta.MaximizeFlags.BOTH);
            return true;
        }
        if (act === 'unmaximize') {
            win.unmaximize(Meta.MaximizeFlags.BOTH);
            return true;
        }
        if (act === 'close') {
            win.delete(global.get_current_time());
            return true;
        }
        return false;
    }

    switchWorkspace(target) {
        const wm = global.workspace_manager;
        if (!wm)
            return false;
        const count = wm.get_n_workspaces();
        const cur = wm.get_active_workspace_index();
        let idx = cur;
        const t = String(target || '').trim().toLowerCase();

        if (t === 'next' || t === 'right')
            idx = Math.min(count - 1, cur + 1);
        else if (t === 'prev' || t === 'previous' || t === 'left')
            idx = Math.max(0, cur - 1);
        else if (/^\d+$/.test(t))
            idx = Math.max(0, Math.min(count - 1, Number.parseInt(t, 10) - 1));
        else
            return false;

        const ws = wm.get_workspace_by_index(idx);
        if (!ws)
            return false;
        ws.activate(global.get_current_time());
        return true;
    }

    launchApp(query) {
        const needle = (query || '').trim().toLowerCase();
        if (!needle)
            return false;
        // Common Russian aliases
        const aliases = {
            'браузер': ['chrome', 'firefox', 'zen', 'browser'],
            'телеграм': ['telegram'],
            'телегу': ['telegram'],
            'терминал': ['ptyxis', 'terminal', 'kitty', 'alacritty'],
            'спотифай': ['spotify'],
            'музыку': ['spotify', 'rhythmbox', 'amberol', 'lollypop'],
            'настройки': ['gnome-control-center', 'settings'],
            'файлы': ['nautilus', 'files'],
            'код': ['code', 'antigravity'],
            'стим': ['steam'],
        };
        const needles = aliases[needle] || [needle];

        const appSys = Shell.AppSystem.get_default();
        const apps = appSys.get_installed();
        for (const n of needles) {
            for (const appInfo of apps) {
                const name = (appInfo.get_name?.() || '').toLowerCase();
                const id = (appInfo.get_id?.() || '').toLowerCase();
                const exec = (appInfo.get_executable?.() || '').toLowerCase();
                if (name.includes(n) || id.includes(n) || exec.includes(n)) {
                    const app = appSys.lookup_app(appInfo.get_id());
                    if (app) {
                        app.activate();
                        return true;
                    }
                    appInfo.launch([], null);
                    return true;
                }
            }
        }
        return false;
    }

    listApps() {
        const appSys = Shell.AppSystem.get_default();
        const names = [];
        const seen = new Set();
        for (const info of appSys.get_installed()) {
            const name = (info.get_name?.() || '').trim();
            if (name && !seen.has(name.toLowerCase())) {
                seen.add(name.toLowerCase());
                names.push(name);
            }
        }
        return names.slice(0, 80);
    }

    listWindows() {
        const wins = [];
        for (const actor of global.get_window_actors()) {
            const w = actor.meta_window;
            if (!w || w.get_window_type?.() !== Meta.WindowType.NORMAL)
                continue;
            const title = w.get_title?.() || '';
            const cls = w.get_wm_class?.() || '';
            if (title === '__ag_avatar_drop__' || cls.toLowerCase().includes('dropcatcher'))
                continue;
            wins.push({ title, wm_class: cls });
        }
        return wins;
    }

    mediaControl(command) {
        const valid = new Set(['Play', 'Pause', 'PlayPause', 'Next', 'Previous', 'Stop']);
        if (!valid.has(command))
            return false;

        Gio.DBus.session.call(
            'org.freedesktop.DBus',
            '/org/freedesktop/DBus',
            'org.freedesktop.DBus',
            'ListNames',
            null,
            null,
            Gio.DBusCallFlags.NONE,
            1000,
            null,
            (conn, res) => {
                try {
                    const [names] = conn.call_finish(res).deep_unpack();
                    const players = names.filter(n => n.startsWith('org.mpris.MediaPlayer2.'));
                    if (players.length === 0) {
                        if (command === 'Play' || command === 'PlayPause')
                            this.launchApp('spotify');
                        return;
                    }
                    // Prefer spotify if present, otherwise first active player
                    const target = players.find(p => p.toLowerCase().includes('spotify')) || players[0];
                    Gio.DBus.session.call(
                        target,
                        '/org/mpris/MediaPlayer2',
                        'org.mpris.MediaPlayer2.Player',
                        command,
                        null,
                        null,
                        Gio.DBusCallFlags.NONE,
                        1000,
                        null,
                        null
                    );
                } catch (_e) {
                    // ignore
                }
            }
        );
        return true;
    }

    getWindowRectByQuery(query) {
        const win = this._findWindow(query);
        if (!win)
            return null;
        const r = win.get_frame_rect();
        return { x: r.x + r.width / 2, y: r.y + r.height / 2, rect: r };
    }

    setSuspended(suspended) {
        this._suspended = Boolean(suspended);
    }

    _startMprisMonitor() {
        this._mprisTimerId = GLib.timeout_add_seconds(GLib.PRIORITY_LOW, 4, () => {
            if (this._suspended || !this._settings.get_boolean('enable-mpris-vibe') || !this._avatar.isVisible())
                return GLib.SOURCE_CONTINUE;

            Gio.DBus.session.call(
                'org.freedesktop.DBus',
                '/org/freedesktop/DBus',
                'org.freedesktop.DBus',
                'ListNames',
                null,
                null,
                Gio.DBusCallFlags.NONE,
                1000,
                null,
                (conn, res) => {
                    try {
                        const [names] = conn.call_finish(res).deep_unpack();
                        const players = names.filter(n => n.startsWith('org.mpris.MediaPlayer2.'));
                        if (players.length === 0) {
                            this._setMprisPlaying(false);
                            return;
                        }
                        this._checkPlayerStatus(players, 0);
                    } catch (_e) {
                        // ignore
                    }
                }
            );
            return GLib.SOURCE_CONTINUE;
        });
    }

    _checkPlayerStatus(players, idx) {
        if (idx >= players.length) {
            this._setMprisPlaying(false);
            return;
        }
        Gio.DBus.session.call(
            players[idx],
            '/org/mpris/MediaPlayer2',
            'org.freedesktop.DBus.Properties',
            'Get',
            new GLib.Variant('(ss)', ['org.mpris.MediaPlayer2.Player', 'PlaybackStatus']),
            null,
            Gio.DBusCallFlags.NONE,
            800,
            null,
            (conn, res) => {
                try {
                    const [val] = conn.call_finish(res).deep_unpack();
                    if (val.deep_unpack() === 'Playing') {
                        this._setMprisPlaying(true);
                        return;
                    }
                } catch (_e) {
                    // ignore
                }
                this._checkPlayerStatus(players, idx + 1);
            }
        );
    }

    _setMprisPlaying(playing) {
        if (this._mprisPlaying === playing)
            return;
        this._mprisPlaying = playing;
        this._cb.onMprisStateChanged?.(playing);
    }

    isFullscreen() {
        return this._inFullscreen;
    }

    getDesktopState() {
        const primary = Main.layoutManager.primaryMonitor;
        const wm = global.workspace_manager;
        const monitors = (Main.layoutManager.monitors || []).map((m, idx) => ({
            index: idx,
            x: m.x,
            y: m.y,
            width: m.width,
            height: m.height,
            primary: m === primary,
        }));
        return {
            visible: this._avatar.isVisible(),
            peeking: this._avatar.isPeeking(),
            fullscreen: this._inFullscreen,
            mpris_playing: this._mprisPlaying,
            active_window_title: this._activeWindowTitle,
            active_window_class: this._activeWindowClass,
            workspace_index: wm ? wm.get_active_workspace_index() + 1 : 1,
            workspace_count: wm ? wm.get_n_workspaces() : 1,
            screen_width: primary ? primary.width : 1920,
            screen_height: primary ? primary.height : 1080,
            stage_width: global.stage?.width || (primary ? primary.width : 1920),
            stage_height: global.stage?.height || (primary ? primary.height : 1080),
            monitors,
            center: this._avatar.getCenter(),
        };
    }

    destroy() {
        if (this._mprisTimerId)
            GLib.source_remove(this._mprisTimerId);
        for (const s of this._signals) {
            try {
                s.obj.disconnect(s.id);
            } catch (_e) {
                // ignore
            }
        }
        this._signals = [];
    }
}
