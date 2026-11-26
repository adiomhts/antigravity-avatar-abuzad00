import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import St from 'gi://St';

import { Extension } from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

import { AvatarActor } from './avatar_actor.js';
import { BubbleUI } from './bubble_ui.js';
import { AvatarDBusBridge } from './dbus_bridge.js';
import { WindowPhysics } from './window_physics.js';

const { cairo: Cairo } = imports;

const AvatarPanelIndicator = GObject.registerClass(
class AvatarPanelIndicator extends PanelMenu.Button {
    _init(extension) {
        super._init(0.0, 'Antigravity Avatar');
        this._ext = extension;

        const box = new St.BoxLayout({ style_class: 'ag-avatar-panel-box' });

        this._miniIcon = new St.DrawingArea({ width: 18, height: 18 });
        this._miniIcon.connect('repaint', area => {
            const cr = area.get_context();
            const [w, h] = area.get_surface_size();
            const cx = w / 2;
            const cy = h / 2 + 1;
            const s = 7.2;
            cr.moveTo(cx, cy - s);
            cr.curveTo(cx + s * 0.4, cy - s, cx + s * 0.65, cy - s * 0.3, cx + s, cy + s * 0.78);
            cr.curveTo(cx + s * 1.1, cy + s, cx + s * 0.75, cy + s * 1.05, cx + s * 0.55, cy + s * 0.8);
            cr.curveTo(cx + s * 0.3, cy + s * 0.45, cx + s * 0.22, cy + s * 0.12, cx, cy + s * 0.12);
            cr.curveTo(cx - s * 0.22, cy + s * 0.12, cx - s * 0.3, cy + s * 0.45, cx - s * 0.55, cy + s * 0.8);
            cr.curveTo(cx - s * 0.75, cy + s * 1.05, cx - s * 1.1, cy + s, cx - s, cy + s * 0.78);
            cr.curveTo(cx - s * 0.65, cy - s * 0.3, cx - s * 0.4, cy - s, cx, cy - s);
            cr.closePath();
            const g = new Cairo.LinearGradient(cx, cy - s, cx, cy + s);
            g.addColorStopRGBA(0.0, 0.98, 0.62, 0.12, 1.0);
            g.addColorStopRGBA(0.5, 0.24, 0.72, 0.42, 1.0);
            g.addColorStopRGBA(1.0, 0.24, 0.54, 0.98, 1.0);
            cr.setSource(g);
            cr.fill();
            cr.$dispose();
        });
        box.add_child(this._miniIcon);

        this._dot = new St.Widget({ style_class: 'ag-avatar-status-dot online', y_align: Clutter.ActorAlign.CENTER });
        box.add_child(this._dot);
        this.add_child(box);

        // Ironclad guard on this.menu so GNOME Shell's menuManager / ArcMenu / Overview / other extensions
        // can NEVER force our top-bar menu open unless user explicitly right-clicked this icon!
        this._menuAllowed = false;
        const origOpen = this.menu.open.bind(this.menu);
        const origClose = this.menu.close.bind(this.menu);
        this.menu.open = (animate) => {
            if (!this._menuAllowed)
                return;
            origOpen(animate);
        };
        this.menu.toggle = () => {};
        this.menu.close = (animate) => {
            this._menuAllowed = false;
            origClose(animate);
        };
        this.menu.actor.connect('notify::visible', () => {
            if (this.menu.actor.visible && !this._menuAllowed)
                this.menu.actor.hide();
        });

        this._buildMenu();
    }

    _buildMenu() {
        this._toggleItem = new PopupMenu.PopupMenuItem('Показать / Спрятать аватара');
        this._toggleItem.connect('activate', () => this._ext.toggleAvatar());
        this.menu.addMenuItem(this._toggleItem);

        const voiceItem = new PopupMenu.PopupMenuItem('🎙 Сказать голосом (Прав. Ctrl+Alt+Space)');
        voiceItem.connect('activate', () => this._ext.triggerVoice());
        this.menu.addMenuItem(voiceItem);

        const resumeItem = new PopupMenu.PopupMenuItem('↩ Продолжить прошлый чат');
        resumeItem.connect('activate', () => this._ext.submitText('давай продолжим с того где мы закончили прошлый раз'));
        this.menu.addMenuItem(resumeItem);

        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());

        const peekItem = new PopupMenu.PopupMenuItem('👀 Спрятаться за край экрана');
        peekItem.connect('activate', () => this._ext.peekAvatar());
        this.menu.addMenuItem(peekItem);

        const perchItem = new PopupMenu.PopupMenuItem('🪟 Посадить на активное окно');
        perchItem.connect('activate', () => this._ext.perchAvatar());
        this.menu.addMenuItem(perchItem);

        const memeItem = new PopupMenu.PopupMenuItem('🎭 Кинуть случайный мем (0 токенов)');
        memeItem.connect('activate', () => this._ext.triggerRandomMeme());
        this.menu.addMenuItem(memeItem);

        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());

        this._gameModeSwitch = new PopupMenu.PopupSwitchMenuItem('🎮 Игровой режим (0% GPU/CPU)', this._ext.getSettings().get_boolean('game-mode'));
        this._gameModeSwitch.connect('toggled', (_item, state) => {
            this._ext.getSettings().set_boolean('game-mode', state);
        });
        this.menu.addMenuItem(this._gameModeSwitch);

        this._muteSwitch = new PopupMenu.PopupSwitchMenuItem('Озвучка голосом (TTS)', this._ext.getSettings().get_string('tts-mode') !== 'off');
        this._muteSwitch.connect('toggled', (_item, state) => {
            this._ext.getSettings().set_string('tts-mode', state ? 'voice-only' : 'off');
        });
        this.menu.addMenuItem(this._muteSwitch);

        this._statsItem = new PopupMenu.PopupMenuItem('📊 Токены сегодня: 0', { reactive: false });
        this.menu.addMenuItem(this._statsItem);

        const prefsItem = new PopupMenu.PopupMenuItem('⚙ Настройки расширения...');
        prefsItem.connect('activate', () => this._ext.openPreferences());
        this.menu.addMenuItem(prefsItem);

        this.menu.connect('open-state-changed', (_m, open) => {
            if (open)
                this._refreshStatsLabel();
        });
    }

    _refreshStatsLabel() {
        const stats = this._ext.readTokenStats();
        this._statsItem.label.text = `📊 Токены сегодня: ${stats.today_tokens || 0} (0-токен команд: ${stats.zero_token_hits || 0})`;
    }

    setStatus(status) {
        this._dot.remove_style_class_name('online');
        this._dot.remove_style_class_name('listening');
        this._dot.remove_style_class_name('thinking');
        this._dot.remove_style_class_name('permission');
        if (status === 'listening')
            this._dot.add_style_class_name('listening');
        else if (status === 'thinking')
            this._dot.add_style_class_name('thinking');
        else if (status === 'permission')
            this._dot.add_style_class_name('permission');
        else
            this._dot.add_style_class_name('online');
    }

    // Strict click handling: LMB toggles avatar cleanly without ever opening menu;
    // ONLY explicit RMB on this indicator opens the panel dropdown!
    vfunc_event(event) {
        const type = event.type();
        if (type === Clutter.EventType.BUTTON_PRESS || type === Clutter.EventType.BUTTON_RELEASE) {
            const btn = event.get_button();
            if (btn === 1) {
                if (type === Clutter.EventType.BUTTON_PRESS) {
                    this.menu.close();
                    this._ext.toggleAvatar();
                }
                return Clutter.EVENT_STOP;
            }
            if (btn === 3) {
                if (type === Clutter.EventType.BUTTON_PRESS) {
                    if (this.menu.isOpen) {
                        this.menu.close(true);
                    } else {
                        this._menuAllowed = true;
                        this.menu.open(true);
                    }
                }
                return Clutter.EVENT_STOP;
            }
            return Clutter.EVENT_STOP;
        }
        // Ignore stray enter/focus/keyboard events that can accidentally pop menus on Overview toggle
        if (type === Clutter.EventType.KEY_PRESS || type === Clutter.EventType.KEY_RELEASE)
            return Clutter.EVENT_PROPAGATE;
        return super.vfunc_event(event);
    }
});

