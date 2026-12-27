// SPDX-License-Identifier: AGPL-3.0-only
(async()=>{
 const group="Field Notes",names=["Noor","Tess","Leo","Malik","Mia","Ren","Lina","Jules"];
 const data=rooms[group]=Array.from({length:100},(_,i)=>({
   name:"studio-"+i,topic:"Walk",role:"Member",people:names,unread:0,
   messages:Array.from({length:1000},(_,j)=>[names[j%8],"8:15 AM",j%17===0?
     "Frame "+j+" · Testing variable-height text during the weekend walk. Lines wrap naturally as we change the size of the window. The reply and the original stay in the same room." :
     "Photo walk message "+j+". Let's meet at the market by the clock tower."])
 }));
 const times=[],flush=()=>{void document.body.offsetHeight};
 const sample=(phase,work)=>{
   const start=performance.now();work();flush();times.push([phase,(performance.now()-start).toFixed(3),(performance.now()-origin).toFixed(3)].join(","));
 };
 const origin=performance.now();openRoom(group,data[0]);flush();
 window.chrome.webview.postMessage("started");
 for(let i=0;i<200;i++){
   await new Promise(resolve=>setTimeout(resolve,Math.max(0,origin+i*50-performance.now())));
   sample(1,()=>{const msg=[names[i%8],"Just now","Local burst · Message "+(i+1)];current.messages.push(msg);appendMessage(msg)});
   sample(2,()=>openRoom(group,data[i%100],true));
   sample(3,()=>{const el=$("message");el.value=i%2?"Morning":"Morning!";el.dispatchEvent(new Event("input"))});
   sample(4,()=>{$("timeline").scrollTop-=i%2?92:-65});
 }
 if(data.some(r=>!r.draft)||data.reduce((a,v)=>a+v.messages.length,0)!==100200)throw Error("lost input");
 window.chrome.webview.postMessage(times.join("\n"));
})().catch(e=>window.chrome.webview.postMessage("ERROR "+e.stack));
