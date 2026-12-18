/** Kazık mı? — vehicle market, discovery, comparison and watch tools. */

'use strict';

const MARKET_API = `${window.location.origin}/api/v1/market`;
const COMPARE_STORAGE_KEY = 'kazikmi_market_compare_v1';
const WATCH_STORAGE_KEY = 'kazikmi_market_watch_v1';
const VISITOR_STORAGE_KEY = 'kazikmi_market_visitor_v1';
const priceFormatter = new Intl.NumberFormat('tr-TR', { maximumFractionDigits: 0 });
const compactPriceFormatter = new Intl.NumberFormat('tr-TR', {
    notation: 'compact',
    maximumFractionDigits: 1,
});
const percentFormatter = new Intl.NumberFormat('tr-TR', {
    minimumFractionDigits: 1,
    maximumFractionDigits: 2,
});

let marketOverview = null;
let selectedInstrument = null;
let compareItems = readStoredList(COMPARE_STORAGE_KEY);
let watchItems = readStoredList(WATCH_STORAGE_KEY);
let searchTimer = null;
let searchController = null;
let historyRequestId = 0;

document.addEventListener('DOMContentLoaded', () => {
    initializeMarketSearch();
    initializeBudgetFinder();
    initializeSpotlightActions();
    initializeWorkspace();
    renderCompare();
    renderWatchlist();
    document.getElementById('closeSpotlight').addEventListener('click', () => {
        document.getElementById('instrumentSpotlight').hidden = true;
    });
    loadMarketOverview();
    loadBudgetFilters();
});

function formatPrice(value) {
    return `${priceFormatter.format(Number(value) || 0)} TL`;
}

function signedPrice(value) {
    if (value == null) return '—';
    const number = Number(value) || 0;
    const sign = number > 0 ? '+' : number < 0 ? '−' : '';
    return `${sign}${priceFormatter.format(Math.abs(number))} TL`;
}

function signedPercent(value) {
    if (value == null) return 'Geçmiş veri yetersiz';
    const number = Number(value) || 0;
    const sign = number > 0 ? '+' : number < 0 ? '−' : '';
    return `${sign}%${percentFormatter.format(Math.abs(number))}`;
}

function instrumentName(item) {
    return item.model ? `${item.brand} ${item.model}` : item.brand;
}

function referenceLabel(item) {
    return `${item.reference_year} · ${priceFormatter.format(item.reference_km)} km`;
}

function createElement(tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
}

function createSvgElement(tag, attributes = {}) {
    const element = document.createElementNS('http://www.w3.org/2000/svg', tag);
    Object.entries(attributes).forEach(([name, value]) => element.setAttribute(name, value));
    return element;
}

function readStoredList(key) {
    try {
        const value = JSON.parse(window.localStorage.getItem(key) || '[]');
        return Array.isArray(value) ? value : [];
    } catch (_error) {
        return [];
    }
}

function persistCollections() {
    window.localStorage.setItem(COMPARE_STORAGE_KEY, JSON.stringify(compareItems));
    window.localStorage.setItem(WATCH_STORAGE_KEY, JSON.stringify(watchItems));
}

function visitorId() {
    let value = window.localStorage.getItem(VISITOR_STORAGE_KEY);
    if (value) return value;
    value = window.crypto?.randomUUID?.() || `visitor-${Date.now().toString(36)}`;
    window.localStorage.setItem(VISITOR_STORAGE_KEY, value);
    return value;
}

function recordMarketEvent(eventType, item) {
    if (!item?.brand) return;
    fetch(`${MARKET_API}/events`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'X-Visitor-ID': visitorId(),
        },
        body: JSON.stringify({
            event_type: eventType,
            brand: item.brand,
            model: item.model || null,
        }),
        keepalive: true,
    }).catch(() => {});
}

function createIdentity(item, rank = null) {
    const identity = createElement('span', 'market-identity');
    identity.appendChild(createElement(
        'span',
        'market-rank',
        rank === null ? '↳' : String(rank).padStart(2, '0'),
    ));
    identity.appendChild(createElement('span', 'market-symbol', item.symbol));
    const name = createElement('span', 'market-name');
    name.appendChild(createElement('strong', '', item.model || item.brand));
    name.appendChild(createElement(
        'small',
        '',
        item.model ? item.brand : 'Marka endeksi',
    ));
    identity.appendChild(name);
    return identity;
}

