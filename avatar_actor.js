import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import { LiquidMetalAvatarSurface } from './liquid_glass.js';
import { paintAvatar, paintPointerArrow } from './meme_renderer.js';

const PADDING = 28;

function clamp(v, lo, hi) {
    return Math.max(lo, Math.min(hi, v));
}

function getMonitorAt(x, y) {
    const monitors = Main.layoutManager.monitors || [];
    for (const m of monitors) {
        if (x >= m.x && x < m.x + m.width && y >= m.y && y < m.y + m.height)
            return m;
    }
    return Main.layoutManager.primaryMonitor;
}

function getTotalBounds() {
    const monitors = Main.layoutManager.monitors || [];
    if (monitors.length === 0) {
        const pm = Main.layoutManager.primaryMonitor;
        return pm
            ? { minX: pm.x, minY: pm.y, maxX: pm.x + pm.width, maxY: pm.y + pm.height }
            : { minX: 0, minY: 0, maxX: 1920, maxY: 1080 };
    }
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (const m of monitors) {
        minX = Math.min(minX, m.x);
        minY = Math.min(minY, m.y);
        maxX = Math.max(maxX, m.x + m.width);
        maxY = Math.max(maxY, m.y + m.height);
    }
    return { minX, minY, maxX, maxY };
}

export class AvatarActor {
    constructor(settings, callbacks) {
        this._settings = settings;
        this._cb = callbacks || {};

        this._size = settings.get_int('avatar-size');
        this._x = 120;
        this._y = 120;
        this._prevX = 120;
        this._prevY = 120;
        this._targetX = 120;
        this._targetY = 120;
        this._visible = false;
        this._peeking = false;
        this._inputPassThrough = false;
        this._dragging = false;
        this._dragMoved = false;
        this._dragOffsetX = 0;
        this._dragOffsetY = 0;
        this._rapidClicks = [];

        // Spring-pendulum leg physics + circular shake detector
        this._legLagX = 0;
        this._legLagY = 0;
        this._legVelX = 0;
        this._legVelY = 0;
        this._shakeEnergy = 0;
        this._prevDragAngle = null;
        this._lastShakeTriggerMs = 0;

        this._state = {
            emotion: 'neutral',
            emotionAge: 0,
            blink: 0,
            lookX: 0,
            lookY: 0,
            listening: false,
            thinking: false,
            micLevel: 0.3,
            time: 0,
            bobY: 0,
            tilt: 0,
            squashX: 1.0,
            squashY: 1.0,
            legLagX: 0,
            legLagY: 0,
            opacity: settings.get_double('avatar-opacity'),
            liquidMetalActive: false,
        };

        this._pointerTarget = null;
        this._emotionResetId = 0;
        this._blinkTimerId = 0;
        this._animTimerId = 0;
        this._lastTickUs = GLib.get_monotonic_time();

        this.actor = new St.Widget({
            name: 'antigravity-avatar-actor',
            reactive: true,
            track_hover: true,
            visible: false,
            layout_manager: new Clutter.BinLayout(),
        });

        // Shape-masked Liquid Metal & BMS Blur layer behind the Cairo glaze
        this._liquidMetal = new LiquidMetalAvatarSurface();
        this.actor.add_child(this._liquidMetal.actor);

        this._canvas = new St.DrawingArea({
            reactive: false,
        });
        this._canvas.connect('repaint', area => {
            const cr = area.get_context();
            const [w, h] = area.get_surface_size();
            paintAvatar(cr, w, h, this._state);
            cr.$dispose();
        });
        this.actor.add_child(this._canvas);

        this._arrowActor = new St.DrawingArea({
            name: 'antigravity-avatar-pointer-arrow',
            reactive: false,
            visible: false,
            width: 56,
            height: 56,
        });
        this._arrowAngle = 0;
        this._arrowActor.connect('repaint', area => {
            const cr = area.get_context();
            const [w, h] = area.get_surface_size();
            const pulse = Math.sin(this._state.time * 8.0);
            paintPointerArrow(cr, w, h, this._arrowAngle, pulse);
            cr.$dispose();
        });

        this._applySize();
        this._attachChrome();
        this._connectInput();
        this._scheduleBlink();
        this._startAnimationLoop();
    }

