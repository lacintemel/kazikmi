import test from 'node:test'
import assert from 'node:assert/strict'
import {
  availableCategory,
  deltaLabel,
  initialRadar,
  radarPath,
  catalogPath,
  empty,
  example,
  money,
  normalize,
  percent,
  selectField,
  target,
  validation,
} from '../src/model.ts'

test('Üst seçim değişince yalnızca bağlı katalog değerleri sıfırlanır', () => {
  const changed = selectField(example, 'model', '5 Serisi')
  for (const k of ['variant', 'package', 'year', 'fuel_type', 'transmission'])
    assert.equal(changed[k], '')
  assert.equal(changed.brand, 'BMW')
  assert.equal(changed.km, example.km)
  assert.equal(selectField(example, 'package', example.package), example)
})
test('Seçim listeleri yalnızca üst alanları ve kodlanmış değerleri gönderir', () => {
  assert.equal(catalogPath(example, 'brand'), 'reference-options')
  assert.equal(catalogPath(example, 'variant'), 'reference-options?brand=BMW&series=3%20Serisi')
  assert.equal(
    catalogPath({ ...example, package: 'A+B & C' }, 'year'),
    'reference-options?brand=BMW&series=3%20Serisi&variant=320i&package=A%2BB%20%26%20C',
  )
})
test('Kilometre sıfır olabilir, fiyat ve Tramer tutarı pozitif olmalı', () => {
  assert.ok(validation(empty, 0))
  assert.equal(validation({ ...example, km: '0' }, 1), '')
  for (const change of [{ km: '' }, { km: '2000001' }, { price: '0' }, { price: '100000001' }])
    assert.ok(validation({ ...example, ...change }, 1))
  assert.ok(validation({ ...example, tramer_record: true, tramer_amount: '0' }, 2))
  assert.equal(validation({ ...example, tramer_record: true, tramer_amount: '' }, 2), '')
})
test('Tramer kapatılınca tutar sunucuya gitmez, panel durumu korunur', () => {
  const car = { ...example, body_condition: { hood: 'painted' }, tramer_amount: '10000' }
  const data = target(car)
  assert.equal(data.tramer_amount, null)
  assert.equal(data.body_condition.hood, 'painted')
  assert.equal(data.year, 2021)
  assert.equal(data.price, 3200000)
  assert.equal(target({ ...car, tramer_record: true }).tramer_amount, 10000)
})
test('Türkçe arama ve sayısal gösterim', () => {
  assert.equal(normalize(' İÇ Işık  '), 'ic isik')
  assert.equal(money(3200000), '3.200.000 TL')
  assert.equal(percent(-2.47), '−%2,5')
})

test('Radar geçerli bütçeyi ve sadece dolu filtreleri gönderir', () => {
  assert.equal(radarPath(initialRadar), 'market/discover?budget=1500000')
  for (const budget of ['0', '99999', '100000001', ''])
    assert.equal(radarPath({ ...initialRadar, budget }), '')
  const filters = { ...initialRadar.filters, fuel_type: 'LPG & Benzin', max_km: '0' }
  assert.equal(
    radarPath({ ...initialRadar, filters }),
    'market/discover?budget=1500000&max_km=0&fuel_type=LPG%20%26%20Benzin',
  )
})
test('Radar boş gruptan ilk dolu gruba geçer, dolu seçimi korur', () => {
  const result = { best_fit: [], cheaper: [{}], stretch: [{}] }
  assert.equal(availableCategory(result, 'best_fit'), 'cheaper')
  assert.equal(availableCategory(result, 'stretch'), 'stretch')
})
test('Bütçenin altında, üstünde ve tam bütçede kalan tutarı gösterir', () => {
  assert.equal(deltaLabel(-19000), '19.000 TL kalır')
  assert.equal(deltaLabel(0), 'Tam bütçede')
  assert.equal(deltaLabel(165000), '165.000 TL ek bütçe')
})

import { alertHit, distribution, priceScore, offer } from '../src/model.ts'
const report = {
  listing: { price: 1200000 },
  valuation: {
    predicted_price: 1000000,
    lower_bound: 960000,
    upper_bound: 1050000,
    verdict: 'overpriced',
  },
  market_context: { peer_count: 4 },
}
test('Pazarlık tutarları ilanı aşmaz ve şüpheli fiyatta bastırılır', () => {
  assert.deepEqual(offer(report), { first: 960000, ideal: 1000000, cap: 1050000 })
  const low = { ...report, listing: { price: 900000 } }
  assert.deepEqual(offer(low), { first: 900000, ideal: 900000, cap: 900000 })
  assert.equal(offer({ ...low, valuation: { ...low.valuation, verdict: 'suspicious_low' } }), null)
  assert.equal(priceScore(low), 0)
  assert.equal(priceScore(report), 80)
  assert.equal(priceScore({ ...report, listing: { price: 1400000 } }), 100)
})
test('Histogramın sınıfları tüm emsalleri bir kez kapsar', () => {
  const bins = distribution({
    same_vehicle_alternatives: [{ price: 1 }, { price: 9 }, { price: 20, km_adjusted_price: 10 }],
  })
  assert.equal(bins.at(-1).to, 10)
  assert.equal(
    bins.reduce((n, b) => n + b.count, 0),
    3,
  )
  assert.deepEqual(distribution({ same_vehicle_alternatives: [] }), [])
})
test('Alarm sembolü ve alt veya üst eşiği dikkate alır', () => {
  const q = { symbol: 'RNO.CLIO', current_price: 1500000 }
  const rule = { symbol: q.symbol, limit: 1400000, above: false }
  assert.equal(alertHit(rule, q), false)
  assert.equal(alertHit({ ...rule, above: true }, q), true)
  assert.equal(alertHit({ ...rule, limit: q.current_price }, q), true)
  assert.equal(alertHit({ ...rule, above: true, symbol: 'FIA.EGEA' }, q), false)
})
test('Radar ek bütçeyi profille birlikte gönderir', () => {
  assert.equal(
    radarPath({ ...initialRadar, extra: 100000, profile: 'city' }),
    'market/discover?budget=1600000&profile=city',
  )
  assert.equal(radarPath({ ...initialRadar, extra: 100000, budget: '100000000' }), '')
})