function createPrice(item) {
    const cell = createElement('span', 'market-price');
    cell.appendChild(createElement('strong', '', formatPrice(item.current_price)));
    cell.appendChild(createElement('small', '', `${item.reference_period} ilan medyanı`));
    return cell;
}

function createDelta(item) {
    const cell = createElement('span', `market-delta ${item.direction}`);
    cell.appendChild(createElement('strong', '', signedPercent(item.change_pct)));
    cell.appendChild(createElement('small', '', signedPrice(item.change_amount)));
    return cell;
}

function createReference(item) {
    const cell = createElement('span', 'market-reference');
    cell.appendChild(createElement('strong', '', referenceLabel(item)));
    cell.appendChild(createElement(
        'small',
        '',
        'Eşlenmiş araçlar',
    ));
    return cell;
}

function populateMarketRow(row, item, rank = null) {
    row.appendChild(createIdentity(item, rank));
    row.appendChild(createPrice(item));
    row.appendChild(createDelta(item));
    row.appendChild(createReference(item));
    row.appendChild(createElement('span', 'market-chevron'));
}

function createBrandGroup(group) {
    const wrapper = createElement('article', 'market-group');
    wrapper.dataset.brand = group.brand.brand;

    const button = createElement('button', 'market-row');
    button.type = 'button';
    button.setAttribute('aria-expanded', 'false');
    populateMarketRow(button, group.brand, group.rank);

    const drawer = createElement('div', 'model-drawer');
    drawer.hidden = true;
    group.models.forEach(model => {
        const modelButton = createElement('button', 'model-row');
        modelButton.type = 'button';
        populateMarketRow(modelButton, model);
        modelButton.addEventListener('click', () => showInstrument(model, true));
        drawer.appendChild(modelButton);
    });

    button.addEventListener('click', () => {
        const willOpen = !wrapper.classList.contains('open');
        wrapper.classList.toggle('open', willOpen);
        button.setAttribute('aria-expanded', String(willOpen));
        drawer.hidden = !willOpen;
        if (willOpen) recordMarketEvent('view', group.brand);
    });
    wrapper.append(button, drawer);
    return wrapper;
}

function renderMarketBoard(groups) {
    const board = document.getElementById('marketBoardRows');
    board.replaceChildren();
    groups.forEach(group => board.appendChild(createBrandGroup(group)));
}

function tickerItem(item) {
    const button = createElement('button', `ticker-item ${item.direction}`);
    button.type = 'button';
    button.appendChild(createElement('b', '', item.symbol));
    button.appendChild(createElement('span', '', formatPrice(item.current_price)));
    button.appendChild(createElement('i', '', signedPercent(item.change_pct)));
    button.addEventListener('click', () => showInstrument(item, true));
    return button;
}

function renderTicker(groups) {
    const ticker = document.getElementById('marketTicker');
    ticker.replaceChildren();
    const items = groups.flatMap(group => group.models.slice(0, 1));
    [...items, ...items].forEach(item => ticker.appendChild(tickerItem(item)));
    ticker.classList.add('loaded');
}

function renderOverviewMeta(data) {
    document.getElementById('catalogCount').textContent =
        `${priceFormatter.format(data.total_brands)} marka · ${priceFormatter.format(data.total_series)} seri · ${priceFormatter.format(data.total_variants)} motor/model`;
    document.getElementById('marketPeriod').textContent =
        `${data.baseline_period} → ${data.reference_period}`;
    document.getElementById('changeBasis').textContent = data.change_basis;
}

async function loadMarketOverview() {
    const board = document.getElementById('marketBoardRows');
    try {
        const response = await fetch(`${MARKET_API}/overview`);
        const payload = await response.json();
        if (!response.ok) throw new Error(payload.detail || 'Piyasa verisi yüklenemedi');
        marketOverview = payload;
        renderOverviewMeta(payload);
        renderTicker(payload.top_brands);
        renderMarketBoard(payload.top_brands);
        refreshCollections();
        loadMarketPopularity();
    } catch (error) {
        board.replaceChildren(createElement(
            'div',
            'market-board-error',
            error.message || 'Piyasa ekranı şu anda hazırlanamadı.',
        ));
        document.getElementById('marketTicker').replaceChildren(
            createElement('span', 'ticker-loading', 'Piyasa verisi kullanılamıyor'),
        );
    }
}