export default class AntigravityAvatarExtension extends Extension {
    enable() {
        this._settings = this.getSettings();
        this._daemonProc = null;
        this._daemonRestartId = 0;
        this._ctrlRightDown = false;
        this._altRightDown = false;
        this._lastVoiceChordMs = 0;
        this._overviewSignals = [];
        this._bgSettings = null;
        this._bgSignals = [];
        this._dndSelectionId = 0;
        this._dndMapId = 0;
        this._dndActive = false;

        this._bubble = new BubbleUI(this._settings, {
            onPermissionResolved: (reqId, decision) => {
                this._indicator?.setStatus('online');
                this._dbus?.emitPermissionResolved(reqId, decision);
                if (decision === 'ask')
                    this._physics?.focusWindowByQuery('antigravity');
            },
            onQuestionAnswered: (reqId, answer) => {
                this._dbus?.emitQuestionAnswered(reqId, answer);
            },
            onSubmitText: text => this.submitText(text),
            onVoiceClick: () => this.triggerVoice(),
            onTriggerRandomMeme: () => this.triggerRandomMeme(),
            onOpenDropzone: () => this._dbus?.emitDesktopEvent('open_dropzone', {}),
            onResumeSession: (id, source) => this._dbus?.emitResumeSessionRequested(id, source),
        });

        this._avatar = new AvatarActor(this._settings, {
            onPositionChanged: center => {
                this._bubble.updateAnchor(center);
                if (this._dndActive)
                    this._repositionAllDropCatchers();
            },
            onLeftClick: () => this.triggerVoice(),
            onRightClick: center => {
                this._bubble.updateAnchor(center);
                this._bubble.toggleQuickPopup(this._readRecentSessions());
            },
            onRapidPoke: () => {
                this._dbus?.emitDesktopEvent('rapid_poke', {});
            },
            onShaken: () => {
                this._dbus?.emitDesktopEvent('avatar_shaken', {});
            },
            onDropPayload: payload => {
                this._avatar.show();
                this._bubble.updateAnchor(this._avatar.getCenter());
                if (payload)
                    this.submitText(`Глянь вот это: ${payload}`);
            },
        });

        this._physics = new WindowPhysics(this._settings, this._avatar, {
            onContextChanged: state => {
                this._dbus?.emitDesktopEvent('context_changed', state);
                this._syncGameMode();
            },
            onWindowOpened: info => {
                if (!this._gameModeActive)
                    this._dbus?.emitDesktopEvent('window_opened', info);
            },
            onMprisStateChanged: playing => {
                if (this._gameModeActive)
                    return;
                if (playing && this._avatar.isVisible())
                    this._avatar.setEmotion('vibing', 0);
                else if (!playing)
                    this._avatar.setEmotion('neutral', 0);
                this._dbus?.emitDesktopEvent('mpris_changed', { playing });
            },
        });
        this._gameModeActive = false;

        this._dbus = new AvatarDBusBridge({
            show: () => this._avatar.show(),
            hide: () => {
                this._bubble.hideBubble();
                this._bubble.hideQuickPopup();
                this._avatar.hide();
            },
            peek: side => this._avatar.peekEdge(side),
            moveTo: (x, y) => this._avatar.moveTo(x, y),
            perchOnActiveWindow: () => this._physics.perchOnActiveWindow(),
            pointAt: (x, y, label, durationMs) => {
                this._avatar.pointAt(x, y, durationMs);
                this._bubble.updateAnchor(this._avatar.getCenter());
                if (label)
                    this._bubble.showThought(label, { header: '👉 Смотри сюда', durationMs });
            },
            pointAtWindow: (query, label) => {
                const target = this._physics.getWindowRectByQuery(query);
                if (!target)
                    return false;
                this._avatar.pointAt(target.x, target.y, 6500);
                this._bubble.updateAnchor(this._avatar.getCenter());
                if (label)
                    this._bubble.showThought(label, { header: '👉 Окно', durationMs: 6500 });
                return true;
            },
            focusWindow: query => this._physics.focusWindowByQuery(query),
            manageWindow: (action, query) => this._physics.manageWindow(action, query),
            switchWorkspace: target => this._physics.switchWorkspace(target),
            launchApp: query => this._physics.launchApp(query),
            listApps: () => this._physics.listApps(),
            listWindows: () => this._physics.listWindows(),
            mediaControl: cmd => this._physics.mediaControl(cmd),
            getClipboard: cb => {
                try {
                    St.Clipboard.get_default().get_text(St.ClipboardType.CLIPBOARD, (_clip, text) => {
                        cb(text || '');
                    });
                } catch (_e) {
                    cb('');
                }
            },
            setClipboard: text => {
                try {
                    St.Clipboard.get_default().set_text(St.ClipboardType.CLIPBOARD, String(text || ''));
                    return true;
                } catch (_e) {
                    return false;
                }
            },
            takeScreenshot: (outPath, cb) => {
                try {
                    const file = Gio.File.new_for_path(outPath);
                    const stream = file.replace(null, false, Gio.FileCreateFlags.REPLACE_DESTINATION, null);
                    const shooter = new Shell.Screenshot();
                    shooter.screenshot(false, stream).then(() => {
                        try { stream.close(null); } catch (_e) {}
                        cb(true);
                    }).catch(() => {
                        try { stream.close(null); } catch (_e) {}
                        cb(false);
                    });
                } catch (_e) {
                    cb(false);
                }
            },
            say: (text, emotion, durationMs) => {
                if (!this._avatar.isVisible())
                    this._avatar.show();
                this._avatar.setEmotion(emotion, durationMs);
                this._bubble.updateAnchor(this._avatar.getCenter());
                this._bubble.showThought(text, { durationMs });
            },
            triggerMeme: (emotion, caption, stickerPath, durationMs) => {
                if (!this._settings.get_boolean('memes-enabled'))
                    return;
                if (this._physics.isFullscreen() && !this._settings.get_boolean('memes-in-fullscreen'))
                    return;
                if (!this._avatar.isVisible())
                    this._avatar.show();
                this._avatar.setEmotion(emotion, durationMs);
                this._bubble.updateAnchor(this._avatar.getCenter());
                if (caption || stickerPath) {
                    this._bubble.showThought(caption || '', {
                        header: '🎭',
                        stickerPath,
                        mode: 'meme',
                        durationMs,
                    });
                }
            },
            setStatus: status => {
                this._indicator?.setStatus(status);
                this._avatar.setListening(status === 'listening');
                this._avatar.setThinking(status === 'thinking');
            },
            askPermission: (reqId, summary, detail, timeoutSec) => {
                if (!this._avatar.isVisible())
                    this._avatar.show();
                this._avatar.setEmotion('permission', timeoutSec * 1000);
                this._indicator?.setStatus('permission');
                this._bubble.updateAnchor(this._avatar.getCenter());
                this._bubble.showPermission(reqId, summary, detail, timeoutSec);
            },
            resolvePermission: decision => this._bubble.resolveActivePermission(decision),
            askQuestion: (reqId, question, options) => {
                if (!this._avatar.isVisible())
                    this._avatar.show();
                this._avatar.setEmotion('thinking', 15000);
                this._bubble.updateAnchor(this._avatar.getCenter());
                this._bubble.showChoice(reqId, question, options);
            },
            getDesktopState: () => this._physics.getDesktopState(),
        });

        this._indicator = new AvatarPanelIndicator(this);
        Main.panel.addToStatusArea('antigravity-avatar', this._indicator, 1, 'right');
        // Detach from panel menuManager scrubbing so opening ArcMenu / App Grid never triggers our dropdown
        try {
            Main.panel.menuManager.removeMenu(this._indicator.menu);
        } catch (_e) {
            // ignore
        }

        // Automatically dismiss ALL popups & menu when entering or leaving Overview / App Grid
        for (const sig of ['showing', 'shown', 'hiding', 'hidden']) {
            const id = Main.overview.connect(sig, () => {
                this._bubble?.hideQuickPopup();
                this._bubble?.hideBubble();
                this._indicator?.menu?.close(false);
            });
            this._overviewSignals.push(id);
        }

        // Watch desktop wallpaper changes (0 tokens!)
        try {
            this._bgSettings = new Gio.Settings({ schema_id: 'org.gnome.desktop.background' });
            for (const k of ['changed::picture-uri', 'changed::picture-uri-dark']) {
                const id = this._bgSettings.connect(k, () => {
                    this._dbus?.emitDesktopEvent('wallpaper_changed', {});
                });
                this._bgSignals.push(id);
            }
        } catch (_e) {
            this._bgSettings = null;
        }

        const visualKeys = new Set([
            'avatar-size', 'avatar-opacity', 'show-in-fullscreen',
            'liquid-metal-avatar', 'avatar-color-theme', 'avatar-blur-radius',
            'avatar-metal-strength', 'avatar-rim-glow',
            'liquid-glass-popups', 'popup-blur-radius', 'popup-refraction',
            'popup-bg-opacity', 'popup-tint-style', 'popup-border-radius',
            'popup-border-width', 'popup-border-opacity',
        ]);
        this._settingsSigId = this._settings.connect('changed', (_s, key) => {
            if (key === 'game-mode' || key === 'game-mode-auto-fullscreen') {
                this._syncGameMode();
                this._indicator?._gameModeSwitch?.setToggleState(this._settings.get_boolean('game-mode'));
            } else if (visualKeys.has(key) && !this._gameModeActive) {
                this._avatar.refreshSettings();
                this._bubble.reattachChrome();
            }
            this._dbus?.emitDesktopEvent('settings_changed', { key });
        });

        this._bindHotkeys();
        this._connectWaylandDndCatcher();
        this._spawnDaemon();

        if (this._settings.get_boolean('avatar-visible'))
            this._avatar.show();
        this._syncGameMode();
    }

