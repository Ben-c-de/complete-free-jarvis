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
const stream = $('stream');
let replyNode = null;

function add(node) {
    document.body.classList.add('talk');  // ab jetzt gehört der Platz dem Gespräch
    stream.append(node);
    while (stream.children.length > 120) stream.firstElementChild.remove();
    follow();
    return node;
}

function follow() {
    stream.scrollTop = stream.scrollHeight;
}
new ResizeObserver(follow).observe(stream);

// Startansicht: Beispiele füllen nur das Eingabefeld, abgeschickt wird selbst
const IDEAS = {
    'E-Mail schreiben': 'Schreib eine E-Mail an ',
    'Präsentation erstellen': 'Erstelle eine PowerPoint-Präsentation über ',
    'Dokument schreiben': 'Schreib ein Word-Dokument über ',
    'App bedienen': 'Öffne die App ',
    'Termin eintragen': 'Trag einen Termin ein: ',
    'Datei finden': 'Such die Datei ',
};
$('ideas').append(...Object.entries(IDEAS).map(([label, start]) => {
    const button = el('button', '', label);
    button.type = 'button';
    button.onclick = () => { $('input').value = start; $('input').focus(); };
    return button;
}));

function showStart({ claude, recent }) {
    $('hint').textContent = claude ? 'Sag es einfach oder tipp auf ein Beispiel und schreib weiter.'
        : 'Gerade antwortet nur das kleine Gratis-Modell. Schließ Jarvis und starte im Jarvis-Ordner die Datei 6_claude_verbinden, dann denkt Claude für mich.';
    $('recent').replaceChildren();
    if (recent?.length) {
        $('recent').append('Zuletzt erstellt:');
        for (const { id, name } of recent.slice(0, 2)) {
            const button = el('button', '', name);
            button.type = 'button';
            button.title = name;
            button.onclick = () => press(id);
            $('recent').append(button);
        }
    }
}

