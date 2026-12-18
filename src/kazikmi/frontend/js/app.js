/** KazikMi — network-free offline-reference and manual-comparable MVP frontend. */

const API_BASE = '';
const SAVED_KEY = 'kazikmi.savedAnalyses.v1';
const VISITOR_KEY = 'kazikmi.visitorId';
let currentAnalysis = null;
let catalogOptions = {
    brands: [], series: [], variants: [], packages: [], years: [], fuel_types: [], transmissions: [],
};
let catalogRefreshId = 0;
const comboValues = new Map();
let openComboId = null;
let activeComboIndex = -1;

const comboInputIds = {
    brandOptions: 'targetBrand',
    seriesOptions: 'targetModel',
    variantOptions: 'targetVariant',
    packageOptions: 'targetPackage',
    yearOptions: 'targetYear',
    fuelOptions: 'targetFuel',
    transmissionOptions: 'targetTransmission',
};

const comboEmptyMessages = {
    brandOptions: 'Aramanızla eşleşen marka bulunamadı.',
    seriesOptions: 'Serileri görmek için önce bir marka seçin.',
    variantOptions: 'Motor/model seçeneklerini görmek için önce bir seri seçin.',
    packageOptions: 'Paketleri görmek için önce motor/model seçin.',
    yearOptions: 'Yılları görmek için araç seçimini tamamlayın.',
    fuelOptions: 'Yakıt seçenekleri araç seçiminize göre gösterilir.',
    transmissionOptions: 'Vites seçenekleri araç seçiminize göre gösterilir.',
};

const TURKISH_CITIES = [
    'Adana', 'Adıyaman', 'Afyonkarahisar', 'Ağrı', 'Aksaray', 'Amasya', 'Ankara',
    'Antalya', 'Ardahan', 'Artvin', 'Aydın', 'Balıkesir', 'Bartın', 'Batman',
    'Bayburt', 'Bilecik', 'Bingöl', 'Bitlis', 'Bolu', 'Burdur', 'Bursa', 'Çanakkale',
    'Çankırı', 'Çorum', 'Denizli', 'Diyarbakır', 'Düzce', 'Edirne', 'Elazığ',
    'Erzincan', 'Erzurum', 'Eskişehir', 'Gaziantep', 'Giresun', 'Gümüşhane',
    'Hakkari', 'Hatay', 'Iğdır', 'Isparta', 'İstanbul', 'İzmir', 'Kahramanmaraş',
    'Karabük', 'Karaman', 'Kars', 'Kastamonu', 'Kayseri', 'Kilis', 'Kırıkkale',
    'Kırklareli', 'Kırşehir', 'Kocaeli', 'Konya', 'Kütahya', 'Malatya', 'Manisa',
    'Mardin', 'Mersin', 'Muğla', 'Muş', 'Nevşehir', 'Niğde', 'Ordu', 'Osmaniye',
    'Rize', 'Sakarya', 'Samsun', 'Siirt', 'Sinop', 'Sivas', 'Şanlıurfa', 'Şırnak',
    'Tekirdağ', 'Tokat', 'Trabzon', 'Tunceli', 'Uşak', 'Van', 'Yalova', 'Yozgat',
    'Zonguldak',
];

const BODY_PANEL_WEIGHTS = {
    front_bumper: 0.50, hood: 1.00, roof: 1.40, trunk: 0.80, rear_bumper: 0.50,
    left_front_fender: 0.75, left_front_door: 0.65, left_rear_door: 0.65,
    left_rear_fender: 1.10, right_front_fender: 0.75, right_front_door: 0.65,
    right_rear_door: 0.65, right_rear_fender: 1.10,
};
const BODY_STATE_PENALTIES = {
    original: 0, local_painted: 0.003, painted: 0.007, replaced: 0.018,
};
const BODY_STATE_LABELS = {
    original: 'Orijinal', local_painted: 'Lokal boyalı', painted: 'Boyalı', replaced: 'Değişen',
};
let activeConditionTool = null;
let selectedBodyPanel = null;

document.addEventListener('DOMContentLoaded', () => {
    initializeComboboxes();
    populateCitySelect(document.getElementById('targetCity'));
    initializeConditionSelector();
    for (let index = 0; index < 3; index += 1) addComparableRow();
    renderSavedAnalyses();
    initializeReferenceSelectors();
});

function populateCitySelect(select, selectedValue = '') {
    select.replaceChildren();
    const emptyOption = document.createElement('option');
    emptyOption.value = '';
    emptyOption.textContent = 'Şehir seçin';
    select.appendChild(emptyOption);
    TURKISH_CITIES.forEach(city => {
        const option = document.createElement('option');
        option.value = city;
        option.textContent = city;
        select.appendChild(option);
    });
    select.value = TURKISH_CITIES.includes(selectedValue) ? selectedValue : '';
}

function initializeConditionSelector() {
    document.querySelectorAll('[data-condition-tool]').forEach(button => {
        button.addEventListener('click', () => {
            if (!selectedBodyPanel) {
                document.getElementById('selectedPanelName').textContent =
                    'Önce araçtan bir parça seçin';
                return;
            }
            activeConditionTool = button.dataset.conditionTool;
            document.querySelectorAll('[data-condition-tool]').forEach(item => {
                item.classList.toggle('active', item === button);
            });
            setPanelCondition(selectedBodyPanel, activeConditionTool);
        });
    });
    document.querySelectorAll('.car-panel').forEach(panel => {
        const applySelection = () => selectBodyPanel(panel);
        panel.addEventListener('click', applySelection);
        panel.addEventListener('keydown', event => {
            if (event.key === 'Enter' || event.key === ' ') {
                event.preventDefault();
                applySelection();
            }
        });
    });
    document.querySelectorAll('input[name="targetHeavyDamage"]').forEach(input => {
        input.addEventListener('change', () => updateConditionSummary());
    });
    document.querySelectorAll('input[name="targetTramerRecord"]').forEach(input => {
        input.addEventListener('change', () => {
            syncTramerControls();
            updateConditionSummary();
        });
    });
    document.getElementById('targetTramerAmount').addEventListener('input', updateConditionSummary);
    document.getElementById('targetPrice').addEventListener('input', updateConditionSummary);
    document.getElementById('resetConditionButton').addEventListener('click', resetBodyCondition);
    syncTramerControls();
    updateConditionSummary();
}

function selectBodyPanel(panel) {
    selectedBodyPanel = panel;
    document.querySelectorAll('.car-panel').forEach(item => {
        item.classList.toggle('selected', item === panel);
    });
    const state = panel.dataset.state || 'original';
    activeConditionTool = state;
    document.querySelectorAll('[data-condition-tool]').forEach(item => {
        item.classList.toggle('active', item.dataset.conditionTool === state);
    });
    document.getElementById('selectedPanelName').textContent =
        `${panel.dataset.panelLabel} · ${BODY_STATE_LABELS[state]}`;
}

