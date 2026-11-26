// Vector Cairo renderer for the Antigravity mascot with spring-pendulum leg physics,
// liquid-metal glaze, dizzy spiral eyes, and procedural meme props.

const { cairo: Cairo } = imports;

function drawArchBody(cr, cx, cy, size, state) {
    const squashX = state.squashX || 1.0;
    const squashY = state.squashY || 1.0;
    const tilt = state.tilt || 0;
    const lagX = (state.legLagX || 0) * size * 0.42;
    const lagY = (state.legLagY || 0) * size * 0.42;
    const glazeAlpha = state.liquidMetalActive
        ? Math.max(0.28, Math.min(0.88, (state.opacity ?? 0.82) * 0.78))
        : (state.opacity ?? 0.98);

    cr.save();
    cr.translate(cx, cy);
    cr.rotate(tilt);
    cr.scale(squashX, squashY);

    const s = size * 0.42;
    const mx = lagX * 0.45;
    const my = lagY * 0.25;

    // Smooth Antigravity boomerang "A" silhouette with physically flexing legs!
    cr.newPath();
    cr.moveTo(0, -s * 1.02);
    cr.curveTo(
        s * 0.38, -s * 1.02,
        s * 0.62 + mx, -s * 0.35 + my,
        s * 1.02 + lagX, s * 0.78 + lagY
    );
    cr.curveTo(
        s * 1.12 + lagX, s * 1.04 + lagY,
        s * 0.80 + lagX * 0.95, s * 1.12 + lagY,
        s * 0.60 + lagX * 0.85, s * 0.86 + lagY * 0.88
    );
    cr.curveTo(
        s * 0.34 + mx * 0.7, s * 0.50 + my * 0.7,
        s * 0.24 + mx * 0.3, s * 0.10 + my * 0.3,
        mx * 0.2, s * 0.10 + my * 0.25
    );
    cr.curveTo(
        -s * 0.24 + mx * 0.3, s * 0.10 + my * 0.3,
        -s * 0.34 + mx * 0.7, s * 0.50 + my * 0.7,
        -s * 0.60 + lagX * 0.85, s * 0.86 + lagY * 0.88
    );
    cr.curveTo(
        -s * 0.80 + lagX * 0.95, s * 1.12 + lagY,
        -s * 1.12 + lagX, s * 1.04 + lagY,
        -s * 1.02 + lagX, s * 0.78 + lagY
    );
    cr.curveTo(
        -s * 0.62 + mx, -s * 0.35 + my,
        -s * 0.38, -s * 1.02,
        0, -s * 1.02
    );
    cr.closePath();

    // Base blue-to-vivid gradient (translucent glaze when liquid-metal shader is active)
    const baseGrad = new Cairo.LinearGradient(0, -s, 0, s);
    baseGrad.addColorStopRGBA(0.0, 0.98, 0.74, 0.02, glazeAlpha);
    baseGrad.addColorStopRGBA(0.32, 0.20, 0.66, 0.33, glazeAlpha);
    baseGrad.addColorStopRGBA(0.55, 0.26, 0.52, 0.96, glazeAlpha);
    baseGrad.addColorStopRGBA(1.0, 0.13, 0.45, 0.98, glazeAlpha);
    cr.setSource(baseGrad);
    cr.fillPreserve();

    // Red-orange radial glow on top-right shoulder
    const redGlow = new Cairo.RadialGradient(s * 0.32, -s * 0.55, s * 0.05, s * 0.26, -s * 0.48, s * 0.78);
    redGlow.addColorStopRGBA(0.0, 0.92, 0.26, 0.21, 0.92 * glazeAlpha);
    redGlow.addColorStopRGBA(0.65, 0.92, 0.26, 0.21, 0.32 * glazeAlpha);
    redGlow.addColorStopRGBA(1.0, 0.92, 0.26, 0.21, 0.0);
    cr.setSource(redGlow);
    cr.fillPreserve();

    // Green radial glow on top-left shoulder
    const greenGlow = new Cairo.RadialGradient(-s * 0.36, -s * 0.35, s * 0.04, -s * 0.32, -s * 0.30, s * 0.68);
    greenGlow.addColorStopRGBA(0.0, 0.20, 0.76, 0.36, 0.88 * glazeAlpha);
    greenGlow.addColorStopRGBA(0.7, 0.20, 0.76, 0.36, 0.18 * glazeAlpha);
    greenGlow.addColorStopRGBA(1.0, 0.20, 0.76, 0.36, 0.0);
    cr.setSource(greenGlow);
    cr.fillPreserve();

    // Liquid-metal specular highlight streak along the crown
    if (state.liquidMetalActive) {
        const spec = new Cairo.LinearGradient(-s * 0.6, -s, s * 0.6, s * 0.4);
        spec.addColorStopRGBA(0.0, 1.0, 1.0, 1.0, 0.48);
        spec.addColorStopRGBA(0.35, 0.85, 0.94, 1.0, 0.12);
        spec.addColorStopRGBA(0.75, 1.0, 1.0, 1.0, 0.04);
        spec.addColorStopRGBA(1.0, 0.90, 0.96, 1.0, 0.30);
        cr.setSource(spec);
        cr.fillPreserve();
    }

    // Glossy chrome rim highlight
    cr.setSourceRGBA(1, 1, 1, state.liquidMetalActive ? 0.55 : 0.26);
    cr.setLineWidth(Math.max(1.3, size * 0.022));
    cr.stroke();

    cr.restore();
}