test('Yakıt ve vites seçenekleri seçilen yıl ve yakıtla sınırlandırılır', () => {
  const car = { ...example, package: '' }
  assert.equal(
    catalogPath(car, 'fuel_type'),
    'reference-options?brand=BMW&series=3%20Serisi&variant=320i&year=2021',
  )
  assert.equal(
    catalogPath(car, 'transmission'),
    'reference-options?brand=BMW&series=3%20Serisi&variant=320i&year=2021&fuel_type=Benzin',
  )
  assert.equal(selectField(car, 'fuel_type', 'Dizel').transmission, '')
  const changed = selectField(car, 'year', '2022')
  assert.equal(changed.fuel_type, '')
  assert.equal(changed.transmission, '')
})

import { checkTargets, purchaseBudget, reportSummary, searchDescription } from '../src/model.ts'

test('Masraflar boşken sıfırdır, araç bütçesi Radar sınırları içinde kalır', () => {
  assert.deepEqual(purchaseBudget('1500000', ['10000', '', '40000']), {
    expenses: 50000,
    remaining: 1450000,
    valid: true,
  })
  assert.equal(purchaseBudget('120000', ['20000']).valid, true)
  assert.equal(purchaseBudget('120000', ['20001']).valid, false)
  assert.equal(purchaseBudget('100000001', []).valid, false)
  assert.equal(purchaseBudget('', ['150000']).valid, false)
})
test('Arama özetinde ek bütçe bir kez sayılır ve sıfır km korunur', () => {
  assert.equal(
    searchDescription({
      ...initialRadar,
      extra: 100000,
      profile: 'city',
      filters: { ...initialRadar.filters, max_km: '0', transmission: 'Otomatik' },
    }),
    '1.600.000 TL · Şehir içi · En çok 0 km · Otomatik · Bütçeye yakın',
  )
})
const clio = {
  last_observed: '2026-12-01',
  cohort_count: 5,
  symbol: 'RNO.CLIO',
  brand: 'Renault',
  model: 'Clio',
  current_price: 1500000,
}
const alert = { symbol: clio.symbol, limit: 1500000, above: false, triggered: false }
test('Alarm eşik geçişinde tek kez oluşur ve geri dönüşten sonra yeniden kurulabilir', () => {
  const first = checkTargets([alert], [clio], [clio], '2026-12-01T13:00:00Z')
  assert.equal(first.events.length, 1)
  assert.equal(first.events[0].read, false)
  assert.equal(checkTargets(first.updated, [clio], [clio], '2026-12-02T13:00:00Z').changed, false)
  const reset = checkTargets(
    first.updated,
    [clio],
    [{ ...clio, current_price: 1600000 }],
    '2026-12-03T13:00:00Z',
  )
  assert.equal(reset.events.length, 0)
  assert.equal(checkTargets(reset.updated, [clio], [clio], '2026-12-04T13:00:00Z').events.length, 1)
})
test('Seri veya marka farklıysa ya da fiyat eksikse alarmın durumu korunur', () => {
  for (const quotes of [
    [],
    [{ ...clio, model: 'Megane' }],
    [{ ...clio, brand: 'BMW' }],
    [{ ...clio, current_price: 0 }],
  ]) {
    for (const triggered of [true, false]) {
      const result = checkTargets([{ ...alert, triggered }], [clio], quotes, '2026-12-01T13:00:00Z')
      assert.equal(result.changed, false)
      assert.equal(result.missing, 1)
      assert.equal(result.events.length, 0)
    }
  }
})
test('Özet risk uyarılarını içerir, kayıt kimliğini ve formu dışarıda bırakır', () => {
  const text = reportSummary({
    ...report,
    listing: { ...report.listing, external_id: 'private', km: 12345, raw_title: 'Clio' },
    input: { city: 'İstanbul' },
    analyzed_at: '2026-12-13',
    valuation: { ...report.valuation, confidence: 0.8, risk_flags: ['Uyarı'] },
  })
  assert.match(text, /Uyarı/)
  assert.match(text, /1\.200\.000 TL/)
  assert.doesNotMatch(text, /private|İstanbul/)
})

test('Tarihsel, tarihsiz ve yetersiz emsaller alarm tetiklemez', () => {
  for (const patch of [{ last_observed: '2026-08-09' }, { last_observed: null }, { cohort_count: 2 }]) {
    const result = checkTargets([alert], [clio], [{ ...clio, ...patch }], '2026-12-18T09:00:00Z')
    assert.equal(result.missing, 1)
    assert.equal(result.events.length, 0)
  }
})