function setPanelCondition(panel, state) {
    panel.dataset.state = state;
    const label = panel.dataset.panelLabel;
    panel.setAttribute('aria-label', `${label}: ${BODY_STATE_LABELS[state]}`);
    document.getElementById('selectedPanelName').textContent =
        `${label} · ${BODY_STATE_LABELS[state]}`;
    updateConditionSummary();
}

function resetBodyCondition() {
    document.querySelectorAll('.car-panel').forEach(panel => {
        panel.dataset.state = 'original';
        panel.setAttribute('aria-label', `${panel.dataset.panelLabel}: Orijinal`);
    });
    selectedBodyPanel = null;
    activeConditionTool = null;
    document.querySelectorAll('.car-panel').forEach(panel => panel.classList.remove('selected'));
    document.querySelectorAll('[data-condition-tool]').forEach(item => item.classList.remove('active'));
    document.getElementById('selectedPanelName').textContent = 'Tüm parçalar orijinal';
    updateConditionSummary();
}

function readBodyCondition() {
    return Object.fromEntries(
        [...document.querySelectorAll('.car-panel')]
            .map(panel => [panel.dataset.panel, panel.dataset.state || 'original'])
    );
}

function hasHeavyDamage() {
    return document.querySelector('input[name="targetHeavyDamage"]:checked')?.value === 'true';
}

function hasTramerRecord() {
    return document.querySelector('input[name="targetTramerRecord"]:checked')?.value === 'true';
}

function readTramerAmount() {
    if (!hasTramerRecord()) return null;
    const value = Number(document.getElementById('targetTramerAmount').value);
    return Number.isInteger(value) && value > 0 ? value : null;
}

function syncTramerControls() {
    const hasRecord = hasTramerRecord();
    const field = document.getElementById('tramerAmountField');
    field.hidden = !hasRecord;
    if (!hasRecord) document.getElementById('targetTramerAmount').value = '';
}

function conditionPenalty(bodyCondition, heavyDamage) {
    const panelPenalty = Object.entries(bodyCondition).reduce((total, [panel, state]) => (
        total + (BODY_PANEL_WEIGHTS[panel] || 0) * (BODY_STATE_PENALTIES[state] || 0)
    ), 0);
    return Math.min(0.25, panelPenalty + (heavyDamage ? 0.12 : 0));
}

function tramerPenaltyPreview(bodyCondition, heavyDamage) {
    if (!hasTramerRecord() || heavyDamage) return 0;
    const amount = readTramerAmount();
    const referenceValue = Number(document.getElementById('targetPrice').value);
    const rawPenalty = amount && referenceValue > 0
        ? Math.min(0.05, 0.005 + amount / referenceValue * 0.20)
        : 0.01;
    const panelPenalty = conditionPenalty(bodyCondition, false);
    const overlapCredit = Math.min(rawPenalty * 0.75, panelPenalty * 0.50);
    return Math.max(0, rawPenalty - overlapCredit);
}

function updateConditionSummary() {
    const conditions = readBodyCondition();
    const counts = Object.values(conditions).reduce((result, state) => {
        result[state] = (result[state] || 0) + 1;
        return result;
    }, {});
    document.getElementById('localPaintedCount').textContent = counts.local_painted || 0;
    document.getElementById('paintedCount').textContent = counts.painted || 0;
    document.getElementById('replacedCount').textContent = counts.replaced || 0;
    const heavyDamage = hasHeavyDamage();
    const tramerRecord = hasTramerRecord();
    const tramerAmount = readTramerAmount();
    const tramerPenalty = tramerPenaltyPreview(conditions, heavyDamage);
    const penalty = Math.min(
        0.30,
        conditionPenalty(conditions, heavyDamage) + tramerPenalty,
    ) * 100;
    document.getElementById('conditionImpactPreview').textContent =
        penalty > 0 ? 'Kondisyon etkisi var' : 'Yok';
    const tramerSummary = document.getElementById('tramerSummary');
    tramerSummary.classList.toggle('has-record', tramerRecord);
    document.getElementById('tramerSummaryValue').textContent = tramerRecord
        ? tramerAmount ? formatPrice(tramerAmount) : 'Var · tutar bilinmiyor'
        : 'Yok';
    document.getElementById('tramerSummaryNote').textContent = !tramerRecord
        ? 'Fiyat etkisi uygulanmaz.'
        : heavyDamage
            ? 'Ayrıca düşülmez; ağır hasar etkisine dahil edilir.'
            : 'Tramer etkisi uygulanır.';
}

function normalizeCatalogValue(value) {
    return String(value ?? '')
        .replaceAll('ı', 'i')
        .replaceAll('İ', 'I')
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, '')
        .toLocaleLowerCase('tr-TR')
        .trim()
        .replace(/\s+/g, ' ');
}

function exactCatalogValue(value, options) {
    const normalized = normalizeCatalogValue(value);
    return options.find(option => normalizeCatalogValue(option) === normalized) ?? null;
}

function renderComboOptions(id, values, query = null) {
    const menu = document.getElementById(id);
    const input = document.getElementById(comboInputIds[id]);
    if (!menu || !input) return;

    const normalizedValues = [...new Set(values.map(value => String(value)))];
    comboValues.set(id, normalizedValues);
    const search = query === null ? '' : normalizeCatalogValue(query);
    const filtered = search
        ? normalizedValues
            .filter(value => normalizeCatalogValue(value).includes(search))
            .sort((left, right) => {
                const leftStarts = normalizeCatalogValue(left).startsWith(search) ? 0 : 1;
                const rightStarts = normalizeCatalogValue(right).startsWith(search) ? 0 : 1;
                return leftStarts - rightStarts || left.localeCompare(right, 'tr');
            })
        : normalizedValues;
    const visibleValues = filtered.slice(0, 120);
    const selectedValue = exactCatalogValue(input.value, normalizedValues);

    menu.replaceChildren();
    if (!visibleValues.length) {
        const empty = document.createElement('span');
        empty.className = 'combo-empty';
        empty.textContent = normalizedValues.length
            ? 'Aramanızla eşleşen bir seçenek bulunamadı.'
            : comboEmptyMessages[id];
        menu.appendChild(empty);
        activeComboIndex = -1;
        input.removeAttribute('aria-activedescendant');
        return;
    }

    visibleValues.forEach((value, index) => {
        const option = document.createElement('button');
        option.type = 'button';
        option.id = `${id}-option-${index}`;
        option.className = 'combo-option';
        option.setAttribute('role', 'option');
        option.dataset.value = value;
        option.textContent = value;
        const isSelected = selectedValue === value;
        option.setAttribute('aria-selected', String(isSelected));
        option.classList.toggle('selected', isSelected);
        option.addEventListener('pointerdown', event => event.preventDefault());
        option.addEventListener('click', () => selectComboOption(id, value));
        menu.appendChild(option);
    });

    if (filtered.length > visibleValues.length) {
        const hint = document.createElement('span');
        hint.className = 'combo-empty';
        hint.textContent = 'Daha fazla sonuç için aramanızı daraltın.';
        menu.appendChild(hint);
    }
}

