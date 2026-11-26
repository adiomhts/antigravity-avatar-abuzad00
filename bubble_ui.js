import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import { LiquidGlassSurface } from './liquid_glass.js';

function clamp(v, lo, hi) {
    return Math.max(lo, Math.min(hi, v));
}

export class BubbleUI {
    constructor(settings, callbacks) {
        this._settings = settings;
        this._cb = callbacks || {};

        this._hideTimerId = 0;
        this._permCountdownId = 0;
        this._activePermissionId = null;
        this._activeQuestionId = null;
        this._anchor = { x: 200, y: 200, size: 84 };

        // 1. Thought / Meme / Permission bubble with Liquid Glass + standard popup-menu-content classes
        this._bubbleWrapper = new St.Widget({
            name: 'antigravity-avatar-bubble-wrapper',
            layout_manager: new Clutter.BinLayout(),
            reactive: true,
            visible: false,
        });
        this._bubbleGlass = new LiquidGlassSurface();
        this._bubbleWrapper.add_child(this._bubbleGlass.actor);

        this._bubble = new St.BoxLayout({
            name: 'antigravity-avatar-bubble',
            style_class: 'ag-bubble-container',
            vertical: true,
            reactive: true,
        });
        this._bubbleWrapper.add_child(this._bubble);

        this._headerLabel = new St.Label({
            style_class: 'ag-bubble-header',
            visible: false,
        });
        this._bubble.add_child(this._headerLabel);

        this._stickerBin = new St.Bin({
            visible: false,
            x_align: Clutter.ActorAlign.CENTER,
        });
        this._bubble.add_child(this._stickerBin);

        this._textLabel = new St.Label({
            style_class: 'ag-bubble-text',
        });
        this._textLabel.clutter_text.line_wrap = true;
        this._textLabel.clutter_text.ellipsize = 0;
        this._bubble.add_child(this._textLabel);

        this._subLabel = new St.Label({
            style_class: 'ag-bubble-subtext',
            visible: false,
        });
        this._subLabel.clutter_text.line_wrap = true;
        this._bubble.add_child(this._subLabel);

        this._actionsBox = new St.BoxLayout({
            style_class: 'ag-bubble-actions',
            vertical: false,
            visible: false,
        });
        this._bubble.add_child(this._actionsBox);

        this._bubble.connect('button-press-event', (_a, event) => {
            if (event.get_button() === 3) {
                this.hideBubble();
                return Clutter.EVENT_STOP;
            }
            return Clutter.EVENT_PROPAGATE;
        });

        // 2. Right-click Quick Input & Recent Chats popup with Liquid Glass
        this._quickWrapper = new St.Widget({
            name: 'antigravity-avatar-quick-wrapper',
            layout_manager: new Clutter.BinLayout(),
            reactive: true,
            visible: false,
        });
        this._quickGlass = new LiquidGlassSurface();
        this._quickWrapper.add_child(this._quickGlass.actor);

        this._quickPopup = new St.BoxLayout({
            name: 'antigravity-avatar-quick-popup',
            style_class: 'ag-quick-popup',
            vertical: true,
            reactive: true,
        });
        this._quickWrapper.add_child(this._quickPopup);
        this._buildQuickPopup();

        this._attachChrome();
    }

    _attachChrome() {
        const trackFullscreen = !this._settings.get_boolean('show-in-fullscreen');
        Main.layoutManager.addTopChrome(this._bubbleWrapper, {
            affectsInputRegion: true,
            trackFullscreen,
        });
        Main.layoutManager.addTopChrome(this._quickWrapper, {
            affectsInputRegion: true,
            trackFullscreen,
        });
        this._syncGlass();
    }

