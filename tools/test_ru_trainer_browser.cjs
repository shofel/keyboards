// Run with Playwright MCP browser_run_code_unsafe(filename). No npm dependency.
async (page) => {
  const results=[];
  const check=(condition,message)=>{if(!condition)throw Error(message);results.push(message);};
  const url='http://127.0.0.1:48917/';
  const errors=[];const remote=[];
  page.on('pageerror',error=>errors.push(String(error)));
  page.on('request',request=>{if(!request.url().startsWith(url)&&!request.url().startsWith('blob:'))remote.push(request.url());});
  await page.addInitScript(()=>{Math.random=()=>0;});
  await page.goto(url);await page.locator('#board .key').first().waitFor();
  await page.evaluate(()=>localStorage.removeItem('cantor-russian-words-v1'));
  await page.reload();await page.locator('#board .key').first().waitFor();
  check(!(await page.locator('#practice').isVisible()),'Warmup opens before play');
  check(await page.locator('#board .key:not([disabled])').count()===33,'All 33 Russian letters inspectable');
  check(await page.locator('.assist-only').count()===3,'Three silent BOO positions explicitly marked');
  await page.locator('#play').click();
  let target=await page.locator('#target').innerText();
  check(target.length>=2&&target.length<=4,'Play starts with a short whole word');
  await page.keyboard.insertText(target.toUpperCase());await page.keyboard.press('Space');
  let saved=await page.evaluate(()=>JSON.parse(localStorage.getItem('cantor-russian-words-v1')).progress);
  check(saved.total===1&&saved.stats[target].clean===1,'Uppercase committed Cyrillic accepted once');
  target=await page.locator('#target').innerText();
  await page.keyboard.insertText('я');await page.keyboard.press('Backspace');await page.keyboard.insertText(target);await page.keyboard.press('Enter');
  saved=await page.evaluate(()=>JSON.parse(localStorage.getItem('cantor-russian-words-v1')).progress);
  check(saved.total===2&&saved.stats[target].clean===0,'Correction retains the earlier error');
  await page.locator('#hint').click();target=await page.locator('#target').innerText();
  check(await page.locator('.hinted').count()===1,'Hint highlights next firmware key');
  await page.keyboard.insertText(target);await page.keyboard.press('Enter');
  saved=await page.evaluate(()=>JSON.parse(localStorage.getItem('cantor-russian-words-v1')).progress);
  check(saved.total===3&&saved.stats[target].clean===0,'Hint-assisted completion is not clean');
  await page.locator('#mode').selectOption('boo');target=await page.locator('#target').innerText();
  const boo=await page.evaluate(async(word)=>{const {keys}=await(await fetch('layout.json')).json();return [...word].map(c=>keys.find(k=>k.ru===c).boo).join('');},target);
  await page.keyboard.insertText(boo);check(await page.locator('#answer').inputValue()===target,'BOO maps emitted characters by firmware position');
  await page.keyboard.press('Enter');
  check((await page.locator('#progress').innerText()).includes('4 attempts'),'BOO completion saved');
  await page.reload();await page.locator('#board .key').first().waitFor();
  check((await page.locator('#progress').innerText()).includes('4 attempts'),'Progress survives reload');
  check(await page.locator('#mode').inputValue()==='boo','Input preference survives reload');
  // Controlled, validated fixture: review one ё word for synthetic IME lifecycle test.
  await page.evaluate(async()=>{
    const {freshState,recordAttempt}=await import('./core.mjs');const s=freshState();s.level=6;recordAttempt(s,'всё',{now:1000});s.recent=[];
    localStorage.setItem('cantor-russian-words-v1',JSON.stringify({progress:s,preferences:{mode:'native',labels:true,personal:false}}));
  });
  await page.reload();await page.locator('#board .key').first().waitFor();await page.locator('#play').click();await page.locator('#review').click();
  check((await page.locator('#target').innerText())==='всё','Review fixture selects ё word');
  await page.locator('#answer').evaluate(input=>{
    input.dispatchEvent(new CompositionEvent('compositionstart',{bubbles:true,data:''}));input.value='compose-prefix';
    input.dispatchEvent(new InputEvent('input',{bubbles:true,isComposing:true,data:'compose-prefix'}));
  });
  check((await page.locator('#feedback').innerText()).includes('Reviewing'),'Preedit is not scored');
  await page.locator('#answer').evaluate(input=>{
    input.value='ВСЁ';input.dispatchEvent(new CompositionEvent('compositionend',{bubbles:true,data:'ВСЁ'}));
    input.dispatchEvent(new InputEvent('input',{bubbles:true,isComposing:false,data:'ВСЁ'}));
  });
  await page.waitForFunction(()=>document.querySelector('#answer').value==='всё');
  await page.keyboard.press('Enter');
  saved=await page.evaluate(()=>JSON.parse(localStorage.getItem('cantor-russian-words-v1')).progress);
  check(saved.total===2&&saved.stats['всё'].clean===2,'Synthetic Compose commit counted once, preedit excluded');
  // Phrase fixture verifies internal spaces do not submit prematurely.
  await page.evaluate(async()=>{
    const {freshState,recordAttempt}=await import('./core.mjs');const s=freshState();s.level=7;recordAttempt(s,'кто это');s.recent=[];
    localStorage.setItem('cantor-russian-words-v1',JSON.stringify({progress:s,preferences:{mode:'native',labels:true,personal:false}}));
  });
  await page.reload();await page.locator('#board .key').first().waitFor();await page.locator('#play').click();await page.locator('#review').click();
  await page.keyboard.insertText('кто ');
  check(await page.locator('#answer').inputValue()==='кто ','Internal phrase space preserved');
  await page.keyboard.insertText('это ');
  saved=await page.evaluate(()=>JSON.parse(localStorage.getItem('cantor-russian-words-v1')).progress);
  check(saved.total===2,'Final phrase space submits once');
  // Click assistance on a silent key is explicit and works.
  await page.locator('.key.assist-only').first().click();
  check((await page.locator('#answer').inputValue())==='ъ','Silent position supports mouse-assisted insertion');
  await page.locator('#answer').evaluate(input=>input.dispatchEvent(new FocusEvent('focus')));
  await page.evaluate(()=>window.dispatchEvent(new Event('blur')));
  check((await page.locator('#status').innerText()).includes('Paused'),'Window blur visibly pauses');
  await page.locator('#answer').blur();await page.locator('#answer').focus();
  check((await page.locator('#status').innerText()).includes('focused'),'Typing-field focus resumes');
  await page.setViewportSize({width:1280,height:900});
  check(await page.locator('#board').evaluate(el=>el.getBoundingClientRect().bottom<900),'Word and keyboard fit laptop viewport during play');
  await page.setViewportSize({width:390,height:844});
  check(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),'Narrow viewport has no page-wide horizontal overflow');
  await page.emulateMedia({colorScheme:'dark'});
  check(await page.evaluate(()=>getComputedStyle(document.documentElement).backgroundColor)==='rgb(18, 22, 28)','House dark theme applied');
  await page.emulateMedia({colorScheme:'light'});await page.setViewportSize({width:1280,height:900});
  const downloadWait=page.waitForEvent('download');await page.locator('#export').click();const download=await downloadWait;
  const chunks=[];for await (const chunk of await download.createReadStream())chunks.push(chunk);
  const bytes=chunks[0].constructor;
  const backup=JSON.parse(chunks.map(chunk=>chunk.toString()).join(''));
  check(backup.progress.total===2,'Export contains the current progress snapshot');
  await page.locator('#skip').click();
  await page.locator('#mode').selectOption('boo');await page.locator('#labels').uncheck();await page.locator('#personal').check();
  await page.evaluate(()=>{window.confirm=()=>true;});
  await page.locator('#import').setInputFiles({name:'progress.json',mimeType:'application/json',buffer:bytes.from(JSON.stringify(backup))});
  await page.waitForFunction(()=>document.querySelector('#status').textContent==='Progress imported.');
  check((await page.locator('#progress').innerText()).includes('2 attempts'),'Import restores progress after confirmation');
  check(await page.locator('#mode').inputValue()==='native'&&await page.locator('#labels').isChecked()&&!(await page.locator('#personal').isChecked()),'Import restores validated input, label and challenge preferences');
  await page.locator('#import').setInputFiles({name:'invalid.json',mimeType:'application/json',buffer:bytes.from('{"progress":{"version":99}}')});
  await page.waitForFunction(()=>document.querySelector('#status').textContent.startsWith('Import not applied:'));
  check((await page.locator('#progress').innerText()).includes('2 attempts'),'Invalid import leaves progress untouched');
  await page.evaluate(()=>localStorage.setItem('cantor-russian-words-v1','corrupt data'));
  await page.reload();await page.locator('#board .key').first().waitFor();
  check((await page.locator('#storage').innerText()).includes('not been overwritten'),'Corrupt saved data gets a visible recovery warning');
  await page.locator('#play').click();target=await page.locator('#target').innerText();await page.keyboard.insertText(target);await page.keyboard.press('Enter');
  check(await page.evaluate(()=>localStorage.getItem('cantor-russian-words-v1'))==='corrupt data','Recovery visit does not silently overwrite corrupt original');
  await page.evaluate(()=>localStorage.removeItem('cantor-russian-words-v1'));await page.reload();await page.locator('#board .key').first().waitFor();await page.locator('#play').click();
  check(errors.length===0,'No uncaught browser errors');check(remote.length===0,'No remote network requests');
  return {passed:results.length,results,errors,remote,limits:'Synthetic composition only; actual Cantor/host Compose hardware path not checked.'};
}