// ---------- Formatierter Text ----------
// Baut nur eigene Elemente und setzt Text ein, fremdes HTML kann so nichts ausführen
function inline(node, text) {
    const pattern = /\*\*(.+?)\*\*|`([^`]+)`|\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)|(https?:\/\/[^\s<>)]+)|(?<![*\w])\*(?!\s)([^*]+?)\*(?!\w)/g;
    let end = 0;
    for (const m of text.matchAll(pattern)) {
        node.append(text.slice(end, m.index));
        if (m[1]) node.append(el('strong', '', m[1]));
        else if (m[2]) node.append(el('code', '', m[2]));
        else if (m[6]) node.append(el('em', '', m[6]));
        else {
            const link = el('a', '', m[3] || m[5].replace(/^https?:\/\/(www\.)?/, ''));
            link.href = m[4] || m[5];
            link.target = '_blank';
            link.rel = 'noreferrer noopener';
            node.append(link);
        }
        end = m.index + m[0].length;
    }
    node.append(text.slice(end));
    return node;
}

function markdown(source) {
    const box = el('div', 'text');
    const lines = source.replace(/\r/g, '').split('\n');
    const isTable = line => /^\s*\|.*\|\s*$/.test(line || '');
    for (let i = 0; i < lines.length; i++) {
        const line = lines[i];
        let m;
        if (/^\s*```/.test(line)) {
            const code = [];
            while (++i < lines.length && !/^\s*```/.test(lines[i])) code.push(lines[i]);
            const pre = el('pre');
            pre.append(el('code', '', code.join('\n')));
            box.append(pre);
        } else if (isTable(line)) {
            const table = el('table');
            let head = true;
            for (; isTable(lines[i]); i++) {
                if (/^[\s|:-]+$/.test(lines[i])) continue;
                const row = el('tr');
                for (const cell of lines[i].trim().replace(/^\||\|$/g, '').split('|')) row.append(inline(el(head ? 'th' : 'td'), cell.trim()));
                table.append(row);
                head = false;
            }
            i--;
            const wrap = el('div', 'wide');
            wrap.append(table);
            box.append(wrap);
        } else if ((m = line.match(/^(#{1,6})\s+(.+)/))) {
            box.append(inline(el(m[1].length < 3 ? 'h4' : 'h5'), m[2]));
        } else if ((m = line.match(/^(\s*)(?:[-*•]|(\d+)[.)])\s+(.+)/))) {
            const kind = m[2] ? 'OL' : 'UL';
            let list = box.lastElementChild;
            if (list?.tagName !== kind) {
                list = el(kind.toLowerCase());
                if (m[2]) list.start = Number(m[2]);
                box.append(list);
            }
            const item = inline(el('li'), m[3]);
            if (m[1].length > 1) item.className = 'sub';
            list.append(item);
        } else if (/^\s*(-{3,}|\*{3,})\s*$/.test(line)) {
            box.append(el('hr'));
        } else if (line.trim()) {
            box.append(inline(el('p'), line.replace(/^>\s?/, '')));
        }
    }
    return box;
}

let stepsNode = null;
function showStep(text) {
    if (!stepsNode?.isConnected) stepsNode = add(el('ul', 'steps'));
    if (stepsNode.lastElementChild?.textContent !== text) stepsNode.append(el('li', '', text));
    replyNode = null;
    follow();
}

const press = id => ws.readyState === WebSocket.OPEN && ws.send(JSON.stringify({ button: id }));

let greeted = false;
function showReply(text) {
    if (!document.body.classList.contains('talk')) {  // Begrüßung groß in der Mitte
        $('greeting').textContent = greeted ? `${$('greeting').textContent} ${text}` : text;
        greeted = true;
        return;
    }
    if (!replyNode?.isConnected) replyNode = add(el('p', 'reply', text));
    else replyNode.textContent += ` ${text}`;
    follow();
}

function showCard(card) {
    const file = /^(pptx|docx|xlsx|pdf|html|txt|md|csv|ics|json|svg|py|css|srt)$/.test(card.kind || '');
    const box = el('div', `card${card.approve ? ' approve' : ''}${file ? ' file' : card.kind === 'mail' ? ' mail' : ''}`);
    if (file) box.append(el('span', `sheet ${card.kind}`, card.kind.toUpperCase()));
    if (card.title) box.append(el('h3', '', card.title));
    if (card.lines?.length) {
        const list = el('ul');
        list.append(...card.lines.map(line => el('li', '', line)));
        box.append(list);
    }
    if (card.text) box.append(el('p', 'long', card.text));
    if (card.code) box.append(el('pre', '', card.code));
    if (card.markdown) box.append(markdown(card.markdown));
    const actions = el('div', 'actions');
    for (const { id, label } of card.buttons || []) {
        const button = el('button', '', label);
        button.type = 'button';
        button.onclick = () => { press(id); if (asking) { asking = false; actions.remove(); } };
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
    replyNode = stepsNode = null;
}

// ---------- Verbindung ----------
let ws;
let started = false;
let turn = 0;        // jede Anfrage hat eine Nummer, veraltete Antworten werden verworfen
let busy = false;
let asking = false;    // Jarvis wartet auf eine Freigabe
const held = [];       // Meldungen, die warten, bis der Nutzer ausgeredet hat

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
        else if (data.type === 'step') { showStep(data.text); if (busy && !playing) setState('thinking', 'Ich arbeite daran'); }
        else if (data.type === 'ask') { asking = true; if (!playing) resume(); }
        else if (data.type === 'card') showCard(data.card);
        else if (data.type === 'response') {
            // Von selbst gemeldet: nicht dazwischenreden
            if (!data.turn && (draft || busy || playing)) { held.push(data); return; }
            queue.push(data);
            if (!playing) playNext();
        } else if (data.type === 'done') {
            busy = asking = false;
            stepsNode = null;
            if (draft === sentText) clearDraft();
            if (!playing) resume();
        }
    };
    ws.onclose = () => {
        busy = asking = false;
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
    asking = answered = false;
    spokenNow = '';
    replyNode = stepsNode = null;
    setState('thinking');
    return true;
}

let saidNode = null;
function submit(text, more = false) {
    if (asking && busy) {
        ws.send(JSON.stringify({ reply: text }));
        asking = false;
        add(el('p', 'said', text));
        clearDraft();
        setState('thinking');
        return true;
    }
    if (playing || busy) interrupt(true);
    if (!request({ text })) return false;
    // Weitergeredet, bevor eine Antwort kam: derselbe Satz, nicht zwei
    if (more && saidNode?.isConnected) saidNode.textContent = text;
    else saidNode = add(el('p', 'said', text));
    sentAt = Date.now();
    $('heard').textContent = '';
    startListening();
    return true;
}

function interrupt(quiet = false) {
    if (busy) ws.send(JSON.stringify({ stop: true }));
    speakUp();
    turn += 1;  // was jetzt noch kommt, gehört zur alten Antwort
    busy = asking = false;
    queue.length = 0;
    currentAudio?.pause();
    window.speechSynthesis?.cancel();
    const finish = finishCurrent;
    finishCurrent = null;
    playing = false;
    currentAudio = null;
    speech += 1;
    finish?.();
    if (!quiet) resume();
}

// ---------- Sprechen ----------
const queue = [];
let playing = false;
let currentAudio = null;
let finishCurrent = null;
const VOLUME = .4;  // bei voller Lautstärke übertönt er am Mikrofon jeden Zuruf
let audioContext, analyser, volume, wave;

function setupAudio() {
    if (audioContext) return;
    audioContext = new AudioContext();
    analyser = audioContext.createAnalyser();
    analyser.fftSize = 512;
    wave = new Uint8Array(analyser.fftSize);
    volume = audioContext.createGain();  // zum Leiserwerden, wenn jemand dazwischenruft
    volume.gain.value = VOLUME;
    analyser.connect(volume).connect(audioContext.destination);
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

let speech = 0;  // zählt hoch, damit eine abgebrochene Wiedergabe nichts mehr auslöst
async function playNext() {
    finishCurrent = null;
    const item = queue.shift();
    if (!item) {
        playing = false;
        if (busy && !asking) { setState('thinking'); startListening(); }
        else resume();
        return;
    }
    const first = !playing;
    playing = answered = true;
    if (first) { clearDraft(); restartListening(); }
    const own = ++speech;
    let done = false;
    const finish = () => {
        if (done) return;
        done = true;
        if (own !== speech) return;
        currentAudio = null;
        playNext();
    };
    finishCurrent = finish;
    showReply(item.text);
    spokenNow = `${spokenNow} ${item.text}`.slice(-600);
    await audioReady();
    if (done || own !== speech) return;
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
const STOP = /\b(stopp?(?:en)?|warte|halt|moment|ruhe|sei still|hör auf|aufhören|abbrechen|schluss|das reicht)\b/g;
const CANCEL = /\b(stopp?(?:en)?|hör auf|aufhören|abbrechen|vergiss es)\b/g;  // während er arbeitet
// Endet der Satz so, kommt fast sicher noch etwas
const OPEN_END = /(?:,|\b(?:und|oder|aber|also|dass|weil|wenn|ob|der|die|das|den|dem|ein|eine|einen|einem|einer|mit|für|von|zu|zum|zur|im|in|an|auf|über|bei|aus|nach|wie|als|sondern|damit|dann|noch|mein|meine|meinen|ich|er|sie|es|soll|kann|möchte|will|äh|ähm|hm|quasi|irgendwie|zum beispiel))$/i;
// Kurze Handgriffe brauchen keine Bedenkzeit
const QUICK = /^(?:jarvis,? )?(?:bitte )?(?:stopp?|pause|weiter|ja|nein|(?:mach )?(?:lauter|leiser)|nächstes lied|wie spät ist es|wie viel uhr ist es|ausführen|(?:öffne|starte|schließe?) [\wäöüß.-]+)$/i;
// Lieber zu früh als zu spät: Weiterreden hält die Antwort an und ergänzt den Satz
const PATIENCE = { kurz: 500, normal: 800, lang: 2200 };
const MERGE = 6000;      // so lange nach dem Absenden zählt Weiterreden noch zum selben Satz

let recognition = null;
let listening = false;
let paused = false;
let micBlocked = false;
let settle;
let draft = '';          // was gerade gesagt wird, auch über Sprechpausen hinweg
let kept = '';           // Teil davon aus früheren Abschnitten der Erkennung
let from = 0;            // ab hier zählen die Ergebnisse des laufenden Abschnitts
let count = 0;
let sentText = '';
let sentAt = 0;
let spokenNow = '';
let answered = false;    // zur laufenden Frage kam schon eine Antwort, ab da ist alles Gehörte Echo oder Zwischenruf
let stoppedAt = 0;

const words = text => text.toLowerCase().replace(/[^\p{L}\p{N} ]/gu, '').replace(/\s+/g, ' ').trim();

function clearDraft() {
    clearTimeout(settle);
    draft = kept = sentText = '';
    from = count;
    $('heard').textContent = '';
}

// final: Chrome ist sicher, dass der Satz zu Ende ist, dafür hat es selbst schon gewartet
function patience(text, final) {
    if (QUICK.test(text.trim())) return final ? 100 : 450;
    const base = PATIENCE[localStorage.getItem('patience')] || PATIENCE.normal;
    return OPEN_END.test(text.trim()) ? base + 1200 : final ? base * .35 : base;
}

// Stoppwort öfter gehört, als er es selbst gesagt hat
function calledOut(text, pattern) {
    const often = source => (words(source).match(pattern) || []).length;
    return often(text) > often(spokenNow);
}

// Er denkt noch nach: „Stopp“ zählt immer, „halt“ und „warte“ nur allein, sonst sind es Füllwörter
function callsOff(text) {
    const all = words(text), sent = words(sentText);
    const extra = sent && all.startsWith(sent) ? all.slice(sent.length).trim() : all;
    return Boolean(extra) && (extra.search(CANCEL) >= 0 || !extra.replace(STOP, '').trim());
}

function heard(text, final) {
    // Er spricht oder arbeitet: nur ein Stoppwort hält ihn an, sein eigenes Echo nicht
    const speaking = playing || (busy && !asking && answered);
    if (speaking ? calledOut(text, STOP) : busy && !asking && callsOff(text)) { stopNow(); return; }
    if (speaking || (busy && !asking && Date.now() - sentAt > MERGE)) return;
    // „Stopp, stopp!“: Der Nachklang ist keine neue Frage
    if (Date.now() - stoppedAt < 3000 && !words(text).replace(STOP, '').trim()) { clearDraft(); restartListening(); return; }
    if (words(text) === words(draft)) {  // nur die Endfassung desselben Satzes: jetzt geht es schneller
        if (final && text !== sentText) { clearTimeout(settle); settle = setTimeout(finishSentence, patience(text, true)); }
        return;
    }
    draft = text;
    if (busy && !asking) {
        if (words(text) === words(sentText)) return;
        // Es geht weiter, obwohl der Satz schon fertig schien: alles anhalten und weiter zuhören
        ws.send(JSON.stringify({ stop: true }));
        turn += 1;
        busy = false;
        queue.length = 0;
        setState('listening');
    }
    $('heard').textContent = text;
    clearTimeout(settle);
    settle = setTimeout(finishSentence, patience(text, final));
}

function finishSentence() {
    if (!draft || playing || (busy && !asking)) return;
    const more = Boolean(sentText);
    sentText = draft;
    if (!submit(draft, more)) sentText = '';
}

if (SpeechRecognition) {
    recognition = new SpeechRecognition();
    recognition.lang = 'de-DE';
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.onresult = event => {
        if (!listening) return;
        count = event.results.length;
        const now = [...event.results].slice(from).map(r => r[0].transcript.trim()).filter(Boolean).join(' ');
        const text = `${kept} ${now}`.trim();
        if (text) heard(text, event.results[count - 1].isFinal);
    };
    recognition.onend = () => {
        listening = false;
        // Chrome beendet die Erkennung regelmäßig von selbst: Angefangenes behalten
        kept = draft;
        from = count = 0;
        setTimeout(startListening, 120);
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
    if (held.length && !draft && !busy && !playing) { queue.push(...held.splice(0)); playNext(); return; }
    if (!recognition) { setState('idle', 'Zum Zuhören bitte Google Chrome installieren'); return; }
    if (micBlocked) { setState('idle', 'Mikrofon ist blockiert'); return; }
    if (paused) { setState('idle'); return; }
    if (!draft) restartListening();  // was von seiner eigenen Stimme übrig ist, verwerfen
    setState('listening', asking ? 'Darf ich?' : STATUS.listening);
}

// ---------- Unterbrechen ----------
// Solange Jarvis laut spricht, überhört die Worterkennung ein „Stopp“ leicht. Darum wird er sofort leise, sobald sich
// am Mikrofon etwas anderes tut als seine eigene Stimme (die filtert Chrome heraus, aber nicht restlos).
// Hört man dann ein Stoppwort oder einen kurzen Zuruf, ist Schluss. Sonst spricht er normal weiter.
let microphone = null;
let echo = -60;          // Grundgeräusch im Raum und Rest seiner Stimme nach dem Filter (Dezibel, gleitender Mittelwert)
let loudFor = 0;         // Millisekunden am Stück
let learned = 0;         // so lange (Millisekunden) hat der Filter seine Stimme schon gehört
let clearFor = 0;        // davon deutlich herausragend, nicht nur ein Rest von ihm
let hold = null;         // { since, last, call, voice } solange er leise ist: seit wann, zuletzt laut, Zuruf und Stimme in Millisekunden
const loudness = () => Math.min(-12, Math.max(-36, echo + 15));  // in lauten Räumen muss man lauter rufen

// Meldet alle 20 Millisekunden die Lautstärke und ob der Laut eine Tonhöhe hat wie eine Stimme (80 bis 400 Hertz).
// Klopfen, Tippen und Rascheln haben keine.
const METER = `registerProcessor('meter', class extends AudioWorkletProcessor {
    constructor() { super(); this.sum = 0; this.n = 0; this.step = Math.round(sampleRate / 8000); this.part = 0; this.k = 0; this.last = new Float32Array(320); this.at = 0; }
    process([input]) {
        for (const v of input[0] || []) {
            this.sum += v * v; this.n++; this.part += v;
            if (++this.k === this.step) { this.last[this.at++ % 320] = this.part / this.step; this.part = this.k = 0; }
        }
        if (this.n >= sampleRate / 50) {
            const db = 10 * Math.log10(this.sum / this.n + 1e-9);
            this.port.postMessage([db, db > -45 && this.pitch() > .6]);
            this.sum = this.n = 0;
        }
        return true;
    }
    pitch() {
        const x = Float32Array.from(this.last, (_, i) => this.last[(this.at + i) % 320]);
        let best = 0;
        for (let lag = 20; lag <= 100; lag++) {
            let ab = 0, aa = 1e-9, bb = 1e-9;
            for (let i = lag; i < 320; i++) { ab += x[i] * x[i - lag]; aa += x[i] * x[i]; bb += x[i - lag] * x[i - lag]; }
            best = Math.max(best, ab / Math.sqrt(aa * bb));
        }
        return best;
    }
})`;

async function openMicrophone() {
    if (!recognition || microphone || paused) return;
    try {
        const input = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: false, autoGainControl: false } });
        if (paused || microphone) { input.getTracks().forEach(t => t.stop()); return; }
        microphone = input;
        setupAudio();
        const url = URL.createObjectURL(new Blob([METER], { type: 'text/javascript' }));
        await audioContext.audioWorklet.addModule(url);
        URL.revokeObjectURL(url);
        const meter = new AudioWorkletNode(audioContext, 'meter', { numberOfOutputs: 0 });
        meter.port.onmessage = event => { if (microphone === input) level(...event.data); };
        audioContext.createMediaStreamSource(input).connect(meter);
    } catch (e) { console.warn('Mithören beim Sprechen geht nicht:', e.name); }
}
function closeMicrophone() {
    microphone?.getTracks().forEach(t => t.stop());
    microphone = null;
}

// Alle 20 Millisekunden: wie laut ist es am Mikrofon, ohne Jarvis' eigene Stimme
function level(db, voiced) {
    const now = performance.now();
    const loud = db > loudness();
    // Auch in der kurzen Pause zwischen zwei Sätzen. Die Ersatzstimme von Windows kann Chrome nicht herausfiltern
    const talking = playing ? currentAudio : busy && answered && !asking;
    loudFor = !talking ? 0 : loud ? Math.min(200, loudFor + 20) : Math.max(0, loudFor - 10);
    const clear = db > loudness() + 3;
    clearFor = !loudFor ? 0 : clear ? clearFor + 20 : clearFor;
    if (playing && currentAudio) learned += 20;  // die ersten Sekunden kommt noch viel von ihm selbst durch
    if (hold) {
        if (loud) hold.last = now;
        if (clear) hold.call += 20;
        // Er ist jetzt leise: Was deutlich herausragt und eine Tonhöhe hat, ist jemand anderes
        if (clear && voiced && now - hold.since > 300) hold.voice += 20;
        const quiet = now - hold.last;
        if (quiet > 450 && hold.call < 900 && ((learned > 10000 && hold.call >= 40) || hold.voice >= 40)) stopNow();
        else if ((quiet > 1000 && now - hold.since > 1800) || now - hold.since > 8000) speakUp();
    } else if (talking) {
        echo += (Math.max(-70, db) - echo) * .01;
        if (loudFor < 40) return;
        hold = { since: now, last: now, call: clearFor, voice: 0 };
        volume.gain.setTargetAtTime(.05, audioContext.currentTime, .02);
    }
}

function speakUp() {
    hold = null;
    loudFor = clearFor = 0;
    volume?.gain.setTargetAtTime(VOLUME, audioContext.currentTime, .08);
}

function stopNow() {
    stoppedAt = Date.now();
    clearDraft();
    // Wartende Meldungen nur noch zeigen, sonst redet er nach dem „Stopp“ gleich weiter
    for (const { text } of held.splice(0)) { replyNode = null; showReply(text); }
    interrupt();
}

function startListening() {
    if (!recognition || listening || paused || micBlocked || ws.readyState !== WebSocket.OPEN) return;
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

function restartListening() {
    if (listening) stopListening();  // startet über onend neu
    else startListening();
}

// Der Reaktor unterbricht oder schaltet ein, aus geht das Mikrofon nur über seinen eigenen Knopf
function setMic(on) {
    paused = !on;
    $('mic').textContent = on ? 'Mikrofon ausschalten' : 'Mikrofon einschalten';
    $('mic').classList.toggle('off', !on);
    if (!on) { stopListening(); closeMicrophone(); clearDraft(); }
    else openMicrophone();
    if (!busy && !playing) resume();
    else if (on) startListening();
}
$('orb').addEventListener('click', () => {
    if (playing || busy) stopNow();
    else if (paused) setMic(true);
});
$('mic').addEventListener('click', () => setMic(paused));
addEventListener('keydown', event => { if (event.key === 'Escape' && !$('panel').open && (playing || busy)) stopNow(); });

// ---------- Anzeige und Einstellungen ----------
function showWeather({ city, weather }) {
    $('weather').textContent = weather ? `${city}, ${weather.temp} °C, ${weather.description}` : '';
}

function showSettings({ voices, voice, brains, brain, claude, recent }) {
    $('voice').replaceChildren(...Object.entries(voices).map(([id, name]) => new Option(name, id, false, id === voice)));
    $('brain').replaceChildren(...Object.entries(brains).map(([id, name]) => new Option(name, id, false, id === brain)));
    $('brain-note').textContent = claude
        ? 'Claude läuft über dein Abo und teilt sich das Limit mit der Claude-App.'
        : 'Für ein richtig kluges Gehirn: 6_claude_verbinden starten.';
    showStart({ claude, recent });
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
    clearDraft();
    if (submit(text)) $('input').value = '';
});
$('voice').addEventListener('change', event => { if (playing || busy) interrupt(); request({ voice: event.target.value }); });
$('brain').addEventListener('change', event => { if (playing || busy) interrupt(); request({ brain: event.target.value }); });
$('patience').value = localStorage.getItem('patience') || 'normal';
$('patience').addEventListener('change', event => localStorage.setItem('patience', event.target.value));
$('open-panel').addEventListener('click', () => $('panel').showModal());
$('close-panel').addEventListener('click', () => $('panel').close());
$('panel').addEventListener('click', event => { if (event.target === $('panel')) $('panel').close(); });

openMicrophone();
connect();
