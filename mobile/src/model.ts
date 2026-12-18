export const labels = {
  brand: 'Marka',
  model: 'Seri',
  variant: 'Motor / model',
  package: 'Paket',
  year: 'Model yılı',
  fuel_type: 'Yakıt',
  transmission: 'Vites',
}
export type Field = keyof typeof labels
export const options = {
  brand: 'brands',
  model: 'series',
  variant: 'variants',
  package: 'packages',
  year: 'years',
  fuel_type: 'fuel_types',
  transmission: 'transmissions',
} as const
export type Catalog = Record<(typeof options)[Field], (string | number)[]>
export const panels = {
  front_bumper: 'Ön tampon',
  hood: 'Kaput',
  roof: 'Tavan',
  trunk: 'Bagaj kapağı',
  rear_bumper: 'Arka tampon',
  left_front_fender: 'Sol ön çamurluk',
  left_front_door: 'Sol ön kapı',
  left_rear_door: 'Sol arka kapı',
  left_rear_fender: 'Sol arka çamurluk',
  right_front_fender: 'Sağ ön çamurluk',
  right_front_door: 'Sağ ön kapı',
  right_rear_door: 'Sağ arka kapı',
  right_rear_fender: 'Sağ arka çamurluk',
}
export const conditions = {
  original: 'Orijinal',
  local_painted: 'Lokal boyalı',
  painted: 'Boyalı',
  replaced: 'Değişen',
}
export type Panel = keyof typeof panels
export type Condition = keyof typeof conditions
export type Vehicle = Record<Field, string> & {
  price: string
  km: string
  city: string
  heavy_damage: boolean
  tramer_record: boolean
  tramer_amount: string
  body_condition: Partial<Record<Panel, Condition>>
}
export const empty: Vehicle = {
  brand: '',
  model: '',
  variant: '',
  package: '',
  year: '',
  fuel_type: '',
  transmission: '',
  price: '',
  km: '',
  city: '',
  heavy_damage: false,
  tramer_record: false,
  tramer_amount: '',
  body_condition: {},
}
export const example: Vehicle = {
  ...empty,
  brand: 'BMW',
  model: '3 Serisi',
  variant: '320i',
  package: 'Sport Line',
  year: '2021',
  km: '45000',
  price: '3200000',
  city: 'İstanbul',
  fuel_type: 'Benzin',
  transmission: 'Otomatik',
}