    _syncGlass() {
        const wantGlass = this._settings.get_boolean('liquid-glass-popups');
        const blurRadius = this._settings.get_int('popup-blur-radius');
        const refraction = this._settings.get_double('popup-refraction');
        const bgOpacity = this._settings.get_double('popup-bg-opacity');
        const tintStyle = this._settings.get_string('popup-tint-style');
        const borderRadius = this._settings.get_int('popup-border-radius');
        const borderWidth = this._settings.get_int('popup-border-width');
        const borderOpacity = this._settings.get_double('popup-border-opacity');

        const bgMap = {
            dark: '16, 18, 26',
            light: '240, 244, 250',
            midnight: '14, 24, 52',
            purple: '32, 16, 54',
            clear: '255, 255, 255',
        };
        const rgb = bgMap[tintStyle] || bgMap.dark;
        const borderRgb = tintStyle === 'light' ? '0, 0, 0' : '255, 255, 255';
        const textColor = tintStyle === 'light' ? '#111827' : '#ffffff';

        for (const [glass, box] of [[this._bubbleGlass, this._bubble], [this._quickGlass, this._quickPopup]]) {
            let ok = false;
            if (wantGlass) {
                ok = glass.ensureAttached({
                    blurRadius,
                    refraction,
                    bgOpacity,
                    tintStyle,
                    borderRadius,
                });
                glass.actor.visible = ok;
            } else {
                glass.detach();
                glass.actor.visible = false;
            }
            const effAlpha = ok ? Math.min(bgOpacity, 0.45) : Math.max(bgOpacity, 0.82);
            box.set_style(
                `background-color: rgba(${rgb}, ${effAlpha.toFixed(2)}); ` +
                `border-radius: ${borderRadius}px; ` +
                `border: ${borderWidth}px solid rgba(${borderRgb}, ${borderOpacity.toFixed(2)}); ` +
                `color: ${textColor};`
            );
        }
    }

    reattachChrome() {
        try {
            Main.layoutManager.removeChrome(this._bubbleWrapper);
            Main.layoutManager.removeChrome(this._quickWrapper);
        } catch (_e) {
            // ignore
        }
        this._attachChrome();
    }

    _buildQuickPopup() {
        const title = new St.Label({
            style_class: 'ag-bubble-header',
            text: 'Antigravity Аватар — Быстрый ввод',
        });
        this._quickPopup.add_child(title);

        this._entry = new St.Entry({
            style_class: 'ag-quick-entry',
            hint_text: 'Команда, вопрос, музыка, окна или agy...',
            can_focus: true,
            x_expand: true,
        });
        this._entry.clutter_text.connect('activate', () => {
            const text = this._entry.get_text().trim();
            if (text) {
                this._entry.set_text('');
                this.hideQuickPopup();
                this._cb.onSubmitText?.(text);
            }
        });
        this._quickPopup.add_child(this._entry);

        const row = new St.BoxLayout({ style_class: 'ag-bubble-actions', vertical: false });
        const voiceBtn = new St.Button({ style_class: 'ag-bubble-btn allow', label: '🎙 Голос' });
        voiceBtn.connect('clicked', () => {
            this.hideQuickPopup();
            this._cb.onVoiceClick?.();
        });
        const resumeBtn = new St.Button({ style_class: 'ag-bubble-btn', label: '↩ Прошлый чат' });
        resumeBtn.connect('clicked', () => {
            this.hideQuickPopup();
            this._cb.onSubmitText?.('давай продолжим с того где мы закончили прошлый раз');
        });
        const memeBtn = new St.Button({ style_class: 'ag-bubble-btn', label: '🎭 Мем' });
        memeBtn.connect('clicked', () => {
            this.hideQuickPopup();
            this._cb.onTriggerRandomMeme?.();
        });
        const dropBtn = new St.Button({ style_class: 'ag-bubble-btn', label: '📥 Файл' });
        dropBtn.connect('clicked', () => {
            this.hideQuickPopup();
            this._cb.onOpenDropzone?.();
        });
        const closeBtn = new St.Button({ style_class: 'ag-bubble-btn', label: '✕' });
        closeBtn.connect('clicked', () => this.hideQuickPopup());

        row.add_child(voiceBtn);
        row.add_child(resumeBtn);
        row.add_child(memeBtn);
        row.add_child(dropBtn);
        row.add_child(closeBtn);
        this._quickPopup.add_child(row);

        this._sessionsBox = new St.BoxLayout({ vertical: true, style: 'spacing: 4px; margin-top: 6px;' });
        this._quickPopup.add_child(this._sessionsBox);
    }

    updateAnchor(center) {
        this._anchor = center;
        if (this._bubbleWrapper.visible)
            this._positionWidget(this._bubbleWrapper, this._bubble, this._bubbleGlass, true);
        if (this._quickWrapper.visible)
            this._positionWidget(this._quickWrapper, this._quickPopup, this._quickGlass, false);
    }

