// Kugel aus Lichtpunkten und Tonspur: beide schlagen mit der Stimme aus, deiner und seiner
const Orb = (() => {
    const canvas = document.getElementById('canvas'), trace = document.getElementById('trace');
    const pen = trace.getContext('2d');
    const calm = matchMedia('(prefers-reduced-motion: reduce)');
    // state: wie hell, wie schnell, wie unruhig, wie warm (0 = Mint, 1 = Bernstein)
    const LOOK = {
        connecting: [.35, .3, .03, 1], idle: [.35, .15, .02, 1], listening: [.7, .35, .04, 0], thinking: [.85, 1.5, .13, 0], speaking: [1, .6, .06, 0],
    };
    const POINTS = 3600;
    let look = [...LOOK.connecting], state = 'connecting', level = () => 0, loud = 0, clock = 0, before = 0;
    const gl = canvas.getContext('webgl', { alpha: true, premultipliedAlpha: true, antialias: false, powerPreference: 'low-power' });

    const VERTEX = `precision highp float;
    attribute float id;
    uniform float time, power, rough, warm, loud, pixels;
    varying vec3 color;
    void main() {
        // gleichmaessig auf der Kugel verteilt
        float y = 1. - 2. * (id + .5) / ${POINTS}.;
        float around = id * 2.3999632;
        vec3 p = vec3(cos(around) * sqrt(1. - y * y), y, sin(around) * sqrt(1. - y * y));
        // Wellen laufen ueber die Oberflaeche, die Stimme macht sie hoch
        float wave = sin(p.x * 4. + time * 1.3) * sin(p.y * 5. - time * 1.7) + .6 * sin(p.z * 7. + time * 2.1 + p.x * 3.);
        // jeder vierte Punkt schwebt innen und bildet den Kern
        float inner = step(mod(id, 4.), .5);
        float radius = mix(.66, .30 + .10 * sin(id), inner) + wave * (rough + loud * .17);
        float turn = time * mix(.35, -.8, inner);
        p = vec3(p.x * cos(turn) + p.z * sin(turn), p.y, p.z * cos(turn) - p.x * sin(turn)) * radius;
        p = vec3(p.x, p.y * .94 - p.z * .34, p.z * .94 + p.y * .34);
        float near = .5 + .5 * p.z / .8;
        float crest = smoothstep(.3, 1.4, wave);
        gl_Position = vec4(p.xy * (1. + p.z * .12), 0., 1.);
        gl_PointSize = pixels * (.005 + .009 * near + .006 * crest + .004 * loud);
        vec3 deep = mix(vec3(.16, .42, 1.), vec3(.75, .36, .16), warm);
        vec3 light = mix(vec3(.49, .96, .82), vec3(1., .77, .42), warm);
        color = mix(deep, light, clamp(near * .55 + crest * .6 + inner * .45 + loud * .35, 0., 1.)) * (.25 + .9 * near + inner * .35) * (.4 + power * .75 + loud * .7);
    }`;
    const FRAGMENT = `precision mediump float;
    varying vec3 color;
    void main() {
        float a = smoothstep(1., .25, length(gl_PointCoord * 2. - 1.));
        gl_FragColor = vec4(color * a, a * max(color.g, color.b));
    }`;

    let uniforms;
    if (gl) {
        const make = (type, source) => {
            const s = gl.createShader(type);
            gl.shaderSource(s, source);
            gl.compileShader(s);
            if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) console.error(gl.getShaderInfoLog(s));
            return s;
        };
        const program = gl.createProgram();
        gl.attachShader(program, make(gl.VERTEX_SHADER, VERTEX));
        gl.attachShader(program, make(gl.FRAGMENT_SHADER, FRAGMENT));
        gl.linkProgram(program);
        if (gl.getProgramParameter(program, gl.LINK_STATUS)) {
            gl.useProgram(program);
            gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
            gl.bufferData(gl.ARRAY_BUFFER, Float32Array.from({ length: POINTS }, (_, i) => i), gl.STATIC_DRAW);
            const id = gl.getAttribLocation(program, 'id');
            gl.enableVertexAttribArray(id);
            gl.vertexAttribPointer(id, 1, gl.FLOAT, false, 0, 0);
            gl.enable(gl.BLEND);
            gl.blendFunc(gl.ONE, gl.ONE);  // Licht addiert sich
            uniforms = Object.fromEntries(['time', 'power', 'rough', 'warm', 'loud', 'pixels'].map(n => [n, gl.getUniformLocation(program, n)]));
        } else console.error(gl.getProgramInfoLog(program));
    }
    if (!uniforms) {  // keine Grafikbeschleunigung: ruhiger Ersatz
        canvas.style.cssText = 'border-radius:50%;scale:.7;background:radial-gradient(circle,#7df5d2,#2a6bff 45%,transparent 70%)';
    }

    function drawOrb() {
        const pixels = Math.min(900, Math.round(canvas.clientWidth * Math.min(devicePixelRatio, 2)));
        if (!pixels) return;
        if (canvas.width !== pixels) { canvas.width = canvas.height = pixels; gl.viewport(0, 0, pixels, pixels); }
        gl.clear(gl.COLOR_BUFFER_BIT);
        const values = { time: clock, power: look[0], rough: look[2], warm: look[3], loud, pixels };
        for (const name in values) gl.uniform1f(uniforms[name], values[name]);
        gl.drawArrays(gl.POINTS, 0, POINTS);
    }

    // Die letzten Sekunden Ton, neu kommt rechts dazu
    const past = new Array(56).fill(0);
    let lastBar = 0;
    function drawTrace(now) {
        if (now - lastBar < 90) return;
        lastBar = now;
        past.push(loud);
        past.shift();
        const scale = Math.min(devicePixelRatio, 2), w = Math.round(trace.clientWidth * scale), h = Math.round(trace.clientHeight * scale);
        if (!w) return;
        if (trace.width !== w || trace.height !== h) { trace.width = w; trace.height = h; }
        pen.clearRect(0, 0, w, h);
        pen.fillStyle = state === 'idle' || state === 'connecting' ? '#ffc46b' : '#7df5d2';
        const gap = w / past.length;
        past.forEach((v, i) => {
            const tall = Math.max(2 * scale, v * h);
            pen.globalAlpha = .3 + .7 * i / past.length;
            pen.fillRect(i * gap, (h - tall) / 2, gap * .5, tall);
        });
    }

    function frame(now) {
        requestAnimationFrame(frame);
        const busy = state === 'speaking' || state === 'thinking' || loud > .05;
        // Im Ruhezustand reichen wenige Bilder: spart Leistung fuer das Sprachmodell
        if (now - before < (calm.matches ? 500 : busy ? 30 : 48)) return;
        const step = Math.min((now - before) / 1000, .2);
        before = now;
        const goal = LOOK[state] || LOOK.idle;
        look = look.map((v, i) => v + (goal[i] - v) * Math.min(1, step * 5));
        loud += (level() - loud) * Math.min(1, step * 14);
        clock += calm.matches ? 0 : step * look[1] * 2;
        if (uniforms) drawOrb();
        drawTrace(now);
    }
    requestAnimationFrame(frame);
    return { set: s => { state = s; }, listen: f => { level = f; } };
})();