async function loadMarketPopularity() {
    try {
        const response = await fetch(`${MARKET_API}/popularity`);
        const payload = await response.json();
        if (!response.ok) return;
        const state = document.getElementById('popularityState');
        state.textContent = payload.basis;
        if (payload.mode === 'observed' && payload.top_brands?.length) {
            document.getElementById('marketBoardTitle').textContent =
                'Kullanıcıların radarındaki 10 marka';
            renderMarketBoard(payload.top_brands);
            renderTicker(payload.top_brands);
        } else if (payload.event_count > 0) {
            state.textContent = `Etkileşimler toplanıyor. ${payload.basis}`;
        }
    } catch (_error) {
        // The reference ranking remains available when the product database is offline.
    }
}

function showInstrument(item, shouldScroll = false, eventType = 'view') {
    selectedInstrument = item;
    const spotlight = document.getElementById('instrumentSpotlight');
    document.getElementById('spotlightSymbol').textContent = item.symbol;
    document.getElementById('spotlightName').textContent = instrumentName(item);
    document.getElementById('spotlightPeriod').textContent = `${item.reference_period} İLAN MEDYANI`;
    document.getElementById('spotlightPrice').textContent = formatPrice(item.current_price);
    const change = document.getElementById('spotlightChange');
    change.className = `spotlight-change ${item.direction}`;
    change.querySelector('strong').textContent =
        `${signedPercent(item.change_pct)} · ${signedPrice(item.change_amount)}`;
    document.getElementById('spotlightVehicle').textContent = referenceLabel(item);
    const observed = item.last_observed?.slice(0, 10).split('-').reverse().join('.');
    document.getElementById('spotlightSamples').textContent =
        priceFormatter.format(item.cohort_count) + ' ilan' + (observed ? ' · Son gözlem ' + observed : '');
    loadIndexEstimate(item);
    updateSpotlightActions();
    spotlight.hidden = false;
    loadInstrumentHistory(item);
    recordMarketEvent(eventType, item);

    if (item.model) openBrandGroup(item.brand);
    if (shouldScroll) spotlight.scrollIntoView({ behavior: 'smooth', block: 'center' });
}

function openBrandGroup(brand) {
    const group = [...document.querySelectorAll('.market-group')]
        .find(element => element.dataset.brand === brand);
    if (!group) return;
    const button = group.querySelector('.market-row');
    const drawer = group.querySelector('.model-drawer');
    group.classList.add('open');
    button.setAttribute('aria-expanded', 'true');
    drawer.hidden = false;
}

function initializeSpotlightActions() {
    document.getElementById('spotlightCompare').addEventListener('click', () => {
        if (selectedInstrument) addToCompare(selectedInstrument);
    });
    document.getElementById('spotlightWatch').addEventListener('click', () => {
        if (selectedInstrument) addToWatchlist(selectedInstrument);
    });
}

function updateSpotlightActions() {
    if (!selectedInstrument) return;
    const compareButton = document.getElementById('spotlightCompare');
    const watchButton = document.getElementById('spotlightWatch');
    const compared = compareItems.some(item => item.symbol === selectedInstrument.symbol);
    const watched = watchItems.some(entry => entry.item?.symbol === selectedInstrument.symbol);
    compareButton.classList.toggle('active', compared);
    watchButton.classList.toggle('active', watched);
    compareButton.textContent = compared ? 'Karşılaştırmada ✓' : 'Karşılaştırmaya ekle';
    watchButton.textContent = watched ? 'Takipte ✓' : 'Takip listesine al';
}

async function loadIndexEstimate(item) {
    const panel = document.getElementById('indexEstimate');
    panel.hidden = true;
    if (!item.model) return;
    const params = new URLSearchParams({symbol: item.symbol, year: item.reference_year});
    try {
        const response = await fetch(`${MARKET_API}/insights?${params}`);
        if (!response.ok) return;
        const {index_estimate: estimate} = await response.json();
        if (!estimate || selectedInstrument !== item) return;
        panel.textContent = [
            `Kazık mı? · ${estimate.segment} segmenti · ${estimate.target_period.slice(0, 7)} tahmini`,
            formatPrice(estimate.estimated_price),
            `${estimate.base_period.slice(0, 7)} dönemindeki ${estimate.sample_count} ilanın medyanı ${formatPrice(estimate.base_price)}`,
            'Aylık segment değişimleri uygulanmıştır. Bireysel araç özellikleri ve Radar filtreleri hesaba katılmaz.',
        ].join(' · ');
        panel.hidden = false;
    } catch {
        // The optional projection never replaces the observed quote.
    }
}

