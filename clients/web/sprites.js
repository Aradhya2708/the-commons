// Which picture stands for what. The world is painted in code (art.js); only the
// small action icons over heads come from Kenney's CC0 "Tiny Town" and "Tiny
// Dungeon" packs (assets/LICENSE-*.txt): 16x16 tiles, 12 per row.
// To reskin the viewer, change this file and art.js.

export const TILE = 16;                     // world units per cell

export const SHEETS = {
  town: 'assets/town.png',
  dungeon: 'assets/dungeon.png',
};

// Things standing on a cell: texture keys painted by scene.makeTextures. A list
// means "pick one by position" for variety. Trees are what a wood deposit looks like.
export const DEPOSITS = {
  wood: ['tree0', 'tree1', 'tree2', 'tree3', 'tree4', 'tree5'],
  berries: ['bush'],
  fiber: ['fiber'],
  stone: ['stones'],
  fish: ['fish'],
};

export const OBJECTS = {hut: 'hut', insulated_hut: 'insulated_hut', storehouse: 'storehouse',
                        writing: 'writing', pile: 'pile', remains: 'remains'};

// Animal species -> painter in art.js, and its size relative to one cell.
export const ANIMALS = {
  grazer: {art: 'deer', scale: 1.0},
  aurochs: {art: 'aurochs', scale: 1.3},
  default: {art: 'deer', scale: 1.0},
};

// People are painted in code (art.paintPerson) so the picture always matches what
// is said about the body: sex, life stage, age, build, height and pregnancy.
// Skin, hair colour and clothes are not part of the body description; they are
// picked from the face only so that people are easy to tell apart.
// Every agent also gets its own colour (from its face) for its ring and name.
export const ELDER_AGE = 50;          // grey hair from here
export const OLD_AGE = 65;            // and a walking stick from here
const TYPICAL_HEIGHT_CM = 170;        // drawn at scale 1

const BUILD_WIDTH = {slight: 4, lean: 5, average: 6, sturdy: 7, heavy: 8};
const SKIN = [0xf2c9a0, 0xe3ad80, 0xc48857, 0x9a6440, 0x6e4529];
const HAIR = [0x2b1d14, 0x4a2c1a, 0x7a4a24, 0xc9963f, 0xa8452a, 0x161616];
const GREY_HAIR = [0xcfcfcf, 0xb3b3b3, 0xe8e8e8];
const CLOTHES = [0x6d8a3a, 0x8a5a2b, 0x4f6d8a, 0x8a3f3f, 0x7a6a4a, 0x5a4a7a, 0x3f7a6a, 0xa07a3a];

// Small icons over a head while an action is in progress.
export const ACTION_ICONS = {
  gather: ['town', 130], hunt: ['town', 119], craft: ['town', 128], build: ['town', 128],
  work: ['town', 128], upgrade: ['town', 128], consume: ['town', 131], write: ['town', 83],
  read: ['town', 83], strike: ['dungeon', 103], take: ['town', 93], transfer: ['town', 107],
  fire: ['generated', 'fire0'], teach: ['dungeon', 66],
};

export function hash(text) {
  let h = 2166136261;
  for (const ch of String(text)) h = Math.imul(h ^ ch.charCodeAt(0), 16777619);
  return h >>> 0;
}

export function pick(list, key) {
  return list[hash(key) % list.length];
}

// A distinct, readable colour for each face.
export function faceColour(face) {
  const hue = hash(face) % 360;
  return hslToInt(hue, 0.75, 0.6);
}

// Everything about a person's picture, and a texture key naming exactly that picture.
export function personLook(agent) {
  const face = String(agent.face);
  const stage = agent.stage || 'adult';
  const look = {
    stage, female: agent.sex === 'female',
    width: BUILD_WIDTH[agent.build] || BUILD_WIDTH.average, heavy: agent.build === 'heavy',
    pregnant: Boolean(agent.pregnant) && stage === 'adult',
    stick: stage === 'adult' && agent.age >= OLD_AGE,
    beard: agent.sex === 'male' && stage === 'adult' && hash(face + ':beard') % 2 === 0,
    skin: pick(SKIN, face + ':skin'),
    hair: stage === 'adult' && agent.age >= ELDER_AGE ? pick(GREY_HAIR, face + ':grey') : pick(HAIR, face + ':hair'),
    clothes: pick(CLOTHES, face + ':clothes'),
  };
  look.key = 'person:' + [stage, look.female ? 'f' : 'm', look.width, look.pregnant ? 'p' : '',
    look.stick ? 's' : '', look.beard ? 'b' : '', look.skin, look.hair, look.clothes].join(':');
  return look;
}

// Size follows height (an adult of 170 cm is one tile tall).
export function personScale(agent) {
  const scale = (agent.height_cm || TYPICAL_HEIGHT_CM) / TYPICAL_HEIGHT_CM;
  return Math.max(agent.stage === 'infant' ? 0.5 : 0.4, Math.min(1.25, scale));
}

function hslToInt(h, s, l) {
  const k = n => (n + h / 30) % 12, a = s * Math.min(l, 1 - l);
  const f = n => Math.round(255 * (l - a * Math.max(-1, Math.min(k(n) - 3, 9 - k(n), 1))));
  return (f(0) << 16) | (f(8) << 8) | f(4);
}
