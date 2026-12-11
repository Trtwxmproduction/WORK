/* =====================================================================
   VibeCut Color Studio — módulo isolado de graduação de cor (global VCS)
   Interface documentada:
     VCS.isActive(grade)                    -> bool
     VCS.drawProcessed(ctx, el, sx,sy,sw,sh, dx,dy,dw,dh, grade, quality)
                                            -> desenha o frame gradado
     VCS.processImageData(img, grade, k)    -> muta pixels
     VCS.parseCube(text)                    -> LUT 3D {size, data}
     VCS.applyLUT(img, lut)                 -> aplica LUT por pixel
     VCS.builtInPresets / VCS.customPresets() / saveCustom / deleteCustom / renameCustom
     VCS.gradeWarnings(grade)               -> avisos
   O módulo não toca na timeline: recebe o elemento de mídia e um objeto
   grade (por clipe) e desenha o resultado. O export usa o mesmo caminho
   do preview (drawFrame -> paintClip), garantindo paridade.
   ===================================================================== */
(function(){
'use strict';
var P0=null; // grade nula padrão
function defGrade(){return{on:false,strength:1,ex:0,con:0,sat:0,vib:0,temp:0,tint:0,hi:0,sh:0,wh:0,bl:0,bw:0,bwWarm:0,bwContrast:0,duoOn:0,duoA:'#1a2a6c',duoB:'#ff9a56',duoAmt:.5,biOn:0,biS:'#2a4d69',biH:'#ff8c69',biAmt:.5,bleach:0,glow:0,glowTint:'#ffd9a0',soft:0,fog:0,halation:0,grain:0,vig:0,vigSoft:.55,sun:0,skylight:0,gradOn:0,gradStrength:.4,gradPos:.5,gradType:'nd',solar:0,lut:null}}
function isActive(g){ if(!g||!g.on)return false; var d=defGrade(),k; for(k in d){ if(k==='on'||k==='strength'||k==='duoA'||k==='duoB'||k==='biS'||k==='biH'||k==='glowTint'||k==='gradType'||k==='lut')continue; if((g[k]||0)!==0)return true } return !!(g.lut&&g.lut.size) }
function clamp255(v){return v<0?0:v>255?255:v}
function hex2rgb(h){h=(h||'#000').replace('#','');if(h.length===3)h=h[0]+h[0]+h[1]+h[1]+h[2]+h[2];var n=parseInt(h,16);return[(n>>16)&255,(n>>8)&255,n&255]}
/* ---------- LUT .cube ---------- */
function parseCube(text){
 var lines=text.split(/\r?\n/),size=0,data=[],i;
 for(i=0;i<lines.length;i++){
  var L=lines[i].trim(); if(!L||L[0]==='#')continue;
  if(L.indexOf('LUT_3D_SIZE')===0){size=+L.split(/\s+/)[1];continue}
  if(L.indexOf('LUT_1D_SIZE')===0)return null; // 1D não suportado
  if(/^[A-Z_]/.test(L))continue;
  var p=L.split(/\s+/); if(p.length<3)continue;
  var r=+p[0],g=+p[1],b=+p[2]; if(isNaN(r)||isNaN(g)||isNaN(b))continue;
  data.push([r,g,b]);
 }
 if(!size||data.length<size*size*size)return null;
 return{size:size,data:data};
}
function lutIdx(lut,r,g,b){
 var s=lut.size-1;
 var ri=Math.min(s,Math.max(0,Math.round(r/255*s))),gi=Math.min(s,Math.max(0,Math.round(g/255*s))),bi=Math.min(s,Math.max(0,Math.round(b/255*s)));
 var e=lut.data[(ri*lut.size+gi)*lut.size+bi];
 return e?[e[0]*255,e[1]*255,e[2]*255]:[r,g,b];
}
/* ---------- processamento por pixel ---------- */
function processImageData(img,g,k){
 var d=img.data,n=d.length,i;
 var ex=Math.pow(2,g.ex*1.2),con=1+g.con, hi=g.hi, sh=g.sh, wh=g.wh, bl=g.bl;
 var temp=g.temp,tint=g.tint,sat=1+g.sat,vib=g.vib,k2=k;
 var bw=g.bw,bwWarm=g.bwWarm,bwc=g.bwContrast;
 var duo=g.duoOn?g.duoAmt*k2:0, duoA=hex2rgb(g.duoA),duoB=hex2rgb(g.duoB);
 var bi=g.biOn?g.biAmt*k2:0, biS=hex2rgb(g.biS),biH=hex2rgb(g.biH);
 var bleach=g.bleach*k2, solar=g.solar*k2;
 var lut=g.lut&&g.lut.size?g.lut:null, lutMix=lut?(g.lutMix!==undefined?g.lutMix:1):0;
 for(i=0;i<n;i+=4){
  var r=d[i],gg=d[i+1],b=d[i+2];
  var or_=r,og=gg,ob=b;
  /* white balance: temperatura e tint */
  if(temp){r+=temp*40;b-=temp*40}
  if(tint){gg+=-tint*30;r+=tint*10;b+=tint*10}
  /* exposição */
  if(g.ex){r*=ex;gg*=ex;b*=ex}
  /* blacks/whites */
  if(bl){var lb=bl*36;r+=lb*(1-r/255);gg+=lb*(1-gg/255);b+=lb*(1-b/255)}
  if(wh){var lw=wh*36;r+=lw*(r/255);gg+=lw*(gg/255);b+=lw*(b/255)}
  /* realces e sombras (suaves, sem clip duro) */
  if(hi){var mx=Math.max(r,gg,b)/255;var wH=hi*70*mx*mx;r+=wH;gg+=wH;b+=wH}
  if(sh){var mn=1-Math.min(r,gg,b)/255;var wS=sh*70*mn*mn;r+=wS;gg+=wS;b+=wS}
  /* contraste em torno do cinza médio */
  if(g.con){r=(r-128)*con+128;gg=(gg-128)*con+128;b=(b-128)*con+128}
  /* saturação e vibrance (vibrance preserva tons já saturados) */
  var l=.2126*r+.7152*gg+.0722*b;
  if(vib){var mx2=Math.max(r,gg,b),mn2=Math.min(r,gg,b);var s0=(mx2-mn2)/255;var vv=vib*(1-s0)*1.4;r+= (r-l)*vv;gg+=(gg-l)*vv;b+=(b-l)*vv}
  if(g.sat){r=l+(r-l)*sat;gg=l+(gg-l)*sat;b=l+(b-l)*sat}
  /* solarização parcial */
  if(solar){var th=128;r=r<th?r:(255-r)*solar+r*(1-solar);gg=gg<th?gg:(255-gg)*solar+gg*(1-solar);b=b<th?b:(255-b)*solar+b*(1-solar)}
  /* duotone (colorize) */
  if(duo){var l2=l/255;r=or_*(1-duo)+(duoA[0]+(duoB[0]-duoA[0])*l2)*duo+or_*0;gg=og*(1-duo)+(duoA[1]+(duoB[1]-duoA[1])*l2)*duo;b=ob*(1-duo)+(duoA[2]+(duoB[2]-duoA[2])*l2)*duo;l=.2126*r+.7152*gg+.0722*b}
  /* bicolor: sombras frias, realças quentes */
  if(bi){var l3=l/255,wB=1-l3;r=r*(1-bi)+(biS[0]*wB+biH[0]*l3)*bi;gg=gg*(1-bi)+(biS[1]*wB+biH[1]*l3)*bi;b=b*(1-bi)+(biS[2]*wB+biH[2]*l3)*bi}
  /* bleach bypass: contraste + desc saturação parcial nos médios */
  if(bleach){var l4=.2126*r+.7152*gg+.0722*b;r=r*(1-bleach*.6)+l4*bleach*.6;gg=gg*(1-bleach*.6)+l4*bleach*.6;b=b*(1-bleach*.6)+l4*bleach*.6;var cc=1+bleach*.9;r=(r-128)*cc+128;gg=(gg-128)*cc+128;b=(b-128)*cc+128}
  /* preto e branco com tom */
  if(bw){var lt=.299*r+.587*gg+.114*b;lt=(lt-128)*(1+bwc)+128;
   if(bwWarm){var warm=bwWarm;var tr=lt+warm*26,tb=lt-warm*26;r=r*(1-bw)+tr*bw;gg=gg*(1-bw)+lt*bw;b=b*(1-bw)+tb*bw}
   else{r=r*(1-bw)+lt*bw;gg=gg*(1-bw)+lt*bw;b=b*(1-bw)+lt*bw}}
  /* LUT */
  if(lut){var lc=lutIdx(lut,clamp255(r),clamp255(gg),clamp255(b));r=r*(1-lutMix)+lc[0]*lutMix;gg=gg*(1-lutMix)+lc[1]*lutMix;b=b*(1-lutMix)+lc[2]*lutMix}
  /* mistura com original pela força global */
  d[i]=or_+(r-or_)*k2; d[i+1]=og+(gg-og)*k2; d[i+2]=ob+(b-ob)*k2;
 }
}
/* ---------- canvas de trabalho (reutilizado) ---------- */
var PC=null,PCX=null,NOISE=null;
function procCanvas(w,h){
 if(!PC){PC=document.createElement('canvas');PCX=PC.getContext('2d',{willReadFrequently:true})}
 if(PC.width!==w||PC.height!==h){PC.width=w;PC.height=h}
 return PC;
}
function noiseTile(){
 if(NOISE)return NOISE;
 NOISE=document.createElement('canvas');NOISE.width=128;NOISE.height=128;
 var cx=NOISE.getContext('2d'),im=cx.createImageData(128,128),d=im.data,i;
 for(i=0;i<d.length;i+=4){var v=110+Math.random()*90;d[i]=d[i+1]=d[i+2]=v;d[i+3]=255}
 cx.putImageData(im,0,0);return NOISE;
}
function overlay(ctx,W,H,g){
 /* efeitos compostos por cima do frame gradado, dentro do espaço do clipe */
 var k=g.strength!==undefined?g.strength:1;
 ctx.save();
 if(g.glow>0||g.soft>0){
  /* glow suave: cópia desfocada misturada por cima */
  ctx.globalCompositeOperation=g.soft>0&&g.glow===0?'source-over':'screen';
  ctx.globalAlpha=clamp(Math.max(g.glow,g.soft)*k*.5,0,.85);
  ctx.filter='blur('+Math.round(Math.max(6,W/90))+'px)';
  try{ctx.drawImage(ctx.canvas,0,0)}catch(e){}
  ctx.filter='none';
  if(g.glowTint&&g.glow>0){ctx.globalCompositeOperation='soft-light';ctx.globalAlpha=g.glow*k*.4;ctx.fillStyle=g.glowTint;ctx.fillRect(0,0,W,H)}
 }
 if(g.halation>0){
  ctx.globalCompositeOperation='screen';ctx.globalAlpha=clamp(g.halation*k*.45,0,.7);
  ctx.filter='blur('+Math.round(Math.max(8,W/60))+'px) brightness(1.2) saturate(1.6) sepia(.5)';
  try{ctx.drawImage(ctx.canvas,0,0)}catch(e){}
  ctx.filter='none';
 }
 if(g.fog>0){
  ctx.globalAlpha=clamp(g.fog*k*.35,0,.6);ctx.fillStyle='#dfe6ee';
  if(ctx.filter!==undefined)ctx.filter='blur('+Math.round(Math.max(4,W/160))+'px)';
  try{ctx.drawImage(ctx.canvas,0,0)}catch(e){}
  ctx.filter='none';
 }
 if(g.sun>0){ctx.globalCompositeOperation='soft-light';ctx.globalAlpha=clamp(g.sun*k*.5,0,.7);var sg=ctx.createLinearGradient(0,0,0,H);sg.addColorStop(0,'#ffb347');sg.addColorStop(1,'#ff7e5f');ctx.fillStyle=sg;ctx.fillRect(0,0,W,H)}
 if(g.skylight>0){ctx.globalCompositeOperation='soft-light';ctx.globalAlpha=clamp(g.skylight*k*.4,0,.6);var kg=ctx.createLinearGradient(0,0,0,H);kg.addColorStop(0,'#7ec8ff');kg.addColorStop(1,'#3a6ea5');ctx.fillStyle=kg;ctx.fillRect(0,0,W,H)}
 if(g.gradOn){
  var gp=g.gradPos||.5,gs=(g.gradStrength||.4)*k;
  var lg=ctx.createLinearGradient(0,0,0,H),c1,c2;
  if(g.gradType==='fog'){c1='rgba(223,230,238,'+(gs*.55)+')';c2='rgba(223,230,238,0)'}
  else if(g.gradType==='warm'){c1='rgba(255,170,90,'+(gs*.45)+')';c2='rgba(255,170,90,0)'}
  else{c1='rgba(0,0,0,'+(gs*.5)+')';c2='rgba(0,0,0,0)'}
  if(gp>.5){lg.addColorStop(0,c2);lg.addColorStop(clamp(gp,0,1),c1);lg.addColorStop(1,c1)}
  else{lg.addColorStop(0,c1);lg.addColorStop(clamp(gp,0,1),c1);lg.addColorStop(1,c2)}
  ctx.globalCompositeOperation='source-over';ctx.globalAlpha=1;ctx.fillStyle=lg;ctx.fillRect(0,0,W,H);
 }
 if(g.vig>0){
  var R=Math.sqrt(W*W+H*H)/2,vg=ctx.createRadialGradient(W/2,H/2,R*(1-g.vigSoft-.35),W/2,H/2,R*1.02);
  vg.addColorStop(0,'rgba(0,0,0,0)');vg.addColorStop(1,'rgba(0,0,0,'+clamp(g.vig*k*.85,0,.92)+')');
  ctx.globalCompositeOperation='source-over';ctx.globalAlpha=1;ctx.fillStyle=vg;ctx.fillRect(0,0,W,H);
 }
 if(g.grain>0){
  ctx.globalCompositeOperation='overlay';ctx.globalAlpha=clamp(g.grain*k*.5,0,.6);
  var nz=noiseTile();
  var pat=ctx.createPattern(nz,'repeat');
  ctx.fillStyle=pat;ctx.fillRect(0,0,W,H);
 }
 ctx.restore();
}
/* ---------- API principal: desenha elemento com grade ---------- */
var PROC_W=480;
function drawProcessed(ctx,el,sx,sy,sw,sh,dx,dy,dw,dh,g,quality){
 var full=quality==='full';
 var pw=full?Math.min(1280,Math.max(320,Math.round(dw))):PROC_W;
 var ph=Math.max(16,Math.round(pw*(sh/sw)));
 var pc=procCanvas(pw,ph);
 var cx2=PCX;
 cx2.clearRect(0,0,pw,ph);
 try{cx2.drawImage(el,sx,sy,sw,sh,0,0,pw,ph)}catch(e){ try{ctx.drawImage(el,sx,sy,sw,sh,dx,dy,dw,dh)}catch(e2){} return }
 var im;
 try{im=cx2.getImageData(0,0,pw,ph)}catch(e){ try{ctx.drawImage(el,sx,sy,sw,sh,dx,dy,dw,dh)}catch(e2){} return }
 processImageData(im,g,g.strength!==undefined?g.strength:1);
 cx2.putImageData(im,0,0);
 /* overlays compostos dentro do canvas do clipe (locais, sem afetar camadas abaixo) */
 overlay(cx2,pw,ph,g);
 ctx.drawImage(PC,0,0,pw,ph,dx,dy,dw,dh);
}
/* ---------- presets ---------- */
function preset(name,g){g=g||{};g.on=true;g.name=name;return g}
var BUILT=[
 preset('Natural',{ex:.02,con:.05,vib:.15,sh:.1}),
 preset('Warm Beauty',{temp:.25,vib:.2,sh:.15,glow:.25,glowTint:'#ffd9a0'}),
 preset('Cool Editorial',{temp:-.2,con:.12,vib:.1,hi:-.05}),
 preset('Vintage Film',{con:.1,bleach:.3,fog:.25,grain:.4,vig:.35,temp:.1,sat:-.1}),
 preset('Bleach Bypass',{bleach:.85,con:.15,sat:-.35}),
 preset('Glamour Glow',{glow:.7,glowTint:'#ffd9a0',soft:.3,vib:.1}),
 preset('Preto & Branco',{bw:1,bwContrast:.15}),
 preset('Midnight',{temp:-.3,con:.2,hi:-.2,bl:-.15,vig:.4,sat:-.15}),
 preset('Indian Summer',{temp:.3,sun:.5,sat:.1}),
 preset('Graduado ND',{gradOn:1,gradStrength:.5,gradPos:.45,gradType:'nd'}),
 preset('Duotone Azul/Laranja',{duoOn:1,duoAmt:.65,duoA:'#1a2a6c',duoB:'#ff9a56'}),
 preset('Cross Process',{tint:.25,con:.18,sat:.2,hi:.1})
];
function LSKEY(){return 'vibecut_color_presets'}
function customPresets(){ try{return JSON.parse(localStorage.getItem(LSKEY())||'[]')}catch(e){return[]} }
function saveCustomPresets(a){ try{localStorage.setItem(LSKEY(),JSON.stringify(a))}catch(e){} }
function saveCustom(name,grade){ var a=customPresets();var g=JSON.parse(JSON.stringify(grade));g.on=true;g.name=name;delete g.__custom; a=a.filter(function(p){return p.name!==name});a.push(g);saveCustomPresets(a);return a }
function deleteCustom(name){ var a=customPresets().filter(function(p){return p.name!==name});saveCustomPresets(a);return a }
function renameCustom(oldN,newN){ var a=customPresets();for(var i=0;i<a.length;i++)if(a[i].name===oldN)a[i].name=newN;saveCustomPresets(a);return a }
function duplicateCustom(name){ var a=customPresets();for(var i=0;i<a.length;i++)if(a[i].name===name){var c=JSON.parse(JSON.stringify(a[i]));c.name=name+' (cópia)';a.push(c);break}saveCustomPresets(a);return a }
function gradeWarnings(g){
 var w=[];
 if(g.ex>0.85)w.push('Exposição muito alta — risco de estourar os realces');
 if(g.ex<-0.85)w.push('Exposição muito baixa — risco de esmagar as sombras');
 if(g.con>0.85)w.push('Contraste extremo — pode perder detalhe');
 if((g.bw||0)>=1&&(g.sat||0)!==0)w.push('Preto e branco ativo: a saturação não tem efeito');
 return w;
}
/* ---------- análise: histograma RGB+luma e auto balanço de brancos ---------- */
function histogram(cv){
 var cx=cv.getContext('2d'),w=cv.width,h=cv.height,im;
 try{im=cx.getImageData(0,0,w,h)}catch(e){return null}
 var d=im.data,r=new Array(256).fill(0),g=new Array(256).fill(0),b=new Array(256).fill(0),l=new Array(256).fill(0),i;
 for(i=0;i<d.length;i+=4){r[d[i]]++;g[d[i+1]]++;b[d[i+2]]++;l[Math.round(.299*d[i]+.587*d[i+1]+.114*d[i+2])]++}
 return{r:r,g:g,b:b,l:l};
}
function autoWBFromCanvas(cv,x,y,patch){
 patch=patch||14;
 var cx=cv.getContext('2d'),w=cv.width,h=cv.height;
 x=Math.round(Math.max(0,Math.min(w-1,x)));y=Math.round(Math.max(0,Math.min(h-1,y)));
 var x0=Math.max(0,x-patch),y0=Math.max(0,y-patch),x1=Math.min(w,x+patch),y1=Math.min(h,y+patch);
 var im;
 try{im=cx.getImageData(x0,y0,x1-x0,y1-y0)}catch(e){return null}
 var d=im.data,n=0,sr=0,sg=0,sb=0,i;
 for(i=0;i<d.length;i+=4){sr+=d[i];sg+=d[i+1];sb+=d[i+2];n++}
 sr/=n;sg/=n;sb/=n;
 var lum=(sr+sg+sb)/3;
 if(lum<18||lum>238)return null;
 var temp=Math.round(clamp2(-(sr-sb)/255*1.6,-1,1)*100)/100;
 var tint=Math.round(clamp2(-((sg*2)-(sr+sb))/255*1.2,-1,1)*100)/100;
 return{temp:temp,tint:tint,avg:[Math.round(sr),Math.round(sg),Math.round(sb)]};
}
function clamp2(v,a,b){return Math.max(a,Math.min(b,v))}
var API={defGrade:defGrade,isActive:isActive,processImageData:processImageData,drawProcessed:drawProcessed,parseCube:parseCube,applyLUT:function(img,lut){var d=img.data,i;for(i=0;i<d.length;i+=4){var c=lutIdx(lut,d[i],d[i+1],d[i+2]);d[i]=c[0];d[i+1]=c[1];d[i+2]=c[2]}},builtInPresets:BUILT,customPresets:customPresets,saveCustom:saveCustom,deleteCustom:deleteCustom,renameCustom:renameCustom,duplicateCustom:duplicateCustom,gradeWarnings:gradeWarnings,hex2rgb:hex2rgb,histogram:histogram,autoWBFromCanvas:autoWBFromCanvas};
if(typeof module!=='undefined'&&module.exports)module.exports=API;
if(typeof globalThis!=='undefined')globalThis.VCS=API;
})();
