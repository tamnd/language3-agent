// Makes the pictures of the people in people.json, with the library DiceBear and the set Notionists.
//
// usage: node avatars.mjs OUT [PEOPLE.json]
//
// Each part of a person has a fixed name in people.json. Nothing comes from a seed, and nothing goes to a server.

import fs from 'node:fs'
import { createAvatar } from '@dicebear/core'
import * as notionists from '@dicebear/notionists'

const read = file => JSON.parse(fs.readFileSync(file))
const beside = name => new URL(name, import.meta.url)
const [out, file = beside('people.json')] = process.argv.slice(2)
if (!out) {
  console.error('usage: node avatars.mjs OUT [PEOPLE.json]')
  process.exit(2)
}
const people = read(file)
const own = read(beside('own.json'))
const moods = read(beside('moods.json'))

// The place of each part in the drawing, in the order of the set.
const PLACE = {
  base: '531 487', body: '178 1057', hair: '266 207', lips: '791 871', beard: '653 805', nose: '901 668',
  eyes: '610 680', glasses: '610 680', brows: '774 657', gesture: '0 559',
}
const MAYBE = ['beard', 'glasses', 'gesture'] // the parts that a person can be without
const HEAD = '365 185 990 990' // the part of the drawing that goes into a circle
const ALL = '0 0 1744 1744'
const WIDE = '-200 -200 2144 1944' // for a person with a size of their own

// Things that stand beside the head, or that a raised hand holds. A face in a circle would show only a piece of them, so it has none.
const BESIDE = ['cupboard', 'big-key', 'motorbike', 'chalk', 'hand-ear', 'type-letter', 'olive', 'lyre', 'film-strip']

