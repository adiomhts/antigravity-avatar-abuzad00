import Clutter from 'gi://Clutter';
import GObject from 'gi://GObject';
import St from 'gi://St';

let BackdropCaptureEffect = null;
let bmsUtils = null;
try {
    const capMod = await import('../blur-my-shell@aunetx/render/backdrop/capture.js');
    BackdropCaptureEffect = capMod.BackdropCaptureEffect;
    bmsUtils = await import('../blur-my-shell@aunetx/conveniences/utils.js');
} catch (_e) {
    BackdropCaptureEffect = null;
    bmsUtils = null;
}

// Unified GLSL Liquid Metal + Antigravity 4-Color Gradient + Exact Silhouette Mask Shader.
// Both the refracted blurred backdrop AND the colorful mascot gradient are computed from the
// EXACT SAME SDF and deformed coordinates (p) so there is ZERO layer mismatch during drag/leg physics!
const LIQUID_METAL_SHADER = `
uniform sampler2D tex;
uniform float u_time;
uniform float u_bob_y;
uniform float u_tilt;
uniform float u_squash_x;
uniform float u_squash_y;
uniform float u_leg_lag_x;
uniform float u_leg_lag_y;
uniform float u_color_opacity;
uniform float u_metal_strength;
uniform float u_rim_glow;
uniform float u_theme_id;

float sdCapsule(vec2 p, vec2 a, vec2 b, float r1, float r2) {
    vec2 pa = p - a;
    vec2 ba = b - a;
    float h = clamp(dot(pa, ba) / max(dot(ba, ba), 0.0001), 0.0, 1.0);
    float r = mix(r1, r2, h);
    return length(pa - ba * h) - r;
}

float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

vec2 toLocal(vec2 uv) {
    vec2 p = (uv - vec2(0.5, 0.5 + u_bob_y)) * 3.22;
    float ct = cos(-u_tilt);
    float st = sin(-u_tilt);
    p = mat2(ct, -st, st, ct) * p;
    p.x /= max(0.5, u_squash_x);
    p.y /= max(0.5, u_squash_y);
    return p;
}

float avatarSDF(vec2 uv) {
    vec2 p = toLocal(uv);

    vec2 apex = vec2(0.0, -0.74);
    vec2 midL = vec2(-0.42 + u_leg_lag_x * 0.45, 0.02 + u_leg_lag_y * 0.25);
    vec2 midR = vec2( 0.42 + u_leg_lag_x * 0.45, 0.02 + u_leg_lag_y * 0.25);
    vec2 tipL = vec2(-0.82 + u_leg_lag_x, 0.84 + u_leg_lag_y);
    vec2 tipR = vec2( 0.82 + u_leg_lag_x, 0.84 + u_leg_lag_y);

    float dCrownL = sdCapsule(p, apex, midL, 0.29, 0.24);
    float dCrownR = sdCapsule(p, apex, midR, 0.29, 0.24);
    float dLegL   = sdCapsule(p, midL, tipL, 0.23, 0.14);
    float dLegR   = sdCapsule(p, midR, tipR, 0.23, 0.14);

    float leftSide = smin(dCrownL, dLegL, 0.16);
    float rightSide = smin(dCrownR, dLegR, 0.16);
    float arch = smin(leftSide, rightSide, 0.22);

    vec2 archHole = vec2(u_leg_lag_x * 0.35, 0.78 + u_leg_lag_y * 0.35);
    float hole = length((p - archHole) * vec2(1.15, 0.82)) - 0.48;
    return max(arch, -hole);
}

vec3 computeMascotColor(vec2 p) {
    // Theme 0: Classic 4-color Antigravity gradient (yellow crown, green left, red right, blue legs)
    if (u_theme_id < 0.5) {
        float yNorm = clamp((p.y + 0.95) / 1.9, 0.0, 1.0);
        vec3 base = mix(vec3(0.98, 0.74, 0.04), vec3(0.16, 0.48, 0.98), smoothstep(0.10, 0.72, yNorm));
        float redW = exp(-dot(p - vec2(0.32, -0.52), p - vec2(0.32, -0.52)) * 2.4);
        float greenW = exp(-dot(p - vec2(-0.36, -0.30), p - vec2(-0.36, -0.30)) * 2.6);
        vec3 col = mix(base, vec3(0.94, 0.26, 0.22), clamp(redW * 0.92, 0.0, 1.0));
        col = mix(col, vec3(0.18, 0.78, 0.36), clamp(greenW * 0.88, 0.0, 1.0));
        return col;
    }
    // Theme 1: Pure Liquid Chrome / Mercury
    if (u_theme_id < 1.5) {
        float sheen = 0.5 + 0.5 * sin(p.x * 2.4 - p.y * 1.8 + u_time * 1.4);
        return mix(vec3(0.76, 0.84, 0.96), vec3(0.96, 0.98, 1.0), sheen);
    }
    // Theme 2: Cyber Neon (cyan -> magenta)
    if (u_theme_id < 2.5) {
        float t = clamp((p.y + 0.9) * 0.55 + p.x * 0.25, 0.0, 1.0);
        return mix(vec3(0.08, 0.92, 0.98), vec3(0.88, 0.18, 0.96), t);
    }
    // Theme 3: Emerald Liquid
    if (u_theme_id < 3.5) {
        float t = clamp((p.y + 0.9) * 0.55, 0.0, 1.0);
        return mix(vec3(0.22, 0.96, 0.58), vec3(0.06, 0.58, 0.76), t);
    }
    // Theme 4: Sunset Gold-Coral
    float t = clamp((p.y + 0.9) * 0.55, 0.0, 1.0);
    return mix(vec3(1.0, 0.80, 0.18), vec3(0.94, 0.22, 0.44), t);
}

void main() {
    vec2 uv = cogl_tex_coord_in[0].xy;
    float d = avatarSDF(uv);

    float mask = 1.0 - smoothstep(-0.028, 0.020, d);
    if (mask <= 0.002) {
        cogl_color_out = vec4(0.0);
        return;
    }

    vec2 p = toLocal(uv);
    float eps = 0.008;
    vec2 grad = vec2(
        avatarSDF(uv + vec2(eps, 0.0)) - avatarSDF(uv - vec2(eps, 0.0)),
        avatarSDF(uv + vec2(0.0, eps)) - avatarSDF(uv - vec2(0.0, eps))
    );
    vec2 n2 = grad / max(length(grad), 0.0001);

    float edgeFactor = clamp(1.0 - (-d / 0.28), 0.0, 1.0);
    float refractAmt = 0.032 * edgeFactor * u_metal_strength;
    vec2 refrUV = clamp(uv - n2 * refractAmt, vec2(0.002), vec2(0.998));

    // Refracted & blurred desktop sample with subtle chromatic fringing
    vec4 bg = bms_texture2D(tex, refrUV);
    float chroma = 0.0045 * edgeFactor * u_metal_strength;
    float rCh = bms_texture2D(tex, clamp(refrUV + n2 * chroma, vec2(0.002), vec2(0.998))).r;
    float bCh = bms_texture2D(tex, clamp(refrUV - n2 * chroma, vec2(0.002), vec2(0.998))).b;
    vec3 refractedBg = vec3(rCh, bg.g, bCh);

    // Embedded mascot color glaze (deforms in exact lockstep with the SDF!)
    vec3 mascotCol = computeMascotColor(p);
    vec3 body = mix(refractedBg, mascotCol, clamp(u_color_opacity, 0.08, 0.96));

    // Liquid-metal Fresnel specular + shifting chrome highlights + crisp outline rim
    vec3 N = normalize(vec3(n2 * edgeFactor * 1.15, sqrt(max(0.05, 1.0 - edgeFactor * edgeFactor * 0.85))));
    vec3 L1 = normalize(vec3(-0.45 + sin(u_time * 0.9) * 0.25, -0.65, 0.72));
    vec3 L2 = normalize(vec3(0.60, 0.35, 0.65));
    float spec1 = pow(max(dot(N, L1), 0.0), 20.0);
    float spec2 = pow(max(dot(N, L2), 0.0), 10.0) * 0.42;
    float fresnel = pow(1.0 - max(N.z, 0.0), 2.2);
    float rimLine = smoothstep(-0.075, -0.005, d) * u_rim_glow;

    body += vec3(1.0, 0.99, 0.97) * (spec1 * 0.65 + spec2 * 0.30) * u_metal_strength;
    body += mix(vec3(0.90, 0.95, 1.0), mascotCol, 0.35) * (fresnel * 0.45 * u_metal_strength + rimLine * 0.42);

    cogl_color_out = vec4(body * mask, mask);
}
`;

