import React from 'react'
import { Image, Linking, Text, View } from 'react-native'
import { normalize, Quote } from './model'
import { VehicleArt } from './VehicleArt'
import { s } from './ui'
import credits from '../assets/models/credits.json'

const sources: Record<string, number> = {
  'bmw 3 serisi': require('../assets/models/bmw-3-serisi.jpg'),
  'volkswagen golf': require('../assets/models/volkswagen-golf.jpg'),
  'fiat egea': require('../assets/models/fiat-egea.jpg'),
  'honda city': require('../assets/models/honda-city.jpg'),
  'hyundai i20': require('../assets/models/hyundai-i20.jpg'),
  'opel corsa': require('../assets/models/opel-corsa.jpg'),
  'renault clio': require('../assets/models/renault-clio.jpg'),
  'toyota corolla': require('../assets/models/toyota-corolla.jpg'),
  'renault megane': require('../assets/models/renault-megane.jpg'),
  'ford focus': require('../assets/models/ford-focus.jpg'),
  'peugeot 308': require('../assets/models/peugeot-308.jpg'),
  'bmw 5 serisi': require('../assets/models/bmw-5-serisi.jpg'),
  'citroen c3': require('../assets/models/citroen-c3.jpg'),
  'opel astra': require('../assets/models/opel-astra.jpg'),
  'suzuki swift': require('../assets/models/suzuki-swift.jpg'),
  'volkswagen polo': require('../assets/models/volkswagen-polo.jpg'),
  'nissan micra': require('../assets/models/nissan-micra.jpg'),
  'volkswagen passat': require('../assets/models/volkswagen-passat.jpg'),
  'seat leon': require('../assets/models/seat-leon.jpg'),
  'toyota yaris': require('../assets/models/toyota-yaris.jpg'),
  'byd dolphin': require('../assets/models/byd-dolphin.jpg'),
  'hyundai i10': require('../assets/models/hyundai-i10.jpg'),
  'skoda fabia': require('../assets/models/skoda-fabia.jpg'),
  'kia rio': require('../assets/models/kia-rio.jpg'),
  'honda civic': require('../assets/models/honda-civic.jpg'),
  'audi a3': require('../assets/models/audi-a3.jpg'),
  'audi a4': require('../assets/models/audi-a4.jpg'),
  'dacia duster': require('../assets/models/dacia-duster.jpg'),
  'fiat linea': require('../assets/models/fiat-linea.jpg'),
  'mercedes-benz c serisi': require('../assets/models/mercedes-benz-c-serisi.jpg'),
  'mercedes-benz e serisi': require('../assets/models/mercedes-benz-e-serisi.jpg'),
  'honda jazz': require('../assets/models/honda-jazz.jpg'),
  'fiat panda': require('../assets/models/fiat-panda.jpg'),
  'kia cerato': require('../assets/models/kia-cerato.jpg'),
  'volkswagen jetta': require('../assets/models/volkswagen-jetta.jpg'),
  'dacia jogger': require('../assets/models/dacia-jogger.jpg'),
  'seat ibiza': require('../assets/models/seat-ibiza.jpg'),
  'mg mg4': require('../assets/models/mg-mg4.jpg'),
  'subaru levorg': require('../assets/models/subaru-levorg.jpg'),
  'kia ceed': require('../assets/models/kia-ceed.jpg'),
  'cupra born': require('../assets/models/cupra-born.jpg'),
  'peugeot 208': require('../assets/models/peugeot-208.jpg'),
  'skoda octavia': require('../assets/models/skoda-octavia.jpg'),
  'skoda scala': require('../assets/models/skoda-scala.jpg'),
  'toyota c-hr': require('../assets/models/toyota-c-hr.jpg'),
  'volvo v40': require('../assets/models/volvo-v40.jpg'),
}
function keyOf(q: Quote) {
  return normalize(q.brand + ' ' + (q.model || '')) as keyof typeof credits
}
export function Photo({ item, body = '', paint = 0 }: { item: Quote; body?: string; paint?: number }) {
  const key = keyOf(item)
  if (!sources[key]) return <VehicleArt body={body} paint={paint} />
  return (
    <Image
      accessibilityLabel={key + ' temsili model fotoğrafı'}
      style={{ width: '100%', height: '100%', borderRadius: 12 }}
      source={sources[key]}
      resizeMode="cover"
    />
  )
}
export function PhotoHeader({ item }: { item: Quote }) {
  const key = keyOf(item),
    info = credits[key]
  if (!info) return null
  return (
    <View style={{ gap: 6 }}>
      <View style={{ aspectRatio: 1.85 }}>
        <Photo item={item} />
      </View>
      <Text style={s.hint}>
        Temsili model fotoğrafı ·{' '}
        <Text
          accessibilityRole="link"
          style={{ textDecorationLine: 'underline' }}
          onPress={() => Linking.openURL(info.url)}
        >
          {info.author}
        </Text>{' '}
        ·{' '}
        <Text accessibilityRole="link" onPress={() => Linking.openURL(info.terms)}>
          {info.license}
        </Text>
      </Text>
    </View>
  )
}
