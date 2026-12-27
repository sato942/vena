// SPDX-License-Identifier: AGPL-3.0-only
#ifndef VENA_LAB
#error "Disposable build only"
#endif
FN int vena_fixture(int mode){
 if(mode==0){Sleep(20);return 0;}
 if(mode==1||mode==5){
   if(mode==1&&!SendMessageW(edit,EM_GETPASSWORDCHAR,0,0))return 0;
   if(mode==5&&focusMode!=11)return 0;
   char line[4097]={};if(!fgets(line,4097,stdin))return 0;
   vena_put(line,strcspn(line,"\r\n"));SecureZeroMemory(line,sizeof line);
   return 1;
 }
 if(mode==2)return arg(L"--cancel")?1:0;
 if(mode==3)return arg(L"--light")?1:0;
 if(mode==4)return arg(L"--resume")?1:0;
 if(mode==6)return arg(L"--second-profile")?1:0;
 if(mode==7)return arg(L"--guard-actions-network")?1:0;
 if(mode==8)return fgetc(stdin)=='1'?1:0;
 if(mode>10){
   if(edit==paragraph&&focusMode==131){
     RECT r{};GetWindowRect(edit,&r);MapWindowPoints(nullptr,win,(POINT*)&r,2);
     int saved=SaveDC(mem);SetViewportOrgEx(mem,r.left,r.top,nullptr);
     SendMessage(edit,WM_PRINTCLIENT,(WPARAM)mem,PRF_CLIENT|PRF_ERASEBKGND);RestoreDC(mem,saved);
   }
   wchar_t out[32];swprintf_s(out,L"test-%d.png",mode);
   screenshot(out);return 1;
 }
 return 0;
}
