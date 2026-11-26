// Requires playwright-core (CP8_BROWSER_MODULE) and Google Chrome.
const {chromium}=require(process.env.CP8_BROWSER_MODULE || '/tmp/day14-cp8-browser/node_modules/playwright-core');
(async()=>{
const [url,out,mode='generic']=process.argv.slice(2);
const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true,args:['--no-sandbox','--disable-dev-shm-usage','--enable-unsafe-swiftshader']});
try{
 const page=await browser.newPage({viewport:{width:1680,height:1100},deviceScaleFactor:1});
 await page.goto(url,{waitUntil:'domcontentloaded',timeout:60000});
 await page.waitForTimeout(mode==='grafana'?15000:7000);
 if(mode.startsWith('trace')){
  const chat=page.getByText(/^chat mock-llm-small$/);
  if(await chat.count())await chat.last().click();
  await page.waitForTimeout(500);
  if(mode==='trace-error'){
   const details=page.getByText('Details',{exact:true});
   if(await details.count())await details.last().click();
   await page.waitForTimeout(300);
   const logs=page.getByText(/^Logs/);
   if(await logs.count())await logs.first().click();
   await page.waitForTimeout(500);
  }
 }
 console.log((await page.locator('body').innerText()).slice(0,10000));
 await page.screenshot({path:out,fullPage:true});
 console.log('Captured '+out);
}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
