// MPR121 Nexus Controller Dashboard Client
// Handles WebSocket streaming, interactive pad configuration, action dispatching, and hardware status.

const dashboard = document.getElementById('dashboard');
const deviceStatusBadge = document.getElementById('deviceStatusBadge');
const statusDot = document.getElementById('statusDot');
const deviceStatusText = document.getElementById('deviceStatusText');
const reconnectBtn = document.getElementById('reconnectBtn');
const startupToggleBtn = document.getElementById('startupToggleBtn');
const startupStateText = document.getElementById('startupState');
const profileSelect = document.getElementById('profileSelect');
const saveProfileBtn = document.getElementById('saveProfileBtn');
const portSelect = document.getElementById('portSelect');
const autoSelectToggleBtn = document.getElementById('autoSelectToggleBtn');
const autoSelectState = document.getElementById('autoSelectState');
const consoleFeed = document.getElementById('consoleFeed');
const clearLogsBtn = document.getElementById('clearLogsBtn');

// Inspector Elements
const inspectorTitle = document.getElementById('inspectorTitle');
const inspectorPadBadge = document.getElementById('inspectorPadBadge');
const placeholderMsg = document.getElementById('placeholderMsg');
const configForm = document.getElementById('configForm');
const padNameInput = document.getElementById('padNameInput');
const inspectorSensSlider = document.getElementById('inspectorSensSlider');
const inspectorSensValue = document.getElementById('inspectorSensValue');
const inspectorSensMinus = document.getElementById('inspectorSensMinus');
const inspectorSensPlus = document.getElementById('inspectorSensPlus');
const tabButtons = document.querySelectorAll('.tab-btn');
const tabContents = document.querySelectorAll('.tab-content');
const savePadBtn = document.getElementById('savePadBtn');
const testPadBtn = document.getElementById('testPadBtn');
const clearPadBtn = document.getElementById('clearPadBtn');

// Action Inputs
const customHotkeyInput = document.getElementById('customHotkeyInput');
const selectedMediaCommand = document.getElementById('selectedMediaCommand');
const mediaSelectionHint = document.getElementById('mediaSelectionHint');
const appPathInput = document.getElementById('appPathInput');
const appArgsInput = document.getElementById('appArgsInput');
const scriptTypeSelect = document.getElementById('scriptTypeSelect');
const scriptCommandInput = document.getElementById('scriptCommandInput');
const webhookMethodSelect = document.getElementById('webhookMethodSelect');
const webhookUrlInput = document.getElementById('webhookUrlInput');
const webhookBodyInput = document.getElementById('webhookBodyInput');
const typeTextInput = document.getElementById('typeTextInput');

// State
let selectedPadId = null;
let currentConfig = { pads: [] };
let autostartEnabled = false;
let autoSelectOnTouch = true;
let previousTouchedState = [false, false, false, false, false, false, false, false, false, false, false, false];
let socket = null;
let wsConnected = false;
let pads = [];

// Initialize 12 Pad Visualizers
for (let i = 0; i < 12; i++) {
    const card = document.createElement('div');
    card.className = 'pad-card';
    card.id = `pad-card-${i}`;
    card.dataset.id = i;

    card.innerHTML = `
        <div class="pad-card-header">
            <span class="pad-id">PAD ${i < 10 ? '0' + i : i}</span>
            <span class="touch-flag" id="flag-${i}">TOUCHED</span>
        </div>
        <div class="pad-name" id="name-${i}">Pad ${i}</div>
        <div class="action-badge" id="badge-${i}">[ NONE ]</div>
        <div class="bar-container">
            <div class="thresh-line" id="thresh-line-${i}" title="Trigger Threshold"></div>
            <div class="bar" id="bar-${i}"></div>
        </div>
        <div class="card-footer">
            <button class="btn-card-test" data-id="${i}" title="Test trigger this pad">TEST</button>
            <div class="value-display" id="val-${i}">0</div>
        </div>
        <div class="card-sens-container">
            <div class="card-sens-header">
                <span class="sens-tiny-label">SENSITIVITY</span>
                <span class="sens-tiny-val" id="sens-val-${i}">55%</span>
            </div>
            <div class="card-sens-controls">
                <button type="button" class="btn-sens-step" data-id="${i}" data-step="-5" title="Decrease Sensitivity">-</button>
                <input type="range" class="card-sens-slider" id="sens-slider-${i}" data-id="${i}" min="5" max="95" value="55" step="1" title="Sensitivity (Higher = easier touch)">
                <button type="button" class="btn-sens-step" data-id="${i}" data-step="5" title="Increase Sensitivity">+</button>
            </div>
        </div>
    `;

    // Click card to select & configure
    card.addEventListener('click', (e) => {
        if (e.target.classList.contains('btn-card-test')) {
            e.stopPropagation();
            testPadAction(i);
            return;
        }
        if (e.target.closest('.card-sens-container')) {
            e.stopPropagation();
            return;
        }
        selectPad(i);
    });

    dashboard.appendChild(card);

    pads.push({
        card: card,
        flag: document.getElementById(`flag-${i}`),
        name: document.getElementById(`name-${i}`),
        badge: document.getElementById(`badge-${i}`),
        bar: document.getElementById(`bar-${i}`),
        val: document.getElementById(`val-${i}`),
        threshLine: document.getElementById(`thresh-line-${i}`),
        sensVal: document.getElementById(`sens-val-${i}`),
        sensSlider: document.getElementById(`sens-slider-${i}`)
    });
}