// Where our own parts lie: on the clothes, behind the hair, on the hair, or on the face.
const LAYER = {
  apron: 'clothes', headphones: 'top', stethoscope: 'clothes', 'bow-tie': 'clothes',
  badge: 'clothes', oil: 'clothes', necklace: 'clothes', 'headphones-neck': 'clothes', cloth: 'clothes', popcorn: 'clothes',
  baby: 'clothes', guitar: 'clothes', accordion: 'clothes', microphone: 'clothes', tape: 'clothes', strap: 'clothes',
  spoon: 'clothes', 'scarf-striped': 'clothes', brooch: 'clothes', plait: 'clothes', 'plait-light': 'clothes',
  pencil: 'behind', 'pencil-ear': 'top', earrings: 'top', headband: 'top', strand: 'top', cord: 'top', 'sunglasses-up': 'top',
  'hat-brim': 'top', 'paper-cap': 'top', stubble: 'face', freckles: 'face',
  'glasses-up': 'top', helmet: 'top', 'motor-helmet': 'top', towel: 'top', 'station-cap': 'top', 'sun-hat': 'top',
  drum: 'clothes', 'name-tag': 'clothes', tablet: 'clothes', wrench: 'clothes', 'coffee-cake': 'clothes',
  buttons: 'clothes', rolls: 'clothes', 'book-box': 'clothes', lantern: 'clothes',
  'oil-lamp': 'clothes', 'neck-pillow': 'clothes', rope: 'clothes', 'fruit-basket': 'clothes',
  whistle: 'clothes', sheet: 'clothes', fan: 'clothes', 'neck-scarf': 'clothes', sari: 'clothes',
  umbrella: 'clothes', bag: 'clothes',
  dust: 'clothes', mango: 'clothes', clock: 'clothes', plaits: 'clothes', stripes: 'clothes', camera: 'clothes',
  waistcoat: 'clothes', 'big-key': 'clothes', mane: 'clothes', knit: 'clothes', cape: 'clothes', 'hand-heart': 'clothes',
  plan: 'clothes', keys: 'clothes', 'open-book': 'clothes', 'life-jacket': 'clothes', notebooks: 'clothes',
  wheel: 'clothes', stamp: 'clothes', loaf: 'clothes', punch: 'clothes', lens: 'clothes',
  mug: 'clothes', cards: 'clothes', clapper: 'clothes', reel: 'clothes', parcel: 'clothes', buns: 'clothes', overalls: 'clothes', goat: 'clothes', rose: 'top',
  banana: 'clothes', newspaper: 'clothes', tray: 'clothes', 'rice-ball': 'clothes', eggs: 'clothes',
  krama: 'clothes', cowl: 'clothes', cross: 'clothes', camel: 'clothes', dog: 'clothes', hen: 'clothes',
  bowl: 'clothes', fish: 'clothes', screwdriver: 'clothes', soap: 'clothes', photo: 'clothes', brush: 'clothes',
  'brush-ear': 'top', paint: 'clothes', plant: 'clothes', phone: 'clothes', card: 'clothes', drawing: 'clothes',
  'shirt-quiet': 'clothes', handbag: 'clothes', mirror: 'clothes', pot: 'clothes', corsage: 'clothes',
  stylus: 'clothes', laptop: 'clothes', folder: 'clothes', cupboard: 'clothes', headdress: 'top',
  'long-beard': 'face',
  motorbike: 'clothes', 'house-model': 'clothes', notebook: 'clothes', chalk: 'clothes',
  'paper-bag': 'clothes', 'paper-cone': 'clothes', curve: 'clothes', 'note-cards': 'clothes',
  tickets: 'clothes', memoir: 'clothes', quill: 'clothes', 'bridal-ring': 'behind', torch: 'clothes', beads: 'clothes', 'hand-ear': 'top',
  'mob-cap': 'top', 'printed-sheets': 'clothes', purse: 'clothes', jugs: 'clothes', lyre: 'clothes', 'ears-big': 'top',
  leaf: 'top', scratch: 'face', ink: 'face', 'type-letter': 'clothes', olive: 'clothes', 'eye-lens': 'face',
  'hands-cheeks': 'face', cheese: 'clothes', 'thick-book': 'clothes', 'big-book': 'clothes', bundle: 'clothes',
  'film-strip': 'clothes', 'glasses-chain': 'top', 'straw-hat': 'clothes', bands: 'clothes', typewriter: 'clothes',
  register: 'clothes', bucket: 'clothes',
  'watering-can': 'clothes', 'linen-cap': 'top', 'paper-pile': 'clothes',
  seaweed: 'clothes', 'file-piles': 'clothes', 'folding-ruler': 'clothes', 'flower-bunch': 'clothes',
  'bowl-spoon': 'clothes', hammer: 'clothes',
  beret: 'top', crown: 'top', stick: 'clothes', letter: 'clothes', cabbage: 'clothes',
  'hard-hat': 'top', boat: 'top', 'cap-back': 'top',
  veil: 'top', headset: 'top', 'cap-small': 'top', 'cone-hat': 'top',
  loupe: 'top', fedora: 'top',
  calculator: 'clothes', 'finger-lips': 'face', 'loupe-cord': 'clothes', 'apron-flowers': 'clothes',
  'pan-tapioca': 'clothes', watch: 'clothes', 'helmet-arm': 'clothes', 'arms-folded': 'clothes',
  tweezers: 'clothes', 'ticket-pocket': 'clothes', handkerchief: 'clothes', 'tape-measure': 'clothes',
  'hammer-pocket': 'clothes', baton: 'clothes', drops: 'top', 'tuning-fork': 'clothes', 'book-cloth': 'clothes',
  'flat-cap': 'top', receiver: 'face', shawl: 'clothes', 'hand-cheek': 'face', 'hand-spoon': 'clothes',
  'chalk-sleeve': 'clothes', tear: 'face',
  scar: 'face',
  lines: 'face', 'eye-lines': 'face', cheeks: 'face', mask: 'face',
}

const pen = drawing => '<g fill="none" stroke="#000" stroke-width="16" stroke-linecap="round" stroke-linejoin="round">'
  + drawing.replaceAll("'", '"') + '</g>'

/** The options of DiceBear for the parts of a person. A name that is not in the set is an error. */
function options(parts) {
  const result = { seed: '0', base: ['variant01'], bodyIconProbability: 0 }
  for (const part of Object.keys(PLACE).filter(p => p !== 'base')) {
    const known = notionists.schema.properties[part].items.enum
    const name = parts[part]
    const inSet = name && !own[`${part}-${name}`]
    const variant = inSet ? [name, `variant${name}`].find(v => known.includes(v)) : known[0]
    if (!variant) throw Error(`the set has no ${part} "${name}"`)
    result[part] = [variant]
    if (MAYBE.includes(part)) result[`${part}Probability`] = inSet ? 100 : 0
  }
  return result
}

