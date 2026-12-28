"use strict";

window.hiringExperience = (() => {
  const $ = id => document.getElementById(id);
  const number = new Intl.NumberFormat("zh-CN");

  function navigation() {
    const links = [...document.querySelectorAll("[data-section]")];
    const sections = links.map(link => $(link.dataset.section));
    const scroller = document.querySelector(".dashboard-scroll") || window;
    let frame = 0;
    function update() {
      frame = 0;
      if(document.body.classList.contains("deck")) return;
      const readingLine = document.querySelector(".navigation").getBoundingClientRect().bottom + 120;
      let active = 0;
      sections.forEach((section, index) => {
        if (section && !section.hidden && section.getBoundingClientRect().top <= readingLine) active = index;
      });
      const root = scroller === window ? document.documentElement : scroller;
      if (root.scrollTop > 0 && root.scrollTop + root.clientHeight >= root.scrollHeight - 2) {
        active = sections.length - 1;
      }
      document.querySelector(".navigation").style.setProperty("--progress",root.scrollTop/Math.max(1, root.scrollHeight-root.clientHeight));
      links.forEach((link, index) => {
        if (index === active) link.setAttribute("aria-current", "location");
        else link.removeAttribute("aria-current");
      });
    }
    function schedule() {
      if (!frame) frame = requestAnimationFrame(update);
    }
    scroller.addEventListener("scroll", schedule, { passive: true });
    new ResizeObserver(schedule).observe(document.querySelector("main"));
    const deepLink = sections.find(section => section && `#${section.id}` === location.hash);
    if (deepLink && !document.body.classList.contains("deck")) requestAnimationFrame(() => deepLink.scrollIntoView({ behavior: "instant" }));
    schedule();
  }

  // 装饰性三维波面：由远到近投影等间距的曲线，独立于实际数据与图表坐标。
  function waveScene() {
    const canvas = $("wave"), ctx = canvas.getContext("2d"), control = $("motion");
    if (!ctx) { control.parentElement.hidden = true; return; }
    const reduced = matchMedia("(prefers-reduced-motion: reduce)");
    let playing = !reduced.matches, visible = true, raf = 0, last = 0, t = 0;
    let w, h, px = 0, py = 0, xAim = 0, yAim = 0, scroll = 0;
    const exp = x => Math.exp(-x*x);
    // 固定种子让星点在暂停、缩放窗口时保持相对位置。
    let seed = 461;
    const random = () => (seed = seed*16807 % 2147483647) / 2147483647;
    const dust = Array.from({length:920}, () => [random(),random(),random()]);
    const hero = $("top");
    let orbit=false, blend=0, yaw=0, pitch=0, drag=null;
    // 把波面上的采样点逐一映射到扭曲的环面，旋转三维坐标后作透视投影。
    function torus(i, n, z, tilt, spin) {
      const u=i/n*2*Math.PI, v=z*2*Math.PI;
      const radius=.68+.24*Math.cos(v)+.06*Math.sin(3*u+t);
      const x=radius*Math.cos(u), y=radius*Math.sin(u);
      const depth=.24*Math.sin(v)+.22*Math.cos(3*u+t*.8);
      const ry=y*Math.cos(tilt)-depth*Math.sin(tilt);
      const rz=y*Math.sin(tilt)+depth*Math.cos(tilt);
      const size=Math.min(w*.21,h*.42)*3/(3+rz);
      return [w*.715+size*(x*Math.cos(spin)-ry*Math.sin(spin)),
              h*(.475+scroll*.2)+size*(x*Math.sin(spin)+ry*Math.cos(spin))];
    }
    function paint() {
      if(!w || !h)return;
      ctx.clearRect(0,0,w,h);
      const glow = ctx.createRadialGradient(w*.73,h*.55,0,w*.73,h*.55,w*.43);
      glow.addColorStop(0,"#092878"); glow.addColorStop(.5,"#071539"); glow.addColorStop(1,"#06091100");
      ctx.fillStyle=glow;ctx.fillRect(0,0,w,h);
      const step=w/16;
      ctx.beginPath();
      for(let i=5;i<17;i++){
        const x=Math.round(i*step)+.5;
        ctx.moveTo(x,0); ctx.lineTo(x,h);
      }
      for(let y=.5;y<h;y+=Math.round(step)) {ctx.moveTo(.3*w,y);ctx.lineTo(w,y);}
      ctx.strokeStyle="#6593ff19";ctx.lineWidth=1;ctx.stroke();
      ctx.fillStyle="#97bcff";
      for(const [u,v,z] of dust) {
        const x=(.31+.72*u)*w+(px*22+t*1.3)*z;
        const y=v*h+(py*23+scroll*42)*z+Math.sin(t+24*u)*6*z;
        ctx.globalAlpha=z*z*.8;
        ctx.fillRect(x%w,y,z*1.8,z*1.8);
      }
      ctx.globalAlpha=1;
      for (const [a,b] of [[7,1],[10,2],[14,1],[15,4],[8,5],[12,4],[6,3]]) {
        const x=Math.round(a*step),y=b*Math.round(step);
        ctx.fillStyle="#a3c7ff8c"; ctx.fillRect(x-4,y,9,1);ctx.fillRect(x,y-4,1,9);
      }
      const lines=112, slices=Math.round(w*.78/4);
      const rows=[];
      const tilt=.84+pitch+py*.41+.24*Math.sin(t*.7), spin=-.5+yaw+px*.32+t*.24;
      const mix=blend*blend*(3-2*blend);
      for(let j=0;j<=lines;j++){
        const z=j/lines, scale=1/(1.35-.55*z), points=[];
        for(let i=0;i<=slices;i++){
          const u=.22+i*.86/slices;
          const x=.71+(u-.71)/scale-px*(z-.5)*.073;
          const q=x-.32*z;
          const ridge=.49*exp((q-.635-.035*Math.sin(t*.83))/.115)
            +.28*exp((q-.388+.04*Math.cos(t))/.11)
            +.39*exp((q-.89+.05*Math.sin(t*.68))/.14);
          const y=.54+z*.36+scroll*(.13+.12*z)+scale*(
            .064*Math.sin(x*19+z*6+t*.62)+.052*Math.cos(x*10-z*5-t)
            -ridge*(.89+.28*Math.sin(z*6+t*.76)) + py*.1*(z-.42));
          const sx=u*w;
          if (mix>0) {
            const [ox,oy]=torus(i,slices,z,tilt,spin);
            points.push(sx+(ox-sx)*mix, y*h+(oy-y*h)*mix);
          } else points.push(sx,y*h);
        }
        rows.push(points);
      }

      ctx.globalCompositeOperation="lighter";
      for(let j=0;j<=lines;j++){
        const z=j/lines,row=rows[j];
        ctx.beginPath();
        for(let i=0;i<row.length;i+=2)ctx.lineTo(row[i],row[i+1]);
        const peak=exp((z-.38)/.096),front=exp((z-.82)/.14);
        ctx.strokeStyle='rgba('+Math.round(11+37*peak)+','+Math.round(64+76*peak+26*front)+',255,'+(.23+.56*peak+.43*front)+')';
        ctx.globalAlpha=1-.44*mix;ctx.lineWidth=.76+.23*peak;ctx.stroke();
        if(j%2===0){
          ctx.fillStyle='rgba(110,177,255,'+(.35+.45*front)+')';
          for(let i=0;i<row.length;i+=4)ctx.fillRect(row[i],row[i+1],1.2,1.2);
        }
      }
      ctx.globalAlpha=1;
      ctx.globalCompositeOperation="source-over";
      const fade=ctx.createLinearGradient(0,0,w,0);
      fade.addColorStop(0,"#07090e");fade.addColorStop(.32,"#07090e");
      if (document.body.classList.contains("deck")) fade.addColorStop(.45,"#07090ec9");
      fade.addColorStop(.57,"#07090e00");
      ctx.fillStyle=fade;ctx.fillRect(0,0,w,h);
    }
    // 离开首屏或切换标签页时停止绘制，避免和图表争用资源。
    function loop(now){
      raf=0;
      if(!playing||!visible||document.hidden)return;
      if(now-last>=32){
        const dt=Math.min(64,now-last); last=now;
        if (!drag) t+=dt*.00055;
        blend=Math.min(1,Math.max(0,blend+(orbit?1:-1)*dt/900));
        px+=(xAim-px)*.09;py+=(yAim-py)*.09;
        scroll=h?Math.max(0,-hero.getBoundingClientRect().top/h):0;
        paint();
      }
      raf=requestAnimationFrame(loop);
    }
    function sync(){
      if(!playing && blend!==Number(orbit)){blend=Number(orbit);paint();}
      control.classList.toggle("paused",!playing);
      control.title=playing?"暂停背景动画":"播放背景动画";
      control.setAttribute("aria-label",control.title);
      if(!raf)raf=requestAnimationFrame(loop);
    }
    new ResizeObserver(()=>{
      w=canvas.clientWidth;h=canvas.clientHeight;
      const ratio=Math.min(2,devicePixelRatio,2500/w);
      if(!w || !h)return;
      canvas.width=w*ratio;canvas.height=h*ratio;
      ctx.setTransform(ratio,0,0,ratio,0,0);paint();
    }).observe(hero);
    for(const id of ["surface","orbit"]) $(id).addEventListener("click",()=>{
      orbit=id==="orbit";
      canvas.classList.toggle("orbit",orbit);
      $("surface").setAttribute("aria-pressed",String(!orbit));
      $("orbit").setAttribute("aria-pressed",String(orbit));
      if(!playing){blend=Number(orbit);paint();}
    });
    canvas.addEventListener("pointerdown",e=>{
      if(!orbit)return;
      drag=[e.clientX,e.clientY,yaw,pitch];
      canvas.setPointerCapture(e.pointerId);
    });
    canvas.addEventListener("lostpointercapture",()=>{drag=null});
    hero.addEventListener("pointermove",e=>{
      if(drag){
        yaw=drag[2]+(e.clientX-drag[0])*.01;
        pitch=drag[3]+(e.clientY-drag[1])*.01;
        if(!playing)paint();
        return;
      }
      xAim=e.clientX/w*2-1; yAim=(e.clientY-hero.getBoundingClientRect().top)/h*2-1;
    });
    hero.addEventListener("pointerleave",()=>{xAim=yAim=0});
    control.addEventListener("click",()=>{playing=!playing;sync()});
    reduced.addEventListener("change",()=>{playing=!reduced.matches;sync()});
    new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;sync()}).observe(hero);
    document.addEventListener("visibilitychange",sync);
    sync();
  }

  /** 首屏按主题月份汇总全部 HN 帖子，点击月份联动主图，首屏自身保持全量。 */
  function preview(payload, filters, deck) {
    const { months, rows, summary } = payload;
    if (!months.length) return;
    const counts = Array(months.length).fill(0);
    rows.forEach(([month]) => counts[month]++);
    $("hero-count").textContent = number.format(rows.length);
    $("hero-period").textContent = `${months[0]} — ${months.at(-1)}`;
    $("summary-count").textContent = number.format(summary?.usable_total ?? rows.length);
    $("summary-sources").textContent = number.format(Object.keys(summary?.usable_by_region ?? { HN: 0 }).length);
    $("summary-months").textContent = number.format(months.length);
    const element = $("hero-trend");
    if(summary) {
      // 日期只来自本批次记录，刷新网页不会改变快照时间。
      if (summary.capture_end_cn) {
        const end = summary.capture_end_cn.slice(0,16).replace("T"," ");
        $("edition-period").textContent = "采集截至 " + end + "（北京时间）";
        $("regional-period").textContent = "地区采集日 " + summary.capture_start_cn.slice(0,10) + "（北京时间） · 保留原币种";
        $("hero-period").textContent += "   /   更新 " + end.slice(0,10);
      }
      $("nav-download").href = $("records-download").href;
      $("nav-download").hidden = false;
    }
    const chart = echarts.init(element, null, { renderer: "canvas" });
    chart.setOption({
      animation: !matchMedia("(prefers-reduced-motion: reduce)").matches,
      animationDuration: 420,
      color: ["#a5c5ff"],
      textStyle: { fontFamily: getComputedStyle(document.body).fontFamily },
      grid: {left: 4, right: 5, top: 7, bottom: 5},
      xAxis: {type:"category",data:months,show:false,boundaryGap:false},
      yAxis: {type:"value",show:false,scale:true},
      tooltip: {trigger:"axis",confine:false,appendToBody:true,backgroundColor:"#141b29",borderColor:"#304975",
        textStyle:{color:"#fff",fontSize:12},valueFormatter:value=>number.format(value)+" 帖"},
      series:[{type:"line",name:"技术招聘帖",data:counts,showSymbol:false,
        lineStyle:{color:"#548aff",width:1.8},areaStyle:{color:new echarts.graphic.LinearGradient(0,0,0,1,[
          {offset:0,color:"#386eff80"},{offset:1,color:"#2455fd00"}
        ])}
      }]
    });
    chart.getZr().on("click", ({offsetX}) => {
      const dataIndex = chart.convertFromPixel({xAxisIndex:0},offsetX);
      if (!Number.isInteger(dataIndex) || dataIndex<0 || dataIndex>=months.length) return;
      filters.month(dataIndex);
      deck.showTrends();
    });
    new ResizeObserver(() => { if(element.clientWidth)chart.resize(); }).observe(element);
  }

  // 同一套图表在大屏与长页间重排，切页时保留已选的筛选项与地区分页。
  function presentation() {
    const links = [...document.querySelectorAll(".chapter-nav a")];
    const ids = links.map(a=>a.dataset.section);
    const scroller = document.querySelector(".dashboard-scroll") || window;
    const root = document.body;
    let deck = new URLSearchParams(location.search).get("view") !== "report";
    let page = Math.max(0, ids.indexOf(location.hash.slice(1)));
    let timer;
    const buttons = links.map((link,i)=>{
      const button=document.createElement("button");
      button.setAttribute("aria-label",link.textContent);
      button.onclick=()=>go(i);
      $("steps").append(button);
      return button;
    });
    function cycle(on) {
      clearInterval(timer);
      timer=on?setInterval(()=>{if (!document.hidden)go(page+1,true)},12000):null;
      $("autoplay").setAttribute("aria-pressed",String(on));
      $("autoplay").querySelector("span").textContent=on?"暂停":"轮播";
      root.classList.toggle("cycling",on);
    }
    function go(i,auto=false) {
      if(!auto)cycle(false);
      page=(i+ids.length)%ids.length;
      const id=ids[page];
      root.classList.toggle("deck",deck);
      $("switch-view").textContent=deck?"滚动版":"大屏演示";
      const nextUrl = new URL(location.href);
      if(deck)nextUrl.searchParams.delete("view");else nextUrl.searchParams.set("view","report");
      nextUrl.hash = id==="top"?"":id;
      if (location.href!==nextUrl.href && location.protocol!=="file:")history.replaceState(null,"",nextUrl);
      if (!deck) {
        delete root.dataset.slide;
        $(id).scrollIntoView({behavior:"instant"});
        window.dispatchEvent(new Event("resize"));
        return;
      }
      root.dataset.slide=id;
      scroller.scrollTo({top:0,behavior:"instant"});
      links.forEach((link,n)=>{
        if(n===page)link.setAttribute("aria-current","page");
        else link.removeAttribute("aria-current");
        buttons[n].setAttribute("aria-pressed",String(n===page));
      });
      $("slide-no").textContent="0"+(page+1)+" / 05";
      $("slide-name").textContent=links[page].textContent;
      const reduced=matchMedia("(prefers-reduced-motion: reduce)").matches;
      if(!reduced)document.querySelector("main").animate(
        [{opacity:.4,transform:"translateY(10px)"},{opacity:1,transform:"none"}],
        {duration:400,easing:"ease-out"});
      requestAnimationFrame(()=>{
        document.querySelectorAll(".chart,#hero-trend").forEach(el=>{
          if(el.clientWidth) echarts.getInstanceByDom(el)?.resize();
        });
      });
    }
    $("previous").onclick=()=>go(page-1);
    $("next").onclick=()=>go(page+1);
    $("switch-view").onclick=()=>{
      if (!deck)page=Math.max(0,links.findIndex(a=>a.hasAttribute("aria-current")));
      deck=!deck;go(page);
    };
    $("autoplay").onclick=()=>cycle(!timer);
    $("deck-clear").onclick=()=>$("reset").click();
    const full=$("fullscreen");
    full.onclick=async()=>{
      try {
        if(document.fullscreenElement)await document.exitFullscreen();
        else await document.documentElement.requestFullscreen();
      } catch {full.title="请使用浏览器全屏快捷键";}
    };
    document.addEventListener("fullscreenchange",()=>{
      full.title=document.fullscreenElement?"退出全屏":"进入全屏";
      full.setAttribute("aria-label",full.title);
    });
    document.addEventListener("click",e=>{
      if(!deck)return;
      const link=e.target.closest("a[href^='#']");
      if(link){
        const target=link.hash.slice(1);
        if(target==="region"){e.preventDefault();return}
        const n=ids.indexOf(target==="overview"?"hn-overview":target);
        if(n>=0){e.preventDefault();go(n)}
      }
      if(timer && e.target.closest("main"))cycle(false);
    });
    document.addEventListener("keydown",e=>{
      if(!deck || e.altKey || e.ctrlKey || e.metaKey || e.target.closest("select,input,textarea"))return;
      const dir={ArrowLeft:-1,ArrowRight:1,PageUp:-1,PageDown:1,ArrowUp:-1,ArrowDown:1}[e.key];
      if(dir){e.preventDefault();go(page+dir)}
    });
    let wheelTime=0, distance=0;
    document.addEventListener("wheel",e=>{
      if(!deck||e.ctrlKey||e.target.closest("#scatter-chart,select,.regional-jobs,.source-links")||Math.abs(e.deltaY)<4)return;
      const now=performance.now();
      if(now-wheelTime<740)return;
      distance+=e.deltaY*(e.deltaMode===1?24:1);
      if(Math.abs(distance)>=65){
        go(page+Math.sign(distance));wheelTime=now;distance=0;
      }
    },{passive:true});
    go(page);
    return {showTrends:()=>deck?go(1):$("hn-overview").scrollIntoView()};
  }

  function mount(payload, filters) {
    const deck=presentation();
    navigation();
    waveScene();
    const reveal = new IntersectionObserver(entries => {
      for (const entry of entries) if (entry.isIntersecting) {
        entry.target.classList.add("revealed");
        reveal.unobserve(entry.target);
      }
    });
    document.querySelectorAll(".section-head,.metrics,.chart-card,.method-grid,.region-browser,.coverage-card").forEach(el=>reveal.observe(el));
    preview(payload, filters, deck);
  }

  return { mount };
})();