// In-Card Sensitivity Event Bindings
for (let i = 0; i < 12; i++) {
    const slider = pads[i].sensSlider;
    if (slider) {
        slider.addEventListener('click', (e) => e.stopPropagation());
        slider.addEventListener('input', (e) => {
            e.stopPropagation();
            const val = parseInt(e.target.value, 10);
            onPadSensitivityChanged(i, val);
        });
        slider.addEventListener('change', (e) => {
            e.stopPropagation();
            const val = parseInt(e.target.value, 10);
            persistPadSensitivity(i, val);
        });
    }

    const minusBtn = pads[i].card.querySelector(`.btn-sens-step[data-step="-5"]`);
    const plusBtn = pads[i].card.querySelector(`.btn-sens-step[data-step="5"]`);

    if (minusBtn) {
        minusBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            stepPadSensitivity(i, -5);
        });
    }
    if (plusBtn) {
        plusBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            stepPadSensitivity(i, 5);
        });
    }
}

// Helper: Handle Sensitivity Change Across UI
function onPadSensitivityChanged(padId, sens) {
    sens = Math.max(5, Math.min(95, sens));
    const thresh = Math.max(5, Math.min(95, 100 - sens));

    // Update local config cache
    if (!currentConfig.pads) currentConfig.pads = [];
    let p = currentConfig.pads.find(x => x.id === padId);
    if (p) {
        p.sensitivity = sens;
        p.threshold = thresh;
    } else {
        currentConfig.pads.push({ id: padId, sensitivity: sens, threshold: thresh });
    }

    // Real-time WebSocket sync to backend
    if (socket && wsConnected && socket.readyState === WebSocket.OPEN) {
        try {
            socket.send(JSON.stringify({
                action: 'set_sensitivity',
                pad_id: padId,
                sensitivity: sens,
                threshold: thresh
            }));
        } catch (_) {}
    }

    // Update in-card elements
    if (pads[padId]) {
        if (pads[padId].sensVal) pads[padId].sensVal.innerText = `${sens}%`;
        if (pads[padId].sensSlider && parseInt(pads[padId].sensSlider.value, 10) !== sens) {
            pads[padId].sensSlider.value = sens;
        }
        if (pads[padId].threshLine) {
            const threshPct = Math.min(100, Math.max(0, (thresh / 120) * 100));
            pads[padId].threshLine.style.bottom = `${threshPct}%`;
        }
    }

    // Update inspector studio if this pad is active
    if (selectedPadId === padId) {
        if (inspectorSensSlider && parseInt(inspectorSensSlider.value, 10) !== sens) {
            inspectorSensSlider.value = sens;
        }
        if (inspectorSensValue) {
            inspectorSensValue.innerText = `${sens}% (Thresh: ${thresh})`;
        }
    }
}

let sensSaveDebounce = {};
function persistPadSensitivity(padId, sens) {
    onPadSensitivityChanged(padId, sens);
    clearTimeout(sensSaveDebounce[padId]);
    sensSaveDebounce[padId] = setTimeout(async () => {
        try {
            const thresh = Math.max(5, Math.min(95, 100 - sens));
            const res = await fetch(`/api/pads/${padId}/sensitivity`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ sensitivity: sens, threshold: thresh })
            });
            if (res.ok) {
                logMessage(`[SENSITIVITY] Pad ${padId} sensitivity saved: ${sens}% (Threshold: ${thresh})`, 'exec');
            }
        } catch (e) {
            logMessage(`[ERROR] Failed to save sensitivity: ${e.message}`, 'err');
        }
    }, 150);
}

function stepPadSensitivity(padId, delta) {
    let currentSens = 55;
    if (currentConfig.pads) {
        const p = currentConfig.pads.find(x => x.id === padId);
        if (p && p.sensitivity !== undefined) currentSens = p.sensitivity;
    }
    const newSens = Math.max(5, Math.min(95, currentSens + delta));
    onPadSensitivityChanged(padId, newSens);
    persistPadSensitivity(padId, newSens);
}

// Inspector Sensitivity Bindings
if (inspectorSensSlider) {
    // 'input' only updates the label — no API/WS calls to prevent violent jumps
    inspectorSensSlider.addEventListener('input', (e) => {
        if (selectedPadId === null) return;
        const sens = Math.max(5, Math.min(95, parseInt(e.target.value, 10)));
        const thresh = Math.max(5, Math.min(95, 100 - sens));
        if (inspectorSensValue) inspectorSensValue.innerText = `${sens}% (Thresh: ${thresh})`;
    });
    // 'change' fires once on mouse-up / keyboard release — do the real update
    inspectorSensSlider.addEventListener('change', (e) => {
        if (selectedPadId === null) return;
        const sens = Math.max(5, Math.min(95, parseInt(e.target.value, 10)));
        onPadSensitivityChanged(selectedPadId, sens);
        persistPadSensitivity(selectedPadId, sens);
    });
}
if (inspectorSensMinus) {
    inspectorSensMinus.addEventListener('click', () => {
        if (selectedPadId !== null) stepPadSensitivity(selectedPadId, -5);
    });
}
if (inspectorSensPlus) {
    inspectorSensPlus.addEventListener('click', () => {
        if (selectedPadId !== null) stepPadSensitivity(selectedPadId, 5);
    });
}

