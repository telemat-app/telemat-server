// Renders the tiles for the Android app, three pixels to a dp: tiles.cjs <folder>
const { chromium } = require(process.env.PW);const fs=require("fs");(async()=>{const b=await chromium.launch({executablePath:"/usr/bin/google-chrome",args:["--headless=new"]});const p=await b.newPage();
for(const n of fs.readdirSync("out").filter(n=>n.endsWith(".svg"))){const s=fs.readFileSync("out/"+n,"utf8");const [width,height]=s.match(/width="(\d+)" height="(\d+)"/).slice(1).map(v=>v*3);await p.setViewportSize({width,height});
await p.setContent(`<body style="margin:0">${s.replace("<svg ",`<svg style="display:block;width:${width}px;height:${height}px" `)}`);await p.screenshot({omitBackground:true,path:process.argv[2]+"/"+n.replace("-","_").replace(".svg",".png")});}
await b.close();})();
