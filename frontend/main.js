// Jarvis - Oberfläche: zuhören, sprechen, Gespräch und Ergebnisse zeigen
const $ = id => document.getElementById(id);
const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
};

const STATUS = {
    connecting: 'Verbinde',
    idle: 'Mikrofon ist aus',
    listening: 'Ich höre zu',
    thinking: 'Einen Moment',
    speaking: 'Jarvis spricht',
};
function setState(next, text = STATUS[next]) {
    Orb.set(next);
    $('status').textContent = text;
}

// ---------- Gespräch anzeigen ----------
const HELP = {
    'Am PC': ['Öffne den Rechner', 'Was liegt auf meinem Desktop?', 'Räum meine Downloads auf', 'Mach einen Screenshot', 'Lautstärke auf 30', 'Wie geht es dem PC?'],
    'Schreiben': ['Schreib eine Mail an Oma, dass ich Sonntag komme', 'Erstelle eine Präsentation über Solarenergie mit 6 Folien', 'Schreib einen Brief an den Vermieter wegen der Heizung', 'Notiere: Milch kaufen'],
    'Wissen': ['Such nach den besten E-Bikes', 'Was gibt es Neues?', 'Wie wird das Wetter morgen?', 'Was siehst du auf meinem Bildschirm?', 'Was ist 17 mal 23?'],
    'Merken und erinnern': ['Erinnere mich in 10 Minuten an die Pizza', 'Merk dir, dass ich Vegetarier bin', 'Was weißt du über mich?'],
    'Andere KIs und Musik': ['Frag Claude, wie ich eine Firma gründe', 'Frag ChatGPT nach einem Logo-Text', 'Spiel Lofi auf YouTube', 'Nächstes Lied'],
};
const stream = $('stream');
let replyNode = null;

function add(node) {
    const start = stream.querySelector('.help.start');
    if (node.className === 'said') start?.remove();  // Beispiele bleiben bis zur ersten Frage stehen
    if (start?.isConnected) start.before(node);
    else stream.append(node);
    while (stream.children.length > 80) stream.firstElementChild.remove();
    follow();
    return node;
}

// Neues unten zeigen. Solange die Beispiele stehen, oben bleiben.
function follow() {
    stream.scrollTop = stream.querySelector('.help.start') ? 0 : stream.scrollHeight;
}

function helpList(className = 'help') {
    const box = el('div', className);
    for (const [title, examples] of Object.entries(HELP)) {
        const group = el('div');
        group.append(el('h3', '', title));
        for (const example of examples) {
            const button = el('button', '', example);
            button.type = 'button';
            button.onclick = () => submit(example);
            group.append(button);
        }
        box.append(group);
    }
    return box;
}

function showReply(text) {
    if (!replyNode?.isConnected) replyNode = add(el('p', 'reply', text));
    else replyNode.textContent += ` ${text}`;
    follow();
}

function showCard(card) {
    if (card.help) { add(helpList()); return; }
    const box = el('div', 'card');
    if (card.title) box.append(el('h3', '', card.title));
    if (card.lines?.length) {
        const list = el('ul');
        list.append(...card.lines.map(line => el('li', '', line)));
        box.append(list);
    }
    if (card.text) box.append(el('p', 'long', card.text));
    const actions = el('div', 'actions');
    for (const { id, label } of card.buttons || []) {
        const button = el('button', '', label);
        button.type = 'button';
        button.onclick = () => ws.readyState === WebSocket.OPEN && ws.send(JSON.stringify({ button: id }));
        actions.append(button);
    }
    if (card.copy) {
        const button = el('button', '', 'Text kopieren');
        button.type = 'button';
        button.onclick = async () => {
            await navigator.clipboard.writeText(card.copy);
            button.textContent = 'Kopiert';
        };
        actions.append(button);
    }
    box.append(actions);
    add(box);
    replyNode = null;
}

// ---------- Verbindung ----------
let ws;
let started = false;
let turn = 0;        // jede Anfrage hat eine Nummer, veraltete Antworten werden verworfen
let busy = false;

