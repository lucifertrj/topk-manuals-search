const {chromium}=require('playwright');const path=require('path');const fs=require('fs');
(async()=>{const mode=process.argv[2];const b=await chromium.launch();const pg=await b.newPage({viewport:{width:1920,height:1080},deviceScaleFactor:1});
await pg.goto('file://'+path.resolve('video.html'));await pg.evaluate(()=>document.fonts.ready);
await pg.waitForFunction(()=>[...document.images].every(i=>i.complete&&i.naturalWidth>0));
if(mode==='stills'){fs.mkdirSync('stills',{recursive:true});for(const t of process.argv.slice(3)){await pg.evaluate(t=>render(+t),t);await pg.screenshot({path:`stills/t${t}.jpg`,type:'jpeg',quality:80});}
 const r=await pg.evaluate(()=>{const f=e=>{const q=document.getElementById(e).getBoundingClientRect();return [q.x,q.y,q.width,q.height]};render(4);return {cV:f('cV'),ask:f('ask'),panel:f('panel')}});console.log(JSON.stringify(r));}
else{fs.mkdirSync('frames',{recursive:true});const N=600;for(let i=0;i<N;i++){await pg.evaluate(t=>render(t),i/30);await pg.screenshot({path:`frames/f${String(i).padStart(4,'0')}.jpg`,type:'jpeg',quality:92});}}
await b.close();})();
