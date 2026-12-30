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
  for (const part of ['body', 'hair']) {
    const mine = own[`${part}-${parts[part]}`]
    if (mine) drawn[part] = pen(mine)
  }
  if (parts.glasses) drawn.brows = `<g transform="translate(0 -46)">${drawn.brows}</g>`
  if (person.light && parts.hair !== 'bald') {
    drawn.hair = drawn.hair.replaceAll('fill="#000"',
      'fill="#fff" stroke="#000" stroke-width="15" stroke-linejoin="round"')
  }
  return drawn
}

function picture(id, person, kind, mood) {
  const { gesture, ...rest } = person.parts
  const parts = { ...rest, ...moods[mood], ...person.moods?.[mood] }
  if (kind === 'body') parts.gesture = gesture
  const d = draw(person, parts)
  const mine = name => person.own?.includes(name) ? pen(own[name]) : ''
  const [language, name] = id.split('/')
  const key = `${language}-${name}-${kind}${mood === 'normal' ? '' : mood}-` // two pictures on one page share no id
  const drawing = [d.base, d.body, mine('apron'), d.hair, d.lips, d.beard, d.nose, d.eyes, d.glasses, d.brows,
    mine('lines'), mine('cheeks'), d.gesture].join('').replaceAll(' id="', ` id="${key}`).replaceAll('url(#', `url(#${key}`)
  const box = kind === 'body' ? ALL : person.box ?? HEAD
  fs.mkdirSync(`${out}/${language}`, { recursive: true })
  fs.writeFileSync(`${out}/${language}/${kind}-${name}${mood === 'normal' ? '' : `-${mood}`}.svg`,
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${box}" fill="none">${drawing}</svg>\n`)
}

for (const [id, person] of Object.entries(people)) {
  if (!person.parts) continue // an animal: its drawing is in the folder animals
  for (const mood of Object.keys(moods)) picture(id, person, 'face', mood)
  picture(id, person, 'body', 'normal')
}