function renderCatalogOptions(options) {
    catalogOptions = options;
    renderComboOptions('brandOptions', options.brands || []);
    renderComboOptions('seriesOptions', options.series || []);
    renderComboOptions('variantOptions', options.variants || []);
    renderComboOptions('packageOptions', options.packages || []);
    renderComboOptions('yearOptions', options.years || []);
    renderComboOptions('fuelOptions', options.fuel_types || []);
    renderComboOptions('transmissionOptions', options.transmissions || []);
}

function openCombo(menuId, showAll = false) {
    if (openComboId && openComboId !== menuId) closeCombo(openComboId);
    const menu = document.getElementById(menuId);
    const input = document.getElementById(comboInputIds[menuId]);
    if (!menu || !input) return;
    const values = comboValues.get(menuId) || [];
    const exactValue = exactCatalogValue(input.value, values);
    renderComboOptions(menuId, values, showAll || exactValue ? '' : input.value);
    menu.classList.add('visible');
    input.closest('.catalog-field')?.classList.add('combo-open');
    input.setAttribute('aria-expanded', 'true');
    openComboId = menuId;
    activeComboIndex = -1;
}

function closeCombo(menuId = openComboId) {
    if (!menuId) return;
    const menu = document.getElementById(menuId);
    const input = document.getElementById(comboInputIds[menuId]);
    menu?.classList.remove('visible');
    input?.closest('.catalog-field')?.classList.remove('combo-open');
    input?.setAttribute('aria-expanded', 'false');
    input?.removeAttribute('aria-activedescendant');
    if (openComboId === menuId) openComboId = null;
    activeComboIndex = -1;
}

function selectComboOption(menuId, value) {
    const input = document.getElementById(comboInputIds[menuId]);
    input.value = value;
    input.dispatchEvent(new Event('change', { bubbles: true }));
    closeCombo(menuId);
    input.focus();
}

function moveComboSelection(menuId, direction) {
    const menu = document.getElementById(menuId);
    const input = document.getElementById(comboInputIds[menuId]);
    const options = [...menu.querySelectorAll('.combo-option')];
    if (!options.length) return;
    options.forEach(option => option.classList.remove('active'));
    activeComboIndex = activeComboIndex < 0
        ? (direction > 0 ? 0 : options.length - 1)
        : (activeComboIndex + direction + options.length) % options.length;
    const activeOption = options[activeComboIndex];
    activeOption.classList.add('active');
    activeOption.scrollIntoView({ block: 'nearest' });
    input.setAttribute('aria-activedescendant', activeOption.id);
}

function initializeComboboxes() {
    Object.entries(comboInputIds).forEach(([menuId, inputId]) => {
        const input = document.getElementById(inputId);
        const trigger = document.querySelector(`[data-combo-trigger="${menuId}"]`);
        input.addEventListener('focus', () => openCombo(menuId));
        input.addEventListener('input', () => {
            renderComboOptions(menuId, comboValues.get(menuId) || [], input.value);
            if (openComboId !== menuId) openCombo(menuId);
        });
        input.addEventListener('keydown', event => {
            if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
                event.preventDefault();
                if (openComboId !== menuId) openCombo(menuId);
                moveComboSelection(menuId, event.key === 'ArrowDown' ? 1 : -1);
            } else if (event.key === 'Enter' && openComboId === menuId && activeComboIndex >= 0) {
                event.preventDefault();
                document.getElementById(menuId).querySelectorAll('.combo-option')[activeComboIndex]?.click();
            } else if (event.key === 'Escape') {
                event.preventDefault();
                closeCombo(menuId);
            } else if (event.key === 'Tab') {
                closeCombo(menuId);
            }
        });
        trigger.addEventListener('pointerdown', event => event.preventDefault());
        trigger.addEventListener('click', () => {
            if (openComboId === menuId) {
                closeCombo(menuId);
            } else {
                openCombo(menuId, true);
                input.focus();
            }
        });
    });

    document.addEventListener('pointerdown', event => {
        if (!event.target.closest('.catalog-field')) closeCombo();
    });
}

async function requestReferenceOptions(params = {}) {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
        if (value) query.set(key, value);
    });
    const suffix = query.size ? `?${query.toString()}` : '';
    const response = await fetch(`${API_BASE}/api/v1/reference-options${suffix}`);
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(apiErrorMessage(body, response.status));
    return body;
}

function clearTargetFields(ids) {
    ids.forEach(id => {
        document.getElementById(id).value = '';
    });
}

async function refreshCatalogScope() {
    const refreshId = ++catalogRefreshId;
    const brandInput = document.getElementById('targetBrand');
    const modelInput = document.getElementById('targetModel');
    const variantInput = document.getElementById('targetVariant');
    const packageInput = document.getElementById('targetPackage');
    const rootOptions = catalogOptions.brands.length
        ? catalogOptions
        : await requestReferenceOptions();
    const brand = exactCatalogValue(brandInput.value, rootOptions.brands || []);
    if (!brand) {
        if (refreshId === catalogRefreshId) {
            renderCatalogOptions({ ...rootOptions, series: [], variants: [], packages: [], years: [], fuel_types: [], transmissions: [] });
        }
        return;
    }

    const brandOptions = await requestReferenceOptions({ brand });
    if (refreshId !== catalogRefreshId) return;
    brandInput.value = brandOptions.selected_brand;
    const series = exactCatalogValue(modelInput.value, brandOptions.series || []);
    if (!series) {
        renderCatalogOptions(brandOptions);
        return;
    }

    const baseParams = { brand: brandOptions.selected_brand, series };
    const seriesOptions = await requestReferenceOptions(baseParams);
    if (refreshId !== catalogRefreshId) return;
    modelInput.value = seriesOptions.selected_series;
    const variant = exactCatalogValue(variantInput.value, seriesOptions.variants || []);
    if (!variant) {
        renderCatalogOptions(seriesOptions);
        return;
    }

    const variantParams = { ...baseParams, variant };
    const variantOptions = await requestReferenceOptions(variantParams);
    if (refreshId !== catalogRefreshId) return;
    variantInput.value = variantOptions.selected_variant;
    const packageValue = packageInput.value.trim();
    const selectedPackage = exactCatalogValue(packageValue, variantOptions.packages || []);
    if (packageValue && !selectedPackage) {
        renderCatalogOptions(variantOptions);
        return;
    }
    const year = document.getElementById('targetYear').value;
    const fuel = document.getElementById('targetFuel').value;
    const packageOptions = selectedPackage || year || fuel ? await requestReferenceOptions({
        ...variantParams,
        package: selectedPackage,
        year,
        fuel_type: fuel,
    }) : variantOptions;
    if (refreshId !== catalogRefreshId) return;
    packageInput.value = packageOptions.selected_package || '';
    renderCatalogOptions(packageOptions);
}