export function selectField(car: Vehicle, field: Field, value: string): Vehicle {
  if (car[field] === value) return car
  const next = { ...car, [field]: value }
  if (field === 'year') next.fuel_type = next.transmission = ''
  if (field === 'fuel_type') next.transmission = ''
  const cascade: Field[] = ['brand', 'model', 'variant', 'package']
  const index = cascade.indexOf(field)
  if (index >= 0) {
    for (const key of cascade.slice(index + 1)) next[key] = ''
    next.year = next.fuel_type = next.transmission = ''
  }
  return next
}
export function catalogPath(car: Vehicle, field: Field) {
  const params: Record<string, string> = {}
  for (const key of ['brand', 'model', 'variant', 'package'] as const) {
    if (key === field || !car[key]) break
    params[key === 'model' ? 'series' : key] = car[key]
  }
  if (field === 'fuel_type' || field === 'transmission') params.year = car.year
  if (field === 'transmission') params.fuel_type = car.fuel_type
  return query('reference-options', params)
}
export function query(path: string, params: Record<string, string>) {
  const pairs = Object.entries(params)
    .filter(([, v]) => v)
    .map(([k, v]) => k + '=' + encodeURIComponent(v))
  return path + (pairs.length ? '?' + pairs.join('&') : '')
}
export function validation(car: Vehicle, step: number) {
  if (step === 0 && !(car.brand && car.model && car.variant && car.year))
    return 'Marka, seri, motor ve model yılını seçin.'
  if (step === 1) {
    if (!car.km || +car.km > 2000000) return '0 ile 2.000.000 arasında bir kilometre girin.'
    if (!+car.price || +car.price > 100000000)
      return '1 ile 100.000.000 TL arasında bir ilan fiyatı girin.'
  }
  if (
    step === 2 &&
    car.tramer_record &&
    car.tramer_amount &&
    (!+car.tramer_amount || +car.tramer_amount > 100000000)
  )
    return 'Tramer tutarını 1 ile 100.000.000 TL arasında girin veya boş bırakın.'
  return ''
}
export function target(car: Vehicle) {
  return {
    ...car,
    year: +car.year,
    km: +car.km,
    price: +car.price,
    package: car.package || null,
    fuel_type: car.fuel_type || null,
    transmission: car.transmission || null,
    city: car.city.trim() || null,
    tramer_amount: car.tramer_record && car.tramer_amount ? +car.tramer_amount : null,
  }
}
export const verdicts = {
  suspicious_low: 'Şüpheli fiyat',
  underpriced: 'İyi fiyat',
  fair: 'Adil fiyat',
  overpriced: 'Pahalı',
}
export type Report = {
  input?: Vehicle
  listing: {
    external_id: string
    raw_title: string
    km: number
    price: number
    city: string | null
    body_condition: Vehicle['body_condition']
    heavy_damage: boolean
    tramer_record: boolean
    tramer_amount: number | null
  }
  valuation: {
    predicted_price: number
    lower_bound: number
    upper_bound: number
    deviation_pct: number
    verdict: keyof typeof verdicts
    confidence: number
    explanation_tr: string[]
    risk_flags: string[]
  }
  analyzed_at: string
  market_context: { peer_count: number }
  same_vehicle_alternatives: Alternative[]
  cross_vehicle_alternatives: Alternative[]
}
type Alternative = {
  km_adjusted_price?: number | null
  title: string
  km: number
  year: number
  price: number
  why: string
}
export type Quote = {
  fromRadar?: boolean
  last_observed?: string | null
  symbol: string
  brand: string
  model: string | null
  current_price: number
  previous_price: number | null
  paired_count: number
  baseline_period: string | null
  comparison_period: string | null
  previous_count: number
  comparison_count: number
  comparison_price: number | null
  listing_count: number
  sample_count: number
  reference_year: number
  reference_km: number
  change_pct: number | null
  reference_period: string
  cohort_count: number
}
export type Overview = {
  top_brands: { brand: Quote; models: Quote[] }[]
  listing_records: number
  total_records: number
  total_brands: number
  total_models: number
  total_series: number
  total_variants: number
  records_with_series: number
  last_observed: string | null
  most_listed: Quote[]
  gainers: Quote[]
  losers: Quote[]
  baseline_period: string
  reference_period: string
  data_source: string
  change_basis: string
}
export type Match = {
  instrument: Quote
  price_delta: number
  price_delta_pct: number
  fuel_type: string
  transmission: string
  body_type: string
  engine_cc: number | null
  engine_hp: number | null
  reason: string
  score: number
}
export const categories = { best_fit: 'Bütçeye yakın', cheaper: 'Daha uygun', stretch: 'Ek bütçeyle' }
export type Category = keyof typeof categories
export type Discovery = Record<Category, Match[]> & { budget: number; result_count: number }
export const initialFilters = {
  min_year: '',
  max_km: '',
  fuel_type: '',
  transmission: '',
  body_type: '',
}
export type Filters = typeof initialFilters
export const initialRadar = {
  budget: '1500000',
  profile: '',
  extra: 0,
  filters: initialFilters,
  category: 'best_fit' as Category,
}
export type RadarState = typeof initialRadar
export function radarPath({ budget, filters, profile, extra }: RadarState) {
  return +budget >= 100000 && +budget + extra <= 100000000
    ? query('market/discover', { budget: String(+budget + extra), profile, ...filters })
    : ''
}
export function availableCategory(data: Discovery, preferred: Category) {
  if (data[preferred].length) return preferred
  return (Object.keys(categories) as Category[]).find((key) => data[key].length) || preferred
}
export const deltaLabel = (delta: number) =>
  delta === 0 ? 'Tam bütçede' : money(Math.abs(delta)) + (delta > 0 ? ' ek bütçe' : ' kalır')

export const number = (value: string | number) => String(value).replace(/\B(?=(\d{3})+(?!\d))/g, '.')
export const money = (value: number) => number(value) + ' TL'
export const percent = (value: number) =>
  (value > 0 ? '+' : value < 0 ? '−' : '') + '%' + Math.abs(value).toFixed(1).replace('.', ',')
export const normalize = (value: string) =>
  value
    .toLowerCase()
    .replace(/ı/g, 'i')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .trim()

export type Owned = {
  id: string
  vehicle: Vehicle
  paid: number
  purchased: string
  value: number
  date: string
}
export type AlertRule = { symbol: string; limit: number; above: boolean; triggered: boolean }
export const dateLabel = (date?: string | null) =>
  date?.slice(0, 10).split('-').reverse().join('.') || 'Tarih yok'
