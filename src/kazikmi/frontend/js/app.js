/**
 * KazikMi — Frontend Application Logic
 *
 * Handles URL analysis, API communication, and dynamic UI rendering.
 */

const API_BASE = '';

// ── Demo Mode ─────────────────────────────────────────────
async function loadDemo() {
    const btn = document.getElementById('analyzeBtn');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span>Demo yükleniyor…';
    hideError();

    try {
        const res = await fetch(`${API_BASE}/api/v1/demo`);
        if (!res.ok) throw new Error('Demo yüklenemedi');
        const data = await res.json();
        document.getElementById('urlInput').value = 'https://www.market.example/ilan/demo-bmw-320i';
        renderResults(data);
    } catch (err) {
        showError(err.message);
    } finally {
        btn.disabled = false;
        btn.innerHTML = 'Analiz Et';
    }
}

// ── Initialization ────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
    loadStats();
    setupKeyboardShortcut();
});

function setupKeyboardShortcut() {
    const input = document.getElementById('urlInput');
    input.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') analyzeUrl();
    });
}

// ── Load Header Stats ─────────────────────────────────────
async function loadStats() {
    try {
        const res = await fetch(`${API_BASE}/api/v1/stats`);
        if (!res.ok) return;
        const data = await res.json();
        document.getElementById('statActive').textContent = formatNumber(data.active_listings);
        document.getElementById('statQuality').textContent =
            data.average_quality_score > 0 ? data.average_quality_score.toFixed(2) : '—';
    } catch {
        // Stats are non-critical, silently fail
    }
}

// ── Main Analysis Flow ────────────────────────────────────
async function analyzeUrl() {
    const input = document.getElementById('urlInput');
    const btn = document.getElementById('analyzeBtn');
    const url = input.value.trim();

    // Validate URL
    if (!url) {
        showError('Lütfen bir ilan linki girin.');
        return;
    }

    if (!url.includes('market.example')) {
        showError('Sadece market.example linkleri desteklenmektedir.');
        return;
    }

    // UI: Loading state
    hideError();
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span>Analiz Ediliyor…';

    try {
        const res = await fetch(`${API_BASE}/api/v1/analyze`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ url })
        });

        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            throw new Error(err.detail || `Sunucu hatası (${res.status})`);
        }

        const data = await res.json();
        renderResults(data);

    } catch (err) {
        showError(err.message || 'Analiz sırasında bir hata oluştu.');
    } finally {
        btn.disabled = false;
        btn.innerHTML = 'Analiz Et';
    }
}