async function initializeReferenceSelectors() {
    try {
        renderCatalogOptions(await requestReferenceOptions());
        document.getElementById('targetBrand').addEventListener('change', () => {
            clearTargetFields(['targetModel', 'targetVariant', 'targetPackage', 'targetYear', 'targetFuel', 'targetTransmission']);
            refreshCatalogScope().catch(error => showError(error.message));
        });
        document.getElementById('targetModel').addEventListener('change', () => {
            clearTargetFields(['targetVariant', 'targetPackage', 'targetYear', 'targetFuel', 'targetTransmission']);
            refreshCatalogScope().catch(error => showError(error.message));
        });
        document.getElementById('targetVariant').addEventListener('change', () => {
            clearTargetFields(['targetPackage', 'targetYear', 'targetFuel', 'targetTransmission']);
            refreshCatalogScope().catch(error => showError(error.message));
        });
        document.getElementById('targetYear').addEventListener('change', () => {
            clearTargetFields(['targetFuel', 'targetTransmission']);
            refreshCatalogScope().catch(error => showError(error.message));
        });
        document.getElementById('targetFuel').addEventListener('change', () => {
            clearTargetFields(['targetTransmission']);
            refreshCatalogScope().catch(error => showError(error.message));
        });
        document.getElementById('targetPackage').addEventListener('change', () => {
            clearTargetFields(['targetYear', 'targetFuel', 'targetTransmission']);
            refreshCatalogScope().catch(error => showError(error.message));
        });
    } catch (error) {
        showError(`Araç seçenekleri yüklenemedi: ${error.message}`);
    }
}

function getVisitorId() {
    let visitorId = localStorage.getItem(VISITOR_KEY);
    if (!visitorId) {
        visitorId = self.crypto?.randomUUID?.() ||
            `visitor_${Date.now()}_${Math.random().toString(36).slice(2)}`;
        localStorage.setItem(VISITOR_KEY, visitorId);
    }
    return visitorId;
}

function addComparableRow(data = {}) {
    const tbody = document.getElementById('comparableRows');
    const row = document.createElement('tr');
    row.innerHTML = `
        <td data-label="Araç / ilan"><input class="comp-title" maxlength="250" placeholder="Örn. Corolla Dream"></td>
        <td data-label="Fiyat"><input class="comp-price" type="number" min="1" max="100000000" placeholder="2.819.000"></td>
        <td data-label="Yıl"><input class="comp-year" type="number" min="1950" max="2100" placeholder="2021"></td>
        <td data-label="Kilometre"><input class="comp-km" type="number" min="0" max="2000000" placeholder="52.000"></td>
        <td data-label="Şehir"><select class="comp-city" aria-label="Emsal şehri"></select></td>
        <td data-label="Ağır hasarlı?">
            <select class="comp-heavy">
                <option value="false">Hayır</option>
                <option value="true">Evet</option>
            </select>
        </td>
        <td data-label="Bağlantı"><input class="comp-url" type="url" maxlength="2048" placeholder="İsteğe bağlı"></td>
        <td><button class="row-remove" type="button" aria-label="Bu emsali sil" title="Emsali sil">×</button></td>
    `;
    row.querySelector('.comp-title').value = data.title || '';
    row.querySelector('.comp-price').value = data.price || '';
    row.querySelector('.comp-year').value = data.year || '';
    row.querySelector('.comp-km').value = data.km ?? '';
    populateCitySelect(row.querySelector('.comp-city'), data.city || '');
    row.querySelector('.comp-heavy').value = String(data.heavy_damage ?? data.damage_level >= 4);
    row.querySelector('.comp-url').value = data.reference_url || data.url || '';
    row.querySelector('.row-remove').addEventListener('click', () => {
        row.remove();
        updateComparableCount();
    });
    row.querySelectorAll('input, select').forEach(element => {
        element.addEventListener('input', updateComparableCount);
    });
    tbody.appendChild(row);
    updateComparableCount();
}

function updateComparableCount() {
    const validRows = [...document.querySelectorAll('#comparableRows tr')]
        .filter(row => (
            row.querySelector('.comp-price').value
            && row.querySelector('.comp-year').value
            && row.querySelector('.comp-km').value
        ));
    document.getElementById('comparableCount').textContent = validRows.length ? 'Emsal hazır' : 'Emsal bekleniyor';
}

function readComparableRows() {
    const comparables = [];
    for (const [index, row] of [...document.querySelectorAll('#comparableRows tr')].entries()) {
        const title = row.querySelector('.comp-title').value.trim();
        const price = row.querySelector('.comp-price').value;
        const year = row.querySelector('.comp-year').value;
        const km = row.querySelector('.comp-km').value;
        const city = row.querySelector('.comp-city').value.trim();
        const referenceUrl = row.querySelector('.comp-url').value.trim();
        const hasAnyValue = title || price || year || km || city || referenceUrl;
        if (!hasAnyValue) continue;
        if (!price || !year || !km) {
            throw new Error(`${index + 1}. emsal satırında fiyat, yıl ve kilometre zorunludur.`);
        }
        comparables.push({
            title: title || null,
            price: Number(price),
            year: Number(year),
            km: Number(km),
            city: city || null,
            heavy_damage: row.querySelector('.comp-heavy').value === 'true',
            damage_level: 0,
            reference_url: referenceUrl || null,
        });
    }
    return comparables;
}

function readTargetVehicle() {
    const optionalValue = id => document.getElementById(id).value.trim() || null;
    return {
        brand: document.getElementById('targetBrand').value.trim(),
        model: document.getElementById('targetModel').value.trim(),
        variant: optionalValue('targetVariant'),
        package: optionalValue('targetPackage'),
        year: Number(document.getElementById('targetYear').value),
        km: Number(document.getElementById('targetKm').value),
        price: Number(document.getElementById('targetPrice').value),
        city: optionalValue('targetCity'),
        fuel_type: document.getElementById('targetFuel').value || null,
        transmission: document.getElementById('targetTransmission').value || null,
        heavy_damage: hasHeavyDamage(),
        tramer_record: hasTramerRecord(),
        tramer_amount: readTramerAmount(),
        body_condition: readBodyCondition(),
        damage_level: 0,
        reference_url: optionalValue('targetReferenceUrl'),
    };
}

function validateTarget(target) {
    const form = document.getElementById('manualAnalysisForm');
    if (!form.reportValidity()) {
        throw new Error('Kırmızıyla işaretlenen zorunlu veya geçersiz alanları düzeltin.');
    }
    if (!target.brand || !target.model || !target.variant) {
        throw new Error('Hedef aracın marka, seri, motor/model, yıl, kilometre ve fiyat alanlarını doldurun.');
    }
    if (!Number.isInteger(target.year) || target.year < 1950 || target.year > 2100) {
        throw new Error('Yıl 1950 ile 2100 arasında olmalıdır.');
    }
    if (!Number.isInteger(target.km) || target.km < 0 || target.km > 2000000) {
        throw new Error('Kilometre 0 ile 2.000.000 arasında olmalıdır.');
    }
    if (!Number.isInteger(target.price) || target.price <= 0 || target.price > 100000000) {
        throw new Error('İstenen fiyat 1 ile 100.000.000 TL arasında olmalıdır.');
    }
}

