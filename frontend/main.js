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
    document.body.dataset.state = next;
    $('status').textContent = text;
}

// ---------- Gespräch anzeigen ----------
const stream = $('stream');
let replyNode = null;

function add(node) {
    if (!document.body.classList.contains('talk')) makeRoom();
    stream.append(node);
    while (stream.children.length > 120) stream.firstElementChild.remove();
    follow();
    return node;
}

// Ab der ersten Frage gehört der Platz dem Gespräch: Die Kugel wandert sichtbar an den Rand
function makeRoom() {
    const old = $('orb').getBoundingClientRect();
    document.body.classList.add('talk');
    const now = $('orb').getBoundingClientRect();
    if (!now.width || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const x = old.x + old.width / 2 - now.x - now.width / 2, y = old.y + old.height / 2 - now.y - now.height / 2;
    $('orb').animate([{ transform: `translate(${x}px, ${y}px) scale(${old.width / now.width})` }, { transform: 'none' }], { duration: 650, easing: 'cubic-bezier(.3, .8, .25, 1)' });
}

function follow() {
    stream.scrollTop = stream.scrollHeight;
}
new ResizeObserver(follow).observe(stream);

// Startansicht: Beispiele füllen nur das Eingabefeld, abgeschickt wird selbst
const IDEAS = ['Schreib eine E-Mail an ', 'Erstelle eine Präsentation über ', 'Erinnere mich morgen an ', 'Denk gründlich darüber nach, ', 'Öffne die App ', 'Such die Datei '];
$('ideas').append(...IDEAS.map(start => {
    const button = el('button', '', `${start.trim().replace(/,$/, '')} …`);
    button.type = 'button';
    button.onclick = () => { $('input').value = start; $('input').focus(); };
    return button;
}));

function showStart({ claude, recent }) {
    $('hint').textContent = claude ? ''
        : 'Gerade antwortet nur das kleine Gratis-Modell. Schließ Jarvis und starte im Jarvis-Ordner die Datei 6_claude_verbinden, dann denkt Claude für mich.';
    $('recent').replaceChildren();
    $('recent-box').hidden = !recent?.length;
    if (recent?.length) {
        for (const { id, name } of recent.slice(0, 4)) {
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
        else if (data.type === 'sound') sound = data.on;
        else if (data.type === 'ignored') saidNode?.remove();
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
            sentText = '';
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
function submit(text, more = false, spoken = false) {
    if (asking && busy) {
        ws.send(JSON.stringify({ reply: text }));
        asking = false;
        add(el('p', 'said', text));
        clearDraft();
        setState('thinking');
        return true;
    }
    if (playing || busy) interrupt(true);
    if (!request({ text, spoken })) return false;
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
const VOLUME = .4;  // immer gleich laut. Bei voller Lautstärke übertönt er am Mikrofon jeden Zuruf
let audioContext, analyser, volume;
let micMeter = null;

function setupAudio() {
    if (audioContext) return;
    audioContext = new AudioContext();
    analyser = audioContext.createAnalyser();
    analyser.fftSize = 512;
    volume = audioContext.createGain();
    volume.gain.value = VOLUME;
    analyser.connect(volume).connect(audioContext.destination);
}

// Lautstärke für Kugel und Tonspur: seine Stimme, sonst das Mikrofon
function loudness(source, full) {
    const samples = new Uint8Array(source.fftSize);
    source.getByteTimeDomainData(samples);
    let sum = 0;
    for (const v of samples) sum += (v - 128) ** 2;
    return Math.min(1, Math.sqrt(sum / samples.length) / full);
}
Orb.listen(() => {
    if (!playing) return micMeter && !busy ? loudness(micMeter, 14) : 0;
    if (!currentAudio) return .35 + .25 * Math.sin(performance.now() / 90) * Math.sin(performance.now() / 310);
    return loudness(analyser, 32);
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
// Nur dieses Wort hält ihn an, und nur, wenn es für sich steht: „Stopp die Zeit“ aus einem Video zählt nicht
const STOP = /^(?:(?:jarvis|hey|ey|ja|okay|bitte|jetzt) )*stopp?(?: (?:stopp?|jarvis|bitte|jetzt|mal))*$/;
// Endet der Satz so, kommt fast sicher noch etwas
const OPEN_END = /(?:,|\b(?:und|oder|aber|also|dass|weil|wenn|ob|der|die|das|den|dem|ein|eine|einen|einem|einer|mit|für|von|zu|zum|zur|im|in|an|auf|über|bei|aus|nach|wie|als|sondern|damit|dann|noch|mein|meine|meinen|ich|er|sie|es|soll|kann|möchte|will|äh|ähm|hm|quasi|irgendwie|vielleicht|überhaupt|eigentlich|einmal|zum beispiel|(?:habe?|haben|hast|kann|können|kannst|könntest|soll|sollen|sollst|wollen|willst|würdest|wirst|werden) (?:wir|du|ihr|man|mir|dir|uns|mich|dich)(?: (?:mal|bitte))*))$/i;
// Das nicht: „mach die Musik aus“ ist fertig
const DONE = /\b(?:mach|schalt|stell|dreh|fahr|geh|hör|ruf|lies|schließ|nimm)\w* .*\b(?:aus|an|auf|zu)$/i;
// Kurze Handgriffe brauchen keine Bedenkzeit
const QUICK = /^(?:jarvis,? )?(?:bitte )?(?:stopp?|pause|weiter|ja|nein|(?:mach )?(?:lauter|leiser)|nächstes lied|wie spät ist es|wie viel uhr ist es|ausführen|(?:öffne|starte|schließe?) [\wäöüß.-]+)$/i;
// Läuft ein Video, zählen nur sein Name und diese Befehle, auch wenn das Video davor hineingeredet hat
const NAME = /\b(?:jarvis|dschawis|javis|jarvi|travis)\b/gi;
const SCROLL = /\b(?:(?:bitte )?(?:scroll\w*|wisch\w*)(?: (?:mal|bitte|weiter|runter|hoch|rauf|nach|unten|oben|zurück|noch|noch mal|nochmal))*|(?:nächstes|vorheriges) (?:video|lied))$/i;
const SHORT = /^(?:bitte )?(?:pause|weiter|stopp?|stumm|(?:mach )?(?:(?:das|die|den) \w+ )?(?:lauter|leiser|aus|zu)|(?:öffne|starte|schließe?)(?: (?:das|den|die))? [\wäöüß.-]+)$/i;
const PATIENCE = { kurz: 700, normal: 1100, lang: 2400 };
const GOES_ON = 2000;    // so kurz nach dem Absenden gehört Weiterreden im selben Atemzug noch zum Satz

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
let sentOpen = false;    // Chrome war mit dem abgeschickten Satz noch nicht fertig
let sound = false;       // ein anderes Programm spielt gerade Ton ab
let stopTimer;
let open = false;
let since = 0;           // seit wann dieser Satz läuft
let calledAt = 0;        // nur „Jarvis“ gesagt, der Auftrag kommt gleich
const STOP_SAID = /\bstopp?\b/i;  // sagt er es gerade selbst, könnte es sein eigenes Echo sein
let spokenNow = '';
let answered = false;    // zur laufenden Frage kam schon eine Antwort, ab da ergänzt nichts mehr die Frage
let stoppedAt = 0;

const words = text => text.toLowerCase().replace(/[^\p{L}\p{N} ]/gu, ' ').replace(/\s+/g, ' ').trim();

// skip: auch überspringen, was Chrome bisher gehört hat
function clearDraft(skip = true) {
    clearTimeout(settle);
    draft = kept = sentText = '';
    if (skip) from = count;
    $('heard').textContent = '';
}

// final: Chrome ist sicher, dass der Satz zu Ende ist, dafür hat es selbst schon gewartet
function patience(text, final) {
    if (QUICK.test(text.trim())) return final ? 100 : 450;
    const base = PATIENCE[localStorage.getItem('patience')] || PATIENCE.normal;
    return OPEN_END.test(text.trim()) && !DONE.test(text.trim()) ? base + 1200 : final ? base * .5 : base;
}

// Was davon ist für ihn? Läuft nebenbei ein Video, hört Chrome beides durcheinander
function meant(text) {
    if (!sound || asking || Date.now() - calledAt < 6000) return text;
    const name = [...text.matchAll(NAME)].pop();
    if (name && words(text.slice(name.index)).includes(' ')) return text.slice(name.index);
    return SHORT.test(text.trim()) ? text : text.match(SCROLL)?.[0] || '';
}

// last: der jüngste Abschnitt allein, final: Chrome ist damit fertig
function heard(text, final, last) {
    clearTimeout(stopTimer);
    if (playing || (busy && !asking)) {
        // Er spricht oder arbeitet: Nur „Stopp“ hält ihn an, alles andere geht an ihm vorbei
        if (STOP.test(words(last)) && !STOP_SAID.test(spokenNow)) {
            stopTimer = setTimeout(stopNow, final ? 0 : 400);  // kommt noch „... die Zeit“?
            return;
        }
        const goesOn = !playing && !answered && sentOpen && !sound && Date.now() - sentAt < GOES_ON
            && words(text).startsWith(`${words(sentText)} `);
        if (!goesOn) return;
        ws.send(JSON.stringify({ stop: true }));
        turn += 1;
        busy = sentOpen = false;
        queue.length = 0;
        setState('listening');
    }
    // „Stopp, stopp!“: Der Nachklang ist keine neue Frage
    if (Date.now() - stoppedAt < 3000 && STOP.test(words(text))) { clearDraft(); restartListening(); return; }
    const mine = meant(text);
    if (!mine) {
        if (final && /\bjarvis$/.test(words(text))) calledAt = Date.now();
        clearDraft(final);
        if (!final) $('heard').textContent = 'Nebenbei läuft Ton. Sag „Jarvis“ dazu, wenn du mich meinst.';
        return;
    }
    if (words(mine) === words(draft)) {  // nur die Endfassung desselben Satzes: jetzt geht es schneller
        if (final) { open = false; clearTimeout(settle); settle = setTimeout(finishSentence, patience(mine, true)); }
        return;
    }
    if (!draft) since = Date.now();
    draft = mine;
    open = !final;
    $('heard').textContent = mine;
    clearTimeout(settle);
    // Ein Video redet einfach weiter: dann nicht ewig auf die Pause warten
    const wait = patience(mine, final);
    settle = setTimeout(finishSentence, sound ? Math.min(wait, Math.max(0, since + 7000 - Date.now())) : wait);
}

function finishSentence() {
    if (!draft || playing || (busy && !asking)) return;
    const more = Boolean(sentText);
    calledAt = 0;
    sentText = draft;
    sentOpen = open;
    if (!submit(draft, more, true)) sentText = '';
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
        if (text) heard(text, event.results[count - 1].isFinal, event.results[count - 1][0].transcript);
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
// Chrome überhört ein „Stopp“ fast immer, solange Jarvis spricht. Darum geht der Ton vom Mikrofon zusätzlich an
// stoppwort.py auf diesem PC. Seine eigene Stimme filtert Chrome vorher heraus. Leiser wird er dabei nie.
let microphone = null;
let hearing = null;      // eigener Tonkanal mit 16 kHz, so braucht ihn die Erkennung
let ear = null;
let noEar = false;       // Stoppwort-Erkennung ist nicht eingerichtet
const SENDER = `registerProcessor('sender', class extends AudioWorkletProcessor {
    constructor() { super(); this.part = new Int16Array(1600); this.n = 0; }
    process([input]) {
        for (const v of input[0] || []) {
            this.part[this.n++] = Math.max(-1, Math.min(1, v)) * 32767;
            if (this.n === 1600) { this.port.postMessage(this.part.slice()); this.n = 0; }
        }
        return true;
    }
})`;

function connectEar() {
    if (ear || noEar || !microphone) return;
    ear = new WebSocket(`ws://${location.host}/ohr`);
    ear.onmessage = event => {
        const { level } = JSON.parse(event.data);
        // Sagt er selbst gerade „Stopp“, muss der Zuruf deutlich lauter sein als der Rest seiner Stimme
        if ((playing || busy) && (level > -35 || !STOP_SAID.test(spokenNow))) stopNow();
    };
    ear.onclose = event => {
        ear = null;
        noEar = event.code === 4000;
        setTimeout(connectEar, 2000);
    };
}

async function openMicrophone() {
    if (!recognition || microphone || paused) return;
    try {
        const input = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: false, autoGainControl: false } });
        if (paused || microphone) { input.getTracks().forEach(t => t.stop()); return; }
        microphone = input;
        hearing = new AudioContext({ sampleRate: 16000 });
        const url = URL.createObjectURL(new Blob([SENDER], { type: 'text/javascript' }));
        await hearing.audioWorklet.addModule(url);
        URL.revokeObjectURL(url);
        const sender = new AudioWorkletNode(hearing, 'sender', { numberOfOutputs: 0, channelCount: 1, channelCountMode: 'explicit' });
        sender.port.onmessage = event => { if (microphone === input && ear?.readyState === WebSocket.OPEN) ear.send(event.data); };
        const source = hearing.createMediaStreamSource(input);
        source.connect(sender);
        micMeter = hearing.createAnalyser();
        micMeter.fftSize = 512;
        source.connect(micMeter);
        connectEar();
    } catch (e) { console.warn('Mithören beim Sprechen geht nicht:', e.name); }
}
function closeMicrophone() {
    microphone?.getTracks().forEach(t => t.stop());
    hearing?.close();
    ear?.close();
    microphone = hearing = micMeter = null;
}

function stopNow() {
    clearTimeout(stopTimer);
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
$('stop').addEventListener('click', stopNow);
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
    const now = new Date();
    $('clock').textContent = now.toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' });
    $('date').textContent = now.toLocaleDateString('de-DE', { weekday: 'long', day: 'numeric', month: 'long' });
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
