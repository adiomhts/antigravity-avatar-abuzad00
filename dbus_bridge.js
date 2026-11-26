import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

const DBUS_IFACE_XML = `
<node>
  <interface name="org.gnome.Shell.Extensions.AntigravityAvatar">
    <method name="Show"/>
    <method name="Hide"/>
    <method name="Peek">
      <arg type="s" direction="in" name="side"/>
    </method>
    <method name="MoveTo">
      <arg type="i" direction="in" name="x"/>
      <arg type="i" direction="in" name="y"/>
    </method>
    <method name="PerchOnActiveWindow"/>
    <method name="PointAt">
      <arg type="i" direction="in" name="x"/>
      <arg type="i" direction="in" name="y"/>
      <arg type="s" direction="in" name="label"/>
      <arg type="i" direction="in" name="duration_ms"/>
    </method>
    <method name="PointAtWindow">
      <arg type="s" direction="in" name="query"/>
      <arg type="s" direction="in" name="label"/>
      <arg type="b" direction="out" name="found"/>
    </method>
    <method name="FocusWindow">
      <arg type="s" direction="in" name="query"/>
      <arg type="b" direction="out" name="found"/>
    </method>
    <method name="ManageWindow">
      <arg type="s" direction="in" name="action"/>
      <arg type="s" direction="in" name="query"/>
      <arg type="b" direction="out" name="ok"/>
    </method>
    <method name="SwitchWorkspace">
      <arg type="s" direction="in" name="target"/>
      <arg type="b" direction="out" name="ok"/>
    </method>
    <method name="LaunchApp">
      <arg type="s" direction="in" name="query"/>
      <arg type="b" direction="out" name="ok"/>
    </method>
    <method name="ListApps">
      <arg type="s" direction="out" name="apps_json"/>
    </method>
    <method name="ListWindows">
      <arg type="s" direction="out" name="windows_json"/>
    </method>
    <method name="MediaControl">
      <arg type="s" direction="in" name="command"/>
      <arg type="b" direction="out" name="ok"/>
    </method>
    <method name="GetClipboard">
      <arg type="s" direction="out" name="text"/>
    </method>
    <method name="SetClipboard">
      <arg type="s" direction="in" name="text"/>
      <arg type="b" direction="out" name="ok"/>
    </method>
    <method name="TakeScreenshot">
      <arg type="s" direction="in" name="path"/>
      <arg type="b" direction="out" name="ok"/>
    </method>
    <method name="Say">
      <arg type="s" direction="in" name="text"/>
      <arg type="s" direction="in" name="emotion"/>
      <arg type="i" direction="in" name="duration_ms"/>
    </method>
    <method name="TriggerMeme">
      <arg type="s" direction="in" name="emotion"/>
      <arg type="s" direction="in" name="caption"/>
      <arg type="s" direction="in" name="sticker_path"/>
      <arg type="i" direction="in" name="duration_ms"/>
    </method>
    <method name="SetStatus">
      <arg type="s" direction="in" name="status"/>
    </method>
    <method name="AskPermission">
      <arg type="s" direction="in" name="request_id"/>
      <arg type="s" direction="in" name="summary"/>
      <arg type="s" direction="in" name="detail"/>
      <arg type="i" direction="in" name="timeout_sec"/>
    </method>
    <method name="ResolvePermission">
      <arg type="s" direction="in" name="decision"/>
      <arg type="b" direction="out" name="resolved"/>
    </method>
    <method name="AskQuestion">
      <arg type="s" direction="in" name="request_id"/>
      <arg type="s" direction="in" name="question"/>
      <arg type="s" direction="in" name="options_json"/>
    </method>
    <method name="GetDesktopState">
      <arg type="s" direction="out" name="state_json"/>
    </method>
    <signal name="PermissionResolved">
      <arg type="s" name="request_id"/>
      <arg type="s" name="decision"/>
    </signal>
    <signal name="QuestionAnswered">
      <arg type="s" name="request_id"/>
      <arg type="s" name="answer"/>
    </signal>
    <signal name="VoiceTriggerPressed"/>
    <signal name="TextSubmitted">
      <arg type="s" name="text"/>
      <arg type="s" name="attachment_path"/>
    </signal>
    <signal name="ResumeSessionRequested">
      <arg type="s" name="session_id"/>
      <arg type="s" name="source"/>
    </signal>
    <signal name="DesktopEvent">
      <arg type="s" name="event_name"/>
      <arg type="s" name="payload_json"/>
    </signal>
  </interface>
</node>`;