    _positionWidget(wrapper, innerBox, _glass, above = true) {
        const monitors = Main.layoutManager.monitors || [];
        let monitor = Main.layoutManager.primaryMonitor;
        for (const m of monitors) {
            if (this._anchor.x >= m.x && this._anchor.x < m.x + m.width &&
                this._anchor.y >= m.y && this._anchor.y < m.y + m.height) {
                monitor = m;
                break;
            }
        }
        if (!monitor)
            return;

        // Let Clutter.BinLayout automatically stretch glass.actor to 100% of innerBox's exact allocation!
        const [, natW] = innerBox.get_preferred_width(-1);
        const [, natH] = innerBox.get_preferred_height(natW);
        const w = Math.max(160, Math.min(natW, 350));
        const h = Math.max(48, natH);

        let x = this._anchor.x - w / 2;
        let y = above
            ? this._anchor.y - this._anchor.size * 0.65 - h - 12
            : this._anchor.y + this._anchor.size * 0.65 + 12;

        if (y < monitor.y + 40)
            y = this._anchor.y + this._anchor.size * 0.65 + 12;
        if (y + h > monitor.y + monitor.height - 20)
            y = monitor.y + monitor.height - h - 20;

        x = clamp(x, monitor.x + 16, monitor.x + monitor.width - w - 16);
        wrapper.set_position(Math.round(x), Math.round(y));
    }

    _clearTimers() {
        if (this._hideTimerId) {
            GLib.source_remove(this._hideTimerId);
            this._hideTimerId = 0;
        }
        if (this._permCountdownId) {
            GLib.source_remove(this._permCountdownId);
            this._permCountdownId = 0;
        }
    }

    _setSticker(stickerPath) {
        this._stickerBin.set_child(null);
        if (!stickerPath) {
            this._stickerBin.visible = false;
            return;
        }
        const file = Gio.File.new_for_path(stickerPath);
        if (!file.query_exists(null)) {
            this._stickerBin.visible = false;
            return;
        }
        const icon = new St.Icon({
            gicon: new Gio.FileIcon({ file }),
            icon_size: 96,
            style_class: 'ag-bubble-sticker',
        });
        this._stickerBin.set_child(icon);
        this._stickerBin.visible = true;
    }

