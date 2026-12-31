// Reaktor: eine kleine Grafik auf der Grafikkarte, sparsam gerechnet
const Orb = (() => {
    const canvas = document.getElementById('canvas');
    const calm = matchMedia('(prefers-reduced-motion: reduce)');
    // state: wie stark, wie schnell, wie warm (0 = Reaktorlicht, 1 = Gold)
    const LOOK = {
        connecting: [.12, .15, 0], idle: [.12, .12, 0], listening: [.42, .45, 0], thinking: [.55, 1.5, 1], speaking: [.75, .8, 0],
    };
    let look = [...LOOK.connecting], state = 'connecting', level = () => 0, loud = 0, clock = 0, before = 0;
    const gl = canvas.getContext('webgl', { alpha: true, premultipliedAlpha: true, antialias: false, powerPreference: 'low-power' });

    const FRAGMENT = `precision highp float;
    uniform vec2 size; uniform float time, power, warm, loud;
    const float TURN = 6.2831853;
    // weicher Ring: Mitte, halbe Breite, Kantenschaerfe
    float ring(float r, float at, float wide, float soft) { return smoothstep(wide + soft, wide, abs(r - at)); }
    // Teilstuecke auf dem Kreis: Anzahl und Anteil, der gefuellt ist
    float parts(float angle, float count, float fill, float soft) {
        float x = abs(fract(angle / TURN * count) - .5) * 2.;
        return smoothstep(fill + soft, fill, x);
    }
    void main() {
        vec2 uv = (gl_FragCoord.xy * 2. - size) / size.y;
        float r = length(uv), angle = atan(uv.y, uv.x), px = 2.5 / size.y;
        vec3 light = mix(vec3(.55, .93, 1.), vec3(1., .74, .30), warm);
        vec3 hot = mix(vec3(.93, 1., 1.), vec3(1., .96, .84), warm);
        vec3 metal = vec3(.95, .70, .30);
        vec3 color = vec3(0.); float solid = 0.;

        // dunkles Gehaeuse
        float body = smoothstep(.80, .80 - px * 2., r);
        color = mix(color, vec3(.085, .02, .035) + .05 * (1. - r), body); solid = body;

        // Kern: pulsiert mit der Stimme
        float core = .17 + loud * .07 + .008 * sin(time * 2.);
        float glow = exp(-max(r - core, 0.) * (8.5 - loud * 3.)) * (.35 + power * .75 + loud * .6);
        color += light * glow * body;
        color = mix(color, hot, smoothstep(core, core - .06, r) * (.45 + power * .55));
        color += light * ring(r, .27 + loud * .05, .006, px * 2.) * (.5 + power);

        // zehn Spulen, die reihum aufleuchten
        float coil = ring(r, .47, .075, px * 2.) * parts(angle + time * .06, 10., .74, .05);
        float chase = .5 + .5 * cos(angle - time * 1.6);
        color = mix(color, metal * (.30 + .16 * cos(r * 90.)), coil);
        color += light * coil * (.10 + power * (.30 + .75 * pow(chase, 3.)) + loud * .5);
        color += light * ring(r, .47, .012, .05) * (.10 + power * .25);
        color = mix(color, metal * .75, ring(r, .585, .008, px * 2.));

        // Skala: Striche schlagen mit der Lautstaerke aus
        float id = floor(angle / TURN * 72.);
        float beat = .5 + .5 * sin(id * 2.4 + time * 5.) * sin(id * .7 - time * 3.);
        float reach = .022 + (loud * .10 + power * .014) * beat;
        float tick = parts(angle, 72., .30, .16) * step(.645, r) * smoothstep(.645 + reach + px, .645 + reach, r);
        color += light * tick * (.35 + power * .8);

        // aeusserer Goldrand mit laufender Marke
        float rim = ring(r, .785, .012, px * 2.);
        color = mix(color, metal * (.62 + .38 * cos(angle * 2. - .9)), rim);
        color += light * ring(r, .785, .010, .02) * pow(max(0., cos((angle + time * .9) * .5)), 40.) * power * 1.6;

        float halo = exp(-max(r - .80, 0.) * 13.) * (.10 + power * .22 + loud * .35) * smoothstep(1., .84, r) * (1. - body);
        gl_FragColor = vec4(color * solid + light * halo, max(solid, halo * .5));
    }`;

    let uniforms;
    if (gl) {
        const make = (type, source) => { const s = gl.createShader(type); gl.shaderSource(s, source); gl.compileShader(s); return s; };
        const program = gl.createProgram();
        gl.attachShader(program, make(gl.VERTEX_SHADER, 'attribute vec2 p; void main() { gl_Position = vec4(p, 0., 1.); }'));
        gl.attachShader(program, make(gl.FRAGMENT_SHADER, FRAGMENT));
        gl.linkProgram(program);
        if (gl.getProgramParameter(program, gl.LINK_STATUS)) {
            gl.useProgram(program);
            gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
            gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
            gl.enableVertexAttribArray(0);
            gl.bindAttribLocation(program, 0, 'p');
            gl.vertexAttribPointer(gl.getAttribLocation(program, 'p'), 2, gl.FLOAT, false, 0, 0);
            uniforms = Object.fromEntries(['size', 'time', 'power', 'warm', 'loud'].map(n => [n, gl.getUniformLocation(program, n)]));
        } else console.error(gl.getProgramInfoLog(program));
    }
    if (!uniforms) {  // keine Grafikbeschleunigung: ruhiger Ersatz
        canvas.style.cssText = 'border-radius:50%;scale:.78;background:radial-gradient(circle,#effeff 12%,#6fdcf0 24%,#1c050b 52%,#1c050b 90%,#f4b94a 92%)';
    }

    function frame(now) {
        requestAnimationFrame(frame);
        const busy = state === 'speaking' || state === 'thinking';
        // Im Ruhezustand reichen wenige Bilder: spart Leistung fuer das Sprachmodell
        if (now - before < (calm.matches ? 500 : busy ? 30 : 48)) return;
        const step = Math.min((now - before) / 1000, .2);
        before = now;
        const goal = LOOK[state] || LOOK.idle;
        look = look.map((v, i) => v + (goal[i] - v) * Math.min(1, step * 5));
        loud += (level() - loud) * Math.min(1, step * 14);
        clock += step * look[1] * 2;
        const pixels = Math.min(620, Math.round(canvas.clientWidth * Math.min(devicePixelRatio, 2)));
        if (!pixels) return;
        if (canvas.width !== pixels) { canvas.width = canvas.height = pixels; gl.viewport(0, 0, pixels, pixels); }
        gl.uniform2f(uniforms.size, pixels, pixels);
        gl.uniform1f(uniforms.time, clock);
        gl.uniform1f(uniforms.power, look[0]);
        gl.uniform1f(uniforms.warm, look[2]);
        gl.uniform1f(uniforms.loud, loud);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
    }
    if (uniforms) requestAnimationFrame(frame);
    return { set: s => { state = s; }, listen: f => { level = f; } };
})();