    _positionDropCatcherWindow(win) {
        if (!win || !this._avatar)
            return;
        const c = this._avatar.getCenter();
        const box = Math.round(c.size + 48);
        const x = Math.round(c.x - box / 2);
        const y = Math.round(c.y - box / 2);
        try {
            win.make_above();
            win.stick();
            win.move_resize_frame(false, x, y, box, box);
        } catch (_e) {
            // ignore
        }
    }

    _repositionAllDropCatchers() {
        for (const actor of global.get_window_actors()) {
            const w = actor.meta_window;
            if (w && (w.get_title?.() === '__ag_avatar_drop__' || (w.get_wm_class?.() || '').toLowerCase().includes('dropcatcher')))
                this._positionDropCatcherWindow(w);
        }
    }

    _connectWaylandDndCatcher() {
        // 1. Snap our invisible GTK4 DropCatcher window pixel-for-pixel onto the Avatar whenever it maps
        this._dndMapId = global.window_manager.connect('map', (_wm, actor) => {
            const win = actor?.meta_window;
            if (!win)
                return;
            const title = win.get_title?.() || '';
            const cls = (win.get_wm_class?.() || '').toLowerCase();
            if (title === '__ag_avatar_drop__' || cls.includes('dropcatcher')) {
                this._positionDropCatcherWindow(win);
                GLib.idle_add(GLib.PRIORITY_DEFAULT, () => {
                    this._positionDropCatcherWindow(win);
                    return GLib.SOURCE_REMOVE;
                });
            }
        });

        // 2. Detect ANY external Wayland / XWayland drag-and-drop start & end via Mutter's Selection API
        try {
            const selection = global.display.get_selection?.();
            const dndType = Meta.SelectionType?.SELECTION_DND ?? 2;
            if (selection) {
                this._dndSelectionId = selection.connect('owner-changed', (_sel, selType, source) => {
                    if (selType !== dndType)
                        return;
                    const active = Boolean(source) &&
                        this._avatar?.isVisible() &&
                        !this._gameModeActive &&
                        !Main.overview.visible;

                    if (active === this._dndActive)
                        return;
                    this._dndActive = active;

                    // Make avatar pass-through during DnD so cursor & drop pass straight through it into DropCatcher!
                    this._avatar?.setInputPassThrough(active);

                    if (active) {
                        const c = this._avatar.getCenter();
                        const box = Math.round(c.size + 48);
                        this._dbus?.emitDesktopEvent('dnd_state', { active: true, width: box, height: box });
                        this._repositionAllDropCatchers();
                    } else {
                        this._dbus?.emitDesktopEvent('dnd_state', { active: false });
                    }
                });
            }
        } catch (_e) {
            // ignore
        }
    }