const THEME_IDS = {
    antigravity: 0.0,
    chrome: 1.0,
    cyber: 2.0,
    emerald: 3.0,
    sunset: 4.0,
};

const TINT_PRESETS = {
    dark: [0.08, 0.10, 0.16],
    light: [0.92, 0.94, 0.98],
    midnight: [0.06, 0.12, 0.28],
    purple: [0.16, 0.08, 0.26],
    clear: [0.50, 0.55, 0.65],
};

let _AvatarLiquidMetalEffectClass = null;

function getAvatarLiquidMetalEffectClass() {
    if (_AvatarLiquidMetalEffectClass)
        return _AvatarLiquidMetalEffectClass;
    if (!bmsUtils?.ShaderEffect || !bmsUtils?.initialize_shader_effect)
        return null;

    let gtypeName = 'AntigravityAvatarLiquidMetalEffectV2';
    if (GObject.type_from_name(gtypeName) !== null)
        gtypeName = `AntigravityAvatarLiquidMetalEffectV2_${Date.now().toString(36)}`;

    _AvatarLiquidMetalEffectClass = GObject.registerClass({
        GTypeName: gtypeName,
    }, class AntigravityAvatarLiquidMetalEffectV2 extends bmsUtils.ShaderEffect {
        constructor() {
            super();
            bmsUtils.initialize_shader_effect(this, LIQUID_METAL_SHADER);
            this._u = {
                u_time: 0.0,
                u_bob_y: 0.0,
                u_tilt: 0.0,
                u_squash_x: 1.0,
                u_squash_y: 1.0,
                u_leg_lag_x: 0.0,
                u_leg_lag_y: 0.0,
                u_color_opacity: 0.68,
                u_metal_strength: 1.0,
                u_rim_glow: 0.65,
                u_theme_id: 0.0,
            };
        }

        static get default_params() {
            return {};
        }

        createTarget(context, textureWidth, textureHeight) {
            super.createTarget(context, textureWidth, textureHeight);
            const p = this.target.pipeline;
            this._locs = {};
            for (const key of Object.keys(this._u))
                this._locs[key] = p.get_uniform_location(key);
        }

        setUniforms(values) {
            Object.assign(this._u, values);
            this.queue_repaint();
        }

        vfunc_paint_target(node, paintContext) {
            if (this.target?.pipeline && this._locs) {
                const p = this.target.pipeline;
                for (const [k, v] of Object.entries(this._u)) {
                    const loc = this._locs[k];
                    if (loc !== undefined && loc >= 0)
                        p.set_uniform_1f(loc, v);
                }
            }
            super.vfunc_paint_target(node, paintContext);
        }
    });
    return _AvatarLiquidMetalEffectClass;
}