async function loadInstrumentHistory(item) {
    const requestId = ++historyRequestId;
    const chart = document.getElementById('historyChart');
    chart.replaceChildren(createElement('span', '', 'Gerçek dönemler hazırlanıyor…'));
    document.getElementById('historyPointCount').textContent = '—';
    const params = new URLSearchParams({ brand: item.brand });
    if (item.model) params.set('model', item.model);
    try {
        const response = await fetch(`${MARKET_API}/history?${params.toString()}`);
        const payload = await response.json();
        if (!response.ok) throw new Error(payload.detail || 'Geçmiş bulunamadı');
        if (requestId !== historyRequestId) return;
        renderHistoryChart(payload.points || []);
    } catch (error) {
        if (requestId === historyRequestId) {
            chart.replaceChildren(createElement('span', '', error.message || 'Geçmiş yüklenemedi.'));
        }
    }
}

function renderHistoryChart(points) {
    const chart = document.getElementById('historyChart');
    chart.replaceChildren();
    document.getElementById('historyPointCount').textContent = 'Gerçek dönemler';
    if (!points.length) {
        chart.appendChild(createElement('span', '', 'Bu araç için dönem verisi yok.'));
        return;
    }

    const width = 520;
    const height = 165;
    const left = 48;
    const right = 472;
    const top = 27;
    const bottom = 121;
    const prices = points.map(point => Number(point.price));
    const minimum = Math.min(...prices);
    const maximum = Math.max(...prices);
    const spread = Math.max(1, maximum - minimum);
    const coordinates = points.map((point, index) => ({
        point,
        x: points.length === 1 ? (left + right) / 2 : left + (right - left) * index / (points.length - 1),
        y: bottom - (Number(point.price) - minimum) / spread * (bottom - top),
    }));

    const svg = createSvgElement('svg', {
        viewBox: `0 0 ${width} ${height}`,
        role: 'img',
        'aria-label': `${points.length} dönemlik fiyat geçmişi`,
    });
    const defs = createSvgElement('defs');
    const gradient = createSvgElement('linearGradient', {
        id: 'historyGradient', x1: '0', y1: '0', x2: '0', y2: '1',
    });
    gradient.append(
        createSvgElement('stop', { offset: '0%', 'stop-color': '#f25f3a', 'stop-opacity': '.55' }),
        createSvgElement('stop', { offset: '100%', 'stop-color': '#f25f3a', 'stop-opacity': '0' }),
    );
    defs.appendChild(gradient);
    svg.appendChild(defs);
    [top, (top + bottom) / 2, bottom].forEach(y => {
        svg.appendChild(createSvgElement('line', {
            class: 'chart-guide', x1: left, x2: right, y1: y, y2: y,
        }));
    });
    const linePath = coordinates.map((coordinate, index) =>
        `${index ? 'L' : 'M'} ${coordinate.x} ${coordinate.y}`).join(' ');
    const areaPath = `${linePath} L ${coordinates.at(-1).x} ${bottom} L ${coordinates[0].x} ${bottom} Z`;
    svg.appendChild(createSvgElement('path', { class: 'chart-area', d: areaPath }));
    svg.appendChild(createSvgElement('path', { class: 'chart-line', d: linePath }));
    coordinates.forEach(({ point, x, y }) => {
        svg.appendChild(createSvgElement('circle', { class: 'chart-point', cx: x, cy: y, r: 5 }));
        const price = createSvgElement('text', {
            class: 'chart-price', x, y: Math.max(15, y - 13), 'text-anchor': 'middle',
        });
        price.textContent = `${compactPriceFormatter.format(point.price)} TL`;
        const period = createSvgElement('text', { x, y: 148, 'text-anchor': 'middle' });
        period.textContent = point.period;
        svg.append(price, period);
    });
    chart.appendChild(svg);
}

function hideSearchResults() {
    const results = document.getElementById('marketSearchResults');
    results.hidden = true;
    document.getElementById('marketSearch').setAttribute('aria-expanded', 'false');
}