function connect() {
    ws = new WebSocket(`ws://${location.host}/ws`);
    ws.onopen = () => {
        busy = false;
        if (started) resume();
        else { started = true; request({ start: true }); }
    };
    ws.onmessage = event => {
        const data = JSON.parse(event.data);
        if (data.turn && data.turn !== turn) return;
        if (data.type === 'hello') showSettings(data);
        else if (data.type === 'weather') showWeather(data);
        else if (data.type === 'status') { if (busy && !playing) setState('thinking', data.text); }
        else if (data.type === 'card') showCard(data.card);
        else if (data.type === 'response') {
            queue.push(data);
            if (!playing) playNext();
        } else if (data.type === 'done') {
            busy = false;
            if (!playing) resume();
        }
    };
    ws.onclose = () => {
        busy = false;
        stopListening();
        setState('connecting', 'Verbindung verloren');
        setTimeout(connect, 2000);
    };
}

function request(message) {
    if (ws?.readyState !== WebSocket.OPEN) return false;
    turn += 1;
    ws.send(JSON.stringify({ ...message, turn }));
    busy = true;
    replyNode = null;
    stopListening();
    setState('thinking');
    return true;
}

function submit(text) {
    if (playing || busy) interrupt();
    if (!request({ text })) return false;
    add(el('p', 'said', text));
    $('heard').textContent = '';
    return true;
}

function interrupt() {
    if (busy) ws.send(JSON.stringify({ stop: true }));
    turn += 1;  // was jetzt noch kommt, gehört zur alten Antwort
    busy = false;
    queue.length = 0;
    currentAudio?.pause();
    window.speechSynthesis?.cancel();
    if (finishCurrent) finishCurrent();
    else resume();
}

// ---------- Sprechen ----------
const queue = [];
let playing = false;
let currentAudio = null;
let finishCurrent = null;
let audioContext, analyser, wave;

function setupAudio() {
    if (audioContext) return;
    audioContext = new AudioContext();
    analyser = audioContext.createAnalyser();
    analyser.fftSize = 512;
    wave = new Uint8Array(analyser.fftSize);
    analyser.connect(audioContext.destination);
}

Orb.listen(() => {
    if (!playing) return 0;
    if (!currentAudio) return .35 + .25 * Math.sin(performance.now() / 90) * Math.sin(performance.now() / 310);
    analyser.getByteTimeDomainData(wave);
    let sum = 0;
    for (const v of wave) sum += (v - 128) ** 2;
    return Math.min(1, Math.sqrt(sum / wave.length) / 32);
});

