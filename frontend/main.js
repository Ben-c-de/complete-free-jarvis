// Jarvis - Oberfläche: zuhören, sprechen, Reaktor zeichnen
const $ = id => document.getElementById(id);
const statusEl = $('status');

const STATUS = {
    connecting: 'Verbinde',
    idle: 'Pausiert. Klick auf den Reaktor, um weiterzureden.',
    listening: 'Ich höre zu',
    thinking: 'Einen Moment',
    speaking: '',
};
let state = 'connecting';
function setState(next, text = STATUS[next]) {
    state = next;
    statusEl.textContent = text;
}

// ---------- Verbindung ----------
let ws;
let greeted = false;
let busy = false;        // Server arbeitet noch an der Antwort
let skip = false;        // Nutzer hat unterbrochen: Rest der Antwort verwerfen
let newReply = true;

function connect() {
    ws = new WebSocket(`ws://${location.host}/ws`);
    ws.onopen = () => {
        if (!greeted) {
            greeted = true;
            send('Jarvis activate', false);
        } else {
            busy = false;
            resume();
        }
    };
    ws.onmessage = event => {
        const data = JSON.parse(event.data);
        if (data.type === 'hello') showVoices(data);
        else if (data.type === 'weather') showWeather(data);
        else if (data.type === 'response' && !skip) {
            queue.push(data);
            if (!playing) playNext();
        } else if (data.type === 'done') {
            busy = false;
            skip = false;
            if (!playing) resume();
        }
    };
    ws.onclose = () => {
        stopListening();
        setState('connecting', 'Verbindung verloren. Läuft Jarvis noch?');
        setTimeout(connect, 3000);
    };
}

function request(message) {
    if (ws.readyState !== WebSocket.OPEN) return false;
    ws.send(JSON.stringify(message));
    busy = true;
    newReply = true;
    stopListening();
    setState('thinking');
    return true;
}

function send(text, show = true) {
    if (busy || playing) return false;
    if (!request({ text })) return false;
    if (show) {
        $('you').textContent = text;
        $('reply').textContent = '';
        addLog('user', text);
    }
    return true;
}

// ---------- Sprechen ----------
const queue = [];
let playing = false;
let currentAudio = null;
let finishCurrent = null;
let audioContext, analyser, spectrum;

function setupAudio() {
    if (audioContext) return;
    audioContext = new AudioContext();
    analyser = audioContext.createAnalyser();
    analyser.fftSize = 256;
    analyser.smoothingTimeConstant = 0.75;
    spectrum = new Uint8Array(analyser.frequencyBinCount);
    analyser.connect(audioContext.destination);
}

// Ohne erlaubten Ton wartet Jarvis auf den ersten Klick
async function audioReady() {
    setupAudio();
    if (audioContext.state === 'running') return;
    audioContext.resume();
    await new Promise(r => setTimeout(r, 150));
    if (audioContext.state === 'running') return;
    setState('idle', 'Klick einmal ins Fenster, dann darf ich sprechen.');
    await new Promise(resolve => {
        const unlock = async () => {
            await audioContext.resume();
            removeEventListener('pointerdown', unlock, true);
            removeEventListener('keydown', unlock, true);
            resolve();
        };
        addEventListener('pointerdown', unlock, true);
        addEventListener('keydown', unlock, true);
    });
}

async function playNext() {
    const item = queue.shift();
    if (!item) {
        playing = false;
        if (busy) setState('thinking');
        else resume();
        return;
    }
    playing = true;
    stopListening();
    await audioReady();
    setState('speaking');
    showReply(item.text);

    let done = false;
    finishCurrent = () => {
        if (done) return;
        done = true;
        currentAudio = null;
        playNext();
    };
    if (item.audio) playAudio(item.audio, finishCurrent);
    else speakInBrowser(item.text, finishCurrent);
}

function playAudio(base64, finish) {
    const bytes = Uint8Array.from(atob(base64), c => c.charCodeAt(0));
    const url = URL.createObjectURL(new Blob([bytes], { type: 'audio/mpeg' }));
    const audio = new Audio(url);
    const end = () => { URL.revokeObjectURL(url); finish(); };
    currentAudio = audio;
    audioContext.createMediaElementSource(audio).connect(analyser);
    audio.onended = end;
    audio.onerror = end;
    audio.play().catch(end);
}

