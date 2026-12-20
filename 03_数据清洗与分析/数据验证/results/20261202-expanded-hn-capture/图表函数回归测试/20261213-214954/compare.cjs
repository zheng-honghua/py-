const {chromium}=require('playwright'),fs=require('fs');
(async()=>{
const b=await chromium.launch({executablePath:'/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge'});
try{
for(const [name,url] of [['offline',require('url').pathToFileURL(process.cwd()+'/index.html').href],['flutter','http://127.0.0.1:8000/']]){
const p=await b.newPage({viewport:{width:1440,height:900},reducedMotion:'reduce'});
const errors=[];p.on('pageerror',e=>errors.push(e.message))
await p.goto(url);await p.waitForSelector('#timeline-chart canvas',{timeout:10000});
const results=[];
for(const [id,value] of [['',''],['month','0'],['category','1'],['mode','3'],['reset','']]){
if(id==='reset')await p.evaluate(()=>document.querySelector('#reset').click());
else if(id)await p.selectOption('#'+id,value);
await p.waitForTimeout(230);
results.push(await p.evaluate(()=>['hero-trend',...Object.keys(HIRING_DATA.options).map(x=>x+'-chart')].map(id=>{
const c=echarts.getInstanceByDom(document.getElementById(id)),o=c.getOption();
return [id,o.series.map(x=>x.data),o.xAxis?.map(x=>x.data),o.yAxis?.map(x=>x.data),o.timeline?.[0]?.data,c.getDataURL()]})));
}
if(errors.length)throw Error(errors.join(' '));
fs.writeFileSync('/tmp/hire-fn/'+name+process.argv[2],JSON.stringify(results));console.log(name,results.map(s=>s[1][1][0].reduce((a,b)=>a+b,0)));
await p.close()
}
}finally{await b.close()}
})()