// Ohne erlaubten Ton wartet Jarvis auf den ersten Klick
async function audioReady() {
    setupAudio();
    if (audioContext.state === 'running') return;
    audioContext.resume();
    await new Promise(r => setTimeout(r, 150));
    if (audioContext.state === 'running') return;
    setState('idle', 'Klick einmal ins Fenster, dann darf ich sprechen');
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
    finishCurrent = null;
    const item = queue.shift();
    if (!item) {
        playing = false;
        if (busy) setState('thinking');
        else resume();
        return;
    }
    playing = true;
    stopListening();
    let done = false;
    const finish = () => {
        if (done) return;
        done = true;
        currentAudio = null;
        playNext();
    };
    finishCurrent = finish;
    showReply(item.text);
    await audioReady();
    if (done) return;
    setState('speaking');
    if (item.audio) playAudio(item.audio, finish);
    else speakInBrowser(item.text, finish);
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

// ---------- Zuhören ----------
const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
const NAME = /\b(jarvis|jarwis|dscharvis|dschawis|tscharwis|java's)\b/i;
const PAUSE = 900;       // so lange still, dann gilt der Satz als fertig
let recognition = null;
let listening = false;
let paused = false;
let micBlocked = false;
let lastAnswer = 0;
let settle;

if (SpeechRecognition) {
    recognition = new SpeechRecognition();
    recognition.lang = 'de-DE';
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.onresult = event => {
        if (busy || playing || !listening) return;
        const results = [...event.results].slice(event.resultIndex);
        const text = results.map(r => r[0].transcript).join(' ').trim();
        if (!text) return;
        // Kurz nach einer Antwort geht das Gespräch auch ohne Namen weiter
        if ($('wake').checked && !NAME.test(text) && Date.now() - lastAnswer > 15000) return;
        $('heard').textContent = text;
        clearTimeout(settle);
        // Nicht auf die Endfassung von Chrome warten: spart rund eine Sekunde
        if (results.every(r => r.isFinal)) submit(text);
        else settle = setTimeout(() => { if (listening && !busy && !playing) submit(text); }, PAUSE);
    };
    recognition.onend = () => {
        listening = false;
        setTimeout(startListening, 200);
    };
    recognition.onerror = event => {
        if (event.error === 'not-allowed') {
            micBlocked = true;
            setState('idle', 'Mikrofon ist blockiert');
            $('heard').textContent = 'Erlaube es über das Symbol oben im Fenster und drück F5.';
        }
    };
}

function resume() {
    lastAnswer = Date.now();
    if (!recognition) { setState('idle', 'Zum Zuhören bitte Google Chrome installieren'); return; }
    if (micBlocked) { setState('idle', 'Mikrofon ist blockiert'); return; }
    if (paused) { setState('idle'); return; }
    setState('listening', $('wake').checked ? 'Sag „Jarvis“' : STATUS.listening);
    startListening();
}

function startListening() {
    if (!recognition || listening || playing || busy || paused || micBlocked || ws.readyState !== WebSocket.OPEN) return;
    try {
        recognition.start();
        listening = true;
    } catch (e) { /* läuft schon */ }
}

function stopListening() {
    clearTimeout(settle);
    if (!recognition || !listening) return;
    listening = false;
    recognition.abort();
}

$('orb').addEventListener('click', () => {
    if (playing || busy) { interrupt(); return; }
    paused = !paused;
    if (paused) stopListening();
    resume();
});

// ---------- Anzeige und Einstellungen ----------
function showWeather({ city, weather }) {
    $('weather').textContent = weather ? `${city}, ${weather.temp} °C, ${weather.description}` : '';
}

function showSettings({ voices, voice, models, model, provider, claude }) {
    $('voice').replaceChildren(...Object.entries(voices).map(([id, name]) => new Option(name, id, false, id === voice)));
    $('model').replaceChildren(...models.map(name => new Option(name, name, false, name === model)));
    $('model-note').textContent = provider === 'ollama'
        ? 'Hier stehen alle Modelle, die du mit Ollama geladen hast. Kleinere antworten schneller, größere klüger.'
        : 'Google Gemini, eingestellt in 1_installieren.';
    $('claude-note').textContent = claude
        ? 'Claude ist verbunden. Sag „Frag Claude …“ oder häng „mit Claude“ an einen Schreibauftrag.'
        : '„Frag Claude …“ öffnet Claude im Browser. Für Antworten direkt hier muss Claude Code installiert sein, siehe README.';
}

function tick() {
    $('clock').textContent = new Date().toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' });
}
tick();
setInterval(tick, 1000);

$('composer').addEventListener('submit', event => {
    event.preventDefault();
    const text = $('input').value.trim();
    if (text && submit(text)) $('input').value = '';
});
$('voice').addEventListener('change', event => { if (playing || busy) interrupt(); request({ voice: event.target.value }); });
$('model').addEventListener('change', event => { if (playing || busy) interrupt(); request({ model: event.target.value }); });
$('wake').checked = localStorage.getItem('wake') === '1';
$('wake').addEventListener('change', event => {
    localStorage.setItem('wake', event.target.checked ? '1' : '0');
    if (!busy && !playing) resume();
});
$('open-help').addEventListener('click', () => add(helpList()));
$('open-panel').addEventListener('click', () => $('panel').showModal());
$('close-panel').addEventListener('click', () => $('panel').close());
$('panel').addEventListener('click', event => { if (event.target === $('panel')) $('panel').close(); });

stream.append(helpList('help start'));
connect();