// Select a Pad to configure in the Inspector
function selectPad(padId) {
    selectedPadId = padId;

    // Highlight selected card
    pads.forEach((p, idx) => {
        if (idx === padId) {
            p.card.classList.add('selected');
        } else {
            p.card.classList.remove('selected');
        }
    });

    placeholderMsg.style.display = 'none';
    configForm.style.display = 'block';

    const padCfg = (currentConfig.pads && currentConfig.pads.find(p => p.id === padId)) || {
        id: padId,
        name: `Pad ${padId}`,
        action: { type: 'none', label: 'None' },
        sensitivity: 55,
        threshold: 45
    };

    inspectorTitle.innerText = `CONFIGURING ELECTRODE ${padId}`;
    inspectorPadBadge.innerText = `PAD ${padId < 10 ? '0' + padId : padId}`;
    padNameInput.value = padCfg.name || `Pad ${padId}`;

    // Update Inspector Sensitivity Controls
    const sens = padCfg.sensitivity !== undefined ? padCfg.sensitivity : 55;
    const thresh = padCfg.threshold !== undefined ? padCfg.threshold : (100 - sens);
    if (inspectorSensSlider) inspectorSensSlider.value = sens;
    if (inspectorSensValue) inspectorSensValue.innerText = `${sens}% (Thresh: ${thresh})`;

    // Populate action form based on current action type
    const action = padCfg.action || { type: 'none' };
    loadActionIntoForm(action);
}

function loadActionIntoForm(action) {
    const actionType = (action.type || 'none').toLowerCase();
    
    // Clear active preset buttons
    document.querySelectorAll('.preset-btn').forEach(b => b.classList.remove('active'));

    // Default values
    customHotkeyInput.value = '';
    appPathInput.value = '';
    appArgsInput.value = '';
    scriptCommandInput.value = '';
    webhookUrlInput.value = '';
    webhookBodyInput.value = '';
    typeTextInput.value = '';

    let targetTab = 'tab-shortcut';

    if (actionType === 'shortcut') {
        targetTab = 'tab-shortcut';
        const combo = action.combo || [];
        const comboStr = Array.isArray(combo) ? combo.join('+').toLowerCase() : String(combo).toLowerCase();
        customHotkeyInput.value = comboStr;
        document.querySelectorAll('#tab-shortcut .preset-btn').forEach(btn => {
            if (btn.dataset.shortcut && btn.dataset.shortcut.toLowerCase() === comboStr) {
                btn.classList.add('active');
            }
        });
    } else if (actionType === 'media') {
        targetTab = 'tab-media';
        const cmd = action.command || 'volume_up';
        if (selectedMediaCommand) selectedMediaCommand.value = cmd;
        if (mediaSelectionHint) mediaSelectionHint.innerText = `ACTIVE COMMAND: ${cmd.replace(/_/g, ' ').toUpperCase()}`;
        document.querySelectorAll('#tab-media .preset-btn').forEach(btn => {
            if (btn.dataset.media === cmd) {
                btn.classList.add('active');
            }
        });
    } else if (actionType === 'app') {
        targetTab = 'tab-app';
        appPathInput.value = action.path || '';
        appArgsInput.value = action.args || '';
        document.querySelectorAll('#tab-app .preset-btn').forEach(btn => {
            if (btn.dataset.app && btn.dataset.app.toLowerCase() === (action.path || '').toLowerCase()) {
                btn.classList.add('active');
            }
        });
    } else if (actionType === 'script') {
        targetTab = 'tab-script';
        scriptTypeSelect.value = action.script_type || 'powershell';
        scriptCommandInput.value = action.command || '';
    } else if (actionType === 'webhook') {
        targetTab = 'tab-webhook';
        webhookMethodSelect.value = action.method || 'POST';
        webhookUrlInput.value = action.url || '';
        webhookBodyInput.value = action.body || '';
    } else if (actionType === 'type_text') {
        targetTab = 'tab-type';
        typeTextInput.value = action.text || '';
    }

    switchTab(targetTab);
}

function switchTab(tabId) {
    tabButtons.forEach(btn => {
        if (btn.dataset.tab === tabId) {
            btn.classList.add('active');
        } else {
            btn.classList.remove('active');
        }
    });

    tabContents.forEach(content => {
        if (content.id === tabId) {
            content.classList.add('active');
        } else {
            content.classList.remove('active');
        }
    });
}

// Tab Switching Listener
tabButtons.forEach(btn => {
    btn.addEventListener('click', () => {
        switchTab(btn.dataset.tab);
    });
});