export function offer(r: Report) {
  const { lower_bound, upper_bound, predicted_price, verdict } = r.valuation
  if (verdict === 'suspicious_low' || r.market_context.peer_count < 3 || !predicted_price) return null
  const cap = Math.min(r.listing.price, upper_bound)
  const ideal = Math.min(cap, predicted_price)
  return { first: Math.min(lower_bound, ideal), ideal, cap }
}
export function priceScore(r: Report) {
  const ratio = r.listing.price / r.valuation.predicted_price
  return Math.max(0, Math.min(100, Math.round((ratio - 1) * 400)))
}
export function distribution(r: Report) {
  const values = r.same_vehicle_alternatives
    .map((v) => v.km_adjusted_price ?? v.price)
    .filter((v) => v > 0)
  if (!values.length) return []
  const min = Math.min(...values),
    max = Math.max(...values)
  const width = Math.max(1, Math.ceil((max - min + 1) / 5))
  const bins = Array.from({ length: Math.ceil((max - min + 1) / width) }, (_, i) => ({
    from: min + i * width,
    to: Math.min(max, min + (i + 1) * width - 1),
    count: 0,
  }))
  values.forEach((v) => bins[Math.floor((v - min) / width)].count++)
  return bins
}
export function alertHit(rule: AlertRule, q: Quote) {
  return (
    rule.symbol === q.symbol &&
    (rule.above ? q.current_price >= rule.limit : q.current_price <= rule.limit)
  )
}

export type SavedSearch = { name: string; state: RadarState }
export const profiles: Record<string, string> = {
  '': 'Tümü',
  family: 'Aile',
  first: 'İlk aracım',
  city: 'Şehir içi',
  sport: 'Sportif paket',
}
export function searchDescription({ budget, extra, filters, profile, category }: RadarState) {
  return [
    money(+budget + extra),
    profile && profiles[profile],
    filters.min_year && filters.min_year + '+',
    filters.max_km && 'En çok ' + number(filters.max_km) + ' km',
    filters.fuel_type,
    filters.transmission,
    filters.body_type,
    categories[category],
  ]
    .filter(Boolean)
    .join(' · ')
}

export function purchaseBudget(total: string, costs: string[]) {
  const expenses = costs.reduce((sum, v) => sum + Number(v), 0)
  const remaining = Number(total) - expenses
  return { expenses, remaining, valid: remaining >= 100000 && remaining <= 100000000 }
}

export type PriceEvent = {
  symbol: string
  title: string
  price: number
  limit: number
  above: boolean
  checkedAt: string
  read: boolean
}
export function sameVehicle(a: Quote, b: Quote) {
  return (
    a.symbol === b.symbol &&
    normalize(a.brand) === normalize(b.brand) &&
    normalize(a.model || '') === normalize(b.model || '')
  )
}
export function observationAge(day?: string | null, now = Date.now()) {
  if (!day) return null
  const delta = Math.floor((now - Date.parse(day.slice(0, 10) + 'T00:00:00+03:00')) / 86400000)
  return Number.isFinite(delta) && delta >= 0 ? delta : null
}

export function observationLabel(q: Quote) {
  const age = observationAge(q.last_observed)
  if (age == null) return 'Gözlem tarihi yok'
  return (
    (age > 60 ? 'Tarihsel fiyat' : age > 30 ? 'Eski veri' : 'Son gözlem') +
    ' · ' +
    dateLabel(q.last_observed)
  )
}

export function checkTargets(rules: AlertRule[], watch: Quote[], quotes: Quote[], checkedAt: string) {
  const events: PriceEvent[] = []
  let missing = 0
  const updated = rules.map((rule) => {
    const saved = watch.find((item) => item.symbol === rule.symbol)
    const q = saved && quotes.find((item) => sameVehicle(item, saved))
    const age = observationAge(q?.last_observed, Date.parse(checkedAt))
    if (!q || !(q.current_price > 0) || q.cohort_count < 3 || age == null || age > 60) {
      missing++
      return rule
    }
    const triggered = alertHit(rule, q)
    if (triggered === rule.triggered) return rule
    if (triggered)
      events.push({
        symbol: q.symbol,
        title: [q.brand, q.model].filter(Boolean).join(' '),
        price: q.current_price,
        limit: rule.limit,
        above: rule.above,
        checkedAt,
        read: false,
      })
    return { ...rule, triggered }
  })
  return { updated, events, missing, changed: updated.some((rule, i) => rule !== rules[i]) }
}

export function reportSummary(r: Report) {
  const { listing, valuation } = r
  return [
    'Kazık mı? · ' + dateLabel(r.analyzed_at),
    listing.raw_title + ' · ' + number(listing.km) + ' km',
    'İlan fiyatı ' + money(listing.price) + ' · ' + verdicts[valuation.verdict],
    'Tahmini değer ' + money(valuation.predicted_price),
    'Tahmin aralığı ' + money(valuation.lower_bound) + ' – ' + money(valuation.upper_bound),
    r.market_context.peer_count + ' emsal · Güven skoru %' + Math.round(valuation.confidence * 100),
    ...valuation.risk_flags.map((flag) => '• ' + flag),
    'Tahminler ekspertiz veya kesin satış değeri değildir.',
  ].join('\n')
}