async function validateCatalogTarget(target) {
    const options = await requestReferenceOptions({
        brand: target.brand,
        series: target.model,
        variant: target.variant,
        package: target.package,
        year: target.year,
        fuel_type: target.fuel_type,
    });
    if (!options.years.includes(target.year)) {
        throw new Error(`Yıl: ${target.year} seçilen araç için katalog seçeneklerinde yok.`);
    }
    const fuel = target.fuel_type
        ? exactCatalogValue(target.fuel_type, options.fuel_types)
        : null;
    if (target.fuel_type && !fuel) {
        throw new Error(`Yakıt: “${target.fuel_type}” katalog seçeneklerinde yok.`);
    }
    const transmission = target.transmission
        ? exactCatalogValue(target.transmission, options.transmissions)
        : null;
    if (target.transmission && !transmission) {
        throw new Error(`Vites: “${target.transmission}” katalog seçeneklerinde yok.`);
    }

    const canonicalTarget = {
        ...target,
        brand: options.selected_brand,
        model: options.selected_series,
        variant: options.selected_variant,
        package: options.selected_package,
        fuel_type: fuel,
        transmission,
    };
    document.getElementById('targetBrand').value = canonicalTarget.brand;
    document.getElementById('targetModel').value = canonicalTarget.model;
    document.getElementById('targetVariant').value = canonicalTarget.variant || '';
    document.getElementById('targetPackage').value = canonicalTarget.package || '';
    document.getElementById('targetFuel').value = canonicalTarget.fuel_type || '';
    document.getElementById('targetTransmission').value = canonicalTarget.transmission || '';
    renderCatalogOptions(options);
    return canonicalTarget;
}

async function analyzeManual(event) {
    event.preventDefault();
    const button = document.getElementById('analyzeBtn');
    hideError();

    try {
        let target = readTargetVehicle();
        const comparables = readComparableRows();
        validateTarget(target);
        if (comparables.length > 0 && comparables.length < 3) {
            throw new Error('Manuel emsal kullanacaksanız en az üç eksiksiz emsal ekleyin veya satırları boş bırakın.');
        }
        target = await validateCatalogTarget(target);

        button.disabled = true;
        const useManualComparables = comparables.length >= 3;
        button.innerHTML = '<span class="spinner"></span>Fiyat ve alternatifler hesaplanıyor…';
        const endpoint = useManualComparables ? 'manual-analysis' : 'reference-analysis';
        const payload = useManualComparables ? { target, comparables } : { target };
        const response = await fetch(`${API_BASE}/api/v1/${endpoint}`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-Visitor-ID': getVisitorId(),
            },
            body: JSON.stringify(payload),
        });
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(apiErrorMessage(body, response.status));
        renderResults(body);
    } catch (error) {
        showError(error.message || 'Analiz sırasında bir hata oluştu.');
    } finally {
        button.disabled = false;
        button.innerHTML = '<span>Emsallerle analiz et</span><i aria-hidden="true">→</i>';
    }
}

async function analyzeReference() {
    const button = document.getElementById('referenceAnalyzeBtn');
    hideError();
    try {
        let target = readTargetVehicle();
        validateTarget(target);
        target = await validateCatalogTarget(target);
        button.disabled = true;
        button.innerHTML = '<span class="spinner"></span>Yerel veri aranıyor…';
        const response = await fetch(`${API_BASE}/api/v1/reference-analysis`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-Visitor-ID': getVisitorId(),
            },
            body: JSON.stringify({ target }),
        });
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(apiErrorMessage(body, response.status));
        renderResults(body);
    } catch (error) {
        showError(error.message || 'Çevrimdışı analiz sırasında bir hata oluştu.');
    } finally {
        button.disabled = false;
        button.innerHTML = '<span>Fiyat analizini başlat</span><i aria-hidden="true">→</i>';
    }
}

function apiErrorMessage(body, status) {
    if (typeof body.detail === 'string') return body.detail;
    if (Array.isArray(body.detail)) {
        const fieldLabels = {
            brand: 'Marka', model: 'Seri', variant: 'Motor / model', package: 'Paket', year: 'Yıl', km: 'Kilometre',
            price: 'İstenen fiyat', city: 'Şehir', fuel_type: 'Yakıt', transmission: 'Vites',
            heavy_damage: 'Ağır hasar kaydı', tramer_record: 'Tramer kaydı',
            tramer_amount: 'Tramer tutarı', body_condition: 'Kaporta durumu',
            damage_level: 'Hasar durumu', reference_url: 'Referans linki', comparables: 'Emsaller',
        };
        const typeMessages = {
            missing: 'zorunludur', greater_than: 'sıfırdan büyük olmalıdır',
            greater_than_equal: 'minimum değerin altında', less_than_equal: 'maksimum değeri aşıyor',
            string_too_long: 'çok uzun', string_too_short: 'çok kısa',
            url_parsing: 'geçerli bir bağlantı değil', int_parsing: 'tam sayı olmalıdır',
        };
        return body.detail.map(item => {
            const location = Array.isArray(item.loc) ? item.loc : [];
            const field = [...location].reverse().find(part => typeof part === 'string' && part !== 'body');
            const label = fieldLabels[field] || field || 'Gönderilen alan';
            let message = typeMessages[item.type];
            if (!message && item.type === 'value_error') {
                message = String(item.msg || '').replace(/^Value error,\s*/i, '');
            }
            return `${label}: ${message || item.msg || 'geçersiz değer'}`;
        }).join(' · ');
    }
    return `Sunucu hatası (${status})`;
}

function fillDemoData() {
    const target = {
        targetBrand: 'BMW', targetModel: '3 Serisi', targetVariant: '320i', targetPackage: 'Sport Line',
        targetYear: 2021, targetKm: 45000, targetPrice: 3200000, targetCity: 'İstanbul',
    };
    Object.entries(target).forEach(([id, value]) => {
        document.getElementById(id).value = value;
    });
    document.getElementById('targetFuel').value = 'Benzin';
    document.getElementById('targetTransmission').value = 'Otomatik';
    document.querySelector('input[name="targetHeavyDamage"][value="false"]').checked = true;
    document.querySelector('input[name="targetTramerRecord"][value="false"]').checked = true;
    syncTramerControls();
    resetBodyCondition();
    const samples = [
        { title: 'BMW 320i Emsal 1', price: 2819000, year: 2021, km: 76500, city: 'İstanbul' },
        { title: 'BMW 320i Emsal 2', price: 2679900, year: 2021, km: 65000, city: 'İstanbul' },
        { title: 'BMW 320i Emsal 3', price: 3058000, year: 2022, km: 88000, city: 'İstanbul' },
        { title: 'BMW 320i Emsal 4', price: 3249000, year: 2023, km: 50000, city: 'İstanbul' },
        { title: 'BMW 320i Emsal 5', price: 2870000, year: 2021, km: 30000, city: 'İstanbul' },
    ];
    document.getElementById('comparableRows').innerHTML = '';
    samples.forEach(addComparableRow);
    document.getElementById('comparablesPanel').open = true;
    hideError();
    refreshCatalogScope().catch(error => showError(error.message));
}