function renderSearchResults(items, query) {
    const results = document.getElementById('marketSearchResults');
    results.replaceChildren();
    if (!items.length) {
        results.appendChild(createElement(
            'span',
            'market-search-empty',
            `“${query}” için katalogda sonuç bulunamadı.`,
        ));
    } else {
        items.forEach(item => {
            const button = createElement('button', 'market-search-result');
            button.type = 'button';
            button.setAttribute('role', 'option');
            button.appendChild(createElement('b', '', item.symbol));
            const identity = createElement('span');
            identity.appendChild(createElement('strong', '', instrumentName(item)));
            identity.appendChild(createElement('small', '', referenceLabel(item)));
            button.appendChild(identity);
            button.appendChild(createElement('strong', '', formatPrice(item.current_price)));
            button.appendChild(createElement(
                'i',
                `market-delta ${item.direction}`,
                signedPercent(item.change_pct),
            ));
            button.addEventListener('click', () => {
                document.getElementById('marketSearch').value = instrumentName(item);
                hideSearchResults();
                showInstrument(item, true, 'search');
            });
            results.appendChild(button);
        });
    }
    results.hidden = false;
    document.getElementById('marketSearch').setAttribute('aria-expanded', 'true');
}

async function searchMarket(query) {
    if (searchController) searchController.abort();
    searchController = new AbortController();
    try {
        const response = await fetch(
            `${MARKET_API}/search?q=${encodeURIComponent(query)}&limit=14`,
            { signal: searchController.signal },
        );
        const payload = await response.json();
        if (!response.ok) throw new Error(payload.detail || 'Arama yapılamadı');
        renderSearchResults(payload.results || [], query);
    } catch (error) {
        if (error.name !== 'AbortError') renderSearchResults([], query);
    }
}

function setSearchQuery(query) {
    const input = document.getElementById('marketSearch');
    input.value = query;
    input.focus();
    window.clearTimeout(searchTimer);
    searchTimer = window.setTimeout(() => searchMarket(query), 80);
}

function initializeMarketSearch() {
    const input = document.getElementById('marketSearch');
    input.addEventListener('input', () => {
        const query = input.value.trim();
        window.clearTimeout(searchTimer);
        if (!query) {
            hideSearchResults();
            return;
        }
        searchTimer = window.setTimeout(() => searchMarket(query), 180);
    });
    input.addEventListener('keydown', event => {
        if (event.key === 'Escape') hideSearchResults();
    });
    document.querySelectorAll('[data-market-query]').forEach(button => {
        button.addEventListener('click', () => setSearchQuery(button.dataset.marketQuery));
    });
    document.addEventListener('click', event => {
        if (!event.target.closest('.market-search-shell')) hideSearchResults();
    });
    document.addEventListener('keydown', event => {
        if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
            event.preventDefault();
            input.focus();
            input.select();
        }
    });
}

function parseBudget(value) {
    return Number(String(value).replace(/\D/g, '')) || 0;
}

function formatBudgetInput() {
    const input = document.getElementById('budgetInput');
    const value = parseBudget(input.value);
    input.value = value ? priceFormatter.format(value) : '';
}

function initializeBudgetFinder() {
    const input = document.getElementById('budgetInput');
    input.addEventListener('input', formatBudgetInput);
    document.getElementById('budgetFinderForm').addEventListener('submit', event => {
        event.preventDefault();
        runBudgetFinder();
    });
}

function fillSelect(selectId, values) {
    const select = document.getElementById(selectId);
    values.forEach(value => {
        const option = document.createElement('option');
        option.value = value;
        option.textContent = value;
        select.appendChild(option);
    });
}

async function loadBudgetFilters() {
    try {
        const response = await fetch(`${MARKET_API}/filters`);
        const payload = await response.json();
        if (!response.ok) return;
        fillSelect('budgetFuel', payload.fuel_types || []);
        fillSelect('budgetTransmission', payload.transmissions || []);
        fillSelect('budgetBody', payload.body_types || []);
    } catch (_error) {
        // The finder can still run with budget, year and mileage filters.
    }
}