/**
 * Single clean Liquid Glass backdrop for popups (no duplicate GNOME popup-menu-content blur!).
 */
export class LiquidGlassSurface {
    constructor() {
        this.actor = new St.Widget({
            name: 'ag-avatar-liquid-glass',
            reactive: false,
            can_focus: false,
            clip_to_allocation: true,
            x_align: Clutter.ActorAlign.FILL,
            y_align: Clutter.ActorAlign.FILL,
            x_expand: true,
            y_expand: true,
            layout_manager: new Clutter.BinLayout(),
        });

        this.contentActor = new St.Widget({
            name: 'ag-avatar-liquid-glass-content',
            reactive: false,
            can_focus: false,
            x_align: Clutter.ActorAlign.FILL,
            y_align: Clutter.ActorAlign.FILL,
            x_expand: true,
            y_expand: true,
        });
        this.contentActor._bms_live_input = true;
        this.actor.add_child(this.contentActor);

        this._captureEffect = null;
        this._blurEffect = null;
        this._refractionEffect = null;
        this._effectsManager = null;
        this._attached = false;
    }

    ensureAttached(opts = {}) {
        const bms = global.blur_my_shell;
        if (!BackdropCaptureEffect || !bms?._effects_manager)
            return false;

        if (this._attached)
            this.detach();

        const radius = opts.blurRadius ?? 16;
        const cornerRadius = opts.borderRadius ?? 18;
        const strength = opts.refraction ?? 0.68;
        const tintStyle = opts.tintStyle || 'dark';
        const tintOpacity = opts.bgOpacity ?? 0.26;
        const [tr, tg, tb] = TINT_PRESETS[tintStyle] || TINT_PRESETS.dark;

        try {
            const em = bms._effects_manager;
            this._effectsManager = em;

            this._captureEffect = new BackdropCaptureEffect(this.contentActor);
            if (this._captureEffect.output)
                this._captureEffect.output.reactive = false;
            this.actor.add_effect(this._captureEffect);

            this._refractionEffect = em.new_refraction_effect({
                strength,
                edge_size: 18,
                blur_radius: Math.max(2, Math.round(radius * 0.6)),
                falloff: 1.25,
                refraction_style: 0,
                corner_radius: cornerRadius,
                corners_top: true,
                corners_bottom: true,
                rim_width: 3.5,
                reach: 0,
                rgb_fringing: 0.14,
                gloss: 0.85,
                fresnel_angle: -35,
                fresnel_width: 1.5,
                fresnel_two_sided: true,
                specular_strength: 0.20,
                edge_shadow: 0.24,
                edge_glow: 0.36,
                tint: tintOpacity,
                tint_red: tr,
                tint_green: tg,
                tint_blue: tb,
                tint_alpha: 1.0,
                backdrop_zoom: 1.02,
                shadow: 0.18,
                opacity_factor: 1.0,
            });

            this._blurEffect = em.new_dual_kawase_blur_effect({
                unscaled_radius: radius,
                brightness: tintStyle === 'light' ? 1.04 : 0.94,
            });

            this.contentActor.add_effect(this._refractionEffect);
            this.contentActor.add_effect(this._blurEffect);
            this._attached = true;
            return true;
        } catch (_e) {
            this.detach();
            return false;
        }
    }

