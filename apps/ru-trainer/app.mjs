import {PACKS, WORDS, freshState, validateState, normalize, mapBoo, selectWord, recordAttempt, insertedErrors, letters} from './core.mjs';
const $ = id => document.getElementById(id);
const STORAGE = 'cantor-russian-words-v1';
let state=freshState(), keys=[], target='', playing=false, composing=false, previous='', errors=0, assisted=false, session=0, cleanSession=0, review=false, paused=false, storageOK=true, imported=false;
let preferences={mode:'native', labels:true, personal:false};
let loadWarning='', lastSaved=null;
try {
  const saved=localStorage.getItem(STORAGE);
  if(saved) {
    const data=JSON.parse(saved); state=validateState(data.progress);
    if (['native','boo'].includes(data.preferences?.mode)) preferences.mode=data.preferences.mode;
    for (const k of ['labels','personal']) if (typeof data.preferences?.[k]==='boolean') preferences[k]=data.preferences[k];
    lastSaved=saved;
  }
} catch { storageOK=false; loadWarning='Saved data could not be loaded. It has not been overwritten. Export this visit before closing.'; }
// Another open tab of this app writes the same storage key; without this
// listener a stale tab would silently overwrite newer progress on its next save.
window.addEventListener('storage', event=>{
  if(event.key!==STORAGE||event.storageArea!==localStorage||event.newValue===null||event.newValue===lastSaved)return;
  try {
    const data=JSON.parse(event.newValue); state=validateState(data.progress);
    if(['native','boo'].includes(data.preferences?.mode))preferences.mode=data.preferences.mode;
    for(const k of ['labels','personal'])if(typeof data.preferences?.[k]==='boolean')preferences[k]=data.preferences[k];
    lastSaved=event.newValue;$('mode').value=preferences.mode;$('labels').checked=preferences.labels;$('personal').checked=preferences.personal;
    modeHelp();refreshBoard();renderProgress();status('Progress synced from another open tab.');
  } catch {/* Malformed external data is ignored; our next save replaces it. */}
});
function save(){
  if(!storageOK && !imported) { renderProgress(); return; }
  const blob=JSON.stringify({progress:state,preferences});
  try {localStorage.setItem(STORAGE,blob);storageOK=true;lastSaved=blob;}
  catch {storageOK=false;}
  renderProgress();
}
function renderProgress(){
  $('progress').textContent=`${state.total} attempts saved in this profile · ${Object.keys(state.stats).length}/${WORDS.length} words tried · ${session} this visit (${cleanSession} clean).`;
  const tried=Object.keys(state.keys).sort((a,b)=>a.localeCompare(b,'ru'));
  const all=[...new Set(keys.filter(k=>k.letter).map(k=>k.ru))];
  $('coverage').textContent=`Letters encountered: ${tried.length}/${all.length || 33}. Still to visit: ${all.filter(c=>!tried.includes(c)).join(' ') || 'all covered'}. Encountered does not mean mastered.`;
  $('storage').textContent=storageOK?'Saved only in this browser profile. Export for a portable backup.':loadWarning || 'Browser storage unavailable. Export progress before closing.';
}
function status(message, kind='info'){ $('status').className=`card ${kind}`; $('status').textContent=message; }
function modeHelp(){
  const help=$('input-help'); help.replaceChildren();
  const strong=document.createElement('strong');
  strong.textContent=preferences.mode==='native'?'Use your balanced Russian layer, not ЙЦУКЕН.':'Use your BOO Latin layer and a Latin host layout.';
  const p=document.createElement('p');
  p.textContent=preferences.mode==='native'?'Text is checked after the input method commits it. The selector does not switch your firmware. ':'BOO emitted characters are mapped by position. Dashed keys have no BOO output: click them as assistance or use actual balanced Russian input. ';
  const link=document.createElement('a'); link.href='reference.html#leader-sequences';link.target='_blank';link.rel='noopener';link.textContent='Generated switching reference ↗';
  p.append(link);help.append(strong,p);
}
function drawBoard(){
  const board=$('board');board.replaceChildren();
  for(let side=0;side<2;side++){
    const hand=document.createElement('div');hand.className='hand';hand.setAttribute('aria-label',side?'Right hand':'Left hand');
    for(let row=0;row<3;row++) for(let col=0;col<6;col++){
      const k=keys[row*12+side*6+col];
      const b=document.createElement('button');b.type='button';b.className='key';b.dataset.index=k.index;b.dataset.column=col;
      if(row===1&&col>=1&&col<=4)b.classList.add('home');
      if(k.letter&&!k.simulatable)b.classList.add('assist-only');
      b.disabled=!k.letter;
      b.title=k.letter?`${k.ru} · BOO: ${k.simulatable?k.boo:'no output; native input or assisted click'}`:k.ru;
      b.setAttribute('aria-label',b.title);
      const ru=document.createElement('span');ru.className='ru';ru.lang='ru';ru.textContent=k.ru==='·'?'—':k.ru;
      const base=document.createElement('small');base.textContent=k.simulatable?k.boo:k.letter?'native / click':'';
      b.append(ru,base);
      b.addEventListener('click',()=>{
        if(!playing){status(`${b.title}. In play, clicking inserts this letter as assistance.`);return;}
        assisted=true;const input=$('answer');const at=input.selectionStart ?? input.value.length;
        input.setRangeText(k.ru,at,input.selectionEnd??at,'end');processInput(true);input.focus();
      });hand.append(b);
    }
    const thumbs=document.createElement('div');thumbs.className='thumbs';
    for(const k of keys.slice(36+side*3,39+side*3)){const span=document.createElement('span');span.textContent=k.boo;thumbs.append(span);}
    hand.append(thumbs);board.append(hand);
  }
  refreshBoard();
}
function refreshBoard(hint=false){
  const value=$('answer').value;
  const mismatch=[...value].findIndex((c,i)=>c!==target[i]);
  const next=target[mismatch<0?value.length:mismatch];
  for(const b of $('board').querySelectorAll('.key')){
    b.classList.toggle('no-label',playing&&!preferences.labels);
    b.classList.toggle('hinted',hint&&keys[Number(b.dataset.index)].ru===next);
  }
}
function renderTarget(){
  const value=$('answer').value;const el=$('target');el.replaceChildren();
  [...target].forEach((c,i)=>{const span=document.createElement('span');span.textContent=c===' '?'\u00a0':c;
    if(i<value.length) span.className=c===value[i]?'target-ok':'target-wrong';
    else if(i===value.length)span.className='target-next';el.append(span);});
}
function nextWord(message=''){
  target=selectWord(state,{review,personal:preferences.personal});
  previous='';errors=0;assisted=false;composing=false;$('answer').value='';
  $('pack').textContent=PACKS[state.level].name;
  $('feedback').textContent=message || 'Type the word, then Space or Enter. Backspace works normally.';
  $('session').textContent=`${session} words this visit · ${cleanSession} clean`;
  const seen=state.stats[target];
  $('reason').textContent=seen?`Review: “${target}” has appeared ${seen.seen} time${seen.seen===1?'':'s'}. Spaced selection mixes prior difficulty with variety.`:`New useful word: “${target}”. Selection balances the current word pool, length, unfamiliar letters and review needs.`;
  renderTarget();refreshBoard();$('answer').focus();
}
function finish(skipped=false){
  if(!playing||composing||paused)return;
  if(!skipped&&$('answer').value!==target){$('feedback').textContent='Not quite yet. Correct the underlined positions, or skip and revisit later.';return;}
  const outcome=recordAttempt(state,target,{errors,assisted,skipped});session++;if(outcome.clean)cleanSession++;
  save();nextWord(outcome.advanced?'More useful words unlocked. No perfection gate—review stays mixed in.':skipped?'Skipped; this word will return after other words.':outcome.clean?'Clean typing. Next word.':'Completed with support or corrections. It will return for review.');
}
function processInput(alreadyMapped=false){
  if(!playing||composing)return;
  const input=$('answer');
  let value=normalize(input.value);
  if(preferences.mode==='boo'&&!alreadyMapped){
    // Existing displayed text is Cyrillic; only newly inserted Latin maps.
    value=mapBoo(value,keys);
  }
  const submitted=value.endsWith(' ')||value.endsWith('\n');
  if(submitted&&target.includes(' ')&&value===target.slice(0,value.length)){
    // A space within a phrase is content; its final trailing space submits.
  } else if(submitted) value=value.replace(/\s+$/u,'');
  const position=input.selectionStart;
  if(input.value!==value){input.value=value;if(position!==null)input.setSelectionRange(Math.min(position,value.length),Math.min(position,value.length));}
  if(value!==previous){errors+=insertedErrors(previous,value,target);previous=value;renderTarget();refreshBoard();}
  if(/[a-z]/i.test(value)&&preferences.mode==='native')$('feedback').textContent='Latin text received. Switch the Cantor to balanced Russian, or choose BOO mode.';
  else if(value.length>target.length||[...value].some((c,i)=>c!==target[i]))$('feedback').textContent='Correct the underlined positions. No rush; mistakes remain part of this attempt.';
  else $('feedback').textContent=value===target?'Correct. Press Space or Enter for the next word.':'Keep going. The diagram is available.';
  if(submitted&&!(target.includes(' ')&&value===target.slice(0,value.length)&&value.length<target.length))finish();
}
function setPlaying(value){
  playing=value;document.body.classList.toggle('playing',value);$('practice').hidden=!value;$('warmup').setAttribute('aria-pressed',String(!value));$('play').setAttribute('aria-pressed',String(value));
  $('layout-title').textContent=value?'Your layout · labels are optional':'Inspect the layout';
  if(value){paused=false;nextWord();status('Play · complete useful words. Space or Enter moves on.');}
  else {status('Warmup · inspect freely. Switch your hardware layer before starting native play.');refreshBoard();}
}
$('answer').addEventListener('compositionstart',()=>{composing=true;});
$('answer').addEventListener('compositionend',()=>{composing=false;setTimeout(()=>processInput(),0);});
$('answer').addEventListener('input',event=>{if(!event.isComposing&&!composing)processInput();});
$('answer').addEventListener('beforeinput',event=>{if(['insertFromPaste','insertFromDrop','insertReplacementText'].includes(event.inputType))assisted=true;});
$('answer').addEventListener('paste',()=>{assisted=true;});$('answer').addEventListener('drop',()=>{assisted=true;});
$('answer').addEventListener('keydown',event=>{if(event.key==='Enter'&&!event.isComposing&&!composing&&event.keyCode!==229){event.preventDefault();finish();}});
$('warmup').onclick=()=>setPlaying(false);$('play').onclick=()=>setPlaying(true);
$('mode').onchange=()=>{preferences.mode=$('mode').value;modeHelp();save();if(playing)nextWord('Input mode changed. This attempt was restarted.');};
$('labels').onchange=()=>{preferences.labels=$('labels').checked;if(playing&&preferences.labels)assisted=true;refreshBoard();save();};
$('personal').onchange=()=>{preferences.personal=$('personal').checked;save();};
$('hint').onclick=()=>{assisted=true;refreshBoard(true);$('feedback').textContent='Next key highlighted. This attempt is assisted.';$('answer').focus();};
$('skip').onclick=()=>finish(true);
$('harder').onclick=()=>{state.level=Math.min(PACKS.length-1,state.level+1);review=false;$('review').setAttribute('aria-pressed','false');save();nextWord('Expanded the useful-word pool. Earlier words remain in review.');};
$('review').onclick=()=>{review=!review;$('review').setAttribute('aria-pressed',String(review));nextWord(review?'Reviewing seen words. If none are seen yet, a starting word is shown.':'New words and review are mixed again.');};
$('export').onclick=()=>{const blob=new Blob([JSON.stringify({progress:state,preferences},null,2)],{type:'application/json'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='cantor-word-progress.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
$('import-button').onclick=()=>$('import').click();
$('import').onchange=async()=>{
  const file=$('import').files[0];if(!file)return;
  try{if(file.size>500000)throw Error('Progress file is too large.');const data=JSON.parse(await file.text());const next=validateState(data.progress);
    const settings={...preferences};
    if(['native','boo'].includes(data.preferences?.mode))settings.mode=data.preferences.mode;
    for(const k of ['labels','personal'])if(typeof data.preferences?.[k]==='boolean')settings[k]=data.preferences[k];
    if(!confirm('Replace current progress and saved preferences with this backup?'))return;
    state=next;preferences=settings;$('mode').value=preferences.mode;$('labels').checked=preferences.labels;$('personal').checked=preferences.personal;
    imported=true;loadWarning='';modeHelp();refreshBoard();save();if(playing)nextWord();status('Progress imported.');
  }catch(error){status(`Import not applied: ${error.message}`,'pending');}finally{$('import').value='';}
};
$('reset').onclick=()=>{if(!confirm('Reset all word progress in this profile? Export a backup first if you want to keep it.'))return;state=freshState();session=cleanSession=0;imported=true;loadWarning='';save();if(playing)nextWord();};
window.addEventListener('blur',()=>{if(playing){paused=true;status('Paused · click the typing field to resume. No time penalty.','pending');}});
$('answer').addEventListener('focus',()=>{paused=false;if(playing)status('Play · focused and ready.');});
async function heartbeat(){try{await fetch('/heartbeat',{method:'POST',cache:'no-store'});}catch{status('Local server is unavailable. Progress stays in this page; export before closing, or reopen the launcher.','pending');}}
try{
  const response=await fetch('layout.json');if(!response.ok)throw Error(`Layout load: ${response.status}`);keys=(await response.json()).keys;
  if(keys.length!==42||keys.filter(k=>k.letter).length!==33)throw Error('Invalid generated layout.');
  $('mode').value=preferences.mode;$('labels').checked=preferences.labels;$('personal').checked=preferences.personal;
  modeHelp();drawBoard();renderProgress();status(loadWarning||'Warmup · inspect freely. Start play when ready.',loadWarning?'pending':'info');
  heartbeat();setInterval(heartbeat,20000);
}catch(error){status(`Cannot start: ${error.message}. Close and relaunch the trainer.`,'fail');$('play').disabled=true;}
