const {chromium}=require('/tmp/device-ui-check/node_modules/playwright');
const path=require('path');
(async()=>{
 const b=await chromium.launch({executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true});
 const p=await b.newPage({viewport:{width:1200,height:1000},deviceScaleFactor:2});const errors=[];p.on('pageerror',e=>errors.push(e.message));
 await p.goto('file:///Users/summer/Documents/ChatGPT/SIOT%20final/output/demo/SIOT Device_Seven_Day_Demo.html');
 await p.locator('#pose-hour').selectOption('18');
 const metadata=await p.evaluate(()=>({label:document.querySelector('#connection').textContent,day:document.querySelector('#day').value,hour:document.querySelector('#pose-hour').value,voice:document.querySelector('#voice-summary').textContent}));
 async function capture(name,selectors,width,extra=''){
  await p.evaluate(({selectors,width,extra})=>{
   document.querySelector('#print-snapshot')?.remove();document.querySelector('#snapshot-style')?.remove();
   const host=document.createElement('div');host.id='print-snapshot';host.style.cssText=`position:absolute;left:0;top:0;width:${width}px;padding:14px;background:#F6F8FC;z-index:99999`;
   for(const selector of selectors)host.append(document.querySelector(selector).cloneNode(true));
   document.body.append(host);const style=document.createElement('style');style.id='snapshot-style';style.textContent=`#print-snapshot header{padding:0 0 16px;display:block}#print-snapshot #connection{display:block;margin-top:8px;color:#176B60;font-size:20px}#print-snapshot section{margin:0}#print-snapshot .instrument{grid-template-columns:310px 1fr;gap:35px;padding:0 0 14px}#print-snapshot .chart-scroll{overflow:hidden}#print-snapshot svg{max-width:100%}#print-snapshot .analysis-chart{min-width:0}#print-snapshot .chart-note{max-width:none}#print-snapshot .ledger{max-height:none}#print-snapshot .ledger tr:nth-child(n+5){display:none}#print-snapshot .ledger thead tr{display:table-row}#print-snapshot .section-head h3{margin:0}#print-snapshot h3{margin-top:4px}${extra}`;document.head.append(style);
  },{selectors,width,extra});
  await p.locator('#print-snapshot').screenshot({path:path.resolve('output/report/assets/'+name+'.png')});
 }
 await capture('html_overview',['header','.instrument'],1000,'#print-snapshot{font-size:20px}#print-snapshot small,#print-snapshot .subtle,#print-snapshot dt{font-size:20px}#print-snapshot h1{font-size:30px}#print-snapshot dd{font-size:24px}#print-snapshot #freshness{display:none}');
 await capture('html_voice',['#voice-bars'],548);
 await capture('html_actions',['#action-bars'],548);
 await capture('html_pose',['#pose-chart'],1028,'#print-snapshot .analysis-chart text{font-size:21px}');
 await capture('html_events',['.ledger'],1028,'#print-snapshot table{font-size:20px}#print-snapshot td,#print-snapshot th{padding:7px 9px}');
 console.log(JSON.stringify({metadata,errors}));await b.close();if(errors.length)process.exit(1);
})();