    detach() {
        if (this._effectsManager) {
            for (const eff of [this._refractionEffect, this._blurEffect]) {
                if (!eff)
                    continue;
                try {
                    this._effectsManager.remove(eff);
                } catch (_e) {
                    try { this.contentActor?.remove_effect(eff); } catch (_e2) {}
                }
            }
        }
        if (this._captureEffect) {
            try { this.actor?.remove_effect(this._captureEffect); } catch (_e) {}
        }
        this._captureEffect = null;
        this._refractionEffect = null;
        this._blurEffect = null;
        this._effectsManager = null;
        this._attached = false;
    }

    destroy() {
        this.detach();
        this.actor?.destroy();
    }
}

/**
 * Exact-silhouette Liquid Metal + Embedded Color Gradient surface for the Antigravity avatar.
 */
export class LiquidMetalAvatarSurface {
    constructor() {
        this.actor = new St.Widget({
            name: 'ag-avatar-liquid-metal',
            reactive: false,
            can_focus: false,
            clip_to_allocation: false,
            layout_manager: new Clutter.BinLayout(),
        });

        this.contentActor = new St.Widget({
            name: 'ag-avatar-liquid-metal-content',
            reactive: false,
            can_focus: false,
            x_align: Clutter.ActorAlign.FILL,
            y_align: Clutter.ActorAlign.FILL,
            x_expand: true,
            y_expand: true,
        });
        this.contentActor._bms_live_input = true;
        this.actor.add_child(this.contentActor);

        this._captureEffect = null;
        this._blurEffect = null;
        this._metalEffect = null;
        this._effectsManager = null;
        this._attached = false;
    }

    ensureAttached(blurRadius = 12) {
        const bms = global.blur_my_shell;
        const MetalClass = getAvatarLiquidMetalEffectClass();
        if (!BackdropCaptureEffect || !bms?._effects_manager || !MetalClass)
            return false;

        if (this._attached)
            this.detach();

        try {
            const em = bms._effects_manager;
            this._effectsManager = em;

            this._captureEffect = new BackdropCaptureEffect(this.contentActor);
            if (this._captureEffect.output)
                this._captureEffect.output.reactive = false;
            this.actor.add_effect(this._captureEffect);

            this._blurEffect = em.new_dual_kawase_blur_effect({
                unscaled_radius: blurRadius,
                brightness: 1.02,
            });
            this._metalEffect = new MetalClass();

            this.contentActor.add_effect(this._blurEffect);
            this.contentActor.add_effect(this._metalEffect);
            this._attached = true;
            return true;
        } catch (_e) {
            this.detach();
            return false;
        }
    }

    updatePhysics(uniforms) {
        if (this._attached && this._metalEffect) {
            if (typeof uniforms.theme === 'string') {
                uniforms.u_theme_id = THEME_IDS[uniforms.theme] ?? 0.0;
                delete uniforms.theme;
            }
            this._metalEffect.setUniforms(uniforms);
        }
    }

    detach() {
        if (this._effectsManager && this._blurEffect) {
            try {
                this._effectsManager.remove(this._blurEffect);
            } catch (_e) {
                try { this.contentActor?.remove_effect(this._blurEffect); } catch (_e2) {}
            }
        }
        if (this._metalEffect) {
            try { this.contentActor?.remove_effect(this._metalEffect); } catch (_e) {}
        }
        if (this._captureEffect) {
            try { this.actor?.remove_effect(this._captureEffect); } catch (_e) {}
        }
        this._captureEffect = null;
        this._blurEffect = null;
        this._metalEffect = null;
        this._effectsManager = null;
        this._attached = false;
    }

    destroy() {
        this.detach();
        this.actor?.destroy();
    }
}