function parseCsvLine(line, delimiter) {
    const fields = [];
    let value = '';
    let quoted = false;
    for (let index = 0; index < line.length; index += 1) {
        const char = line[index];
        if (char === '"') {
            if (quoted && line[index + 1] === '"') {
                value += '"';
                index += 1;
            } else {
                quoted = !quoted;
            }
        } else if (char === delimiter && !quoted) {
            fields.push(value.trim());
            value = '';
        } else {
            value += char;
        }
    }
    fields.push(value.trim());
    return fields;
}

function normalizeCsvHeader(value) {
    return value.toLocaleLowerCase('tr-TR').replace(/[\s_-]+/g, '');
}

async function importComparableCsv(input) {
    const file = input.files?.[0];
    if (!file) return;
    try {
        const text = (await file.text()).replace(/^\uFEFF/, '');
        const lines = text.split(/\r?\n/).filter(line => line.trim());
        if (lines.length < 2) throw new Error('CSV dosyasında başlık ve en az bir veri satırı olmalıdır.');
        const delimiter = (lines[0].match(/;/g) || []).length > (lines[0].match(/,/g) || []).length ? ';' : ',';
        const headers = parseCsvLine(lines[0], delimiter).map(normalizeCsvHeader);
        const aliases = {
            title: ['title', 'başlık', 'baslik'], price: ['price', 'fiyat'], year: ['year', 'yıl', 'yil'],
            km: ['km', 'kilometre'], city: ['city', 'şehir', 'sehir'],
            heavy_damage: ['heavydamage', 'agirhasar', 'ağırhasar', 'agirhasarli', 'ağırhasarlı'],
            reference_url: ['referenceurl', 'url', 'link', 'referanslinki'],
        };
        const columnIndex = key => headers.findIndex(header => aliases[key].includes(header));
        if (columnIndex('price') < 0 || columnIndex('year') < 0 || columnIndex('km') < 0) {
            throw new Error('CSV içinde fiyat/price, yıl/year ve km/kilometre sütunları bulunmalıdır.');
        }
        const rows = lines.slice(1).map(line => {
            const cells = parseCsvLine(line, delimiter);
            const cell = key => cells[columnIndex(key)] || '';
            const kmValue = cell('km').replace(/[^0-9]/g, '');
            return {
                title: cell('title'), price: Number(cell('price').replace(/[^0-9]/g, '')),
                year: Number(cell('year').replace(/[^0-9]/g, '')),
                km: kmValue ? Number(kmValue) : null,
                city: cell('city'),
                heavy_damage: ['1', 'true', 'evet', 'yes'].includes(normalizeCatalogValue(cell('heavy_damage'))),
                reference_url: cell('reference_url'),
            };
        }).filter(row => row.price && row.year && row.km !== null);
        if (!rows.length) throw new Error('CSV içinde kullanılabilir emsal bulunamadı.');
        document.getElementById('comparableRows').innerHTML = '';
        rows.slice(0, 50).forEach(addComparableRow);
        document.getElementById('comparablesPanel').open = true;
        hideError();
    } catch (error) {
        showError(error.message);
    } finally {
        input.value = '';
    }
}

function downloadCsvTemplate() {
    const csv = 'title,price,year,km,city,heavy_damage,reference_url\nBMW 320i Emsal,2819000,2021,76500,İstanbul,hayır,\n';
    const blobUrl = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
    const link = document.createElement('a');
    link.href = blobUrl;
    link.download = 'kazikmi-emsal-sablonu.csv';
    link.click();
    URL.revokeObjectURL(blobUrl);
}

function renderResults(data) {
    currentAnalysis = data;
    const listing = data.listing || {};
    renderListingDetails(listing);
    renderVerdict(listing, data.valuation || {});
    renderMarketSummary(data.market_context || {}, data.valuation || {});
    renderDamage(listing, data.valuation || {});
    renderAlternatives(data.same_vehicle_alternatives || []);
    renderMarketRecommendations(data.cross_vehicle_alternatives || []);
    const isOfflineReference = data.valuation?.method === 'offline_reference_median';
    document.getElementById('valuationMethodSubtitle').textContent = isOfflineReference
        ? 'İlan medyanı'
        : 'Kendi seçtiğiniz emsallerin medyanı';
    document.getElementById('actionStatus').textContent = '';
    const section = document.getElementById('resultsSection');
    section.classList.add('visible');
    setTimeout(() => section.scrollIntoView({ behavior: 'smooth', block: 'start' }), 100);
}

function renderListingDetails(listing) {
    document.getElementById('listingTitle').textContent = listing.raw_title || '—';
    document.getElementById('listingSubtitle').textContent =
        `${listing.brand || ''} ${listing.model || ''}`.trim() || 'Araç Detayları';
    const fields = [
        ['İstenen fiyat', formatPrice(listing.price)], ['Yıl', listing.year || '—'],
        ['Kilometre', listing.km !== null ? `${formatNumber(listing.km)} km` : '—'],
        ['Yakıt', listing.fuel_type || '—'], ['Vites', listing.transmission || '—'],
        ['Şehir', listing.city || '—'],
        ['Ağır hasar kaydı', listing.heavy_damage ? 'Evet' : 'Hayır'],
        ['Tramer kaydı', listing.tramer_record
            ? listing.tramer_amount ? formatPrice(listing.tramer_amount) : 'Var · tutar bilinmiyor'
            : 'Yok'],
        ['Veri yöntemi', listing.seller_type || 'Manuel giriş'],
    ];
    document.getElementById('listingDetails').innerHTML = fields.map(([label, value]) => `
        <div class="detail-row"><span class="detail-label">${escapeHtml(label)}</span><span class="detail-value">${escapeHtml(value)}</span></div>
    `).join('');
}

