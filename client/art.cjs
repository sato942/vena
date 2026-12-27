// SPDX-License-Identifier: AGPL-3.0-only
// Original vector artwork for the prototype. Only needed to regenerate the PNG atlas.
const {chromium}=require("playwright");
const icons=[
'M4 9h16M3 15h16M10 3L6 21M18 3l-4 18', // 0 room
'M5 9h5l10-5v16l-10-5H5Q2 12 5 9ZM10 9v6M6 15l2 5h3l-1-5',
'M5 11h14v10H5zM8 11V7a4 4 0 0 1 8 0v4M12 15v2',
'M2 20a7 7 0 0 1 14 0M5 8a4 4 0 1 0 8 0 4 4 0 1 0-8 0M16 5a3 3 0 0 1 0 6M17 14q5 1 5 6',
'M20 20l-5-5M3 10a7 7 0 1 0 14 0 7 7 0 1 0-14 0',
'M14 3l7 7-2 1-2-1-4 5v4l-8-8h4l5-4-1-2zM9 15l-6 6',
'M6 9l6 6 6-6',
'M12 5v14M5 12h14',
'M2 12a10 10 0 1 0 20 0 10 10 0 1 0-20 0M8 14q4 5 8 0M9 9v1M15 9v1',
'M3 4l18 8L3 20l3-8ZM6 12h14',
'M3 12a9 9 0 0 1 18 0 9 9 0 0 1-13 8l-5 1 1-5zM8 11h8M8 15h5',
'M12 8a4 4 0 1 0 0 8 4 4 0 1 0 0-8M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5L19 19M19 5l-1.5 1.5M6.5 17.5L5 19',
'M21 14a9 9 0 0 1-11-11A9 9 0 1 0 21 14Z',
'M4 6h16M4 12h16M4 18h16',
'M6 6l12 12M6 18 18 6',
'M10 5l-7 7 7 7v-4q7-1 11 4 0-10-11-10z',
'M5 3h14v18l-7-5-7 5z',
'M2 8l4 9h12l4-9-6 3-4-7-4 7zM7 20h10',
'M12 20S2 14 2 8q2-8 10-2 8-6 10 2c0 6-10 12-10 12z',
'M12 3l2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5z',
'M12 2l8 3v6q0 7-8 11-8-4-8-11V5zM8 11l3 3 5-5',
'M4 6h4l2-2h4l2 2h4q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V8q0-2 2-2M8 13a4 4 0 1 0 8 0 4 4 0 1 0-8 0',
'M5 12l4 4 10-10',
'M5 20l7-7 7 7M2 16l10-10 10 10'
];
const people=[
 ['#efac76','#ba6950','#3d201f','#faf0d2'],['#d9b9ec','#ffd1ac','#332732','#cd6256'],
 ['#b6cb83','#f0ac74','#813b29','#f9dc89'],['#ffd275','#a4533a','#251e20','#5d3439'],
 ['#dd8f81','#ffd5bc','#48241d','#b64034'],['#d6c99a','#d4926a','#171711','#76804b'],
 ['#e6aecc','#ffd1a4','#a14a32','#f9e8d7'],['#93ab7d','#a9634a','#251920','#ead6b3'],
 ['#f2c681','#ffcc9b','#372622','#ec7144'],['#dbc3a6','#b7764d','#121714','#9b5456']
];
function portrait([bg,skin,hair,tee],i){
 const hat=i%3===0, long=i%2, glasses=i%3===1;
 let head= long?'<path d="M14 99Q9 47 22 26T57 10Q90 8 92 48L98 91Z"/>':
 Array.from({length:11},(_,j)=>`<circle cx="${53+Math.cos(j*.33)*26}" cy="${40-Math.sin(j*.33)*19}" r="${11+j%4}"/>`).join('');
 return `<g transform="translate(${i*112} 0)"><circle cx="56" cy="56" r="56" fill="${bg}"/>
 <g clip-path="url(#crop)"><g fill="${hair}">${head}</g>
 <path fill="${tee}" d="M-1 114Q8 85 46 83h18q40 2 49 31Z"/>
 <rect x="44" y="66" width="23" height="28" rx="10" fill="${skin}"/>
 <g fill="${skin}"><ellipse cx="32" cy="57" rx="9" ry="10"/><ellipse cx="81" cy="57" rx="8" ry="9"/>
 <rect x="31" y="23" width="51" height="60" rx="24"/></g>
 <path fill="${hair}" d="M24 53q-7-36 30-36t31 36q-11-1-15-20Q57 50 35 42l-4 14z"/>
 ${hat?' <path fill="#ca482b" d="M17 42Q14 6 51 5q35-1 39 37z"/><rect fill="#ef6737" x="13" y="32" width="82" height="13" rx="6"/><rect x="52" y="34" width="16" height="10" rx="2" fill="#fff4cb"/>':''}
 <g fill="#241a16"><ellipse cx="47" cy="56" rx="2.7" ry="3.6"/><ellipse cx="70" cy="56" rx="2.7" ry="3.6"/></g>
 <g fill="none" stroke="#332421" stroke-linecap="round" stroke-width="2.4"><path d="M54 69q6 4 11-1"/>
 ${glasses?'<circle cx="46" cy="55" r="10"/><circle cx="71" cy="55" r="10"/><path d="M56 55h5"/>':''}</g></g></g>`
}
let seed=22;
function rand(){seed=(seed*16807)%2147483647;return seed/2147483647}
function ridge(y,amplitude,col,phase){
 let s='M0 448 ';
 for(let x=0;x<=1152;x+=6){
   const h=y+amplitude*(.45*Math.sin(x*.009+phase)+.3*Math.cos(x*.023+phase)+.13*Math.sin(x*.045+phase)+.12*rand());
   s+='L'+x+' '+h.toFixed(1)
 }
 return `<path fill="${col}" d="${s}V448Z"/>`
}
function tree(x,y,h){
 let d='M0 0 ';
 for(let i=1;i<=12;i++)d+=` L${.018*i} ${i*.08} L${i*.010} ${i*.074}`;
 for(let i=12;i>0;i--)d+=` L${-i*.018} ${i*.08} L${-i*.010} ${i*.074}`;
 return `<path transform="translate(${x} ${y-h}) scale(${h})" d="${d}Z"/>`;
}
let mountains=`<rect width="1152" height="448" fill="url(#sky)"/><circle cx="727" cy="154" r="82" fill="#ffedaf"/>
<path fill="#ffdc93" opacity=".7" d="M280 76l397 8-312 8H172zm576 16 316-10v8l-218 11H832zM410 123l319-5-48 10H350z"/>
${ridge(182,65,'#ee9058',2.4)}${ridge(213,92,'#cf6245',.9)}${ridge(269,95,'#9d4241',3)}
<path d="M0 210l190 44 152 50 180 14q111 33 258-11l170-43 202-37v221H0Z" fill="#fc9d61"/>
<path fill="#ffd488" d="M572 326h216l-104 11 134 6-55 5H485l151-12zM404 362h340l-110 13h191l-309 9-117-5 165-10zM280 395l597-6-64 10-200 8z"/>
<path fill="#71353a" d="M0 166l187 57 105 52 147 23 89 42L0 370zM1152 164l-188 92-64 9-134 50-45 3-55 10 486 14z"/>
<g fill="#43252d">`;
for(let i=0;i<235;i++){
 const x=rand()*1152,h=rand()*65+7;
 if(x<456||x>810)mountains+=tree(x,354-(Math.abs(x-620)-150)*.19,h)
}
mountains+=' <path d="M0 248l510 126-510-6zm1152-10L754 363l398-16z"/></g><g fill="#251c21">';
for(let i=0;i<150;i++){
 const x=rand()*1152;
 if(x<348||x>823)mountains+=tree(x,440-85*Math.abs(x-600)/600,rand()*130+27)
}
mountains+=tree(88,430,337)+tree(192,424,261)+tree(1060,420,280)+'<path d="M0 333l298 56 317 46 252-17 285-88v200H0z"/></g><path fill="none" stroke="#482c28" stroke-width="4" stroke-linecap="round" d="M488 96q12-3 18 6 4-10 16-9M434 123q8-4 12 4 6-8 15-8M547 70q10 0 14 6 4-8 12-8"/>';
let art=`<svg xmlns="http://www.w3.org/2000/svg" width="1152" height="912">
<defs><clipPath id="crop"><circle cx="56" cy="56" r="56"/></clipPath>
<linearGradient id="sky" x2="0" y2="1"><stop stop-color="#ee6846"/><stop offset=".47" stop-color="#ffbc70"/><stop offset="1" stop-color="#ffd490"/></linearGradient></defs>
${people.map(portrait).join('')}
<g transform="translate(0 112)">
<rect width="112" height="112" fill="#f6b276"/><circle cx="73" cy="35" r="19" fill="#ffefb6"/><path d="M0 94l46-65 73 74v9H0" fill="#aa412c"/><path d="M-1 61l47 29L89 51l24 20v41H-1" fill="#45282a"/>
<rect x="112" width="112" height="112" fill="#b2c68b"/><path fill="#314633" d="M165 91q-40-8-37-53 26-3 38 20 2-36 41-41 7 47-35 55v19z"/>
<rect x="224" width="112" height="112" fill="#c7a4dd"/><circle cx="280" cy="56" r="39" fill="#392a42"/><circle cx="280" cy="56" r="17" fill="#f9ba8b"/><circle cx="280" cy="56" r="5" fill="#322638"/>
<rect x="336" width="112" height="112" fill="#242222"/>
<g transform="translate(354 17) scale(1.6)" fill="#e74735">${require('fs').readFileSync('mark.svg','utf8').match(/<path[^>]+>/)[0]}</g>
</g>
<svg y="224" width="1152" height="448" overflow="hidden">${mountains}</svg>`;
['#f6f3ee','#292625','#aaa7a3','#ff8572','#ad3526'].forEach((color,j)=>icons.forEach((d,i)=>art+=`<path transform="translate(${i*48} ${672+j*48}) scale(2)" fill="none" stroke="${color}" stroke-linejoin="round" stroke-linecap="round" stroke-width="1.8" d="${d}"/>`));
(async()=>{const b=await chromium.launch({channel:"chrome",headless:true});try{
 const p=await b.newPage({viewport:{width:1152,height:912},offline:true});
 await p.setContent('<style>body{margin:0}</style>'+art+'</svg>');
 await p.screenshot({path:'art.png',omitBackground:true});
}finally{await b.close()}})().catch(e=>{console.error(e);process.exitCode=1});