// Preset Buttons Handler (Keyboard, Media, Apps)
document.addEventListener('click', (e) => {
    const presetBtn = e.target.closest('.preset-btn');
    if (!presetBtn || selectedPadId === null) return;

    // Highlight clicked preset within its tab
    const parentTab = presetBtn.closest('.tab-content');
    if (parentTab) {
        parentTab.querySelectorAll('.preset-btn').forEach(b => b.classList.remove('active'));
    }
    presetBtn.classList.add('active');

    const padName = presetBtn.dataset.name;
    if (padName) {
        padNameInput.value = padName;
    }

    if (presetBtn.dataset.shortcut) {
        customHotkeyInput.value = presetBtn.dataset.shortcut;
        switchTab('tab-shortcut');
    } else if (presetBtn.dataset.media) {
        const mediaCmd = presetBtn.dataset.media;
        if (selectedMediaCommand) selectedMediaCommand.value = mediaCmd;
        if (mediaSelectionHint) mediaSelectionHint.innerText = `ACTIVE COMMAND: ${padName.toUpperCase()}`;
        switchTab('tab-media');
    } else if (presetBtn.dataset.app) {
        appPathInput.value = presetBtn.dataset.app;
        switchTab('tab-app');
    }
});

// Construct action object from currently active tab
function getCurrentFormAction() {
    const activeTab = document.querySelector('.tab-btn.active').dataset.tab;
    const padName = padNameInput.value.trim() || `Pad ${selectedPadId}`;

    if (activeTab === 'tab-shortcut') {
        const comboStr = customHotkeyInput.value.trim();
        if (!comboStr) return { type: 'none', label: 'None' };
        const combo = comboStr.split('+').map(k => k.trim().toLowerCase());
        return {
            type: 'shortcut',
            combo: combo,
            label: `${padName} (${combo.join('+').toUpperCase()})`
        };
    } else if (activeTab === 'tab-media') {
        const cmd = (selectedMediaCommand && selectedMediaCommand.value) ? selectedMediaCommand.value : 'volume_up';
        return {
            type: 'media',
            command: cmd,
            label: padName
        };
    } else if (activeTab === 'tab-app') {
        const path = appPathInput.value.trim();
        const args = appArgsInput.value.trim();
        if (!path) return { type: 'none', label: 'None' };
        return {
            type: 'app',
            path: path,
            args: args,
            label: padName
        };
    } else if (activeTab === 'tab-script') {
        const cmd = scriptCommandInput.value.trim();
        const stype = scriptTypeSelect.value;
        if (!cmd) return { type: 'none', label: 'None' };
        return {
            type: 'script',
            script_type: stype,
            command: cmd,
            label: padName
        };
    } else if (activeTab === 'tab-webhook') {
        const url = webhookUrlInput.value.trim();
        const method = webhookMethodSelect.value;
        const body = webhookBodyInput.value.trim();
        if (!url) return { type: 'none', label: 'None' };
        return {
            type: 'webhook',
            url: url,
            method: method,
            body: body,
            label: padName
        };
    } else if (activeTab === 'tab-type') {
        const text = typeTextInput.value;
        if (!text) return { type: 'none', label: 'None' };
        return {
            type: 'type_text',
            text: text,
            label: `${padName} (Type Text)`
        };
    }

    return { type: 'none', label: 'None' };
}

// Save Pad Action
savePadBtn.addEventListener('click', async () => {
    if (selectedPadId === null) return;
    const action = getCurrentFormAction();
    const name = padNameInput.value.trim() || `Pad ${selectedPadId}`;
    await savePadConfig(selectedPadId, name, action);
});

async function savePadConfig(padId, name, action) {
    try {
        const existingCfg = (currentConfig.pads && currentConfig.pads.find(p => p.id === padId)) || {};
        const sens = existingCfg.sensitivity !== undefined ? existingCfg.sensitivity : 55;
        const thresh = existingCfg.threshold !== undefined ? existingCfg.threshold : (100 - sens);

        const padData = {
            id: padId,
            name: name,
            action: action,
            color: '#39ff14',
            sensitivity: sens,
            threshold: thresh
        };

        const res = await fetch(`/api/pads/${padId}`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(padData)
        });

        if (res.ok) {
            logMessage(`[CONFIG SAVED] Pad ${padId} updated -> ${action.label || action.type}`, 'exec');
            if (!currentConfig.pads) currentConfig.pads = [];
            const pIdx = currentConfig.pads.findIndex(p => p.id === padId);
            if (pIdx >= 0) {
                currentConfig.pads[pIdx] = padData;
            } else {
                currentConfig.pads.push(padData);
            }
            updatePadUI(padData);
            // Flash button green
            savePadBtn.innerText = 'SAVED!';
            setTimeout(() => { savePadBtn.innerText = 'SAVE TO PAD'; }, 1200);
        } else {
            logMessage(`[ERROR] Failed to save Pad ${padId}`, 'err');
        }
    } catch (e) {
        logMessage(`[ERROR] Save request failed: ${e.message}`, 'err');
    }
}

// Clear Pad Action
clearPadBtn.addEventListener('click', async () => {
    if (selectedPadId === null) return;
    const noneAction = { type: 'none', label: 'None' };
    const name = `Pad ${selectedPadId}`;
    padNameInput.value = name;
    loadActionIntoForm(noneAction);
    await savePadConfig(selectedPadId, name, noneAction);
});