function renderVerdict(listing, valuation) {
    const verdictMap = {
        suspicious_low: { label: 'ŞÜPHELİ FİYAT', cls: 'suspicious-low', color: 'var(--red)', pct: 8 },
        underpriced: { label: 'İYİ FİYAT', cls: 'underpriced', color: 'var(--green)', pct: 85 },
        fair: { label: 'ADİL FİYAT', cls: 'fair', color: 'var(--yellow)', pct: 55 },
        overpriced: { label: 'PAHALI', cls: 'overpriced', color: 'var(--red)', pct: 25 },
    };
    const verdict = verdictMap[valuation.verdict] || verdictMap.fair;
    document.getElementById('verdictPrice').textContent = formatPrice(listing.price);
    document.getElementById('verdictBadge').innerHTML = `<span class="verdict-badge ${verdict.cls}">${verdict.label}</span>`;
    const gauge = document.getElementById('verdictGauge');
    gauge.style.width = `${verdict.pct}%`;
    gauge.style.background = verdict.color;
    const deviation = Number(valuation.deviation_pct || 0);
    const explanationItems = (valuation.explanation_tr || []).map(escapeHtml).map(text => `<li>${text}</li>`).join('');
    document.getElementById('verdictConfidence').innerHTML = `
        Km ve kondisyona göre adil değer: <strong>${formatPrice(valuation.predicted_price)}</strong>
        &nbsp;|&nbsp; Sapma: <strong>${deviation > 0 ? '+' : ''}${deviation.toFixed(1)}%</strong>
        <ul class="explanation-list">${explanationItems}</ul>
    `;
    const riskAlert = document.getElementById('priceRiskAlert');
    const riskFlags = valuation.risk_flags || [];
    if (riskFlags.length) {
        const heading = valuation.risk_level === 'high'
            ? 'İşlem yapmadan önce ilanı ayrıntılı inceleyin'
            : 'Satın almadan önce doğrulayın';
        riskAlert.innerHTML = `
            <strong>${escapeHtml(heading)}</strong>
            <ul>${riskFlags.map(flag => `<li>${escapeHtml(flag)}</li>`).join('')}</ul>`;
        riskAlert.hidden = false;
    } else {
        riskAlert.replaceChildren();
        riskAlert.hidden = true;
    }
}

function renderMarketSummary(context, valuation) {
    document.getElementById('peerCount').textContent = context.peer_count ? 'Çevrimdışı medyan' : '—';
    document.getElementById('marketMedian').textContent = formatPrice(context.model_median_price);
    const range = context.segment_price_range;
    document.getElementById('marketRange').textContent =
        Array.isArray(range) ? `${formatPrice(range[0])} – ${formatPrice(range[1])}` : '—';
    document.getElementById('marketSegment').textContent = context.segment_label || 'Eşleşme yok';
    document.getElementById('segmentMedian').textContent = context.segment_median_price
        ? formatPrice(context.segment_median_price)
        : '—';
    const kmAdjustment = Number(valuation.km_adjustment_pct_per_10k || 0);
    document.getElementById('kmAdjustment').textContent = kmAdjustment < 0
        ? 'Kilometre düzeltmesi uygulandı'
        : 'Güvenilir eğri oluşmadı';
    const conf = valuation.confidence || 0;
    const trustLabel = conf > 0.75 ? 'Yüksek' : conf > 0.4 ? 'Orta' : 'Düşük';
    document.getElementById('trustScore').textContent = trustLabel;
}

function renderDamage(listing, valuation = {}) {
    const conditions = listing.body_condition || {};
    const counts = Object.values(conditions).reduce((result, state) => {
        result[state] = (result[state] || 0) + 1;
        return result;
    }, {});
    document.getElementById('damageMeter').innerHTML = `
        <div class="result-condition-chip local"><i></i><span>Lokal boyalı</span><b>${counts.local_painted || 0}</b></div>
        <div class="result-condition-chip painted"><i></i><span>Boyalı</span><b>${counts.painted || 0}</b></div>
        <div class="result-condition-chip replaced"><i></i><span>Değişen</span><b>${counts.replaced || 0}</b></div>`;
    const label = document.getElementById('damageLabel');
    const tramerText = listing.tramer_record
        ? listing.tramer_amount ? formatPrice(listing.tramer_amount) : 'Var · tutar bilinmiyor'
        : 'Yok';
    label.textContent = `Ağır hasar: ${listing.heavy_damage ? 'Evet' : 'Hayır'} · Tramer: ${tramerText}`;
    label.style.color = listing.heavy_damage || listing.tramer_record ? 'var(--red)' : 'var(--green)';
    const impact = document.getElementById('damagePriceImpact');
    const adjustment = Number(valuation.damage_adjustment_pct || 0);
    if (adjustment < 0 && valuation.undamaged_predicted_price) {
        const tramerAdjustment = Number(valuation.tramer_adjustment_pct || 0);
        const tramerDetail = tramerAdjustment < 0
            ? ' Ek Tramer düzeltmesi uygulanmıştır.'
            : listing.tramer_record && listing.heavy_damage
                ? ' Tramer tutarı ağır hasar etkisiyle ikinci kez düşülmedi.'
                : '';
        impact.textContent = `Orijinal kaportalı, ağır hasar ve Tramer kayıtsız eşdeğer ${formatPrice(valuation.undamaged_predicted_price)}. Kondisyon durumu fiyatı etkilemiştir.${tramerDetail}`;
    } else {
        impact.textContent = 'Kaporta, ağır hasar veya Tramer kaynaklı fiyat indirimi uygulanmadı.';
    }
}

function renderAlternatives(alternatives) {
    const container = document.getElementById('altList');
    if (!alternatives.length) {
        container.innerHTML = '<p class="empty-state">Kullanılabilir emsal yok.</p>';
        return;
    }
    const renderItem = item => {
        const url = safeReferenceUrl(item.url);
        const adjustedPrice = item.km_adjusted_price && item.km_adjusted_price !== item.price
            ? `<div class="alt-reason">Karşılaştırma için düzeltilmiş: ${formatPrice(item.km_adjusted_price)}</div>`
            : '';
        const meta = [
            item.year,
            item.km !== null ? `${formatNumber(item.km)} km` : null,
            item.city || null,
        ].filter(Boolean).join(' · ');
        const content = `
            <div class="alt-info">
                <div class="alt-title">${escapeHtml(item.title || 'Emsal araç')}</div>
                <div class="alt-meta">${escapeHtml(meta)}</div>
            </div>
            <div><div class="alt-price">${formatPrice(item.price)}</div>${adjustedPrice}<div class="alt-reason">${escapeHtml(item.why || '')}</div></div>`;
        return url
            ? `<a class="alt-item" href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">${content}</a>`
            : `<div class="alt-item">${content}</div>`;
    };
    const initiallyVisible = alternatives.slice(0, 5);
    const remaining = alternatives.slice(5);
    container.innerHTML = `
        <div class="peer-list">${initiallyVisible.map(renderItem).join('')}</div>
        ${remaining.length ? `
            <details class="more-peers">
                <summary><span>Daha fazla emsal göster</span><i aria-hidden="true"></i></summary>
                <div class="peer-list peer-list-more">${remaining.map(renderItem).join('')}</div>
            </details>` : ''}`;
}

