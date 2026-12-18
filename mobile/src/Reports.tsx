import React, { useState } from 'react'
import { Platform, Pressable, ScrollView, Share, Text, View } from 'react-native'
import {
  ArrowLeft,
  Bookmark,
  Check,
  ChevronRight,
  Plus,
  Trash2,
  Share2,
  Pencil,
} from 'lucide-react-native'
import {
  conditions,
  money,
  sameVehicle,
  reportSummary,
  Vehicle,
  number,
  Panel,
  panels,
  percent,
  Quote,
  Report,
  verdicts,
} from './model'
import { Button, c, Notice, Pair, s, serif, Sheet } from './ui'
import { Mark, PriceRow, PriceSheet, titleOf, WatchProps } from './Prices'
import { AddCar, PriceAlert } from './Garage'
import { Decision } from './Decision'
import { AlertRule, Owned } from './model'
import { useResource } from './api'

export function Result({
  report,
  edit,
  add,
  owned,
  back,
  start,
  saved,
  toggle,
}: {
  report: Report
  edit: (vehicle: Vehicle) => void
  add: (v: Owned) => void
  owned: boolean
  back: () => void
  start: () => void
  saved: boolean
  toggle: () => void
}) {
  const [sharing, setSharing] = useState(false)
  const [shareError, setShareError] = useState(false)
  const [adding, setAdding] = useState(false)
  const [confirm, setConfirm] = useState(false)
  const [details, setDetails] = useState(false)
  const { listing: l, valuation: v } = report
  const risk = v.verdict === 'suspicious_low' || v.verdict === 'overpriced'
  return (
    <>
      <Pressable style={[s.row, { minHeight: 40 }]} onPress={back}>
        <ArrowLeft color={c.ink} size={20} />
        <Text style={s.bold}>Geri</Text>
      </Pressable>
      <Text style={s.eyebrow}>
        ANALİZ FİŞİ / {report.analyzed_at.slice(0, 10).split('-').reverse().join('.')}
      </Text>
      <Text style={s.h2}>{l.raw_title}</Text>
      <View style={s.card}>
        <View style={s.between}>
          <Text
            style={{
              fontFamily: serif,
              fontSize: 26,
              fontWeight: 'bold',
              color: risk ? c.red : c.green,
            }}
          >
            {verdicts[v.verdict]}
          </Text>
          <Text style={s.bold}>{percent(v.deviation_pct)}</Text>
        </View>
        <Pair label="İlan fiyatı" value={money(l.price)} />
        <Pair label="Tahmini adil değer" value={money(v.predicted_price)} />
        <View style={[s.line, { borderStyle: 'dashed' }]} />
        <Text style={s.eyebrow}>ADİL FİYAT ARALIĞI</Text>
        <Text style={s.h2}>
          {money(v.lower_bound)} – {money(v.upper_bound)}
        </Text>
        <Pair label="Emsal sayısı" value={String(report.market_context.peer_count)} />
        <Pair label="Güven skoru" value={'%' + Math.round(v.confidence * 100)} />
        {!!v.risk_flags.length && (
          <View style={s.alert}>
            <Text style={[s.bold, { color: c.red }]}>Satın almadan önce doğrulayın</Text>
            {v.risk_flags.map((flag) => (
              <Text style={s.body} key={flag}>
                • {flag}
              </Text>
            ))}
          </View>
        )}
        <Text style={s.hint}>Bu tahmin ekspertiz veya kesin satış değeri değildir.</Text>
        <Button
          label={saved ? 'Kayıtlardan kaldır' : 'Analizi kaydet'}
          icon={saved ? Trash2 : Bookmark}
          secondary={saved}
          onPress={() => (saved ? setConfirm(true) : toggle())}
        />
        {report.input &&
          (owned ? (
            <Text style={s.hint}>Bu araç garajınızda.</Text>
          ) : (
            <Button secondary label="Garajıma ekle" onPress={() => setAdding(true)} />
          ))}
        <Button
          label="Özeti paylaş"
          icon={Share2}
          secondary
          onPress={() => {
            setShareError(false)
            setSharing(true)
          }}
        />
        {report.input && (
          <Button
            label="Kopyasını düzenle"
            secondary
            icon={Pencil}
            onPress={() => edit(report.input!)}
          />
        )}
      </View>
      {sharing && (
        <Sheet title="Paylaşım önizlemesi" close={() => setSharing(false)}>
          <ScrollView contentContainerStyle={s.stack}>
            <Text selectable style={s.body}>
              {reportSummary(report)}
            </Text>
            {Platform.OS === 'web' ? (
              <Text style={s.hint}>Metni seçip kopyalayabilirsiniz.</Text>
            ) : (
              <Button
                label="Paylaşım menüsünü aç"
                icon={Share2}
                onPress={async () => {
                  try {
                    await Share.share({ message: reportSummary(report) })
                    setSharing(false)
                  } catch {
                    setShareError(true)
                  }
                }}
              />
            )}
            {shareError && (
              <Text style={s.hint}>Paylaşım açılamadı. Metni seçip kopyalayabilirsiniz.</Text>
            )}
          </ScrollView>
        </Sheet>
      )}
      {adding && <AddCar report={report} close={() => setAdding(false)} add={add} />}
      <Decision report={report} />
      <View style={s.card}>
        <Text style={s.h2}>Hesaplama detayları</Text>
        <Pair label="Kilometre" value={number(l.km) + ' km'} />
        <Pair label="Ağır hasar" value={l.heavy_damage ? 'Var' : 'Yok'} />
        <Pair
          label="Tramer"
          value={l.tramer_amount ? money(l.tramer_amount) : l.tramer_record ? 'Var' : 'Yok'}
        />
        {(Object.keys(l.body_condition) as Panel[]).map((key) => (
          <Pair key={key} label={panels[key]} value={conditions[l.body_condition[key]!]} />
        ))}
        {v.explanation_tr.map((line, i) => (
          <Text key={i} style={s.hint}>
            • {line}
          </Text>
        ))}
        <Button
          secondary
          label={details ? 'Araçları gizle' : 'Emsal ve alternatifleri gör'}
          onPress={() => setDetails(!details)}
        />
        {details &&
          [report.same_vehicle_alternatives, report.cross_vehicle_alternatives].map((group, i) => (
            <View key={i} style={s.stack}>
              <Text style={s.bold}>
                {i ? 'Alternatif araçlar' : 'Emsaller'} ({group.length})
              </Text>
              {group.map((a, j) => (
                <View key={j} style={[s.line, { paddingTop: 8, gap: 5 }]}>
                  <Text style={s.body}>{a.title}</Text>
                  <Pair
                    label={a.year + (a.km == null ? '' : ' · ' + number(a.km) + ' km')}
                    value={money(a.price)}
                  />
                  <Text style={s.hint}>{a.why}</Text>
                </View>
              ))}
            </View>
          ))}
      </View>
      <Button label="Yeni analiz" onPress={start} icon={Plus} />
      {confirm && (
        <Sheet title="Bu analiz silinsin mi?" close={() => setConfirm(false)}>
          <View style={s.stack}>
            <Button
              label="Sil"
              icon={Trash2}
              onPress={() => {
                setConfirm(false)
                toggle()
              }}
            />
            <Button secondary label="Vazgeç" onPress={() => setConfirm(false)} />
          </View>
        </Sheet>
      )}
    </>
  )
}