// ── Interactive Hotkey Recorder ──────────────────────────────────────────────
(function setupHotkeyRecorder() {
    const input = customHotkeyInput;
    if (!input) return;

    const KEY_LABELS = {
        ' ': 'space', 'Enter': 'enter', 'Backspace': 'backspace',
        'Tab': 'tab', 'Escape': 'escape', 'Delete': 'delete', 'Insert': 'insert',
        'Home': 'home', 'End': 'end', 'PageUp': 'pageup', 'PageDown': 'pagedown',
        'ArrowUp': 'up', 'ArrowDown': 'down', 'ArrowLeft': 'left', 'ArrowRight': 'right',
        'PrintScreen': 'printscreen', 'ScrollLock': 'scrolllock', 'Pause': 'pause',
        'CapsLock': 'capslock', 'NumLock': 'numlock',
    };
    const MODIFIER_KEYS = new Set(['Control', 'Alt', 'Shift', 'Meta', 'AltGraph']);

    let recording = false;

    function buildCombo(e) {
        const parts = [];
        if (e.ctrlKey)  parts.push('ctrl');
        if (e.altKey)   parts.push('alt');
        if (e.shiftKey) parts.push('shift');
        if (e.metaKey)  parts.push('win');
        if (!MODIFIER_KEYS.has(e.key)) {
            const key = e.key;
            let label = KEY_LABELS[key];
            if (!label) {
                if (/^F\d+$/.test(key)) label = key.toLowerCase();
                else label = key.toLowerCase().replace(/^digit/, '').replace(/^key/, '');
            }
            parts.push(label);
        }
        return parts.join('+');
    }

    function activate() {
        recording = true;
        input.classList.add('recording-active');
        input.placeholder = '\uD83D\uDD34 Recording\u2026 press your combo';
    }
    function deactivate() {
        recording = false;
        input.classList.remove('recording-active');
        input.placeholder = 'Click here and press keys...';
    }

    input.addEventListener('focus', activate);
    input.addEventListener('blur', deactivate);
    input.addEventListener('keydown', (e) => {
        if (!recording) return;
        e.preventDefault();
        e.stopPropagation();
        if (e.key === 'Escape') { input.value = ''; deactivate(); input.blur(); return; }
        const combo = buildCombo(e);
        if (combo) input.value = combo;
    });

    const clearBtn = document.getElementById('clearHotkeyBtn');
    if (clearBtn) {
        clearBtn.addEventListener('click', () => { input.value = ''; input.focus(); });
    }
})();

// Test Action Trigger
testPadBtn.addEventListener('click', () => {
    if (selectedPadId !== null) {
        testPadAction(selectedPadId);
    }
});

async function testPadAction(padId) {
    try {
        // Trigger visual touch animation
        flashPadTouch(padId);
        
        const res = await fetch(`/api/trigger/${padId}`, { method: 'POST' });
        const data = await res.json();
        if (data.success) {
            logMessage(`[TEST TRIGGER] Pad ${padId} executed -> ${data.message}`, 'exec');
        } else {
            logMessage(`[TEST TRIGGER] Pad ${padId} warning: ${data.message}`, 'err');
        }
    } catch (e) {
        logMessage(`[TEST ERROR] ${e.message}`, 'err');
    }
}

function flashPadTouch(padId) {
    const p = pads[padId];
    if (!p) return;
    p.card.classList.add('touched');
    setTimeout(() => {
        p.card.classList.remove('touched');
    }, 350);
}

// Update Single Pad UI Card
function updatePadUI(padData) {
    const i = padData.id;
    if (i < 0 || i >= 12) return;
    
    pads[i].name.innerText = padData.name || `Pad ${i}`;
    
    const act = padData.action || { type: 'none' };
    let badgeText = '[ NONE ]';
    if (act.type === 'shortcut') {
        const combo = Array.isArray(act.combo) ? act.combo.join('+') : act.combo;
        badgeText = `⌨️ ${combo ? combo.toUpperCase() : 'KEY'}`;
    } else if (act.type === 'media') {
        badgeText = `🎵 ${act.command || 'MEDIA'}`;
    } else if (act.type === 'app') {
        badgeText = `🚀 ${act.path ? act.path.split('\\').pop() : 'APP'}`;
    } else if (act.type === 'script') {
        badgeText = `⚡ ${act.script_type || 'SCRIPT'}`;
    } else if (act.type === 'webhook') {
        badgeText = `🌐 WEBHOOK`;
    } else if (act.type === 'type_text') {
        badgeText = `📝 TYPE TEXT`;
    }
    pads[i].badge.innerText = badgeText;

    // Update sensitivity UI
    const sens = padData.sensitivity !== undefined ? padData.sensitivity : 55;
    const thresh = padData.threshold !== undefined ? padData.threshold : (100 - sens);
    if (pads[i].sensVal) pads[i].sensVal.innerText = `${sens}%`;
    if (pads[i].sensSlider) pads[i].sensSlider.value = sens;
    if (pads[i].threshLine) {
        const threshPct = Math.min(100, Math.max(0, (thresh / 120) * 100));
        pads[i].threshLine.style.bottom = `${threshPct}%`;
    }
    if (selectedPadId === i) {
        if (inspectorSensSlider) inspectorSensSlider.value = sens;
        if (inspectorSensValue) inspectorSensValue.innerText = `${sens}% (Thresh: ${thresh})`;
    }
}

// Render All Pads from Config
function renderConfig(cfg) {
    currentConfig = cfg;
    if (cfg.pads && Array.isArray(cfg.pads)) {
        cfg.pads.forEach(p => updatePadUI(p));
    }
    if (cfg.active_profile) {
        profileSelect.value = cfg.active_profile;
    }
    if (cfg.autostart_enabled !== undefined) {
        setAutostartUI(cfg.autostart_enabled);
    }
}

