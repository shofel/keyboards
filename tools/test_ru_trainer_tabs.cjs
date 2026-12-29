// Run with Playwright MCP browser_run_code_unsafe(filename). No npm dependency.
// Regression: two tabs of the trainer share one localStorage; a tab holding a
// stale in-memory snapshot used to overwrite newer progress written by the
// other tab ("stats jumped back after a page reload").
async (page) => {
  const results=[];
  const check=(condition,message)=>{if(!condition)throw Error(message);results.push(message);};
  const url='http://127.0.0.1:48917/';
  await page.addInitScript(()=>{Math.random=()=>0;});
  await page.goto(url);await page.locator('#board .key').first().waitFor();
  await page.evaluate(()=>localStorage.removeItem('cantor-russian-words-v1'));
  // Tab 2 opens before any progress exists, so its in-memory snapshot is empty.
  const tab2=await page.context().newPage();
  await tab2.addInitScript(()=>{Math.random=()=>0;});
  await tab2.goto(url);await tab2.locator('#board .key').first().waitFor();
  // Reload tab 1 so its in-memory snapshot restarts empty too.
  await page.reload();await page.locator('#board .key').first().waitFor();
  // Tab 1 plays three clean words; every finish() writes the whole blob.
  await page.locator('#play').click();
  for(let i=0;i<3;i++){
    const target=await page.locator('#target').innerText();
    await page.keyboard.insertText(target.toUpperCase());await page.keyboard.press('Space');
  }
  const saved1=await page.evaluate(()=>JSON.parse(localStorage.getItem('cantor-russian-words-v1')).progress.total);
  check(saved1===3,'Tab 1 saved 3 attempts');
  // Tab 2 enters play (toggles live only there) and flips a preference:
  // save() must not resurrect its stale empty snapshot.
  await tab2.locator('#play').click();
  await tab2.locator('#labels').click();
  const saved2=await tab2.evaluate(()=>JSON.parse(localStorage.getItem('cantor-russian-words-v1')).progress.total);
  check(saved2===3,'Tab 2 save() kept the newer progress (no stale overwrite)');
  // Reload tab 1: the visible stats must not jump back.
  await page.reload();await page.locator('#board .key').first().waitFor();
  check((await page.locator('#progress').innerText()).includes('3 attempts'),'Reload shows no jumped-back stats');
  console.log(results.join('\n'));
}