export function Saved({
  reports,
  rules,
  onRule,
  show,
  ...props
}: WatchProps & {
  reports: Report[]
  rules: AlertRule[]
  onRule: (symbol: string, rule?: AlertRule) => void
  show: (r: Report) => void
}) {
  const [selectedQuote, inspect] = useState<Quote>()
  const [ids, setIds] = useState<string[]>([])
  const symbols = props.watch.map((q) => q.symbol).join(',')
  const quotes = useResource<{ results: Quote[] }>(
    symbols ? 'market/quotes?symbols=' + encodeURIComponent(symbols) : '',
  )
  const selected = reports.filter((r) => ids.includes(r.listing.external_id))
  return (
    <>
      <View style={s.card}>
        <Text style={s.h2}>Analizler ({reports.length})</Text>
        <Text style={s.hint}>
          {reports.length > 1
            ? 'Karşılaştırmak için iki veya üç analiz seçin.'
            : 'Kaydettiğiniz fiyat analizlerine bu cihazdan çevrimdışı erişebilirsiniz.'}
        </Text>
        {reports.map((r) => {
          const id = r.listing.external_id
          const checked = ids.includes(id)
          return (
            <View key={id} style={[s.row, s.line, { paddingTop: 10, gap: 5 }]}>
              {reports.length > 1 && (
                <Pressable
                  accessibilityRole="checkbox"
                  accessibilityLabel={r.listing.raw_title}
                  accessibilityState={{ checked }}
                  disabled={!checked && ids.length >= 3}
                  style={s.iconButton}
                  onPress={() => setIds(checked ? ids.filter((i) => i !== id) : [...ids, id])}
                >
                  <View
                    style={{
                      borderColor: c.ink,
                      borderWidth: 1,
                      borderRadius: 4,
                      width: 23,
                      height: 23,
                      backgroundColor: checked ? c.ink : c.card,
                    }}
                  >
                    {checked && <Check color="white" size={20} />}
                  </View>
                </Pressable>
              )}
              <Pressable style={[s.row, s.grow]} onPress={() => show(r)}>
                <View style={s.grow}>
                  <Text style={s.bold}>{r.listing.raw_title}</Text>
                  <Text style={s.hint}>
                    {money(r.listing.price)} · {verdicts[r.valuation.verdict]}
                  </Text>
                </View>
                <ChevronRight size={18} color={c.ink} />
              </Pressable>
            </View>
          )
        })}
      </View>
      {selected.length >= 2 && (
        <View style={s.card}>
          <Text style={s.h2}>Karşılaştırma</Text>
          {selected.map((r) => (
            <View style={[s.line, { gap: 6, paddingTop: 12 }]} key={r.listing.external_id}>
              <Text style={s.bold}>{r.listing.raw_title}</Text>
              <Pair label="İlan" value={money(r.listing.price)} />
              <Pair label="Adil değer" value={money(r.valuation.predicted_price)} />
              <Pair label="Sapma" value={percent(r.valuation.deviation_pct)} />
              <Pair label="Kilometre" value={number(r.listing.km) + ' km'} />
            </View>
          ))}
        </View>
      )}
      <View style={s.card}>
        <View style={s.between}>
          <Text style={[s.h2, s.grow]}>Takip listesi ({props.watch.length})</Text>
          {!!quotes.data && (
            <Pressable accessibilityRole="button" style={s.iconButton} onPress={quotes.retry}>
              <Text style={[s.bold, { color: c.red }]}>Yenile</Text>
            </Pressable>
          )}
        </View>
        <Text style={s.hint}>
          {symbols
            ? 'Yüzdeler referans dönemleri arasındaki değişimi gösterir.'
            : 'Piyasada veya radarda yer imi simgesine dokunarak bir araç ekleyin.'}
        </Text>
        {symbols && !quotes.data ? <Notice {...quotes} /> : null}
        {selectedQuote && (
          <PriceSheet item={selectedQuote} close={() => inspect(undefined)} {...props} />
        )}
        {props.watch.map((saved) => {
          const current = quotes.data?.results.find((q) => sameVehicle(q, saved))
          if (!current)
            return (
              <View key={saved.symbol} style={s.between}>
                <View style={s.grow}>
                  <Text style={s.bold}>{titleOf(saved)}</Text>
                  <Text style={s.hint}>İlk kayıt · {money(saved.current_price)}</Text>
                  <Text style={s.hint}>
                    {quotes.error
                      ? 'Güncel fiyat alınamadı.'
                      : quotes.data
                        ? 'Bu araç için güncel ilan bulunamadı.'
                        : 'Fiyat bekleniyor.'}
                  </Text>
                </View>
                <Mark item={saved} {...props} />
              </View>
            )
          return (
            <View key={saved.symbol}>
              <PriceRow
                item={current}
                inspect={() => inspect(current)}
                {...props}
                detail={
                  saved.fromRadar
                    ? 'Radar kaydı ' +
                      money(saved.current_price) +
                      ' · Takipte filtresiz medyan kullanılır.'
                    : saved.reference_year !== current.reference_year
                      ? 'İlk kayıt ' + saved.reference_year + ' · ' + money(saved.current_price)
                      : saved.comparison_count != null
                        ? 'İlk kayıt ' +
                          money(saved.current_price) +
                          ' · Fark ' +
                          money(current.current_price - saved.current_price)
                        : 'Güncel ilan medyanı'
                }
              />
              <PriceAlert
                item={current}
                rule={rules.find((r) => r.symbol === saved.symbol)}
                change={(r) => onRule(saved.symbol, r)}
              />
            </View>
          )
        })}
      </View>
    </>
  )
}