/** The first group of the text, with the groups in it. */
function group(text) {
  let depth = 0
  for (const tag of text.matchAll(/<\/?g\b[^>]*>/g)) {
    depth += tag[0].startsWith('</') ? -1 : 1
    if (depth === 0) return text.slice(0, tag.index + tag[0].length)
  }
  throw Error('a group has no end')
}

/** The drawing of each part. */
function draw(person, parts) {
  const svg = createAvatar(notionists, options(parts)).toString()
  const drawn = {}
  let from = 0
  for (const [part, place] of Object.entries(PLACE)) {
    from = svg.indexOf(`<g transform="translate(${place})">`, from)
    if (from < 0) throw Error(`the drawing has no ${part}: the version of the set is not the one in package.json`)
    drawn[part] = group(svg.slice(from))
    from += drawn[part].length
  }
  for (const part of ['body', 'hair', 'eyes']) {
    const mine = own[`${part}-${parts[part]}`]
    if (mine) drawn[part] = pen(mine)
  }
  if (parts.glasses) drawn.brows = `<g transform="translate(0 -46)">${drawn.brows}</g>`
  const white = drawing => drawing.replaceAll('fill="#000"',
    'fill="#fff" stroke="#000" stroke-width="15" stroke-linejoin="round"')
  if (person.light && parts.hair !== 'bald') drawn.hair = white(drawn.hair)
  if (person.darkHat) drawn.hair = drawn.hair.replaceAll('#fff', '#-').replaceAll('#000', '#fff').replaceAll('#-', '#000')
  if (person.lightBeard) drawn.beard = white(drawn.beard)
  if (person.child) child(drawn)
  return drawn
}

/** A child has a small body, a short neck and a face that sits low in a large head. */
function child(drawn) {
  drawn.body = `<g transform="translate(168 0) scale(0.8 1)">${drawn.body}</g>`
  for (const part of ['eyes', 'brows', 'glasses']) drawn[part] = `<g transform="translate(0 52)">${drawn[part]}</g>`
  drawn.nose = `<g transform="translate(0 34)">${drawn.nose}</g>`
  drawn.lips = `<g transform="translate(0 16)">${drawn.lips}</g>`
}

function picture(id, person, kind, mood) {
  const { gesture, ...rest } = person.parts
  const parts = { ...rest, ...moods[mood], ...person.moods?.[mood] }
  if (kind === 'body') parts.gesture = gesture
  const d = draw(person, parts)
  const shown = (person.own ?? []).filter(name => kind === 'body' || !BESIDE.includes(name))
  const mine = layer => shown.filter(name => LAYER[name] === layer).map(name => pen(own[name])).join('')
  const [language, name] = id.split('/')
  const key = `${language}-${name}-${kind}${mood === 'normal' ? '' : mood}-` // two pictures on one page share no id
  let drawing = [d.base, d.body, mine('clothes'), mine('behind'), d.hair, mine('top'), d.lips, d.beard, d.nose, d.eyes,
    d.glasses, d.brows, mine('face'), d.gesture].join('').replaceAll(' id="', ` id="${key}`).replaceAll('url(#', `url(#${key}`)
  const box = kind === 'body' ? (person.size ? WIDE : ALL) : person.box ?? HEAD
  if (kind === 'body' && person.size) { // smaller or larger than the others, on the same lower edge
    drawing = `<g transform="translate(872 1744) scale(${person.size}) translate(-872 -1744)">${drawing}</g>`
  }
  fs.mkdirSync(`${out}/${language}`, { recursive: true })
  fs.writeFileSync(`${out}/${language}/${kind}-${name}${mood === 'normal' ? '' : `-${mood}`}.svg`,
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${box}" fill="none">${drawing}</svg>\n`)
}

for (const [id, person] of Object.entries(people)) {
  if (!person.parts) continue // an animal: its drawing is in the folder animals
  for (const mood of Object.keys(moods)) picture(id, person, 'face', mood)
  picture(id, person, 'body', 'normal')
}
