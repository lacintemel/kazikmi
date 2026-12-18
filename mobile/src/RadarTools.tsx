import React, { useState } from 'react'
import { Pressable, ScrollView, Text, View } from 'react-native'
import { BookMarked, Calculator, ChevronRight, Trash2 } from 'lucide-react-native'
import {
  money,
  normalize,
  purchaseBudget,
  radarPath,
  RadarState,
  SavedSearch,
  searchDescription,
} from './model'
import { Button, c, Input, Pair, s, Sheet } from './ui'
import { styles as u } from './Prices'

const costLabels = ['Devir ve ekspertiz', 'Sigorta ve kasko', 'Bakım ve diğer masraflar']
function CostSheet({
  initial,
  apply,
  close,
}: {
  initial: number
  apply: (budget: string) => void
  close: () => void
}) {
  const [total, setTotal] = useState(String(initial || ''))
  const [costs, setCosts] = useState(costLabels.map(() => ''))
  const { expenses, remaining, valid } = purchaseBudget(total, costs)
  return (
    <Sheet title="Masraf hesabı" close={close}>
      <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={s.stack}>
        <Text style={s.hint}>
          Kendi masraf tahminlerinizi girin. Boş alanlar sıfır sayılır. Radar’a yalnızca araç için kalan
          tutar aktarılır.
        </Text>
        <Input
          label="Toplam bütçe"
          unit="TL"
          value={total}
          placeholder="1.500.000"
          onChange={setTotal}
        />
        {costLabels.map((label, i) => (
          <Input
            key={label}
            label={label}
            unit="TL"
            value={costs[i]}
            placeholder="0"
            onChange={(v) => setCosts(costs.map((old, j) => (i === j ? v : old)))}
          />
        ))}
        <Pair label="Toplam masraf" value={money(expenses)} />
        <View style={u.dark}>
          <Text style={u.light}>{remaining < 0 ? 'Bütçe açığı' : 'Araca kalan'}</Text>
          <Text style={[u.title, { color: 'white' }]}>{money(Math.abs(remaining))}</Text>
        </View>
        {!valid && (
          <Text style={[s.hint, { color: c.red }]}>
            Araca kalan tutar 100.000 ile 100.000.000 TL arasında olmalı.
          </Text>
        )}
        <Button label="Kalan bütçeyle ara" disabled={!valid} onPress={() => apply(String(remaining))} />
      </ScrollView>
    </Sheet>
  )
}

export type SearchProps = {
  state: RadarState
  setState: (next: RadarState) => void
  searches: SavedSearch[]
  changeSearches: (next: SavedSearch[]) => void
}
export function RadarTools({ state, setState, searches, changeSearches }: SearchProps) {
  const [mode, setMode] = useState<'cost' | 'saved'>()
  const [name, setName] = useState('')
  const [removing, setRemoving] = useState('')
  const duplicate = searches.some((v) => normalize(v.name) === normalize(name))
  function close() {
    setMode(undefined)
    setName('')
    setRemoving('')
  }
  return (
    <>
      <View style={[s.row, { gap: 6 }]}>
        <Pressable
          accessibilityRole="button"
          style={[u.pill, s.grow, { paddingHorizontal: 3, minHeight: 44 }]}
          onPress={() => setMode('cost')}
        >
          <Calculator color={c.red} size={16} />
          <Text style={u.label}>Masraf hesabı</Text>
        </Pressable>
        <Pressable
          accessibilityRole="button"
          style={[u.pill, s.grow, { paddingHorizontal: 3, minHeight: 44 }]}
          onPress={() => setMode('saved')}
        >
          <BookMarked color={c.red} size={16} />
          <Text style={u.label}>Aramalarım ({searches.length})</Text>
        </Pressable>
      </View>
      {mode === 'cost' && (
        <CostSheet
          initial={+state.budget + state.extra}
          close={close}
          apply={(budget) => {
            setState({ ...state, budget, extra: 0, category: 'best_fit' })
            close()
          }}
        />
      )}
      {mode === 'saved' && (
        <Sheet title="Aramalarım" close={close}>
          <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={s.stack}>
            {radarPath(state) ? (
              <>
                <Text style={s.eyebrow}>MEVCUT ARAMA</Text>
                <Text style={s.body}>{searchDescription(state)}</Text>
                <Input
                  numeric={false}
                  label="Arama adı"
                  value={name}
                  placeholder="Örn. Şehir içi otomatik"
                  onChange={(v) => setName(v.slice(0, 40))}
                />
                {duplicate && (
                  <Text style={[s.hint, { color: c.red }]}>Bu ad kullanımda. Farklı bir ad seçin.</Text>
                )}
                <Button
                  label="Aramayı kaydet"
                  disabled={!name.trim() || duplicate}
                  onPress={() => {
                    changeSearches([{ name: name.trim(), state }, ...searches])
                    setName('')
                  }}
                />
              </>
            ) : (
              <Text style={s.hint}>Aramayı kaydetmek için geçerli bir bütçe girin.</Text>
            )}
            <Text style={s.hint}>
              Aramalar bu cihazda saklanır. Bir aramayı açtığınızda sonuçlar yeniden yüklenir.
            </Text>
            {searches.map((item) => (
              <View key={item.name} style={[u.line, { paddingTop: 12, gap: 10 }]}>
                <View style={s.row}>
                  <Pressable
                    style={[s.grow, s.row]}
                    accessibilityRole="button"
                    accessibilityLabel={item.name + ' aramasını aç'}
                    onPress={() => {
                      setState({ ...item.state })
                      close()
                    }}
                  >
                    <View style={[s.grow, { gap: 4 }]}>
                      <Text style={s.bold}>{item.name}</Text>
                      <Text style={s.hint}>{searchDescription(item.state)}</Text>
                    </View>
                    <ChevronRight size={17} color={c.muted} />
                  </Pressable>
                  <Pressable
                    accessibilityRole="button"
                    accessibilityLabel={item.name + ' aramasını sil'}
                    style={s.iconButton}
                    onPress={() => setRemoving(item.name)}
                  >
                    <Trash2 size={18} color={c.red} />
                  </Pressable>
                </View>
                {removing === item.name && (
                  <View style={s.row}>
                    <View style={s.grow}>
                      <Button
                        label="Sil"
                        onPress={() => {
                          changeSearches(searches.filter((v) => v.name !== item.name))
                          setRemoving('')
                        }}
                      />
                    </View>
                    <View style={s.grow}>
                      <Button secondary label="Vazgeç" onPress={() => setRemoving('')} />
                    </View>
                  </View>
                )}
              </View>
            ))}
          </ScrollView>
        </Sheet>
      )}
    </>
  )
}
