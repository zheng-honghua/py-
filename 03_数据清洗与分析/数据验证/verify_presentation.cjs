// 项目根目录运行 node 03_数据清洗与分析/数据验证/verify_presentation.cjs，需启动本地 Flutter 服务。
const {chromium} = require("playwright");
const assert = require("node:assert/strict");
const {pathToFileURL} = require("node:url");
const path = require("node:path");
(async () => {
  const browser = await chromium.launch({channel: "msedge"});
  try {
    for (const [width,height,url] of [
      [1280,720,pathToFileURL(path.resolve("index.html")).href],
      [1920,1080,"http://127.0.0.1:8000/"]
    ]) {
      const page = await browser.newPage({viewport:{width,height},reducedMotion:"reduce"});
      page.setDefaultTimeout(5000);
      const errors=[];
      page.on("pageerror",e=>errors.push(e.message));
      await page.goto(url);
      await page.waitForSelector("#trend-chart canvas");
      // 从已由独立 CSV 核对脚本验证的明细重新汇总，不写死上次发布的数值。
      const expected = await page.evaluate(()=>{
        const {rows, regional_rows, modes}=window.HIRING_DATA;
        const bins=[0,0,0,0,0,0,0];
        for (const row of rows) if (row[3]!=null) bins[[100,150,200,250,300,350].filter(n=>row[3]>=n).length]++;
        return {count:rows.length, bins, modes:modes.map((_,i)=>rows.filter(r=>r[2]===i).length),
          sample:String(rows.filter(r=>r[0]===0&&r[1]===1).length),
          pairs:rows.filter(r=>r[3]!=null&&r[4]!=null).length,
          japan:Math.ceil(regional_rows.filter(r=>r.region==="JP").length/8)};
      });
      const slide = () => page.locator("body").getAttribute("data-slide");
      const click = selector => page.locator(selector).click();
      const series = id => page.evaluate(id=>echarts.getInstanceByDom(document.getElementById(id+"-chart")).getOption().series[0],id);
      for(const id of ["top","hn-overview","pay","coverage","method"]) {
        assert.equal(await slide(),id);
        await page.waitForTimeout(180);
        assert(await page.evaluate(()=>{
          const dock=document.querySelector(".dock").getBoundingClientRect();
          return dock.bottom<=innerHeight+1 && dock.right<=innerWidth+1 &&
            [...document.querySelectorAll(".chart")].filter(c=>c.clientWidth).every(c=>c.clientHeight>=140&&c.querySelector("canvas").width>0);
        }),id);
        await page.keyboard.press("ArrowRight");
      }
      await click("#orbit");
      const wave = ()=>page.locator("#wave").evaluate(c=>c.toDataURL());
      const before = await wave();
      await page.mouse.move(width*.71,height*.23);
      await page.mouse.down();
      await page.mouse.move(width*.79,height*.24,{steps:4});
      await page.mouse.up();
      assert(before!==await wave(),"星环拖动");
      await click("#surface");
      await click("#trend-bar");
      assert.equal((await series("trend")).type,"bar");
      assert.equal((await series("trend")).data.reduce((a,b)=>a+b),expected.count);
      assert.deepEqual((await series("mode")).data.map(d=>d.value),expected.modes);
      assert.deepEqual((await series("histogram")).data,expected.bins);
      await click("#trend-line");
      await click("#hero-trend");
      assert.equal(await slide(),"hn-overview");
      assert.notEqual(await page.inputValue("#month"),"");
      await page.selectOption("#month","0");
      await page.selectOption("#category","1");
      assert.equal(await page.innerText("#kpi-posts"),expected.sample);
      await click("#next");
      assert.equal(await slide(),"pay");
      assert.equal(await page.innerText("#kpi-posts"),expected.sample);
      await click("#deck-clear");
      await page.waitForFunction(n=>document.getElementById("kpi-posts").textContent===n,expected.count.toLocaleString("zh-CN"));
      assert.equal((await series("scatter")).data.length,expected.pairs);
      await click("#next");
      await page.selectOption("#region","JP");
      await click("#region-next");
      assert.equal(await page.innerText("#region-page"),"2 / "+expected.japan);
      if(url.startsWith("http")){
        const [download]=await Promise.all([page.waitForEvent("download"),click("#records-download")]);
        assert.equal(download.suggestedFilename(),"可用记录.csv");
      }
      await click("#switch-view");
      assert.equal(await slide(),null);
      await click("#switch-view");
      await click("#fullscreen");
      await page.waitForFunction(()=>!!document.fullscreenElement);
      await click("#fullscreen");
      await page.waitForFunction(()=>!document.fullscreenElement);
      if(url.startsWith("http")){
        await click('[data-section="top"]');
        await click("#autoplay");
        await page.waitForFunction(()=>document.body.dataset.slide==="hn-overview",null,{timeout:14500});
        await click("#autoplay");
        assert.equal(await page.getAttribute("#autoplay","aria-pressed"),"false");
      }
      assert.deepEqual(errors,[]);
      console.log(width+"×"+height, "PASS",url.startsWith("http")?"Flutter, CSV, autoplay":"offline");
      await page.close();
    }
  } finally { await browser.close(); }
})();
