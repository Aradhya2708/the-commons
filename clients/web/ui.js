// Small DOM helpers shared by the page, play mode and god mode.
import {faceColour} from './sprites.js';

export const $ = selector => document.querySelector(selector);

// el('button', {class: 'x', onclick: f}, 'text', child, ...)
export function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attributes)) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else if (key === 'class') node.className = value;
    else if (value === true) node.setAttribute(key, '');
    else node.setAttribute(key, value);
  }
  node.append(...children.flat().filter(c => c !== null && c !== undefined && c !== false));
  return node;
}

let toastTimer;
export function toast(text, kind = 'error') {
  const box = $('#toast');
  box.textContent = text;
  box.className = kind;
  box.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { box.hidden = true; }, 4000);
}

// A menu of [label, action] at a screen position; null entries become separators.
export function showMenu(screen, title, items) {
  const menu = $('#menu');
  menu.replaceChildren(el('div', {class: 'menu-title'}, title));
  for (const item of items) {
    if (!item) { menu.append(el('hr')); continue; }
    const [label, action, hint] = item;
    menu.append(el('button', {type: 'button', role: 'menuitem', title: hint,
      onclick: () => { hideMenu(); action(); }}, label));
  }
  menu.hidden = false;
  const {innerWidth: w, innerHeight: h} = window, rect = menu.getBoundingClientRect();
  menu.style.left = `${Math.min(screen.x + 6, w - rect.width - 8)}px`;
  menu.style.top = `${Math.min(screen.y + 6, h - rect.height - 8)}px`;
}

export function hideMenu() {
  $('#menu').hidden = true;
}

document.addEventListener('keydown', event => { if (event.key === 'Escape') hideMenu(); });
document.addEventListener('pointerdown', event => { if (!$('#menu').contains(event.target)) hideMenu(); }, true);

export function swatch(face) {
  return el('span', {class: 'swatch', style: `background:#${faceColour(face).toString(16).padStart(6, '0')}`});
}

export function bars(needs) {
  return Object.entries(needs).map(([need, value]) => [
    el('dt', {}, need),
    el('dd', {}, el('div', {class: `bar${value < 25 ? ' low' : ''}`}, el('i', {style: `width:${value}%`}))),
  ]).flat();
}

export function rows(pairs) {
  return pairs.filter(Boolean).map(([label, value]) => [el('dt', {}, label), el('dd', {}, value)]).flat();
}

export function goodsText(goods) {
  return Object.entries(goods || {}).map(([k, v]) => `${k} ${v}`).join(', ') || 'nothing';
}

// A labelled number/text/select input for small inline forms.
export function field(label, input) {
  return el('label', {class: 'field'}, label, input);
}

export function options(values, selected) {
  return values.map(v => el('option', {value: v, selected: v === selected}, v));
}