// Autostart Reboot Persistence Toggle
startupToggleBtn.addEventListener('click', async () => {
    const newState = !autostartEnabled;
    try {
        const res = await fetch('/api/system/startup', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ enable: newState })
        });
        const data = await res.json();
        if (data.success) {
            setAutostartUI(data.enabled);
            logMessage(`[PERSISTENCE] Windows autostart on reboot: ${data.enabled ? 'ENABLED' : 'DISABLED'}`, 'exec');
        }
    } catch (e) {
        logMessage(`[ERROR] Failed to toggle autostart: ${e.message}`, 'err');
    }
});

function setAutostartUI(enabled) {
    autostartEnabled = enabled;
    startupStateText.innerText = enabled ? 'ON' : 'OFF';
    if (enabled) {
        startupToggleBtn.classList.add('active');
        startupStateText.style.color = 'var(--hud-cyan)';
    } else {
        startupToggleBtn.classList.remove('active');
        startupStateText.style.color = '#888';
    }
}

async function loadProfilesList() {
    if (!profileSelect) return;
    try {
        const res = await fetch('/api/profiles');
        if (res.ok) {
            const data = await res.json();
            const active = data.active_profile || 'Productivity';
            const profiles = data.profiles || [];
            profileSelect.innerHTML = '';
            profiles.forEach(pName => {
                const opt = document.createElement('option');
                opt.value = pName;
                opt.innerText = pName;
                if (pName === active) opt.selected = true;
                profileSelect.appendChild(opt);
            });
            if (active) profileSelect.value = active;
        }
    } catch (e) {
        console.error('Failed to load profiles list:', e);
    }
}

// Profile Switcher
profileSelect.addEventListener('change', async () => {
    const profileName = profileSelect.value;
    try {
        const res = await fetch('/api/profiles/load', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name: profileName })
        });
        const data = await res.json();
        if (data.success) {
            currentConfig.pads = data.pads;
            data.pads.forEach(p => updatePadUI(p));
            logMessage(`[PROFILE] Loaded profile: "${profileName}"`, 'exec');
            if (selectedPadId !== null) selectPad(selectedPadId);
        }
    } catch (e) {
        logMessage(`[ERROR] Failed to load profile: ${e.message}`, 'err');
    }
});

saveProfileBtn.addEventListener('click', async () => {
    const currentName = profileSelect.value || "Custom Deck";
    const name = prompt(`Enter profile name to save current setup:`, currentName);
    if (!name || !name.trim()) return;
    const cleanName = name.trim();
    try {
        const res = await fetch('/api/profiles/save', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name: cleanName })
        });
        const data = await res.json();
        if (data.success) {
            logMessage(`[PROFILE] Profile "${cleanName}" saved!`, 'exec');
            await loadProfilesList();
            profileSelect.value = cleanName;
        }
    } catch (e) {
        logMessage(`[ERROR] Save profile failed: ${e.message}`, 'err');
    }
});

// Port Selection & Refresh
async function refreshPorts() {
    if (!portSelect) return;
    try {
        const res = await fetch('/api/ports');
        if (res.ok) {
            const data = await res.json();
            const currentVal = portSelect.value || data.configured_port || 'AUTO';
            portSelect.innerHTML = '';
            
            const autoOpt = document.createElement('option');
            autoOpt.value = 'AUTO';
            autoOpt.innerText = 'AUTO (Scan USB)';
            portSelect.appendChild(autoOpt);

            data.ports.forEach(p => {
                const opt = document.createElement('option');
                opt.value = p.device;
                const rpTag = p.is_rp2040 ? ' [RP2040]' : '';
                opt.innerText = `${p.device}: ${p.description || 'Serial'}${rpTag}`;
                portSelect.appendChild(opt);
            });

            portSelect.value = currentVal;
        }
    } catch (e) {
        console.error('Failed to fetch ports', e);
    }
}

if (portSelect) {
    portSelect.addEventListener('change', async () => {
        const chosen = portSelect.value;
        try {
            const res = await fetch('/api/device/port', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ port: chosen })
            });
            if (res.ok) {
                logMessage(`[PORT] Configured port set to: ${chosen}`, 'system');
            }
        } catch (e) {
            logMessage(`[ERROR] Failed to set port: ${e.message}`, 'err');
        }
    });
}

// Auto-Select Pad on Touch Toggle
if (autoSelectToggleBtn) {
    autoSelectToggleBtn.addEventListener('click', () => {
        autoSelectOnTouch = !autoSelectOnTouch;
        autoSelectState.innerText = autoSelectOnTouch ? 'ON' : 'OFF';
        if (autoSelectOnTouch) {
            autoSelectToggleBtn.classList.add('active');
        } else {
            autoSelectToggleBtn.classList.remove('active');
        }
        logMessage(`[HUD] Auto-select pad on touch: ${autoSelectOnTouch ? 'ENABLED' : 'DISABLED'}`, 'system');
    });
}