function drawEyes(cr, cx, cy, size, state) {
    const s = size * 0.42;
    const eyeY = cy - s * 0.32;
    const eyeSpacing = s * 0.24;
    const eyeR = s * 0.16;
    const blinkScale = Math.max(0.08, 1.0 - (state.blink || 0));
    const lookX = (state.lookX || 0) * eyeR * 0.45;
    const lookY = (state.lookY || 0) * eyeR * 0.45;
    const emotion = state.emotion || 'neutral';
    const t = state.time || 0;

    if (emotion === 'dizzy') {
        // Spinning cartoon spiral eyes when shaken!
        for (const dir of [-1, 1]) {
            const ex = cx + dir * eyeSpacing;
            cr.save();
            cr.translate(ex, eyeY);
            cr.arc(0, 0, eyeR * 1.05, 0, Math.PI * 2);
            cr.setSourceRGBA(1, 1, 1, 0.96);
            cr.fill();

            cr.rotate(t * 7.5 * dir);
            cr.setSourceRGBA(0.10, 0.12, 0.22, 0.95);
            cr.setLineWidth(Math.max(1.5, size * 0.024));
            cr.newPath();
            for (let a = 0; a < Math.PI * 4.5; a += 0.25) {
                const r = (a / (Math.PI * 4.5)) * eyeR * 0.92;
                const px = Math.cos(a) * r;
                const py = Math.sin(a) * r;
                if (a === 0)
                    cr.moveTo(px, py);
                else
                    cr.lineTo(px, py);
            }
            cr.stroke();
            cr.restore();
        }
        return;
    }

    if (emotion === 'skull') {
        cr.setSourceRGBA(1, 1, 1, 0.96);
        cr.setLineWidth(Math.max(2.2, size * 0.038));
        cr.setLineCap(Cairo.LineCap.ROUND);
        for (const dir of [-1, 1]) {
            const ex = cx + dir * eyeSpacing;
            const r = eyeR * 0.72;
            cr.moveTo(ex - r, eyeY - r);
            cr.lineTo(ex + r, eyeY + r);
            cr.moveTo(ex + r, eyeY - r);
            cr.lineTo(ex - r, eyeY + r);
            cr.stroke();
        }
        return;
    }

    if (emotion === 'sleepy') {
        cr.setSourceRGBA(0.08, 0.10, 0.16, 0.92);
        cr.setLineWidth(Math.max(2.0, size * 0.032));
        cr.setLineCap(Cairo.LineCap.ROUND);
        for (const dir of [-1, 1]) {
            const ex = cx + dir * eyeSpacing;
            cr.arc(ex, eyeY, eyeR * 0.85, 0.15 * Math.PI, 0.85 * Math.PI);
            cr.stroke();
        }
        return;
    }

    for (const dir of [-1, 1]) {
        const ex = cx + dir * eyeSpacing;
        cr.save();
        cr.translate(ex, eyeY);

        let localScaleY = blinkScale;
        if (emotion === 'sus' && dir === -1)
            localScaleY *= 0.48;
        if (emotion === 'pepe_sad' || emotion === 'pepe_smug')
            localScaleY *= 0.65;
        if (emotion === 'happy' || emotion === 'gachi_flex')
            localScaleY *= 0.92;

        cr.scale(1.0, localScaleY);

        cr.arc(0, 0, eyeR, 0, Math.PI * 2);
        cr.setSourceRGBA(1, 1, 1, 0.98);
        cr.fillPreserve();
        cr.setSourceRGBA(0.08, 0.10, 0.18, 0.65);
        cr.setLineWidth(Math.max(1.0, size * 0.015));
        cr.stroke();

        const pupilR = eyeR * (emotion === 'this_is_fine' ? 0.36 : 0.52);
        cr.arc(lookX, lookY, pupilR, 0, Math.PI * 2);
        if (emotion === 'laser_eyes')
            cr.setSourceRGBA(1.0, 0.12, 0.12, 1.0);
        else
            cr.setSourceRGBA(0.07, 0.09, 0.16, 1.0);
        cr.fill();

        cr.arc(lookX - pupilR * 0.32, lookY - pupilR * 0.32, pupilR * 0.32, 0, Math.PI * 2);
        cr.setSourceRGBA(1, 1, 1, 0.95);
        cr.fill();

        cr.restore();
    }

    // Eyebrows
    cr.save();
    cr.setLineWidth(Math.max(2.0, size * 0.032));
    cr.setLineCap(Cairo.LineCap.ROUND);
    cr.setSourceRGBA(0.08, 0.09, 0.15, 0.92);

    if (emotion === 'sus' || emotion === 'permission') {
        cr.moveTo(cx - eyeSpacing - eyeR * 0.9, eyeY - eyeR * 1.0);
        cr.lineTo(cx - eyeSpacing + eyeR * 0.9, eyeY - eyeR * 0.85);
        cr.stroke();

        cr.moveTo(cx + eyeSpacing - eyeR * 0.85, eyeY - eyeR * 1.45);
        cr.curveTo(
            cx + eyeSpacing, eyeY - eyeR * 2.05,
            cx + eyeSpacing + eyeR * 0.65, eyeY - eyeR * 1.9,
            cx + eyeSpacing + eyeR * 0.95, eyeY - eyeR * 1.35
        );
        cr.stroke();
    } else if (emotion === 'thinking' || emotion === 'confused') {
        cr.moveTo(cx - eyeSpacing - eyeR * 0.8, eyeY - eyeR * 1.35);
        cr.lineTo(cx - eyeSpacing + eyeR * 0.8, eyeY - eyeR * 1.1);
        cr.moveTo(cx + eyeSpacing - eyeR * 0.8, eyeY - eyeR * 1.25);
        cr.lineTo(cx + eyeSpacing + eyeR * 0.8, eyeY - eyeR * 1.5);
        cr.stroke();
    } else if (emotion === 'pepe_sad') {
        cr.moveTo(cx - eyeSpacing - eyeR * 0.9, eyeY - eyeR * 0.9);
        cr.lineTo(cx - eyeSpacing + eyeR * 0.8, eyeY - eyeR * 1.35);
        cr.moveTo(cx + eyeSpacing - eyeR * 0.8, eyeY - eyeR * 1.35);
        cr.lineTo(cx + eyeSpacing + eyeR * 0.9, eyeY - eyeR * 0.9);
        cr.stroke();
    }
    cr.restore();
}

