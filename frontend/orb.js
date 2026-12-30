// Energiekugel: eine kleine Grafik auf der Grafikkarte, sparsam gerechnet
const Orb = (() => {
    const canvas = document.getElementById('canvas');
    const calm = matchMedia('(prefers-reduced-motion: reduce)');
    // state: wie stark, wie schnell, wie warm (0 = Eis, 1 = Glut)
    const LOOK = {
        connecting: [.12, .15, 0], idle: [.12, .12, 0], listening: [.42, .45, 0], thinking: [.55, 1.5, 1], speaking: [.75, .8, 0],
    };
    let look = [...LOOK.connecting], state = 'connecting', level = () => 0, loud = 0, clock = 0, before = 0;
    const gl = canvas.getContext('webgl', { alpha: true, premultipliedAlpha: true, antialias: false, powerPreference: 'low-power' });

    const FRAGMENT = `precision mediump float;
    uniform vec2 size; uniform float time, power, warm, loud;
    float wave(vec3 p) {
        p += .55 * sin(p.yzx * 1.7 + time * .7);
        p += .35 * sin(p.zxy * 2.9 - time * .5);
        return .5 + .5 * sin(p.x * 2.1 + p.y * 1.6 + p.z * 2.4 + time * .4);
    }
    void main() {
        vec2 uv = (gl_FragCoord.xy * 2. - size) / size.y;
        float angle = atan(uv.y, uv.x), r = length(uv);
        float radius = .62 + loud * .09 + (.012 + loud * .05) * sin(angle * 5. + time * 2.) * sin(angle * 3. - time * 1.3);
        vec3 deep = mix(vec3(.05, .20, .62), vec3(.50, .16, .20), warm);
        vec3 mid  = mix(vec3(.16, .60, 1.), vec3(1., .50, .24), warm);
        vec3 hot  = mix(vec3(.84, .98, 1.), vec3(1., .93, .76), warm);
        float d = r / radius;
        vec3 color = vec3(0.); float alpha = 0.;
        if (d < 1.) {
            float z = sqrt(1. - d * d);
            vec3 n = vec3(uv / radius, z);
            float a = wave(n * 1.5), b = wave(n * 2.6 + a * 1.6);
            float vein = pow(1. - abs(b - .5) * 2., 5.);
            color = mix(deep * .55, mid, a * (.35 + power * .5));
            color += hot * vein * (.22 + power * .75 + loud * .6);
            color += mid * pow(1. - z, 2.6) * (.9 + power);
            color += hot * pow(max(dot(n, normalize(vec3(-.45, .65, .7))), 0.), 22.) * .3;
            alpha = smoothstep(1., .975, d);
        }
        float halo = exp(-max(r - radius, 0.) * 6.5) * (.16 + power * .3 + loud * .35) * smoothstep(1., .72, r);
        vec3 light = mid * halo * (1. - alpha);
        gl_FragColor = vec4(color * alpha + light, max(alpha, halo * (1. - alpha) * .5));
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
    if (!uniforms) {  // keine Grafikbeschleunigung: ruhige Ersatzkugel
        canvas.style.cssText = 'border-radius:50%;scale:.62;background:radial-gradient(circle at 35% 30%,#d6f8ff,#2a9aff 45%,#0d338f)';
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
        const pixels = Math.min(460, Math.round(canvas.clientWidth * Math.min(devicePixelRatio, 1.5)));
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
