import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {PACKS, WORDS, PERSONAL, freshState, validateState, normalize, mapBoo, poolFor, selectWord, recordAttempt, insertedErrors, letters} from './core.mjs';
const {keys}=JSON.parse(readFileSync(new URL('./layout.json',import.meta.url)));

test('firmware-derived model covers all Russian letters; unavailable BOO keys explicit',()=>{
  assert.equal(keys.length,42);
  assert.equal(new Set(keys.filter(k=>k.letter).map(k=>k.ru)).size,33);
  assert.deepEqual(keys.filter(k=>k.letter&&!k.simulatable).map(k=>k.ru).sort(),['х','ъ','ы'].sort());
  const valid=keys.filter(k=>k.simulatable);
  assert.equal(new Set(valid.map(k=>k.boo)).size,30);
  for(const key of valid)assert.equal(mapBoo(key.boo,keys),key.ru);
  assert.equal(mapBoo('АО ё',keys),'АО ё'.toLowerCase());
  assert.equal(mapBoo('AO',keys),keys.find(k=>k.boo==='a').ru+keys.find(k=>k.boo==='o').ru);
});
test('useful words rather than single-letter drills; curriculum covers all33 and ё distinctly',()=>{
  assert(PACKS[0].words.every(w=>w.length>=2&&w.length<=4));
  assert.equal(new Set(WORDS.flatMap(letters)).size,33);
  assert(WORDS.includes('все'));assert(WORDS.includes('всё'));
  assert.equal(normalize('ВСЁ'),'всё');assert.notEqual(normalize('всё'),normalize('все'));
  assert(PERSONAL.every(w=>WORDS.includes(w)));
});
test('scheduler begins inside first pool and excludes immediate repetition',()=>{
  const s=freshState();
  for(let n=0;n<100;n++)assert(PACKS[0].words.includes(selectWord(s,{random:()=>n/100})));
  const word=selectWord(s,{random:()=>0});recordAttempt(s,word);
  for(let n=0;n<100;n++)assert.notEqual(selectWord(s,{random:()=>n/100}),word);
});
test('soft exposure unlock is not a perfection gate; six distinct words required',()=>{
  const s=freshState();
  for(let n=0;n<8;n++)recordAttempt(s,PACKS[0].words[0],{skipped:true});
  assert.equal(s.level,0);
  for(const w of PACKS[0].words.slice(1,6))recordAttempt(s,w,{errors:3});
  assert.equal(s.level,1);
  assert(poolFor(s).includes(PACKS[0].words[0]));assert(poolFor(s).includes(PACKS[1].words[0]));
});
test('review returns seen words; optional personal pack does not force opening challenges',()=>{
  const s=freshState();assert(!poolFor(s).includes('который'));assert(poolFor(s,false,true).includes('который'));
  recordAttempt(s,'не');recordAttempt(s,'он');
  assert.deepEqual(poolFor(s,true),['не','он']);
});
test('errors and assists schedule later review, clean attempts reduce word support weight',()=>{
  const s=freshState();recordAttempt(s,'не',{errors:1,now:1000});
  assert.equal(s.stats['не'].clean,0);assert.equal(s.stats['не'].dueTurn,5);assert.equal(s.keys['н'].weak,1);
  recordAttempt(s,'не',{assisted:true,now:1000});assert.equal(s.stats['не'].clean,0);
  recordAttempt(s,'не',{now:1000});assert.equal(s.stats['не'].clean,1);assert.equal(s.stats['не'].weak,1.5);
  assert(s.stats['не'].dueAt>1000);assert(s.bigrams['не']);
});
test('edits count wrong insertions once, deletions and matching suffix are not new errors',()=>{
  assert.equal(insertedErrors('','н','нет'),0);assert.equal(insertedErrors('н','нт','нет'),1);
  assert.equal(insertedErrors('нт','н','нет'),0);assert.equal(insertedErrors('н','не','нет'),0);
  assert.equal(insertedErrors('нт','нет','нет'),0);assert.equal(insertedErrors('нет','неа','нет'),1);
});
test('import validates version and bounded numeric records, drops unknown words and keys',()=>{
  const s=freshState();recordAttempt(s,'не');assert.deepEqual(validateState(JSON.parse(JSON.stringify(s))),s);
  for(const bad of [{},{...s,level:99},{...s,version:2},{...s,turn:-1},{...s,stats:{не:{seen:-1}}},{...s,stats:[]}])assert.throws(()=>validateState(bad));
  const extra={...s,stats:{...s.stats,'<script>':{seen:1}},keys:{...s.keys,abc:{seen:1}}};
  assert.equal(validateState(extra).stats['<script>'],undefined);assert.equal(validateState(extra).keys.abc,undefined);
});
test('long deterministic practice remains valid and review never becomes empty',()=>{
  const s=freshState();let seed=123;
  const random=()=>{seed=(seed*1664525+1013904223)>>>0;return seed/2**32;};
  for(let i=0;i<2000;i++){
    const w=selectWord(s,{random,now:i*100000,review:i%9===0});assert(WORDS.includes(w));
    recordAttempt(s,w,{errors:i%5===0?1:0,now:i*100000});
  }
  assert.equal(s.level,PACKS.length-1);assert.equal(new Set(Object.keys(s.keys)).size,33);assert.deepEqual(validateState(s),s);
});