function drawMemeProps(cr, cx, cy, size, state) {
    const s = size * 0.42;
    const eyeY = cy - s * 0.32;
    const emotion = state.emotion || 'neutral';
    const t = state.time || 0;

    if (emotion === 'deal_with_it') {
        const slide = Math.min(1.0, (state.emotionAge || 1.0) * 2.8);
        const gy = eyeY - (1.0 - slide) * s * 0.85;
        const gw = s * 0.88;
        const gh = s * 0.24;
        cr.save();
        cr.setSourceRGBA(0.05, 0.05, 0.08, 0.98);
        cr.rectangle(cx - gw * 0.52, gy - gh * 0.45, gw * 1.04, gh * 0.35);
        cr.rectangle(cx - gw * 0.46, gy - gh * 0.15, gw * 0.38, gh * 0.72);
        cr.rectangle(cx + gw * 0.08, gy - gh * 0.15, gw * 0.38, gh * 0.72);
        cr.fill();
        cr.setSourceRGBA(1, 1, 1, 0.9);
        const px = gw * 0.06;
        cr.rectangle(cx - gw * 0.38, gy - gh * 0.05, px, px);
        cr.rectangle(cx - gw * 0.32, gy + gh * 0.12, px, px);
        cr.rectangle(cx + gw * 0.16, gy - gh * 0.05, px, px);
        cr.rectangle(cx + gw * 0.22, gy + gh * 0.12, px, px);
        cr.fill();
        cr.restore();
    } else if (emotion === 'smart_glasses') {
        cr.save();
        const r = s * 0.21;
        const sp = s * 0.25;
        cr.setSourceRGBA(0.10, 0.12, 0.18, 0.95);
        cr.setLineWidth(Math.max(2.0, size * 0.032));
        cr.arc(cx - sp, eyeY, r, 0, Math.PI * 2);
        cr.stroke();
        cr.arc(cx + sp, eyeY, r, 0, Math.PI * 2);
        cr.stroke();
        cr.moveTo(cx - sp + r, eyeY);
        cr.lineTo(cx + sp - r, eyeY);
        cr.stroke();
        const flash = 0.55 + 0.35 * Math.sin(t * 4.0);
        cr.setSourceRGBA(0.85, 0.95, 1.0, flash);
        cr.arc(cx - sp - r * 0.25, eyeY - r * 0.25, r * 0.28, 0, Math.PI * 2);
        cr.arc(cx + sp - r * 0.25, eyeY - r * 0.25, r * 0.28, 0, Math.PI * 2);
        cr.fill();
        cr.restore();
    } else if (emotion === 'laser_eyes') {
        cr.save();
        for (const dir of [-1, 1]) {
            const ex = cx + dir * s * 0.24;
            const flare = new Cairo.RadialGradient(ex, eyeY, 1, ex, eyeY, s * 0.55);
            flare.addColorStopRGBA(0.0, 1.0, 0.2, 0.15, 0.95);
            flare.addColorStopRGBA(0.4, 1.0, 0.05, 0.05, 0.55);
            flare.addColorStopRGBA(1.0, 1.0, 0.0, 0.0, 0.0);
            cr.setSource(flare);
            cr.arc(ex, eyeY, s * 0.55, 0, Math.PI * 2);
            cr.fill();
            cr.setSourceRGBA(1.0, 0.35, 0.30, 0.85);
            cr.setLineWidth(Math.max(2.0, size * 0.03));
            cr.moveTo(ex - s * 0.65, eyeY);
            cr.lineTo(ex + s * 0.65, eyeY);
            cr.stroke();
        }
        cr.restore();
    } else if (emotion === 'clown') {
        cr.save();
        const colors = [
            [0.95, 0.22, 0.22],
            [0.98, 0.72, 0.10],
            [0.18, 0.78, 0.38],
            [0.24, 0.54, 0.98],
        ];
        for (let i = 0; i < 4; i++) {
            const ang = -Math.PI * 0.8 + i * 0.52;
            const px = cx + Math.cos(ang) * s * 0.45;
            const py = cy - s * 0.95 + Math.sin(ang) * s * 0.18;
            cr.setSourceRGBA(colors[i][0], colors[i][1], colors[i][2], 0.95);
            cr.arc(px, py, s * 0.18, 0, Math.PI * 2);
            cr.fill();
        }
        cr.setSourceRGBA(0.95, 0.12, 0.16, 0.98);
        cr.arc(cx, eyeY + s * 0.24, s * 0.15, 0, Math.PI * 2);
        cr.fill();
        cr.setSourceRGBA(1, 1, 1, 0.65);
        cr.arc(cx - s * 0.05, eyeY + s * 0.19, s * 0.045, 0, Math.PI * 2);
        cr.fill();
        cr.restore();
    } else if (emotion === 'this_is_fine') {
        cr.save();
        for (let i = -2; i <= 2; i++) {
            const fx = cx + i * s * 0.36;
            const flicker = Math.sin(t * 9.0 + i * 1.7) * s * 0.08;
            const fy = cy + s * 0.95;
            cr.moveTo(fx - s * 0.16, fy);
            cr.curveTo(fx - s * 0.18, fy - s * 0.35, fx, fy - s * 0.55 + flicker, fx + s * 0.03, fy - s * 0.62 + flicker);
            cr.curveTo(fx + s * 0.16, fy - s * 0.35, fx + s * 0.18, fy - s * 0.15, fx + s * 0.16, fy);
            cr.closePath();
            cr.setSourceRGBA(1.0, 0.42, 0.05, 0.85);
            cr.fill();
            cr.arc(fx, fy - s * 0.12, s * 0.09, 0, Math.PI * 2);
            cr.setSourceRGBA(1.0, 0.88, 0.18, 0.9);
            cr.fill();
        }
        cr.restore();
    } else if (emotion === 'vibing' || emotion === 'rickroll') {
        cr.save();
        cr.setSourceRGBA(0.12, 0.14, 0.22, 0.95);
        cr.setLineWidth(Math.max(3.0, size * 0.055));
        cr.arc(cx, cy - s * 0.35, s * 0.64, Math.PI * 1.08, Math.PI * 1.92);
        cr.stroke();
        cr.setSourceRGBA(0.24, 0.78, 0.96, 0.95);
        cr.arc(cx - s * 0.62, cy - s * 0.28, s * 0.16, 0, Math.PI * 2);
        cr.arc(cx + s * 0.62, cy - s * 0.28, s * 0.16, 0, Math.PI * 2);
        cr.fill();
        const noteY = cy - s * 1.08 + Math.sin(t * 5.0) * s * 0.1;
        cr.setSourceRGBA(0.98, 0.80, 0.22, 0.95);
        cr.selectFontFace('Sans', Cairo.FontSlant.NORMAL, Cairo.FontWeight.BOLD);
        cr.setFontSize(size * 0.22);
        cr.moveTo(cx + s * 0.55, noteY);
        cr.showText('♪');
        cr.restore();
    } else if (emotion === 'sleepy') {
        cr.save();
        const drift = (t * 0.8) % 1.0;
        cr.selectFontFace('Sans', Cairo.FontSlant.ITALIC, Cairo.FontWeight.BOLD);
        cr.setFontSize(size * 0.18);
        cr.setSourceRGBA(0.75, 0.85, 1.0, 1.0 - drift);
        cr.moveTo(cx + s * 0.45 + drift * s * 0.25, cy - s * 0.85 - drift * s * 0.45);
        cr.showText('Zzz');
        cr.restore();
    } else if (emotion === 'zhdun') {
        cr.save();
        cr.setSourceRGBA(0.78, 0.78, 0.82, 0.94);
        cr.arc(cx - s * 0.14, cy + s * 0.22, s * 0.18, 0, Math.PI * 2);
        cr.arc(cx + s * 0.14, cy + s * 0.22, s * 0.18, 0, Math.PI * 2);
        cr.fill();
        cr.setSourceRGBA(0.35, 0.35, 0.42, 0.7);
        cr.setLineWidth(1.5);
        cr.moveTo(cx, cy + s * 0.08);
        cr.lineTo(cx, cy + s * 0.36);
        cr.stroke();
        cr.restore();
    } else if (emotion === 'pepe_sad' || emotion === 'pepe_smug') {
        cr.save();
        cr.setSourceRGBA(0.34, 0.66, 0.28, 0.92);
        cr.arc(cx, cy - s * 0.02, s * 0.24, 0, Math.PI * 2);
        cr.fill();
        cr.setSourceRGBA(0.72, 0.30, 0.22, 0.95);
        cr.setLineWidth(Math.max(2.2, size * 0.036));
        cr.moveTo(cx - s * 0.20, cy + s * 0.04);
        if (emotion === 'pepe_sad')
            cr.curveTo(cx - s * 0.08, cy - s * 0.06, cx + s * 0.08, cy - s * 0.06, cx + s * 0.20, cy + s * 0.04);
        else
            cr.curveTo(cx - s * 0.05, cy + s * 0.14, cx + s * 0.12, cy + s * 0.12, cx + s * 0.22, cy - s * 0.02);
        cr.stroke();
        cr.restore();
    } else if (emotion === 'gachi_flex') {
        cr.save();
        const pulse = 0.35 + 0.2 * Math.sin(t * 7.0);
        const aura = new Cairo.RadialGradient(cx, cy, s * 0.4, cx, cy, s * 1.18);
        aura.addColorStopRGBA(0.0, 1.0, 0.84, 0.20, 0.0);
        aura.addColorStopRGBA(0.65, 1.0, 0.78, 0.10, pulse);
        aura.addColorStopRGBA(1.0, 1.0, 0.65, 0.0, 0.0);
        cr.setSource(aura);
        cr.arc(cx, cy, s * 1.18, 0, Math.PI * 2);
        cr.fill();
        cr.restore();
    } else if (emotion === 'dizzy') {
        // Orbiting cartoon stars above head
        cr.save();
        for (let i = 0; i < 3; i++) {
            const ang = t * 5.0 + i * ((Math.PI * 2) / 3);
            const sx = cx + Math.cos(ang) * s * 0.55;
            const sy = cy - s * 1.08 + Math.sin(ang) * s * 0.16;
            cr.setSourceRGBA(1.0, 0.88, 0.20, 0.95);
            cr.arc(sx, sy, s * 0.09, 0, Math.PI * 2);
            cr.fill();
        }
        cr.restore();
    }
}