async function runBudgetFinder() {
    const status = document.getElementById('budgetFinderStatus');
    const button = document.querySelector('.budget-submit');
    const budget = parseBudget(document.getElementById('budgetInput').value);
    if (budget < 100000) {
        status.className = 'budget-status error';
        status.textContent = 'En az 100.000 TL bütçe girin.';
        return;
    }
    const params = new URLSearchParams({ budget: String(budget) });
    const filters = [
        ['min_year', 'budgetMinYear'],
        ['max_km', 'budgetMaxKm'],
        ['fuel_type', 'budgetFuel'],
        ['transmission', 'budgetTransmission'],
        ['body_type', 'budgetBody'],
    ];
    filters.forEach(([name, id]) => {
        const value = document.getElementById(id).value.trim();
        if (value) params.set(name, value);
    });
    button.disabled = true;
    status.className = 'budget-status';
    status.textContent = 'Bütçene yakın veri grupları taranıyor…';
    try {
        const response = await fetch(`${MARKET_API}/discover?${params.toString()}`);
        const payload = await response.json();
        if (!response.ok) throw new Error(payload.detail || 'Alternatifler bulunamadı');
        renderBudgetResults(payload);
        status.textContent = payload.result_count
            ? 'Alternatifler bulundu. Fiyatlar paket değil model grubu medyanıdır.'
            : 'Bu filtrelerle yeterli emsal grubu bulunamadı. Bir filtreyi genişletmeyi deneyin.';
    } catch (error) {
        status.className = 'budget-status error';
        status.textContent = error.message || 'Bütçe analizi şu anda çalıştırılamadı.';
    } finally {
        button.disabled = false;
    }
}

function renderBudgetResults(payload) {
    const results = document.getElementById('budgetResults');
    results.replaceChildren();
    const lanes = [
        ['cheaper', 'Daha ucuza', 'Bütçenin altında'],
        ['best_fit', 'Tam bütçene göre', '± %8 bandı'],
        ['stretch', 'Biraz daha koyup', 'En fazla +%30'],
    ];
    lanes.forEach(([key, title, subtitle]) => {
        const lane = createElement('section', `budget-lane ${key}`);
        const header = document.createElement('header');
        header.append(createElement('strong', '', title), createElement('span', '', subtitle));
        lane.appendChild(header);
        const options = payload[key] || [];
        if (!options.length) {
            lane.appendChild(createElement(
                'span',
                'budget-lane-empty',
                'Bu aralıkta filtrelere uyan yeterli veri grubu yok.',
            ));
        }
        options.forEach(option => lane.appendChild(createBudgetOption(option)));
        results.appendChild(lane);
    });
    results.hidden = false;
}

function createBudgetOption(option) {
    const item = option.instrument;
    const card = createElement('article', 'budget-option');
    const head = createElement('div', 'budget-option-head');
    const identity = document.createElement('span');
    identity.append(
        createElement('strong', '', instrumentName(item)),
        createElement('span', '', referenceLabel(item)),
    );
    head.append(identity, createElement('b', '', formatPrice(item.current_price)));
    const chips = createElement('div', 'budget-option-chips');
    [option.fuel_type, option.transmission, option.body_type]
        .forEach(value => chips.appendChild(createElement('span', '', value)));
    const actions = createElement('div', 'budget-option-actions');
    const inspect = createElement('button', '', 'İncele');
    const compare = createElement('button', '', 'Kıyasla +');
    inspect.type = 'button';
    compare.type = 'button';
    inspect.addEventListener('click', () => showInstrument(item, true));
    compare.addEventListener('click', () => addToCompare(item));
    actions.append(inspect, compare);
    card.append(head, chips, createElement('p', '', option.reason), actions);
    return card;
}

function initializeWorkspace() {
    document.getElementById('refreshWatchlist').addEventListener('click', refreshCollections);
}

function addToCompare(item) {
    const existingIndex = compareItems.findIndex(candidate => candidate.symbol === item.symbol);
    if (existingIndex >= 0) {
        compareItems.splice(existingIndex, 1);
    } else if (compareItems.length < 3) {
        compareItems.push(item);
        recordMarketEvent('compare', item);
    } else {
        const count = document.getElementById('compareCount');
        count.textContent = 'Önce birini çıkar';
        window.setTimeout(() => { count.textContent = `${compareItems.length} / 3`; }, 1800);
        return;
    }
    persistCollections();
    renderCompare();
    updateSpotlightActions();
}