    _syncGameMode() {
        if (!this._settings || !this._physics)
            return;
        const manual = this._settings.get_boolean('game-mode');
        const autoFs = this._settings.get_boolean('game-mode-auto-fullscreen') && this._physics.isFullscreen();
        const active = manual || autoFs;
        if (active === this._gameModeActive)
            return;

        this._gameModeActive = active;
        this._avatar?.setSuspended(active);
        this._physics?.setSuspended(active);
        if (active) {
            this._bubble?.hideBubble();
            this._bubble?.hideQuickPopup();
        }
        this._dbus?.emitDesktopEvent('game_mode', { active });
    }

    _bindHotkeys() {
        // Fallback standard keybindings
        Main.wm.addKeybinding(
            'hotkey-voice',
            this._settings,
            Meta.KeyBindingFlags.NONE,
            Shell.ActionMode.NORMAL | Shell.ActionMode.OVERVIEW,
            () => {
                if (!this._settings.get_boolean('voice-use-right-ctrl-alt-space'))
                    this.triggerVoice();
            }
        );
        Main.wm.addKeybinding(
            'hotkey-toggle',
            this._settings,
            Meta.KeyBindingFlags.NONE,
            Shell.ActionMode.NORMAL | Shell.ActionMode.OVERVIEW,
            () => this.toggleAvatar()
        );

        // Exact Right Ctrl + Right Alt + Space chord via stage captured-event
        this._keyCaptureId = global.stage.connect('captured-event', (_stage, event) => {
            if (!this._settings.get_boolean('voice-use-right-ctrl-alt-space'))
                return Clutter.EVENT_PROPAGATE;

            const type = event.type();
            if (type !== Clutter.EventType.KEY_PRESS && type !== Clutter.EventType.KEY_RELEASE)
                return Clutter.EVENT_PROPAGATE;

            const sym = event.get_key_symbol();
            const isCtrlR = sym === Clutter.KEY_Control_R;
            const isAltR = sym === Clutter.KEY_Alt_R || sym === Clutter.KEY_ISO_Level3_Shift;
            const isSpace = sym === Clutter.KEY_space;

            if (type === Clutter.EventType.KEY_PRESS) {
                if (isCtrlR)
                    this._ctrlRightDown = true;
                else if (isAltR)
                    this._altRightDown = true;
                else if (isSpace && this._ctrlRightDown && this._altRightDown) {
                    const now = Date.now();
                    if (now - this._lastVoiceChordMs > 400) {
                        this._lastVoiceChordMs = now;
                        this.triggerVoice();
                    }
                    return Clutter.EVENT_STOP;
                }
            } else if (type === Clutter.EventType.KEY_RELEASE) {
                if (isCtrlR)
                    this._ctrlRightDown = false;
                else if (isAltR)
                    this._altRightDown = false;
            }
            return Clutter.EVENT_PROPAGATE;
        });
    }

