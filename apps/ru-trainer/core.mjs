// Pure curriculum and scheduler logic. No browser, keystroke logging or network.
export const VERSION = 1;
export const PACKS = [
  {name: 'First useful words', words: 'не он то но от со нет вот кто все они кино'.split(' ')},
  {name: 'Everyday essentials', words: 'на как так она нас да до дом там надо дома'.split(' ')},
  {name: 'People and actions', words: 'я мы ты вы это что мне тебе он они где тут'.split(' ')},
  {name: 'Useful requests', words: 'уже ещё можно нужно хочу могу будет пока если есть'.split(' ')},
  {name: 'Everyday patterns', words: 'для или при под над без был была были мой моя мои твой наш ваша'.split(' ')},
  {name: 'Time and work', words: 'день ночь час год когда время дело работа потом сейчас снова'.split(' ')},
  {name: 'Broader coverage', words: 'люди люблю цена фото факт цель чай чей щука всё идёт объём подъезд экран жизнь быть пять'.split(' ')},
  {name: 'Words into phrases', words: ['который', 'спасибо', 'почему', 'потому', 'хорошо', 'сегодня', 'кто это', 'мне надо', 'мы дома', 'так и есть', 'что дальше', 'всё хорошо']},
];
export const PERSONAL = ['который', 'щука', 'чей', 'твой'];
export const WORDS = [...new Set(PACKS.flatMap(p => p.words))];
const LEVEL = new Map(WORDS.map(w => [w, PACKS.findIndex(p => p.words.includes(w))]));
const LETTER = /^[а-яё]$/u;
export const letters = text => [...text].filter(c => LETTER.test(c));
export const normalize = text => text.normalize('NFC').toLocaleLowerCase('ru');
export const pairs = word => [...word].slice(1).map((c, i) => word[i] + c).filter(p => !p.includes(' '));
export function freshState() {
  return {version: VERSION, level: 0, turn: 0, total: 0, stats: {}, keys: {}, bigrams: {}, recent: []};
}
export function validateState(value) {
  if (!value || value.version !== VERSION || !Number.isInteger(value.level) || value.level < 0 || value.level >= PACKS.length ||
      !Number.isSafeInteger(value.turn) || value.turn < 0 || !Number.isSafeInteger(value.total) || value.total < 0) throw Error('Unsupported or invalid progress file.');
  const out = freshState();
  Object.assign(out, {level:value.level, turn:value.turn, total:value.total});
  for (const [field, valid] of [['stats', k => WORDS.includes(k)], ['keys', k => LETTER.test(k)], ['bigrams', k => /^[а-яё]{2}$/u.test(k)]]) {
    if (!value[field] || typeof value[field] !== 'object' || Array.isArray(value[field])) throw Error('Invalid progress records.');
    for (const [key, record] of Object.entries(value[field])) {
      if (!valid(key)) continue;
      if (!record || typeof record !== 'object') throw Error('Invalid progress record.');
      const clean = {};
      for (const name of ['seen', 'clean', 'weak', 'dueTurn', 'dueAt']) {
        const n = record[name] ?? 0;
        if (!Number.isFinite(n) || n < 0 || n > Number.MAX_SAFE_INTEGER) throw Error('Invalid progress number.');
        clean[name] = n;
      }
      out[field][key] = clean;
    }
  }
  out.recent = Array.isArray(value.recent) ? value.recent.filter(w => WORDS.includes(w)).slice(-8) : [];
  return out;
}
export function mapBoo(text, keys) {
  const mapping = new Map(keys.filter(k => k.simulatable).map(k => [k.boo, k.ru]));
  return [...normalize(text)].map(c => c === ' ' || c === '\n' ? c : mapping.get(c) ?? c).join('');
}
export function poolFor(state, review = false, personal = false) {
  const pool = WORDS.filter(w => LEVEL.get(w) <= state.level);
  if (personal) for (const w of PERSONAL) if (!pool.includes(w)) pool.push(w);
  const seen = pool.filter(w => state.stats[w]?.seen);
  return review && seen.length ? seen : pool;
}
export function selectWord(state, {review=false, personal=false, now=Date.now(), random=Math.random} = {}) {
  let pool = poolFor(state, review, personal);
  // Avoid immediate repeats; reduce recent exclusion for a small review pool.
  const recent = state.recent.slice(-Math.min(3, Math.max(0, pool.length - 1)));
  const varied = pool.filter(w => !recent.includes(w));
  if (varied.length) pool = varied;
  const scores = pool.map(word => {
    const s = state.stats[word];
    const novelty = [...new Set(letters(word))].filter(c => !state.keys[c]?.clean).length;
    const transferable = pairs(word).reduce((sum, p) => sum + Math.min(state.bigrams[p]?.weak ?? 0, 3), 0);
    // Hand-curated usefulness packs are the prior; no invented frequency ranks.
    let score = !s ? 2.5 / (1 + novelty * .3 + Math.max(0, word.length - 4) * .12) : 1;
    if (s) {
      const due = state.turn >= s.dueTurn || now >= s.dueAt;
      score += due ? 3 + Math.min(s.weak, 4) : .15;
    }
    score += Math.min(transferable * .25, 2);
    return score;
  });
  let roll = Math.max(0, Math.min(.99999999, random())) * scores.reduce((a,b) => a+b, 0);
  for (let i=0; i<pool.length; i++) { roll -= scores[i]; if (roll < 0) return pool[i]; }
  return pool.at(-1);
}
function update(store, key, clean, now, turn) {
  const s = store[key] ?? {seen:0, clean:0, weak:0, dueTurn:0, dueAt:0};
  s.seen++;
  s.clean += clean ? 1 : 0;
  s.weak = clean ? Math.max(0, s.weak - .5) : Math.min(10, s.weak + 1);
  s.dueTurn = turn + (clean ? 10 : 4);
  s.dueAt = now + (clean ? Math.min(7, Math.max(1, s.clean)) * 86400000 : 86400000);
  store[key] = s;
}
export function recordAttempt(state, word, {errors=0, assisted=false, skipped=false, now=Date.now()} = {}) {
  if (!WORDS.includes(word)) throw Error('Unknown curriculum word.');
  state.turn++;
  state.total++;
  const clean = errors === 0 && !assisted && !skipped;
  update(state.stats, word, clean, now, state.turn);
  for (const c of new Set(letters(word))) update(state.keys, c, clean, now, state.turn);
  for (const p of new Set(pairs(word))) update(state.bigrams, p, clean, now, state.turn);
  state.recent.push(word); state.recent = state.recent.slice(-8);
  // Exposure, not perfection: unlocks are a soft route, and the learner can expand manually.
  const exposures = WORDS.filter(w => LEVEL.get(w) === state.level && state.stats[w]?.seen).length;
  const advanced = exposures >= 6 && state.level < PACKS.length - 1;
  if (advanced) state.level++;
  return {clean, advanced};
}
export function insertedErrors(before, after, target) {
  let start=0;
  while (start < before.length && start < after.length && before[start] === after[start]) start++;
  let endBefore=before.length, endAfter=after.length;
  while (endBefore > start && endAfter > start && before[endBefore-1] === after[endAfter-1]) {endBefore--;endAfter--;}
  let errors=0;
  for (let i=start; i<endAfter; i++) if (after[i] !== target[i]) errors++;
  return errors;
}