    showThought(text, { header = '', subtext = '', stickerPath = '', mode = 'normal', durationMs = 6000 } = {}) {
        if (Main.overview.visible)
            return;
        this._clearTimers();
        this._activePermissionId = null;
        this._activeQuestionId = null;

        this._bubble.remove_style_class_name('meme-mode');
        this._bubble.remove_style_class_name('permission-mode');
        this._headerLabel.remove_style_class_name('meme');
        this._headerLabel.remove_style_class_name('permission');

        if (mode === 'meme') {
            this._bubble.add_style_class_name('meme-mode');
            this._headerLabel.add_style_class_name('meme');
        }

        const maxChars = this._settings.get_int('bubble-max-chars');
        const trimmed = text.length > maxChars ? `${text.slice(0, maxChars - 1)}…` : text;

        this._headerLabel.text = header;
        this._headerLabel.visible = Boolean(header);
        this._setSticker(stickerPath);
        this._textLabel.text = trimmed;
        this._subLabel.text = subtext;
        this._subLabel.visible = Boolean(subtext);

        this._actionsBox.destroy_all_children();
        this._actionsBox.visible = false;

        this._syncGlass();
        this._bubbleWrapper.visible = true;
        this._positionWidget(this._bubbleWrapper, this._bubble, this._bubbleGlass, true);

        if (durationMs > 0) {
            this._hideTimerId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, durationMs, () => {
                this._hideTimerId = 0;
                this.hideBubble();
                return GLib.SOURCE_REMOVE;
            });
        }
    }

    showPermission(requestId, summary, detail, timeoutSec = 25) {
        this._clearTimers();
        this._activePermissionId = requestId;
        this._activeQuestionId = null;

        this._bubble.remove_style_class_name('meme-mode');
        this._bubble.add_style_class_name('permission-mode');
        this._headerLabel.remove_style_class_name('meme');
        this._headerLabel.add_style_class_name('permission');

        this._setSticker('');
        let remaining = Math.max(5, timeoutSec);
        this._headerLabel.text = `⚠️ Нужно разрешение (${remaining}с)`;
        this._headerLabel.visible = true;
        this._textLabel.text = summary;
        this._subLabel.text = detail || '';
        this._subLabel.visible = Boolean(detail);

        this._actionsBox.destroy_all_children();

        const allowBtn = new St.Button({ style_class: 'ag-bubble-btn allow', label: 'Разрешить ✅' });
        allowBtn.connect('clicked', () => this.resolveActivePermission('allow'));

        const denyBtn = new St.Button({ style_class: 'ag-bubble-btn deny', label: 'Отклонить ❌' });
        denyBtn.connect('clicked', () => this.resolveActivePermission('deny'));

        const focusBtn = new St.Button({ style_class: 'ag-bubble-btn', label: 'В окне ↗' });
        focusBtn.connect('clicked', () => this.resolveActivePermission('ask'));

        this._actionsBox.add_child(allowBtn);
        this._actionsBox.add_child(denyBtn);
        this._actionsBox.add_child(focusBtn);
        this._actionsBox.visible = true;

        this._syncGlass();
        this._bubbleWrapper.visible = true;
        this._positionWidget(this._bubbleWrapper, this._bubble, this._bubbleGlass, true);

        this._permCountdownId = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 1, () => {
            remaining -= 1;
            if (remaining <= 0) {
                this._permCountdownId = 0;
                this.resolveActivePermission('ask');
                return GLib.SOURCE_REMOVE;
            }
            this._headerLabel.text = `⚠️ Нужно разрешение (${remaining}с)`;
            return GLib.SOURCE_CONTINUE;
        });
    }

    hasActivePermission() {
        return Boolean(this._activePermissionId);
    }

    resolveActivePermission(decision) {
        const reqId = this._activePermissionId;
        if (!reqId)
            return false;
        this._clearTimers();
        this._activePermissionId = null;
        this.hideBubble();
        this._cb.onPermissionResolved?.(reqId, decision);
        return true;
    }

    showChoice(requestId, question, options = []) {
        this._clearTimers();
        this._activePermissionId = null;
        this._activeQuestionId = requestId;

        this._bubble.remove_style_class_name('meme-mode');
        this._bubble.remove_style_class_name('permission-mode');
        this._headerLabel.text = '💬 Вопрос от Antigravity';
        this._headerLabel.visible = true;
        this._setSticker('');
        this._textLabel.text = question;
        this._subLabel.visible = false;

        this._actionsBox.destroy_all_children();
        const safeOpts = options.length > 0 ? options.slice(0, 4) : ['Да', 'Нет'];
        for (const opt of safeOpts) {
            const btn = new St.Button({ style_class: 'ag-bubble-btn', label: String(opt) });
            btn.connect('clicked', () => {
                const qid = this._activeQuestionId;
                this._activeQuestionId = null;
                this.hideBubble();
                this._cb.onQuestionAnswered?.(qid, String(opt));
            });
            this._actionsBox.add_child(btn);
        }
        this._actionsBox.visible = true;
        this._syncGlass();
        this._bubbleWrapper.visible = true;
        this._positionWidget(this._bubbleWrapper, this._bubble, this._bubbleGlass, true);
    }

    hideBubble() {
        this._clearTimers();
        this._bubbleWrapper.visible = false;
    }

    toggleQuickPopup(sessions = []) {
        if (Main.overview.visible) {
            this.hideQuickPopup();
            return;
        }
        if (this._quickWrapper.visible) {
            this.hideQuickPopup();
            return;
        }
        this._sessionsBox.destroy_all_children();
        if (sessions.length > 0) {
            const lbl = new St.Label({
                style_class: 'ag-bubble-subtext',
                text: 'Недавние чаты (клик чтобы продолжить):',
            });
            this._sessionsBox.add_child(lbl);
            for (const s of sessions.slice(0, 4)) {
                const btn = new St.Button({
                    style_class: 'ag-quick-session-btn',
                    label: `${s.source === 'avatar' ? '🤖' : '⚡'} ${s.title || s.id}`,
                    x_expand: true,
                });
                btn.connect('clicked', () => {
                    this.hideQuickPopup();
                    this._cb.onResumeSession?.(s.id, s.source);
                });
                this._sessionsBox.add_child(btn);
            }
        }
        this._syncGlass();
        this._quickWrapper.visible = true;
        this._positionWidget(this._quickWrapper, this._quickPopup, this._quickGlass, false);
        global.stage.set_key_focus(this._entry.clutter_text);
    }

    hideQuickPopup() {
        this._quickWrapper.visible = false;
    }

    destroy() {
        this._clearTimers();
        this._bubbleGlass?.destroy();
        this._quickGlass?.destroy();
        try {
            Main.layoutManager.removeChrome(this._bubbleWrapper);
            Main.layoutManager.removeChrome(this._quickWrapper);
        } catch (_e) {
            // ignore
        }
        this._bubbleWrapper.destroy();
        this._quickWrapper.destroy();
    }
}