    _spawnDaemon() {
        const home = GLib.get_home_dir();
        const venvPy = `${home}/.local/share/antigravity-avatar/.venv/bin/python`;
        const pythonBin = GLib.file_test(venvPy, GLib.FileTest.IS_EXECUTABLE) ? venvPy : '/usr/bin/python3';
        const daemonScript = `${this.path}/daemon/avatar_daemon.py`;

        if (!GLib.file_test(daemonScript, GLib.FileTest.EXISTS))
            return;

        try {
            this._daemonProc = Gio.Subprocess.new(
                [pythonBin, daemonScript],
                Gio.SubprocessFlags.NONE
            );
            this._daemonProc.wait_async(null, (proc, res) => {
                try {
                    proc.wait_finish(res);
                } catch (_e) {
                    // ignore
                }
                if (this._daemonProc === proc) {
                    this._daemonProc = null;
                    this._daemonRestartId = GLib.timeout_add_seconds(GLib.PRIORITY_LOW, 5, () => {
                        this._daemonRestartId = 0;
                        if (this._settings)
                            this._spawnDaemon();
                        return GLib.SOURCE_REMOVE;
                    });
                }
            });
        } catch (e) {
            console.error(`[antigravity-avatar] Failed to spawn daemon: ${e.message}`);
        }
    }