function renderMarketRecommendations(alternatives) {
    const groups = {
        same_budget_better: document.getElementById('sameBudgetRecommendations'),
        cheaper_same_segment: document.getElementById('cheaperRecommendations'),
        upper_segment_upgrade: document.getElementById('upgradeRecommendations'),
    };
    const emptyMessages = {
        same_budget_better: 'Bu bütçede daha iyi verilere sahip uygun bir alternatif bulunamadı.',
        cheaper_same_segment: 'Aynı sınıfta daha düşük fiyatlı uygun bir alternatif bulunamadı.',
        upper_segment_upgrade: 'Ek bütçe aralığında uygun bir üst segment alternatif bulunamadı.',
    };

    Object.entries(groups).forEach(([type, container]) => {
        const items = alternatives.filter(item => item.recommendation_type === type);
        if (!items.length) {
            container.innerHTML = `<p class="empty-state">${escapeHtml(emptyMessages[type])}</p>`;
            return;
        }
        container.innerHTML = items.map(item => {
            const delta = Number(item.price_delta || 0);
            const deltaText = delta > 0
                ? `${formatPrice(delta)} ek bütçe`
                : delta < 0
                    ? `${formatPrice(Math.abs(delta))} daha ucuz`
                    : 'Aynı fiyat seviyesi';
            const deltaClass = delta > 0 ? 'positive' : '';
            return `
                <article class="recommendation-item">
                    <div class="alt-title">${escapeHtml(item.title || 'Alternatif araç')}</div>
                    <div class="alt-meta">${escapeHtml(`${item.segment_label || 'Segment'} · ${item.year} · ${formatNumber(item.km)} km · Kaynak güveni: ${item.source_confidence || '—'}`)}</div>
                    <div class="alt-price">${formatPrice(item.price)}</div>
                    <span class="recommendation-delta ${deltaClass}">${escapeHtml(deltaText)}</span>
                    <div class="alt-reason">${escapeHtml(item.why || '')}</div>
                </article>`;
        }).join('');
    });
}

function readSavedAnalyses() {
    try { return JSON.parse(localStorage.getItem(SAVED_KEY) || '[]'); }
    catch { return []; }
}

function saveCurrentAnalysis() {
    if (!currentAnalysis?.listing?.url) return;
    const saved = readSavedAnalyses().filter(item => item.listing?.url !== currentAnalysis.listing.url);
    saved.unshift({ ...currentAnalysis, saved_at: new Date().toISOString() });
    localStorage.setItem(SAVED_KEY, JSON.stringify(saved.slice(0, 20)));
    setActionStatus('Analiz bu tarayıcıya kaydedildi.');
    renderSavedAnalyses();
}

function removeSavedAnalysis(index) {
    const saved = readSavedAnalyses();
    saved.splice(index, 1);
    localStorage.setItem(SAVED_KEY, JSON.stringify(saved));
    renderSavedAnalyses();
}

function renderSavedAnalyses() {
    const container = document.getElementById('savedList');
    const saved = readSavedAnalyses();
    if (!saved.length) {
        container.innerHTML = '<p class="empty-state">Henüz kayıtlı analiz yok.</p>';
        return;
    }
    container.innerHTML = saved.map((item, index) => `
        <div class="saved-item">
            <input class="compare-check" type="checkbox" value="${index}" aria-label="Karşılaştırmaya ekle">
            <div><div class="saved-title">${escapeHtml(item.listing?.raw_title || 'Araç')}</div>
            <div class="saved-meta">${formatPrice(item.listing?.price)} · Emsal ${formatPrice(item.valuation?.predicted_price)} · ${escapeHtml(verdictLabel(item.valuation?.verdict))}</div></div>
            <button class="saved-remove" type="button" onclick="removeSavedAnalysis(${index})">Sil</button>
        </div>
    `).join('');
}

function compareSelected() {
    const indices = [...document.querySelectorAll('.compare-check:checked')].map(input => Number(input.value));
    const target = document.getElementById('comparisonTable');
    if (indices.length < 2 || indices.length > 3) {
        target.innerHTML = '<p class="empty-state">Karşılaştırmak için iki veya üç analiz seçin.</p>';
        return;
    }
    const selected = indices.map(index => readSavedAnalyses()[index]);
    const rows = [
        ['Araç', item => item.listing?.raw_title || '—'],
        ['İstenen fiyat', item => formatPrice(item.listing?.price)],
        ['Emsal medyanı', item => formatPrice(item.valuation?.predicted_price)],
        ['Sonuç', item => verdictLabel(item.valuation?.verdict)],
        ['Yıl', item => item.listing?.year || '—'],
        ['Kilometre', item => item.listing?.km !== null ? `${formatNumber(item.listing.km)} km` : '—'],
        ['Güven', item => `${Math.round((item.valuation?.confidence || 0) * 100)}%`],
    ];
    target.innerHTML = `<table class="comparison-table"><tbody>${rows.map(([label, getter]) =>
        `<tr><th>${escapeHtml(label)}</th>${selected.map(item => `<td>${escapeHtml(getter(item))}</td>`).join('')}</tr>`
    ).join('')}</tbody></table>`;
}

async function sendFeedback(useful) {
    if (!currentAnalysis?.listing?.url) return;
    try {
        const response = await fetch(`${API_BASE}/api/v1/feedback`, {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                visitor_id: getVisitorId(), analysis_id: currentAnalysis.analysis_id,
                listing_url: currentAnalysis.listing.url, useful,
            }),
        });
        if (!response.ok) throw new Error('Geri bildirim kaydedilemedi.');
        setActionStatus('Teşekkürler, geri bildiriminiz kaydedildi.');
    } catch (error) {
        setActionStatus(error.message, true);
    }
}

function setActionStatus(message, isError = false) {
    const status = document.getElementById('actionStatus');
    status.textContent = message;
    status.style.color = isError ? 'var(--red)' : 'var(--green)';
}

function verdictLabel(verdict) {
    return ({
        suspicious_low: 'Şüpheli fiyat', underpriced: 'İyi fiyat', fair: 'Adil fiyat', overpriced: 'Pahalı',
    })[verdict] || 'Veri yetersiz';
}

function showError(message) {
    document.getElementById('errorText').textContent = message;
    document.getElementById('errorCard').classList.add('visible');
}

function hideError() {
    document.getElementById('errorCard').classList.remove('visible');
}

function formatPrice(value) {
    if (!Number.isFinite(Number(value)) || Number(value) <= 0) return '—';
    return new Intl.NumberFormat('tr-TR', {
        style: 'currency', currency: 'TRY', maximumFractionDigits: 0,
    }).format(Number(value));
}

function formatNumber(value) {
    if (value === null || value === undefined || value === '') return '—';
    return new Intl.NumberFormat('tr-TR').format(Number(value));
}

function escapeHtml(value) {
    return String(value ?? '').replace(/[&<>'"]/g, character => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;',
    })[character]);
}

function safeReferenceUrl(value) {
    if (!value) return null;
    try {
        const url = new URL(value);
        if ((url.protocol === 'http:' || url.protocol === 'https:') && !url.username && !url.password) {
            return url.href;
        }
    } catch { /* invalid reference */ }
    return null;
}