export class AvatarDBusBridge {
    constructor(handlers) {
        this._handlers = handlers;
        this._dbusImpl = Gio.DBusExportedObject.wrapJSObject(DBUS_IFACE_XML, this);
        this._dbusImpl.export(Gio.DBus.session, '/org/gnome/Shell/Extensions/AntigravityAvatar');
    }

    Show() {
        this._handlers.show?.();
    }

    Hide() {
        this._handlers.hide?.();
    }

    Peek(side) {
        this._handlers.peek?.(side || 'right');
    }

    MoveTo(x, y) {
        this._handlers.moveTo?.(x, y);
    }

    PerchOnActiveWindow() {
        this._handlers.perchOnActiveWindow?.();
    }

    PointAt(x, y, label, durationMs) {
        this._handlers.pointAt?.(x, y, label, durationMs || 6000);
    }

    PointAtWindow(query, label) {
        return Boolean(this._handlers.pointAtWindow?.(query, label));
    }

    FocusWindow(query) {
        return Boolean(this._handlers.focusWindow?.(query));
    }

    ManageWindow(action, query) {
        return Boolean(this._handlers.manageWindow?.(action, query));
    }

    SwitchWorkspace(target) {
        return Boolean(this._handlers.switchWorkspace?.(target));
    }

    LaunchApp(query) {
        return Boolean(this._handlers.launchApp?.(query));
    }

    ListApps() {
        return JSON.stringify(this._handlers.listApps?.() || []);
    }

    ListWindows() {
        return JSON.stringify(this._handlers.listWindows?.() || []);
    }

    MediaControl(command) {
        return Boolean(this._handlers.mediaControl?.(command));
    }

    GetClipboardAsync(_params, invocation) {
        if (!this._handlers.getClipboard) {
            invocation.return_value(new GLib.Variant('(s)', ['']));
            return;
        }
        this._handlers.getClipboard(text => {
            invocation.return_value(new GLib.Variant('(s)', [String(text || '')]));
        });
    }

    SetClipboard(text) {
        return Boolean(this._handlers.setClipboard?.(text));
    }

    TakeScreenshotAsync([path], invocation) {
        if (!this._handlers.takeScreenshot) {
            invocation.return_value(new GLib.Variant('(b)', [false]));
            return;
        }
        this._handlers.takeScreenshot(path, ok => {
            invocation.return_value(new GLib.Variant('(b)', [Boolean(ok)]));
        });
    }

    Say(text, emotion, durationMs) {
        this._handlers.say?.(text, emotion || 'neutral', durationMs || 6000);
    }

    TriggerMeme(emotion, caption, stickerPath, durationMs) {
        this._handlers.triggerMeme?.(emotion || 'sus', caption || '', stickerPath || '', durationMs || 6500);
    }

    SetStatus(status) {
        this._handlers.setStatus?.(status || 'idle');
    }

    AskPermission(requestId, summary, detail, timeoutSec) {
        this._handlers.askPermission?.(requestId, summary, detail, timeoutSec || 25);
    }

    ResolvePermission(decision) {
        return Boolean(this._handlers.resolvePermission?.(decision));
    }

    AskQuestion(requestId, question, optionsJson) {
        let options = [];
        try {
            options = JSON.parse(optionsJson || '[]');
        } catch (_e) {
            options = [];
        }
        this._handlers.askQuestion?.(requestId, question, options);
    }

    GetDesktopState() {
        const state = this._handlers.getDesktopState?.() || {};
        return JSON.stringify(state);
    }

    emitPermissionResolved(requestId, decision) {
        this._dbusImpl.emit_signal('PermissionResolved', new GLib.Variant('(ss)', [requestId, decision]));
    }

    emitQuestionAnswered(requestId, answer) {
        this._dbusImpl.emit_signal('QuestionAnswered', new GLib.Variant('(ss)', [requestId, answer]));
    }

    emitVoiceTriggerPressed() {
        this._dbusImpl.emit_signal('VoiceTriggerPressed', null);
    }

    emitTextSubmitted(text, attachmentPath = '') {
        this._dbusImpl.emit_signal('TextSubmitted', new GLib.Variant('(ss)', [text, attachmentPath]));
    }

    emitResumeSessionRequested(sessionId, source) {
        this._dbusImpl.emit_signal('ResumeSessionRequested', new GLib.Variant('(ss)', [sessionId, source]));
    }

    emitDesktopEvent(eventName, payload = {}) {
        this._dbusImpl.emit_signal('DesktopEvent', new GLib.Variant('(ss)', [eventName, JSON.stringify(payload)]));
    }

    destroy() {
        try {
            this._dbusImpl.unexport();
        } catch (_e) {
            // ignore
        }
    }
}