    _readJsonFile(path, fallback) {
        try {
            const [ok, bytes] = GLib.file_get_contents(path);
            if (!ok)
                return fallback;
            const str = new TextDecoder().decode(bytes);
            return JSON.parse(str);
        } catch (_e) {
            return fallback;
        }
    }

    _readRecentSessions() {
        return this._readJsonFile(`${GLib.get_home_dir()}/.local/share/antigravity-avatar/recent_sessions.json`, []);
    }

    readTokenStats() {
        return this._readJsonFile(`${GLib.get_home_dir()}/.local/share/antigravity-avatar/stats.json`, {
            today_tokens: 0,
            zero_token_hits: 0,
        });
    }

    toggleAvatar() {
        if (this._avatar.isVisible()) {
            this._bubble.hideBubble();
            this._bubble.hideQuickPopup();
            this._avatar.hide();
        } else {
            this._avatar.show();
            this._avatar.setEmotion('happy', 2200);
        }
    }

    peekAvatar() {
        this._avatar.peekEdge('right');
    }

    perchAvatar() {
        if (!this._avatar.isVisible())
            this._avatar.show();
        this._physics.perchOnActiveWindow();
    }

    triggerVoice() {
        if (!this._avatar.isVisible())
            this._avatar.show();
        this._dbus?.emitVoiceTriggerPressed();
    }