export function paintAvatar(cr, width, height, state) {
    const cx = width / 2;
    const cy = height / 2;
    const size = Math.min(width, height) * 0.74;
    const t = state.time || 0;

    if (state.listening) {
        const level = Math.max(0.15, Math.min(1.0, state.micLevel || (0.4 + 0.3 * Math.sin(t * 8.0))));
        const r = size * (0.58 + level * 0.18);
        const grad = new Cairo.RadialGradient(cx, cy, size * 0.32, cx, cy, r);
        grad.addColorStopRGBA(0.0, 0.94, 0.26, 0.26, 0.0);
        grad.addColorStopRGBA(0.7, 0.94, 0.26, 0.26, 0.42);
        grad.addColorStopRGBA(1.0, 0.94, 0.26, 0.26, 0.0);
        cr.setSource(grad);
        cr.arc(cx, cy, r, 0, Math.PI * 2);
        cr.fill();
    } else if (state.thinking) {
        const angle = (t * 4.2) % (Math.PI * 2);
        cr.save();
        cr.setSourceRGBA(0.38, 0.65, 0.98, 0.85);
        cr.setLineWidth(3.0);
        cr.arc(cx, cy, size * 0.60, angle, angle + Math.PI * 0.85);
        cr.stroke();
        cr.restore();
    }

    // Soft drop shadow underneath
    cr.save();
    cr.translate(cx + (state.legLagX || 0) * size * 0.15, cy + size * 0.48);
    cr.scale(1.0, 0.28);
    const shadow = new Cairo.RadialGradient(0, 0, 2, 0, 0, size * 0.46);
    shadow.addColorStopRGBA(0.0, 0, 0, 0, 0.36);
    shadow.addColorStopRGBA(1.0, 0, 0, 0, 0.0);
    cr.setSource(shadow);
    cr.arc(0, 0, size * 0.46, 0, Math.PI * 2);
    cr.fill();
    cr.restore();

    const bobY = (state.bobY || 0) * size;
    // When the unified Liquid Metal GLSL shader is active, it renders the exact body + 4-color gradient
    // in lockstep with leg physics, so Cairo only draws the crisp eyes, eyebrows, and meme props (zero drift!).
    if (!state.liquidMetalActive)
        drawArchBody(cr, cx, cy + bobY, size, state);
    drawEyes(cr, cx, cy + bobY, size, state);
    drawMemeProps(cr, cx, cy + bobY, size, state);
}

export function paintPointerArrow(cr, width, height, targetAngle, pulse) {
    const cx = width / 2;
    const cy = height / 2;
    const len = Math.min(width, height) * 0.42;

    cr.save();
    cr.translate(cx, cy);
    cr.rotate(targetAngle);
    cr.translate(pulse * 6, 0);

    cr.moveTo(-len * 0.5, -5);
    cr.lineTo(len * 0.25, -5);
    cr.lineTo(len * 0.25, -13);
    cr.lineTo(len * 0.65, 0);
    cr.lineTo(len * 0.25, 13);
    cr.lineTo(len * 0.25, 5);
    cr.lineTo(-len * 0.5, 5);
    cr.closePath();

    const grad = new Cairo.LinearGradient(-len * 0.5, 0, len * 0.65, 0);
    grad.addColorStopRGBA(0.0, 0.24, 0.54, 0.98, 0.85);
    grad.addColorStopRGBA(1.0, 0.98, 0.78, 0.15, 0.98);
    cr.setSource(grad);
    cr.fillPreserve();
    cr.setSourceRGBA(1, 1, 1, 0.85);
    cr.setLineWidth(1.5);
    cr.stroke();

    cr.restore();
}