function renderCompare() {
    const content = document.getElementById('compareContent');
    document.getElementById('compareCount').textContent = `${compareItems.length} / 3`;
    content.replaceChildren();
    if (!compareItems.length) {
        content.appendChild(createElement(
            'div',
            'workspace-empty',
            'Arama, bütçe radarı veya araç detayından en fazla üç model ekleyin.',
        ));
        return;
    }
    const grid = createElement('div', 'compare-grid');
    compareItems.forEach(item => {
        const card = createElement('article', 'compare-card');
        const remove = createElement('button', 'remove-tool-item', '×');
        remove.type = 'button';
        remove.setAttribute('aria-label', `${instrumentName(item)} karşılaştırmadan çıkar`);
        remove.addEventListener('click', () => addToCompare(item));
        const title = createElement('b', '', instrumentName(item));
        title.tabIndex = 0;
        title.addEventListener('click', () => showInstrument(item, true));
        const metrics = createElement('div', 'compare-metrics');
        [
            ['Yıl / km', referenceLabel(item)],
            ['Aylık fark', signedPercent(item.change_pct)],
        ].forEach(([label, value]) => {
            const row = document.createElement('span');
            row.append(createElement('span', '', label), createElement('b', '', value));
            metrics.appendChild(row);
        });
        card.append(remove, title, createElement('strong', '', formatPrice(item.current_price)), metrics);
        grid.appendChild(card);
    });
    content.appendChild(grid);
}

function addToWatchlist(item) {
    const existingIndex = watchItems.findIndex(entry => entry.item?.symbol === item.symbol);
    if (existingIndex >= 0) {
        watchItems.splice(existingIndex, 1);
    } else {
        watchItems.unshift({
            item,
            saved_price: item.current_price,
            saved_period: item.reference_period,
            saved_at: new Date().toISOString(),
        });
        watchItems = watchItems.slice(0, 20);
        recordMarketEvent('watch', item);
    }
    persistCollections();
    renderWatchlist();
    updateSpotlightActions();
}

function renderWatchlist() {
    const content = document.getElementById('watchContent');
    content.replaceChildren();
    if (!watchItems.length) {
        content.appendChild(createElement(
            'div',
            'workspace-empty',
            'Takibe aldığınız model burada kalır; yeni veri döneminde fiyat farkı otomatik görünür.',
        ));
        return;
    }
    const list = createElement('div', 'watch-list');
    watchItems.forEach(entry => {
        const item = entry.item;
        if (!item) return;
        const delta = Number(item.current_price) - Number(entry.saved_price);
        const deltaPct = entry.saved_price ? delta / entry.saved_price * 100 : 0;
        const row = createElement('article', 'watch-row');
        const remove = createElement('button', 'remove-tool-item', '×');
        remove.type = 'button';
        remove.setAttribute('aria-label', `${instrumentName(item)} takipten çıkar`);
        remove.addEventListener('click', () => addToWatchlist(item));
        const identity = document.createElement('span');
        identity.append(
            createElement('b', '', instrumentName(item)),
            createElement('small', '', `${entry.saved_period} döneminde takibe alındı`),
        );
        identity.tabIndex = 0;
        identity.addEventListener('click', () => showInstrument(item, true));
        const quote = createElement('span', 'watch-quote');
        quote.appendChild(createElement('strong', '', formatPrice(item.current_price)));
        const change = createElement(
            'em',
            delta < 0 ? 'down' : '',
            delta === 0 ? 'Yeni dönem bekleniyor' : `${signedPercent(deltaPct)} takipten beri`,
        );
        quote.appendChild(change);
        row.append(remove, identity, quote);
        list.appendChild(row);
    });
    content.appendChild(list);
}

async function refreshCollections() {
    const symbols = [...new Set([
        ...compareItems.map(item => item.symbol),
        ...watchItems.map(entry => entry.item?.symbol),
    ].filter(Boolean))];
    if (!symbols.length) return;
    try {
        const response = await fetch(
            `${MARKET_API}/quotes?symbols=${encodeURIComponent(symbols.join(','))}`,
        );
        const payload = await response.json();
        if (!response.ok) return;
        const quotes = new Map((payload.results || []).map(item => [item.symbol, item]));
        compareItems = compareItems.map(item => quotes.get(item.symbol) || item);
        watchItems = watchItems.map(entry => ({
            ...entry,
            item: quotes.get(entry.item?.symbol) || entry.item,
        }));
        persistCollections();
        renderCompare();
        renderWatchlist();
        updateSpotlightActions();
    } catch (_error) {
        // Previously saved data remains usable while refresh is unavailable.
    }
}