// Ersatzstimme: Windows liest vor
function speakInBrowser(text, finish) {
    if (!window.speechSynthesis) { finish(); return; }
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = 'de-DE';
    const german = speechSynthesis.getVoices().filter(v => v.lang.startsWith('de'));
    const voice = german.find(v => /Natural|Conrad|Killian|Stefan/.test(v.name)) || german[0];
    if (voice) utterance.voice = voice;
    utterance.onend = finish;
    utterance.onerror = finish;
    // Falls das Ende nie gemeldet wird, trotzdem weitermachen
    setTimeout(finish, 5000 + text.length * 120);
    speechSynthesis.speak(utterance);
}

function interrupt() {
    skip = busy;
    queue.length = 0;
    if (currentAudio) currentAudio.pause();
    if (window.speechSynthesis) speechSynthesis.cancel();
    if (finishCurrent) finishCurrent();
}

// ---------- Zuhören ----------
const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
const NAME = /\b(jarvis|jarwis|dscharvis|dschawis|tscharwis|java's)\b/i;
let recognition = null;
let listening = false;
let paused = false;
let micBlocked = false;
let lastAnswer = 0;

if (SpeechRecognition) {
    recognition = new SpeechRecognition();
    recognition.lang = 'de-DE';
    recognition.continuous = true;
    recognition.interimResults = false;
    recognition.onresult = event => {
        const result = event.results[event.results.length - 1];
        const text = result.isFinal ? result[0].transcript.trim() : '';
        if (!text) return;
        // Kurz nach einer Antwort geht das Gespräch auch ohne Namen weiter
        const addressed = NAME.test(text) || Date.now() - lastAnswer < 15000;
        if ($('wake').checked && !addressed) return;
        send(text);
    };
    recognition.onend = () => {
        listening = false;
        setTimeout(startListening, 300);
    };
    recognition.onerror = event => {
        if (event.error === 'not-allowed') {
            micBlocked = true;
            setState('idle', 'Mikrofon ist blockiert. Erlaube es über das Symbol oben im Fenster und drück F5.');
        }
    };
}

function resume() {
    lastAnswer = Date.now();
    if (!recognition) { setState('idle', 'Dieser Browser kann nicht zuhören. Bitte Google Chrome installieren.'); return; }
    if (micBlocked) { setState('idle', 'Mikrofon ist blockiert. Du kannst unten schreiben.'); return; }
    if (paused) { setState('idle'); return; }
    startListening();
}

function startListening() {
    if (!recognition || listening || playing || busy || paused || micBlocked || ws.readyState !== WebSocket.OPEN) return;
    try {
        recognition.start();
        listening = true;
        setState('listening', $('wake').checked ? 'Sag „Jarvis“' : STATUS.listening);
    } catch (e) { /* läuft schon */ }
}

function stopListening() {
    if (!recognition || !listening) return;
    listening = false;
    recognition.stop();
}

$('reactor').addEventListener('click', () => {
    if (playing) { interrupt(); return; }
    if (busy) return;
    paused = !paused;
    if (paused) stopListening();
    resume();
});

// ---------- Anzeige ----------
function showReply(text) {
    const reply = $('reply');
    reply.textContent = newReply ? text : `${reply.textContent} ${text}`;
    if (newReply) addLog('jarvis', text);
    else $('log').lastElementChild.textContent += ` ${text}`;
    newReply = false;
    $('caption').scrollTop = $('caption').scrollHeight;
}

function addLog(role, text) {
    const log = $('log');
    log.querySelector('.empty')?.remove();
    const p = document.createElement('p');
    p.className = role;
    p.textContent = text;
    log.appendChild(p);
    log.scrollTop = log.scrollHeight;
}

function showWeather({ city, weather }) {
    $('weather').textContent = weather ? `${city}, ${weather.temp} °C, ${weather.description}` : '';
}

function showVoices({ voices, voice }) {
    $('voice').replaceChildren(...Object.entries(voices).map(([id, name]) => new Option(name, id, false, id === voice)));
}

function tick() {
    $('clock').textContent = new Date().toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' });
}
tick();
setInterval(tick, 1000);

$('composer').addEventListener('submit', event => {
    event.preventDefault();
    const text = $('input').value.trim();
    if (!text) return;
    if (playing) interrupt();
    if (send(text)) $('input').value = '';
});
$('voice').addEventListener('change', event => {
    if (playing) interrupt();
    if (!busy) request({ voice: event.target.value });
});
$('wake').checked = localStorage.getItem('wake') === '1';
$('wake').addEventListener('change', event => {
    localStorage.setItem('wake', event.target.checked ? '1' : '0');
    if (state === 'listening') setState('listening', event.target.checked ? 'Sag „Jarvis“' : STATUS.listening);
});
$('open-panel').addEventListener('click', () => $('panel').showModal());
$('close-panel').addEventListener('click', () => $('panel').close());
$('panel').addEventListener('click', event => { if (event.target === $('panel')) $('panel').close(); });

// ---------- Reaktor ----------
const canvas = $('canvas');
const draw = canvas.getContext('2d');
const calm = matchMedia('(prefers-reduced-motion: reduce)');
const RAYS = 160;
const COILS = 10;
const TAU = Math.PI * 2;
const heights = new Float32Array(RAYS);
let glow = 0.3;
let turn = 0;
let before = 0;

function level(i, t) {
    const side = Math.abs(i / RAYS * 2 - 1);  // links und rechts gespiegelt
    if (state === 'speaking') {
        if (currentAudio && spectrum) return spectrum[Math.floor(2 + side * 60)] / 255;
        return 0.35 + 0.3 * Math.sin(t * 9 + side * 14) * Math.sin(t * 3.1);
    }
    if (state === 'thinking') {
        const distance = Math.abs(((i / RAYS - t * 0.55) % 1 + 1) % 1 - 0.5);
        return Math.max(0, distance - 0.3) * 3.2;
    }
    if (state === 'listening') return 0.1 + 0.05 * Math.sin(t * 1.6 + i / RAYS * TAU * 3);
    return 0.02;
}

function render(now) {
    requestAnimationFrame(render);
    if (calm.matches && now - before < 120) return;
    const step = Math.min((now - before) / 1000, 0.1);
    before = now;
    const t = now / 1000;

    const ratio = devicePixelRatio || 1;
    const size = Math.round(Math.min(canvas.clientWidth, canvas.clientHeight) * ratio);
    if (!size) return;
    if (canvas.width !== size) canvas.width = canvas.height = size;
    if (analyser && state === 'speaking') analyser.getByteFrequencyData(spectrum);

    const r = size / 2;
    const light = { speaking: 1, listening: 0.75, thinking: 0.5, idle: 0.25, connecting: 0.15 }[state];
    glow += (light - glow) * Math.min(1, step * 5);
    if (!calm.matches) turn += step * (state === 'thinking' ? 0.7 : 0.05);

    draw.setTransform(1, 0, 0, 1, r, r);
    draw.clearRect(-r, -r, size, size);

    // Kern
    const core = draw.createRadialGradient(0, 0, 0, 0, 0, r * 0.62);
    core.addColorStop(0, `rgba(255,255,255,${0.25 + glow * 0.75})`);
    core.addColorStop(0.28, `rgba(214,244,255,${0.12 + glow * 0.6})`);
    core.addColorStop(0.55, `rgba(160,215,240,${glow * 0.22})`);
    core.addColorStop(1, 'rgba(160,215,240,0)');
    draw.fillStyle = core;
    draw.beginPath();
    draw.arc(0, 0, r * 0.62, 0, TAU);
    draw.fill();

    // Zehn Kupferspulen
    draw.save();
    draw.rotate(turn);
    for (let i = 0; i < COILS; i++) {
        draw.rotate(TAU / COILS);
        draw.beginPath();
        draw.arc(0, 0, r * 0.52, -0.23, 0.23);
        draw.arc(0, 0, r * 0.42, 0.21, -0.21, true);
        draw.closePath();
        draw.fillStyle = '#2b060b';
        draw.fill();
        draw.strokeStyle = '#e9bd6b';
        draw.lineWidth = r * 0.008;
        draw.stroke();
        draw.lineWidth = r * 0.005;
        for (let k = -2; k <= 2; k++) {
            const a = k * 0.075;
            draw.beginPath();
            draw.moveTo(Math.cos(a) * r * 0.43, Math.sin(a) * r * 0.43);
            draw.lineTo(Math.cos(a) * r * 0.51, Math.sin(a) * r * 0.51);
            draw.stroke();
        }
    }
    draw.restore();

    // Stimme als Strahlenkranz
    draw.lineCap = 'round';
    draw.lineWidth = r * 0.009;
    draw.strokeStyle = state === 'thinking' ? '#e9bd6b' : '#e4f8ff';
    draw.globalAlpha = 0.35 + glow * 0.65;
    draw.beginPath();
    for (let i = 0; i < RAYS; i++) {
        heights[i] += (level(i, t) - heights[i]) * Math.min(1, step * 16);
        const a = i / RAYS * TAU + Math.PI / 2;
        const inner = r * 0.6;
        const outer = inner + r * (0.012 + Math.max(0, heights[i]) * 0.36);
        draw.moveTo(Math.cos(a) * inner, Math.sin(a) * inner);
        draw.lineTo(Math.cos(a) * outer, Math.sin(a) * outer);
    }
    draw.stroke();
    draw.globalAlpha = 1;
}
requestAnimationFrame(render);

connect();