// Force Serial Reconnect
reconnectBtn.addEventListener('click', async () => {
    try {
        logMessage('[SERIAL] Scanning COM ports for RP2040...', 'system');
        await fetch('/api/device/reconnect', { method: 'POST' });
        refreshPorts();
    } catch (e) {
        logMessage(`[ERROR] Reconnect failed: ${e.message}`, 'err');
    }
});

// Clear Event Log
clearLogsBtn.addEventListener('click', () => {
    consoleFeed.innerHTML = '';
});

function logMessage(text, type = 'system') {
    const time = new Date().toLocaleTimeString();
    const entry = document.createElement('div');
    entry.className = `log-entry ${type}`;
    entry.innerText = `[${time}] ${text}`;
    consoleFeed.prepend(entry);
    // Limit log length
    if (consoleFeed.children.length > 50) {
        consoleFeed.removeChild(consoleFeed.lastChild);
    }
}

// WebSocket Connection
function connectWebSocket() {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/ws`;

    socket = new WebSocket(wsUrl);

    socket.onopen = () => {
        wsConnected = true;
        logMessage('[WEBSOCKET] Connected to Nexus Host Engine', 'exec');
        refreshPorts();
    };

    socket.onclose = () => {
        wsConnected = false;
        deviceStatusText.innerText = 'ENGINE DISCONNECTED';
        statusDot.className = 'status-dot disconnected';
        // Auto retry reconnect
        setTimeout(connectWebSocket, 2000);
    };

    socket.onerror = () => {
        socket.close();
    };

    socket.onmessage = (event) => {
        try {
            const msg = JSON.parse(event.data);
            handleServerMessage(msg);
        } catch (e) {
            console.error('Invalid WS payload', e);
        }
    };
}

function handleServerMessage(msg) {
    if (msg.type === 'init') {
        renderConfig(msg.config);
        updateDeviceStatus(msg.connected, msg.port);
        setAutostartUI(msg.autostart);
    } else if (msg.type === 'telemetry') {
        updateTelemetry(msg.prox, msg.touched);
        updateDeviceStatus(msg.connected, msg.port);
    } else if (msg.type === 'touch_event') {
        const actionLabel = msg.action ? (msg.action.label || msg.action.type) : 'None';
        logMessage(`PAD ${msg.pad_id} TOUCHED -> Action: ${actionLabel} [${msg.message}]`, 'touch');
        flashPadTouch(msg.pad_id);
        
        // Auto-select touched pad so user can immediately assign its action
        if (autoSelectOnTouch && selectedPadId !== msg.pad_id) {
            const activeTag = document.activeElement ? document.activeElement.tagName : '';
            if (activeTag !== 'INPUT' && activeTag !== 'TEXTAREA') {
                selectPad(msg.pad_id);
            }
        }
    } else if (msg.type === 'device_status') {
        updateDeviceStatus(msg.connected, msg.port);
        refreshPorts();
    } else if (msg.type === 'port_configured') {
        if (portSelect) portSelect.value = msg.port;
    } else if (msg.type === 'config_updated') {
        renderConfig(msg.config);
    } else if (msg.type === 'pad_updated') {
        if (!currentConfig.pads) currentConfig.pads = [];
        const pIdx = currentConfig.pads.findIndex(p => p.id === msg.pad.id);
        if (pIdx >= 0) {
            currentConfig.pads[pIdx] = msg.pad;
        } else {
            currentConfig.pads.push(msg.pad);
        }
        updatePadUI(msg.pad);
        if (selectedPadId === msg.pad.id) {
            selectPad(selectedPadId);
        }
    } else if (msg.type === 'profile_loaded') {
        currentConfig.pads = msg.pads;
        msg.pads.forEach(p => updatePadUI(p));
        if (profileSelect) profileSelect.value = msg.name;
        if (selectedPadId !== null) selectPad(selectedPadId);
    } else if (msg.type === 'startup_status') {
        setAutostartUI(msg.enabled);
    } else if (msg.type === 'pad_sensitivity_updated') {
        onPadSensitivityChanged(msg.pad_id, msg.sensitivity);
    }
}

function updateDeviceStatus(connected, port) {
    if (connected && port) {
        deviceStatusText.innerText = `ONLINE [${port}]`;
        statusDot.className = 'status-dot connected';
    } else {
        deviceStatusText.innerText = 'RP2040 DISCONNECTED (SCANNING USB...)';
        statusDot.className = 'status-dot disconnected';
    }
}

// Real-Time Telemetry & RED Touch Rendering
function updateTelemetry(proxArray, touchedArray) {
    if (!proxArray || proxArray.length !== 12) return;

    for (let i = 0; i < 12; i++) {
        const val = proxArray[i];

        // Per-pad threshold
        const padCfg = currentConfig && currentConfig.pads ? currentConfig.pads.find(p => p.id === i) : null;
        const padThresh = (padCfg && padCfg.threshold !== undefined) ? padCfg.threshold : 
                          (padCfg && padCfg.sensitivity !== undefined ? (100 - padCfg.sensitivity) : 45);

        const isTouched = (val !== undefined && val !== null && val >= padThresh) || Boolean(touchedArray && touchedArray[i]);

        // Scale bar height (0 to 120 prox)
        let heightPct = Math.min(100, Math.max(0, (val / 120) * 100));
        pads[i].bar.style.height = `${heightPct}%`;
        pads[i].val.innerText = val;

        // Position threshold marker line
        if (pads[i].threshLine) {
            const threshPct = Math.min(100, Math.max(0, (padThresh / 120) * 100));
            pads[i].threshLine.style.bottom = `${threshPct}%`;
        }

        // TURN VIBRANT RED ON TOUCH
        if (isTouched) {
            pads[i].card.classList.add('touched');
            pads[i].flag.style.display = 'inline-block';

            // Rising edge detection for instant pad selection
            if (!previousTouchedState[i]) {
                previousTouchedState[i] = true;
                if (autoSelectOnTouch && selectedPadId !== i) {
                    const activeTag = document.activeElement ? document.activeElement.tagName : '';
                    if (activeTag !== 'INPUT' && activeTag !== 'TEXTAREA') {
                        selectPad(i);
                    }
                }
            }
        } else {
            pads[i].card.classList.remove('touched');
            pads[i].flag.style.display = 'none';
            previousTouchedState[i] = false;
        }
    }
}

// Initial bootstrap
connectWebSocket();
refreshPorts();
loadProfilesList();

// Also fetch config via REST as immediate fallback
fetch('/api/config')
    .then(r => r.json())
    .then(cfg => renderConfig(cfg))
    .catch(() => {});

// ========================================================
// THEME SWITCHER & DUAL ICONS8 ICON PACK MANAGER
// ========================================================
const themeToggleBtn = document.getElementById('themeToggleBtn');
const themeToggleIcon = document.getElementById('themeToggleIcon');
const themeToggleText = document.getElementById('themeToggleText');

const THEME_ICON_PACKS = {
    light: {
        logo: "https://img.icons8.com/?id=12096&format=png&size=48", // Color Proximity Sensor
        badge: "https://img.icons8.com/?id=20415&format=png&size=16", // 3D Touch
        keyboard: "https://img.icons8.com/?id=Roqno4dyy1MO&format=png&size=20", // Fluent Keyboard
        media: "https://img.icons8.com/?id=KuE98PwlmLf5&format=png&size=20", // Color Music
        app: "https://img.icons8.com/?id=CNwCliesWEeX&format=png&size=20", // Color Rocket
        script: "https://img.icons8.com/?id=19293&format=png&size=20", // Color Code
        webhook: "https://img.icons8.com/?id=11871&format=png&size=20", // Color Cloud
        type: "https://img.icons8.com/?id=62176&format=png&size=20" // Color Touch ID
    },
    dark: {
        logo: "https://img.icons8.com/?id=44815&format=png&size=48", // Nolan Gradient Sensor/Hardware
        badge: "https://img.icons8.com/?id=69499&format=png&size=16", // Nolan Gradient Touch ID
        keyboard: "https://img.icons8.com/?id=44815&format=png&size=20", // Nolan Gradient Line Keyboard
        media: "https://img.icons8.com/?id=44029&format=png&size=20", // Nolan Gradient Line Music
        app: "https://img.icons8.com/?id=48342&format=png&size=20", // Nolan Gradient Line Rocket
        script: "https://img.icons8.com/?id=43988&format=png&size=20", // Nolan Gradient Line Code
        webhook: "https://img.icons8.com/?id=43612&format=png&size=20", // Nolan Gradient Line Cloud
        type: "https://img.icons8.com/?id=69499&format=png&size=20" // Nolan Gradient Line Touch ID
    }
};

function applyTheme(theme) {
    const isDark = (theme === 'dark');
    document.body.classList.toggle('dark-theme', isDark);
    localStorage.setItem('nexus_theme', theme);

    if (themeToggleIcon && themeToggleText) {
        themeToggleIcon.innerText = isDark ? '☀️' : '🌙';
        themeToggleText.innerText = isDark ? 'LIGHT HUD' : 'DARK HUD';
    }

    const pack = isDark ? THEME_ICON_PACKS.dark : THEME_ICON_PACKS.light;

    const logo = document.querySelector('.header-logo-icon');
    if (logo) logo.src = pack.logo;

    const badge = document.querySelector('.sys-badge .inline-icon');
    if (badge) badge.src = pack.badge;

    const tabKb = document.querySelector('[data-tab="tab-shortcut"] img');
    if (tabKb) tabKb.src = pack.keyboard;

    const tabMed = document.querySelector('[data-tab="tab-media"] img');
    if (tabMed) tabMed.src = pack.media;

    const tabApp = document.querySelector('[data-tab="tab-app"] img');
    if (tabApp) tabApp.src = pack.app;

    const tabScr = document.querySelector('[data-tab="tab-script"] img');
    if (tabScr) tabScr.src = pack.script;

    const tabWeb = document.querySelector('[data-tab="tab-webhook"] img');
    if (tabWeb) tabWeb.src = pack.webhook;

    const tabTyp = document.querySelector('[data-tab="tab-type"] img');
    if (tabTyp) tabTyp.src = pack.type;
}

if (themeToggleBtn) {
    themeToggleBtn.addEventListener('click', () => {
        const currentTheme = document.body.classList.contains('dark-theme') ? 'dark' : 'light';
        applyTheme(currentTheme === 'dark' ? 'light' : 'dark');
    });
}

// Initialize theme from storage
const currentSavedTheme = localStorage.getItem('nexus_theme') || 'light';
applyTheme(currentSavedTheme);