    submitText(text) {
        if (!this._avatar.isVisible())
            this._avatar.show();
        this._dbus?.emitTextSubmitted(text, '');
    }

    triggerRandomMeme() {
        this._dbus?.emitDesktopEvent('manual_meme', {});
    }

    disable() {
        if (this._daemonRestartId) {
            GLib.source_remove(this._daemonRestartId);
            this._daemonRestartId = 0;
        }
        if (this._daemonProc) {
            try {
                this._daemonProc.force_exit();
            } catch (_e) {
                // ignore
            }
            this._daemonProc = null;
        }

        if (this._keyCaptureId) {
            global.stage.disconnect(this._keyCaptureId);
            this._keyCaptureId = 0;
        }
        if (this._dndMapId) {
            try { global.window_manager.disconnect(this._dndMapId); } catch (_e) {}
            this._dndMapId = 0;
        }
        if (this._dndSelectionId) {
            try { global.display.get_selection?.()?.disconnect(this._dndSelectionId); } catch (_e) {}
            this._dndSelectionId = 0;
        }
        for (const id of this._overviewSignals) {
            try { Main.overview.disconnect(id); } catch (_e) {}
        }
        this._overviewSignals = [];

        if (this._bgSettings) {
            for (const id of this._bgSignals) {
                try { this._bgSettings.disconnect(id); } catch (_e) {}
            }
            this._bgSignals = [];
            this._bgSettings = null;
        }

        try {
            Main.wm.removeKeybinding('hotkey-voice');
            Main.wm.removeKeybinding('hotkey-toggle');
        } catch (_e) {
            // ignore
        }

        if (this._settingsSigId && this._settings) {
            this._settings.disconnect(this._settingsSigId);
            this._settingsSigId = 0;
        }

        this._dbus?.destroy();
        this._physics?.destroy();
        this._bubble?.destroy();
        this._avatar?.destroy();
        this._indicator?.destroy();

        this._dbus = null;
        this._physics = null;
        this._bubble = null;
        this._avatar = null;
        this._indicator = null;
        this._settings = null;
    }
}
