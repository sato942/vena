// SPDX-License-Identifier: AGPL-3.0-only
"use strict";
// Use the same saved choice before the first paint of sign-in and offline pages.
const systemDark=matchMedia("(prefers-color-scheme: dark)");
function applyTheme(){
  let theme;
  try{theme=localStorage.getItem("rook.theme")??localStorage.getItem("scout.theme")}catch{}
  const dark=theme==="dark"||(theme!=="light"&&systemDark.matches);
  document.documentElement.dataset.theme=dark?"dark":"light";
  document.querySelector('meta[name="theme-color"]').content=dark?"#20201f":"#efede8";
}
applyTheme();
systemDark.addEventListener("change",applyTheme);
window.addEventListener("storage",applyTheme);
document.addEventListener("DOMContentLoaded",()=>{
  const form=document.querySelector("#pair");
  if(!form)return;
  if("serviceWorker" in navigator)navigator.serviceWorker.register("/sw.js").catch(()=>{});
  const code=document.getElementById("code"),error=document.getElementById("error");
  if(location.protocol==="http:")document.getElementById("hint").textContent=
    "Get a one-time code from your Vena container. It expires in 5 minutes.";
  form.onsubmit=async event=>{
    event.preventDefault();
    const button=form.querySelector("button");
    button.disabled=true;error.hidden=true;
    try{
      const response=await fetch("/api/login",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({code:code.value.trim()})});
      const data=await response.json();
      if(response.ok&&data.ok){code.value="";location.replace("/");return}
      error.textContent=data.message||"Try again.";
    }catch{error.textContent="Couldn’t reach Vena. Check your connection."}
    error.hidden=false;button.disabled=false;code.focus();
  };
});
