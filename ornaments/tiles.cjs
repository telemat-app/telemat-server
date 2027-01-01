// Renders the tiles for the Android app, three pixels to a dp: tiles.cjs <folder>
const { chromium } = require(process.env.PW);const fs=require("fs");(async()=>{const b=await chromium.launch({executablePath:"/usr/bin/google-chrome",args:["--headless=new"]});const c=await b.newContext({deviceScaleFactor:3});const p=await c.newPage();
for(const n of fs.readdirSync("out").filter(n=>n.endsWith(".svg"))){const s=fs.readFileSync("out/"+n,"utf8");const [,w,h]=s.match(/width="([\d.]+)" height="([\d.]+)"/);await p.setViewportSize({width:Math.ceil(+w),height:Math.ceil(+h)});
// A tile of a fractional size is stretched to whole dp.
await p.setContent(`<body style="margin:0">${s.replace("<svg ",`<svg preserveAspectRatio="none" style="display:block;width:${Math.round(+w)}px;height:${Math.round(+h)}px" `).replace(/ width="[\d.]+" height="[\d.]+"/,"")}`);await p.screenshot({path:process.argv[2]+"/"+n.replace("-","_").replace(".svg",".png"),clip:{x:0,y:0,width:Math.round(+w),height:Math.round(+h)}});}
await b.close();})();