    _attachChrome() {
        const trackFullscreen = !this._settings.get_boolean('show-in-fullscreen');
        Main.layoutManager.addTopChrome(this.actor, {
            affectsInputRegion: !this._inputPassThrough,
            trackFullscreen,
        });
        Main.layoutManager.addTopChrome(this._arrowActor, {
            affectsInputRegion: false,
            trackFullscreen,
        });
        this._syncLiquidMetal();
    }

    setInputPassThrough(passThrough) {
        const next = Boolean(passThrough);
        if (this._inputPassThrough === next)
            return;
        this._inputPassThrough = next;
        this.actor.reactive = !next;
        this.reattachChrome();
    }

    _syncLiquidMetal() {
        const wantMetal = this._settings.get_boolean('liquid-metal-avatar');
        if (wantMetal) {
            const blurR = this._settings.get_int('avatar-blur-radius');
            const ok = this._liquidMetal.ensureAttached(blurR);
            this._liquidMetal.actor.visible = ok;
            this._state.liquidMetalActive = ok;
        } else {
            this._liquidMetal.detach();
            this._liquidMetal.actor.visible = false;
            this._state.liquidMetalActive = false;
        }
    }

    reattachChrome() {
        try {
            Main.layoutManager.removeChrome(this.actor);
            Main.layoutManager.removeChrome(this._arrowActor);
        } catch (_e) {
            // ignore
        }
        this._attachChrome();
    }

    _applySize() {
        this._size = this._settings.get_int('avatar-size');
        const box = this._size + PADDING * 2;
        this.actor.set_size(box, box);
        this._liquidMetal.actor.set_size(box, box);
        this._canvas.set_size(box, box);
        this._state.opacity = this._settings.get_double('avatar-opacity');
        // Keep actor full opacity so eyes & liquid-metal rim stay crisp while body glaze uses opacity!
        this.actor.opacity = 255;
        this._syncLiquidMetal();
        this._canvas.queue_repaint();
    }

    refreshSettings() {
        this._applySize();
        this.reattachChrome();
    }

    _connectInput() {
        this.actor.connect('button-press-event', (_actor, event) => {
            if (Main.overview.visible)
                return Clutter.EVENT_PROPAGATE;
            const button = event.get_button();
            if (button === 3) {
                this._cb.onRightClick?.(this.getCenter());
                return Clutter.EVENT_STOP;
            }
            if (button === 1) {
                const [sx, sy] = event.get_coords();
                this._dragging = true;
                this._dragMoved = false;
                this._dragOffsetX = sx - this._x;
                this._dragOffsetY = sy - this._y;
                this._shakeEnergy = 0;
                this._prevDragAngle = null;
                return Clutter.EVENT_STOP;
            }
            return Clutter.EVENT_PROPAGATE;
        });

        this._stageCaptureId = global.stage.connect('captured-event', (_stage, event) => {
            if (!this._dragging)
                return Clutter.EVENT_PROPAGATE;

            const type = event.type();
            if (type === Clutter.EventType.MOTION) {
                const [sx, sy] = event.get_coords();
                const nx = sx - this._dragOffsetX;
                const ny = sy - this._dragOffsetY;
                const dx = nx - this._x;
                const dy = ny - this._y;
                const dist = Math.hypot(dx, dy);

                if (dist > 4)
                    this._dragMoved = true;

                if (this._dragMoved) {
                    this._x = nx;
                    this._y = ny;
                    this._targetX = nx;
                    this._targetY = ny;
                    this._peeking = false;
                    this._applyPosition();
                    this._cb.onPositionChanged?.(this.getCenter());

                    // Detect rapid circular / back-and-forth shaking!
                    if (dist > 6) {
                        const angle = Math.atan2(dy, dx);
                        if (this._prevDragAngle !== null) {
                            let diff = Math.abs(angle - this._prevDragAngle);
                            if (diff > Math.PI)
                                diff = Math.PI * 2 - diff;
                            // High speed + direction changes build shake energy
                            this._shakeEnergy += Math.min(2.2, (dist / 22.0) * (0.45 + diff));
                        }
                        this._prevDragAngle = angle;

                        const now = Date.now();
                        if (this._shakeEnergy > 18.0 && (now - this._lastShakeTriggerMs) > 5500) {
                            this._lastShakeTriggerMs = now;
                            this._shakeEnergy = 0;
                            this.setEmotion('dizzy', 5500);
                            this._cb.onShaken?.();
                        }
                    }
                }
                return Clutter.EVENT_STOP;
            }

            if (type === Clutter.EventType.BUTTON_RELEASE) {
                this._dragging = false;
                this._prevDragAngle = null;
                if (this._dragMoved) {
                    this._settings.set_int('avatar-pos-x', Math.round(this._x));
                    this._settings.set_int('avatar-pos-y', Math.round(this._y));
                    // Fun landing bounce impulse on legs
                    this._legVelY += 2.2;
                } else if (!Main.overview.visible) {
                    const now = Date.now();
                    this._rapidClicks = this._rapidClicks.filter(ts => now - ts < 2200);
                    this._rapidClicks.push(now);
                    if (this._rapidClicks.length >= 4) {
                        this._rapidClicks = [];
                        this._cb.onRapidPoke?.();
                    } else {
                        this._cb.onLeftClick?.();
                    }
                }
                return Clutter.EVENT_STOP;
            }
            return Clutter.EVENT_PROPAGATE;
        });

        // Remove misleading shell-only DnD highlight on Wayland TopChrome; external files use Dropzone (RMB -> 📥 Файл)
        this.actor.connect('leave-event', () => {
            this.actor.remove_style_class_name('ag-drop-highlight');
            return Clutter.EVENT_PROPAGATE;
        });
    }