// ── Render Results ────────────────────────────────────────
function renderResults(data) {
    const section = document.getElementById('resultsSection');
    section.classList.add('visible');

    // Smooth scroll to results
    setTimeout(() => {
        section.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 100);

    const listing = data.listing || {};
    renderListingDetails(listing);
    renderVerdict(listing, data.valuation || {});
    renderNLPSignals(listing.nlp_signals || {});
    renderDamage(listing.damage_level ?? 0);

    // Combine both alternative lists
    const allAlts = [
        ...(data.same_vehicle_alternatives || []),
        ...(data.cross_vehicle_alternatives || []),
    ];
    renderAlternatives(allAlts);
}

// ── Listing Details ───────────────────────────────────────
function renderListingDetails(listing) {
    const title = listing.raw_title || listing.title || '—';
    document.getElementById('listingTitle').textContent = title;
    document.getElementById('listingSubtitle').textContent =
        `${listing.brand || ''} ${listing.model || ''}`.trim() || 'İlan Detayları';

    const fields = [
        ['Fiyat', listing.price ? formatPrice(listing.price) : '—'],
        ['Yıl', listing.year || '—'],
        ['Kilometre', listing.km ? formatNumber(listing.km) + ' km' : '—'],
        ['Yakıt', listing.fuel_type || '—'],
        ['Vites', listing.transmission || '—'],
        ['Kasa', listing.body_type || '—'],
        ['Renk', listing.color || '—'],
        ['Şehir', listing.city || '—'],
        ['Satıcı', listing.seller_type || '—'],
    ];

    const container = document.getElementById('listingDetails');
    container.innerHTML = fields.map(([label, value]) => `
        <div class="detail-row">
            <span class="detail-label">${label}</span>
            <span class="detail-value">${value}</span>
        </div>
    `).join('');
}

// ── Verdict ───────────────────────────────────────────────
function renderVerdict(listing, valuation) {
    const price = listing.price;
    const predicted = valuation.predicted_price;
    const verdict = valuation.verdict || 'analyzing';
    const deviation = valuation.deviation_pct || 0;
    const confidence = valuation.confidence || 0;

    document.getElementById('verdictPrice').textContent =
        price ? formatPrice(price) : '—';

    const badgeEl = document.getElementById('verdictBadge');
    const gaugeEl = document.getElementById('verdictGauge');
    const confEl = document.getElementById('verdictConfidence');

    if (predicted && confidence > 0) {
        const verdictMap = {
            underpriced: { label: '✅ İYİ FİYAT', cls: 'underpriced', color: 'var(--green)', pct: 85 },
            fair: { label: '⚖️ ADİL FİYAT', cls: 'fair', color: 'var(--yellow)', pct: 55 },
            overpriced: { label: '❌ PAHALI', cls: 'overpriced', color: 'var(--red)', pct: 25 },
        };

        const v = verdictMap[verdict] || verdictMap.fair;
        badgeEl.innerHTML = `<span class="verdict-badge ${v.cls}">${v.label}</span>`;
        gaugeEl.style.width = `${v.pct}%`;
        gaugeEl.style.background = `linear-gradient(90deg, ${v.color}, ${v.color}88)`;
        confEl.innerHTML = `
            Tahmini piyasa değeri: <strong>${formatPrice(predicted)}</strong>
            &nbsp;|&nbsp; Sapma: <strong>${deviation > 0 ? '+' : ''}${deviation.toFixed(1)}%</strong>
            &nbsp;|&nbsp; Güven: <strong>${(confidence * 100).toFixed(0)}%</strong>
        `;

        // Show explanations if available
        if (valuation.explanation_tr && valuation.explanation_tr.length > 0) {
            confEl.innerHTML += '<div style="margin-top: 8px; font-size: 12px; color: var(--text-muted)">'
                + valuation.explanation_tr.join(' · ')
                + '</div>';
        }
    } else {
        badgeEl.innerHTML = `<span class="verdict-badge fair">🔄 VERİ İŞLENDİ</span>`;
        gaugeEl.style.width = '50%';
        gaugeEl.style.background = 'var(--accent)';
        confEl.innerHTML = `
            <span style="color: var(--text-muted)">
                İlan başarıyla analiz edildi. ML modeli eğitildikten sonra fiyat tahmini yapılacak.
            </span>
        `;
    }
}

// ── NLP Signals ───────────────────────────────────────────
function renderNLPSignals(signals) {
    const grid = document.getElementById('signalsGrid');

    const signalLabels = {
        boyasız: '🎨 Boyasız',
        tramersiz: '📄 Tramersiz',
        garaj_arabası: '🏠 Garaj Arabası',
        ilk_sahibi: '👤 İlk Sahibi',
        servis_bakımlı: '🔧 Servis Bakımlı',
        full_donanım: '⭐ Full Donanım',
        kazasız: '✅ Kazasız',
        değişensiz: '🔩 Değişensiz',
        az_kullanılmış: '📉 Az Kullanılmış',
        orjinal: '💎 Orijinal',
        bakımlı: '🛠️ Bakımlı',
        ağır_hasar: '💥 Ağır Hasar',
        motor_arızası: '⚙️ Motor Arızası',
        hasarlı: '⚠️ Hasarlı',
        boya_var: '🖌️ Boya Var',
        değişen_var: '🔄 Değişen Var',
        lpg_var: '⛽ LPG Var',
        çürük_var: '🚨 Çürük Var',
        acil_satılık: '🏃 Acil Satılık',
        takas_olur: '🔁 Takas Olur',
        nakit_satılık: '💰 Nakit Satılık',
        sel_baskını: '🌊 Sel Baskını',
        opsiyon_yok: '🚫 Opsiyon Yok',
    };

    const positiveKeys = [
        'boyasız', 'tramersiz', 'garaj_arabası', 'ilk_sahibi',
        'servis_bakımlı', 'full_donanım', 'kazasız', 'değişensiz',
        'az_kullanılmış', 'orjinal', 'bakımlı', 'nakit_satılık'
    ];

    if (!signals || Object.keys(signals).length === 0) {
        grid.innerHTML = '<p style="color: var(--text-muted); font-size: 13px;">İlan açıklaması analiz edilemedi.</p>';
        document.getElementById('trustScore').textContent = '—';
        return;
    }

    const tags = Object.entries(signals)
        .filter(([, v]) => v === true)
        .map(([key]) => {
            const isPositive = positiveKeys.includes(key);
            const label = signalLabels[key] || key;
            return `<span class="signal-tag ${isPositive ? 'positive' : 'negative'}">${label}</span>`;
        });

    grid.innerHTML = tags.length > 0
        ? tags.join('')
        : '<p style="color: var(--text-muted); font-size: 13px;">Belirgin sinyal tespit edilmedi.</p>';

    // Trust score from NLP result
    const trustVal = signals.trust_score;
    document.getElementById('trustScore').textContent =
        trustVal !== undefined ? (trustVal * 100).toFixed(0) + '%' : '—';
}

// ── Damage Meter ──────────────────────────────────────────
function renderDamage(level) {
    const meter = document.getElementById('damageMeter');
    const label = document.getElementById('damageLabel');

    const labels = ['Hasarsız', 'Çok Hafif', 'Hafif Hasar', 'Orta Hasar', 'Ağır Hasar'];
    const colors = ['level-0', 'level-1', 'level-2', 'level-3', 'level-4'];

    let bars = '';
    for (let i = 0; i < 5; i++) {
        const active = i <= level ? `active ${colors[i]}` : '';
        bars += `<div class="bar ${active}"></div>`;
    }
    meter.innerHTML = bars;
    label.textContent = labels[level] || 'Bilinmiyor';
    label.style.color = level === 0 ? 'var(--green)' :
                         level <= 2 ? 'var(--yellow)' : 'var(--red)';
}

// ── Alternatives ──────────────────────────────────────────
function renderAlternatives(alts) {
    const container = document.getElementById('altList');

    if (!alts || alts.length === 0) {
        container.innerHTML = `
            <p style="color: var(--text-muted); font-size: 14px;">
                Yeterli veri toplandıktan ve ML modeli eğitildikten sonra benzer araç önerileri burada görünecek.
            </p>
        `;
        return;
    }

    container.innerHTML = alts.map(alt => `
        <div class="alt-item" onclick="window.open('${alt.url || '#'}', '_blank')">
            <div class="alt-info">
                <div class="alt-title">${alt.title || '—'}</div>
                <div class="alt-meta">${alt.year || ''} · ${alt.km ? formatNumber(alt.km) + ' km' : ''} · ${alt.city || ''}</div>
            </div>
            <div>
                <div class="alt-price">${alt.price ? formatPrice(alt.price) : '—'}</div>
                <div class="alt-reason">${alt.why || ''}</div>
            </div>
        </div>
    `).join('');
}

// ── Error Handling ────────────────────────────────────────
function showError(msg) {
    const card = document.getElementById('errorCard');
    document.getElementById('errorText').textContent = msg;
    card.classList.add('visible');
}

function hideError() {
    document.getElementById('errorCard').classList.remove('visible');
}

// ── Formatting Helpers ────────────────────────────────────
function formatPrice(val) {
    if (!val) return '—';
    return new Intl.NumberFormat('tr-TR', {
        style: 'currency',
        currency: 'TRY',
        maximumFractionDigits: 0,
    }).format(val);
}

function formatNumber(val) {
    if (val === null || val === undefined) return '—';
    return new Intl.NumberFormat('tr-TR').format(val);
}