    _scheduleBlink() {
        const nextMs = 2400 + Math.floor(Math.random() * 3400);
        this._blinkTimerId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, nextMs, () => {
            this._blinkTimerId = 0;
            if (this._visible && !['sleepy', 'skull', 'dizzy'].includes(this._state.emotion)) {
                this._state.blink = 1.0;
                this._canvas.queue_repaint();
                GLib.timeout_add(GLib.PRIORITY_DEFAULT, 110, () => {
                    this._state.blink = 0.0;
                    this._canvas.queue_repaint();
                    return GLib.SOURCE_REMOVE;
                });
            }
            this._scheduleBlink();
            return GLib.SOURCE_REMOVE;
        });
    }

    _startAnimationLoop() {
        this._animTimerId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 33, () => {
            if (!this._visible)
                return GLib.SOURCE_CONTINUE;

            const nowUs = GLib.get_monotonic_time();
            const dt = Math.min(0.08, Math.max(0.008, (nowUs - this._lastTickUs) / 1e6));
            this._lastTickUs = nowUs;

            this._state.time += dt;
            this._state.emotionAge += dt;
            this._shakeEnergy = Math.max(0, this._shakeEnergy - dt * 6.5);

            // Smooth spring movement toward target when not dragged
            if (!this._dragging) {
                const dx = this._targetX - this._x;
                const dy = this._targetY - this._y;
                if (Math.abs(dx) > 0.4 || Math.abs(dy) > 0.4) {
                    const k = Math.min(1.0, dt * 10.5);
                    this._x += dx * k;
                    this._y += dy * k;
                    this._applyPosition();
                    this._cb.onPositionChanged?.(this.getCenter());
                }
            }

            // Compute instantaneous velocity for physical leg pendulum inertia!
            const vx = (this._x - this._prevX) / dt;
            const vy = (this._y - this._prevY) / dt;
            this._prevX = this._x;
            this._prevY = this._y;

            const targetLagX = clamp(-vx / 1400.0, -0.42, 0.42);
            const targetLagY = clamp(-vy / 1600.0, -0.32, 0.36);

            // Damped harmonic spring for lively leg sway
            const stiffness = 68.0;
            const damping = 9.5;
            this._legVelX += ((targetLagX - this._legLagX) * stiffness - this._legVelX * damping) * dt;
            this._legVelY += ((targetLagY - this._legLagY) * stiffness - this._legVelY * damping) * dt;
            this._legLagX = clamp(this._legLagX + this._legVelX * dt, -0.48, 0.48);
            this._legLagY = clamp(this._legLagY + this._legVelY * dt, -0.36, 0.42);

            // Compute breathing / vibing / dizzy / drag tilt & squash
            const t = this._state.time;
            let bobY = Math.sin(t * 2.6) * 0.025;
            let tilt = clamp(-this._legLagX * 0.55, -0.32, 0.32);
            let squashX = 1.0 - clamp(this._legLagY * 0.16, -0.10, 0.12);
            let squashY = 1.0 + clamp(this._legLagY * 0.20, -0.12, 0.14);

            if (this._state.emotion === 'vibing' || this._state.emotion === 'rickroll') {
                bobY = Math.abs(Math.sin(t * 6.5)) * -0.075;
                tilt += Math.sin(t * 3.25) * 0.14;
                squashX *= 1.0 + Math.sin(t * 6.5) * 0.05;
                squashY *= 1.0 - Math.sin(t * 6.5) * 0.05;
            } else if (this._state.emotion === 'gachi_flex') {
                squashX *= 1.08 + Math.sin(t * 8.0) * 0.04;
                squashY *= 0.96;
            } else if (this._state.emotion === 'dizzy') {
                tilt += Math.sin(t * 9.0) * 0.22;
            }

            this._state.bobY = bobY;
            this._state.tilt = tilt;
            this._state.squashX = squashX;
            this._state.squashY = squashY;
            this._state.legLagX = this._legLagX;
            this._state.legLagY = this._legLagY;

            // Sync exact physical state + appearance settings into unified Liquid Metal GLSL shader!
            if (this._state.liquidMetalActive) {
                const box = this._size + PADDING * 2;
                this._liquidMetal.updatePhysics({
                    u_time: t,
                    u_bob_y: (bobY * this._size) / box,
                    u_tilt: tilt,
                    u_squash_x: squashX,
                    u_squash_y: squashY,
                    u_leg_lag_x: this._legLagX,
                    u_leg_lag_y: this._legLagY,
                    u_color_opacity: this._settings.get_double('avatar-opacity'),
                    u_metal_strength: this._settings.get_double('avatar-metal-strength'),
                    u_rim_glow: this._settings.get_double('avatar-rim-glow'),
                    theme: this._settings.get_string('avatar-color-theme'),
                });
            }

            // Eye gaze tracking
            const center = this.getCenter();
            let gx = center.x;
            let gy = center.y;
            const nowMs = Date.now();
            if (this._pointerTarget && nowMs < this._pointerTarget.untilMs) {
                gx = this._pointerTarget.x;
                gy = this._pointerTarget.y;
                this._arrowAngle = Math.atan2(gy - center.y, gx - center.x);
                const dist = Math.min(this._size * 0.72, Math.hypot(gx - center.x, gy - center.y) * 0.5);
                this._arrowActor.set_position(
                    Math.round(center.x + Math.cos(this._arrowAngle) * dist - 28),
                    Math.round(center.y + Math.sin(this._arrowAngle) * dist - 28)
                );
                this._arrowActor.visible = true;
                this._arrowActor.queue_repaint();
            } else {
                this._pointerTarget = null;
                if (this._arrowActor.visible)
                    this._arrowActor.visible = false;
                try {
                    const [px, py] = global.get_pointer();
                    gx = px;
                    gy = py;
                } catch (_e) {
                    // ignore
                }
            }

            const vxGaze = gx - center.x;
            const vyGaze = gy - center.y;
            const d = Math.hypot(vxGaze, vyGaze) || 1;
            const factor = Math.min(1.0, d / 260);
            this._state.lookX = (vxGaze / d) * factor;
            this._state.lookY = (vyGaze / d) * factor;

            this._canvas.queue_repaint();
            return GLib.SOURCE_CONTINUE;
        });
    }

    _applyPosition() {
        this.actor.set_position(Math.round(this._x), Math.round(this._y));
    }

    getCenter() {
        const half = (this._size + PADDING * 2) / 2;
        return {
            x: this._x + half,
            y: this._y + half,
            size: this._size,
        };
    }

    isVisible() {
        return this._visible;
    }

    isPeeking() {
        return this._peeking;
    }

    show(x = null, y = null) {
        const monitor = Main.layoutManager.primaryMonitor;
        if (x !== null && y !== null) {
            this._targetX = x;
            this._targetY = y;
        } else if (this._settings.get_int('avatar-pos-x') >= 0) {
            this._targetX = this._settings.get_int('avatar-pos-x');
            this._targetY = this._settings.get_int('avatar-pos-y');
        } else if (monitor) {
            this._targetX = monitor.x + monitor.width - (this._size + PADDING * 2) - 28;
            this._targetY = monitor.y + monitor.height - (this._size + PADDING * 2) - 96;
        }

        if (!this._visible) {
            this._x = this._targetX;
            this._y = this._targetY + 40;
            this._prevX = this._x;
            this._prevY = this._y;
            this._applyPosition();
        }
        this._visible = true;
        this._peeking = false;
        this.actor.visible = true;
        this._syncLiquidMetal();
        this._settings.set_boolean('avatar-visible', true);
        this._canvas.queue_repaint();
    }

    hide() {
        this._visible = false;
        this._peeking = false;
        this._pointerTarget = null;
        this.actor.visible = false;
        this._arrowActor.visible = false;
        this._settings.set_boolean('avatar-visible', false);
    }

    peekEdge(side = 'right') {
        const center = this.getCenter();
        const monitor = getMonitorAt(center.x, center.y);
        if (!monitor)
            return;
        if (!this._visible)
            this.show();
        const box = this._size + PADDING * 2;
        this._peeking = true;
        if (side === 'left')
            this._targetX = monitor.x - box * 0.56;
        else
            this._targetX = monitor.x + monitor.width - box * 0.44;
        this._targetY = clamp(this._y, monitor.y + 80, monitor.y + monitor.height - box - 80);
    }

    moveTo(x, y) {
        const bounds = getTotalBounds();
        const box = this._size + PADDING * 2;
        x = clamp(x - box / 2, bounds.minX - 10, bounds.maxX - box + 10);
        y = clamp(y - box / 2, bounds.minY + 30, bounds.maxY - box + 10);
        if (!this._visible)
            this.show(x, y);
        this._peeking = false;
        this._targetX = x;
        this._targetY = y;
    }

    pointAt(targetX, targetY, durationMs = 6000) {
        const monitor = getMonitorAt(targetX, targetY);
        const box = this._size + PADDING * 2;
        let destX = targetX + 75;
        let destY = targetY - 65;
        if (monitor && destX + box > monitor.x + monitor.width - 20)
            destX = targetX - 75;
        if (monitor && destY < monitor.y + 48)
            destY = targetY + 75;

        this.moveTo(destX, destY);
        this._pointerTarget = {
            x: targetX,
            y: targetY,
            untilMs: Date.now() + durationMs,
        };
    }

    setEmotion(emotion, durationMs = 5500) {
        if (this._emotionResetId) {
            GLib.source_remove(this._emotionResetId);
            this._emotionResetId = 0;
        }
        this._state.emotion = emotion || 'neutral';
        this._state.emotionAge = 0;
        this._canvas.queue_repaint();

        if (durationMs > 0 && emotion && emotion !== 'neutral') {
            this._emotionResetId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, durationMs, () => {
                this._emotionResetId = 0;
                this._state.emotion = 'neutral';
                this._canvas.queue_repaint();
                return GLib.SOURCE_REMOVE;
            });
        }
    }

    setListening(active) {
        this._state.listening = Boolean(active);
        this._canvas.queue_repaint();
    }

    setThinking(active) {
        this._state.thinking = Boolean(active);
        this._canvas.queue_repaint();
    }

    setSuspended(suspended) {
        if (suspended) {
            if (this._animTimerId) {
                GLib.source_remove(this._animTimerId);
                this._animTimerId = 0;
            }
            this._liquidMetal.detach();
            this._liquidMetal.actor.visible = false;
            this._state.liquidMetalActive = false;
            this.actor.visible = false;
            this._arrowActor.visible = false;
        } else {
            if (!this._animTimerId) {
                this._lastTickUs = GLib.get_monotonic_time();
                this._startAnimationLoop();
            }
            if (this._visible) {
                this.actor.visible = true;
                this._syncLiquidMetal();
                this._canvas.queue_repaint();
            }
        }
    }

    destroy() {
        if (this._animTimerId)
            GLib.source_remove(this._animTimerId);
        if (this._blinkTimerId)
            GLib.source_remove(this._blinkTimerId);
        if (this._emotionResetId)
            GLib.source_remove(this._emotionResetId);
        if (this._stageCaptureId)
            global.stage.disconnect(this._stageCaptureId);
        this._liquidMetal?.destroy();
        try {
            Main.layoutManager.removeChrome(this.actor);
            Main.layoutManager.removeChrome(this._arrowActor);
        } catch (_e) {
            // ignore
        }
        this.actor.destroy();
        this._arrowActor.destroy();
    }
}
