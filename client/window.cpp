// SPDX-License-Identifier: AGPL-3.0-only
// Windows device adapter. The Blood program owns rooms, transcripts, actions and layout.
#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#define UNICODE
#define _UNICODE
#include <windows.h>
#include <windowsx.h>
#include <shellapi.h>
#include <d2d1.h>
#include <dwrite.h>
#include <wincodec.h>
#include <dwmapi.h>
#include <stdio.h>
#include <stdint.h>
#include <math.h>
#include "core.h"
#ifndef VENA_CONNECTED
#define VENA_TITLE L"Vena   ·   Offline prototype"
#define VENA_CLASS L"VenaBloodDemo"
#define VENA_LIMIT 2048
#endif
#pragma comment(linker, "/SUBSYSTEM:WINDOWS")
#pragma comment(linker, "/ENTRY:mainCRTStartup")
static const unsigned char atlas[]={
#embed "art.png"
};
static unsigned char iconData[]={
#embed "app.png"
};
#define FN extern "C"
static HWND win,edit,lineEdit,paragraph;
static WNDPROC editBase;
static HFONT font;
static HBRUSH editBrush;
static COLORREF editInk,editPaper;
static HDC mem;
static void* pixels;
static HBITMAP dib,oldBmp;
static ID2D1Factory *factory;
static ID2D1DCRenderTarget *rt;
static ID2D1SolidColorBrush *ink;
static IDWriteFactory *dw;
static IDWriteTextFormat *faces[64][2];
static IWICImagingFactory *wic;
static ID2D1Bitmap *sheet;
static ID2D1BitmapBrush *artBrush;
static bool bindSurface=true,hadText=false;
static int W,H,bw,bh,hover,queued,wheel,dirty;
static float scale=1;
static bool headless,bench,capture,liveFrame,quit,drawn,core;
static double start,mark,nextPost;
static wchar_t cue[200];
static COLORREF cueColor;
static int benchStep;
static double now(){LARGE_INTEGER n,h;QueryPerformanceCounter(&n);QueryPerformanceFrequency(&h);return n.QuadPart*1000./h.QuadPart;}
template<typename T> static void drop(T*& p){if(p){p->Release();p=nullptr;}}
static int px(float v){return (int)roundf(v*scale);}
static COLORREF rgb(int c){return RGB(c>>16,(c>>8)&255,c&255);}
static bool arg(const wchar_t* k){
 int n=0;auto argv=CommandLineToArgvW(GetCommandLineW(),&n);
 if(!argv)return false;
 bool found=false;
 for(int i=1;i<n;i++)if(!wcscmp(argv[i],k))found=true;
 LocalFree(argv);return found;
}
static void require(HRESULT hr){if(FAILED(hr)){fprintf(stderr,"Vena drawing error %08lx\n",hr);ExitProcess(2);}}
static void loadSheet(){
 IWICStream* stream=nullptr; IWICBitmapDecoder* decoder=nullptr; IWICBitmapFrameDecode* frame=nullptr; IWICFormatConverter* conv=nullptr;
 require(wic->CreateStream(&stream)); require(stream->InitializeFromMemory((BYTE*)atlas,sizeof(atlas)));
 require(wic->CreateDecoderFromStream(stream,nullptr,WICDecodeMetadataCacheOnLoad,&decoder));
 require(decoder->GetFrame(0,&frame)); require(wic->CreateFormatConverter(&conv));
 require(conv->Initialize(frame,GUID_WICPixelFormat32bppPBGRA,WICBitmapDitherTypeNone,nullptr,0,WICBitmapPaletteTypeCustom));
 require(rt->CreateBitmapFromWicBitmap(conv,&sheet));
 require(rt->CreateBitmapBrush(sheet,&artBrush));
 drop(conv);drop(frame);drop(decoder);drop(stream);
}
static void screenshot(const wchar_t* name){
 IWICStream* stream=nullptr; IWICBitmapEncoder* enc=nullptr; IWICBitmapFrameEncode* frame=nullptr;
 require(wic->CreateStream(&stream));require(stream->InitializeFromFilename(name,GENERIC_WRITE));
 require(wic->CreateEncoder(GUID_ContainerFormatPng,nullptr,&enc));require(enc->Initialize(stream,WICBitmapEncoderNoCache));
 require(enc->CreateNewFrame(&frame,nullptr));require(frame->Initialize(nullptr));require(frame->SetSize(bw,bh));
 WICPixelFormatGUID f=GUID_WICPixelFormat32bppBGRA;require(frame->SetPixelFormat(&f));
 for(int i=0;i<bw*bh;i++)((uint32_t*)pixels)[i]|=0xff000000u;
 require(frame->WritePixels(bh,bw*4,bw*bh*4,(BYTE*)pixels));require(frame->Commit());require(enc->Commit());
 drop(frame);drop(enc);drop(stream);
}
static void resize(int x,int y){
 if(x<=0||y<=0)return;
 bw=x;bh=y;W=(int)(x/scale);H=(int)(y/scale);dirty=1;drawn=false;bindSurface=true;
 if(dib){SelectObject(mem,oldBmp);DeleteObject(dib);}
 BITMAPINFO bi={};bi.bmiHeader.biSize=sizeof(BITMAPINFOHEADER);bi.bmiHeader.biWidth=x;
 bi.bmiHeader.biHeight=-y;bi.bmiHeader.biPlanes=1;bi.bmiHeader.biBitCount=32;
 dib=CreateDIBSection(mem,&bi,DIB_RGB_COLORS,&pixels,nullptr,0);
 if(!dib)ExitProcess(3);
 oldBmp=(HBITMAP)SelectObject(mem,dib);
}
struct Hit {int x,y,w,h,id;};
static Hit hits[1024];static int nh;
static int at(int x,int y){
 for(int i=nh-1;i>=0;i--){Hit a=hits[i];if(x>=a.x&&x<a.x+a.w&&y>=a.y&&y<a.y+a.h)return a.id;}
 return 0;
}
FN int vena_hover(){return hover;}
FN int vena_width(){return W;}
FN int vena_height(){return H;}
FN int vena_wheel(){return wheel;}
FN int vena_mode(){return (bench?1:0)|(arg(L"--light")?2:0)|(arg(L"--stress")?4:0)|(capture?8:0)|(core?16:0)|(arg(L"--verify")?32:0);}
FN void vena_hit(int x,int y,int w,int h,int id){if(nh<1024)hits[nh++]={x,y,w,h,id};}
FN void vena_rect(int x,int y,int w,int h,int r,int c){
 if(w<=0||h<=0)return;
 ink->SetColor(D2D1::ColorF(c,1.f));
 auto box=D2D1::RectF(x,y,x+w,y+h);
 if(r)rt->FillRoundedRectangle(D2D1::RoundedRect(box,r,r),ink);
 else rt->FillRectangle(box,ink);
}
FN void vena_shade(){
 ink->SetColor(D2D1::ColorF(0x090706u,.60f));
 rt->FillRectangle(D2D1::RectF(0,0,W,H),ink);
}
FN void vena_clip(int x,int y,int w,int h){rt->PushAxisAlignedClip(D2D1::RectF(x,y,x+w,y+h),D2D1_ANTIALIAS_MODE_ALIASED);}
FN void vena_unclip(){rt->PopAxisAlignedClip();}
FN void vena_pic(int id,int x,int y,int w,int h,int r){
 int sx=0,sy=0,sw=112,sh=112;
 if(id==20){sw=1152;sh=448;sy=224;}
 else if(id>=100){sx=(id%100)*48;sy=672+(id/100-1)*48;sw=sh=48;}
 else{sx=(id%10)*112;sy=(id/10)*112;}
 auto src=D2D1::RectF(sx+.45f,sy+.45f,sx+sw-.45f,sy+sh-.45f),dst=D2D1::RectF(x,y,x+w,y+h);
 if(r){
   artBrush->SetTransform(D2D1::Matrix3x2F::Translation(-src.left,-src.top)*D2D1::Matrix3x2F::Scale(w/(sw-.9f),h/(sh-.9f))*D2D1::Matrix3x2F::Translation(x,y));
   rt->FillRoundedRectangle(D2D1::RoundedRect(dst,r,r),artBrush);
 }else rt->DrawBitmap(sheet,dst,1,D2D1_BITMAP_INTERPOLATION_MODE_LINEAR,src);
}
static int wide(const char* s,size_t len,wchar_t*out,int cap){
 int n=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s,(int)len,out,cap-1);
 out[n]=0;return n;
}
// Cache text shaping across hover, scroll and burst frames. A hit must match the complete byte string.
struct Layout { IDWriteTextLayout *text; int width,style; size_t n; char *key; float h,w; };
static Layout cache[1024];
FN int vena_text(int x,int y,int w,int style,int c,const char *s,size_t n){
 if(!n||w<1||n>16384)return 0;
 unsigned h=2166136261u;
 for(size_t k=0;k<n;k++)h=(h^(unsigned char)s[k])*16777619u;
 Layout& a=cache[(h^(w*31u+style*101u))%1024];
 // 400-series styles use the theme ink for reaction controls and counts.
 const int size=style%100,bold=style/100%2,wrap=style>=200&&style<400;
 if(!a.text||a.n!=n||style!=a.style||a.width!=w||memcmp(a.key,s,n)){
  drop(a.text);free(a.key);a.key=(char*)malloc(n);if(!a.key)ExitProcess(3);
  memcpy(a.key,s,n);a.width=w;a.n=n;a.style=style;
  auto &face=faces[size][bold];if(!face){
    require(dw->CreateTextFormat(L"Segoe UI",nullptr,bold?DWRITE_FONT_WEIGHT_SEMI_BOLD:DWRITE_FONT_WEIGHT_NORMAL,DWRITE_FONT_STYLE_NORMAL,DWRITE_FONT_STRETCH_NORMAL,(float)size,L"en-US",&face));
  }
  wchar_t str[16385];int len=wide(s,n,str,16385);
  require(dw->CreateTextLayout(str,len,face,w,65536,&a.text));
  if(style>=600&&style<700)a.text->SetFontFamilyName(L"Segoe MDL2 Assets",{0,(UINT32)len});
  a.text->SetWordWrapping(wrap?DWRITE_WORD_WRAPPING_WRAP:DWRITE_WORD_WRAPPING_NO_WRAP);
  DWRITE_TEXT_METRICS mt; a.text->GetMetrics(&mt);a.h=mt.height;a.w=mt.widthIncludingTrailingWhitespace;
 }
 if(c>=0){
   ink->SetColor(D2D1::ColorF(c,1.f));
   bool clip=a.w>w;
   if(clip)vena_clip(x,y,w,(int)ceilf(a.h)+2);
   rt->DrawTextLayout(D2D1::Point2F(x,y),a.text,ink,style>=400?D2D1_DRAW_TEXT_OPTIONS_NONE:D2D1_DRAW_TEXT_OPTIONS_ENABLE_COLOR_FONT);
   if(clip)vena_unclip();
 }
 return (int)ceilf(wrap?a.h:a.w);
}
static int focusMode=-1;
FN void vena_field(int x,int y,int width,int bg,int fg,int mode){
 if(mode!=focusMode && (mode==31||mode==32||focusMode==31||focusMode==32)){
   // Never draw migration credentials or leave them in the native undo stack.
   SetWindowTextW(edit,L"");
   SendMessageW(edit,EM_EMPTYUNDOBUFFER,0,0);
   SendMessageW(edit,EM_SETPASSWORDCHAR,(mode==31||mode==32)?0x25CF:0,0);
 }
 if(width<1){
   if(focusMode>=0){if(!headless)SetFocus(win);ShowWindow(edit,SW_HIDE);}
   focusMode=-1;return;
 }
 if(!editBrush||rgb(bg)!=editPaper||rgb(fg)!=editInk){
   if(editBrush)DeleteObject(editBrush);
   editPaper=rgb(bg);editInk=rgb(fg);editBrush=CreateSolidBrush(editPaper);
   InvalidateRect(edit,nullptr,TRUE);
 }
 if(!headless || bench || edit==paragraph){
   int height=px(edit==paragraph?132:24);
   RECT area{};GetWindowRect(edit,&area);MapWindowPoints(nullptr,win,(POINT*)&area,2);
   if(area.left!=px(x)||area.top!=px(y)||area.right-area.left!=px(width)||area.bottom-area.top!=height)
      SetWindowPos(edit,HWND_TOP,px(x),px(y),px(width),height,SWP_NOACTIVATE);
   ShowWindow(edit,SW_SHOWNA);
   if(mode!=focusMode&&!headless)SetFocus(edit);
 }
 focusMode=mode;
}
// A description may have 8,000 UTF-8 bytes. Allow twice as many native
// characters for CRLF and some overflow so a long paste cannot silently fit.
static int paragraphText(char* out,size_t cap){
 wchar_t raw[16003];int n=GetWindowTextW(edit,raw,16003),len=0;
 for(int i=0;i<n;++i){
   if(raw[i]=='\r'){
     if(i+1<n&&raw[i+1]=='\n')++i;
     raw[len++]='\n';
   }else raw[len++]=raw[i];
 }
 if(!len)return 0;
 int bytes=WideCharToMultiByte(CP_UTF8,0,raw,len,out,(int)cap,nullptr,nullptr);
 return bytes?bytes:-1;
}
FN int vena_get(char* out,size_t cap){
 if(edit==paragraph)return paragraphText(out,cap);
 wchar_t str[4098];int n=GetWindowTextW(edit,str,4098);
 return WideCharToMultiByte(CP_UTF8,0,str,n,out,(int)cap,nullptr,nullptr);
}
// Keep the larger scratch space off the ordinary single-line path. A
// read-only card can include both short and long descriptions.
static __declspec(noinline) void putParagraph(const char*s,size_t len){
 wchar_t value[16001],native[32001];int n=wide(s,len,value,16001),out=0;
 for(int i=0;i<n;++i){
   if(value[i]=='\r'||value[i]=='\n'){
     if(value[i]=='\r'&&i+1<n&&value[i+1]=='\n')++i;
     native[out++]='\r';native[out++]='\n';
   }else native[out++]=value[i];
 }
 native[out]=0;SetWindowTextW(edit,native);SendMessage(edit,EM_SETSEL,0,0);
}
FN void vena_put(const char*s,size_t len){
 if(edit==paragraph){putParagraph(s,len);return;}
 wchar_t str[4098];int n=wide(s,len,str,4098);SetWindowTextW(edit,str);
 SendMessage(edit,EM_SETSEL,n,n);
}
FN void vena_focus(){if(!headless)SetFocus(edit);}
// A list-only wheel event can reuse the rest of the previously painted DIB.
// Rebuild the full hit map even when the render target is narrower.
static int requestedWidth,paintWidth;
static uint64_t frameSerial=0;
static RECT paintArea{};
FN void vena_partial(int width){requestedWidth=width;}
static void beginArea(RECT area,int bg){
 ++frameSerial;
 requestedWidth=0;
 nh=0;dirty=0;
 if(bindSurface||!EqualRect(&area,&paintArea)){
   require(rt->BindDC(mem,&area));
   paintArea=area;paintWidth=area.right-area.left;
   rt->SetDpi(scale*96,scale*96);bindSurface=false;
 }
 rt->BeginDraw();
 rt->SetTransform(D2D1::Matrix3x2F::Translation(-area.left/scale,-area.top/scale));
 rt->Clear(D2D1::ColorF(bg,1.f));rt->SetTextAntialiasMode(D2D1_TEXT_ANTIALIAS_MODE_CLEARTYPE);
}
FN void vena_begin(int bg){
 int width=bw;
 if(requestedWidth>0&&requestedWidth<W&&drawn&&!dirty&&!bindSurface)width=px(requestedWidth);
 beginArea({0,0,width,bh},bg);
}
// Only a fully opaque modal can replace the entire hit map on its own.
FN int vena_region(int x,int y,int width,int height,int bg){
 if(!drawn||bindSurface||x<0||y<0||width<1||height<1||x+width>W||y+height>H)return 0;
 beginArea({px(x),px(y),px(x+width),px(y+height)},bg);
 return 1;
}
static void bench_record(double ms);
FN void vena_end(){
 require(rt->EndDraw());drawn=true;
 if(!headless){
  if(!liveFrame){ShowWindow(win,SW_SHOWNORMAL);liveFrame=true; if(focusMode>=0)SetFocus(edit);}
  InvalidateRect(win,&paintArea,FALSE);UpdateWindow(win);
 }else if(capture){
   screenshot(L"Vena.png");quit=true;
 }
 if(bench){
   if(focusMode>=0){
     // Render the native input control as well as the Direct2D frame, offscreen.
     RECT r{};GetWindowRect(edit,&r);MapWindowPoints(nullptr,win,(POINT*)&r,2);
     int saved=SaveDC(mem);SetViewportOrgEx(mem,r.left,r.top,nullptr);
     SendMessage(edit,WM_PRINTCLIENT,(WPARAM)mem,PRF_CLIENT|PRF_ERASEBKGND);RestoreDC(mem,saved);
   }
   bench_record(now()-mark);
 }
}


static int key(WPARAM c){
#if defined(VENA_CONNECTED) && !defined(VENA_SHARED)
 if(c==VK_F10 && GetKeyState(VK_SHIFT)<0)return 985;
#endif
 if(c==VK_F1)return 10;
 if(c==VK_ESCAPE)return 2;
 if(c==VK_RETURN)return 3;
 if(c==VK_PRIOR||c==VK_NEXT){wheel=c==VK_PRIOR?H-200:200-H;return 4;}
 if(GetKeyState(VK_CONTROL)<0){
#ifdef VENA_CONNECTED
   if(c=='P'&&GetKeyState(VK_SHIFT)<0)return 1129;
   if(GetKeyState(VK_SHIFT)<0&&(c==VK_UP||c==VK_DOWN))return c==VK_UP?1172:1173;
   if(c=='M')return 26;
   if(c=='G')return 66;
   if(c=='I')return 948;
   if(c=='O')return 78;
   if(c=='A'&&GetKeyState(VK_SHIFT)<0)return 79;
   if(c==VK_OEM_COMMA)return 68;
#endif
   if(c=='F')return 5;if(c=='K')return 6;if(c=='U')return 7;if(c=='L')return 8;
   if(c==VK_END)return 11;
   if(c==VK_UP)return 12;if(c==VK_DOWN)return 13;
   if(c>='1'&&c<='4')return 100+(int)c-'1';
 }
 if(c==VK_UP || c==VK_DOWN)return c==VK_UP?24:25;
 return 0;
}
FN void vena_cue(const char* s,size_t n,int color){
 wchar_t value[200];wide(s,n,value,200);
 if(cueColor!=rgb(color)||wcscmp(value,cue)){
    wcscpy_s(cue,value);cueColor=rgb(color);
    InvalidateRect(edit,nullptr,TRUE);
 }
}
// Use the native UTF-16 selection. Never replace a highlighted range, a
// partial word to the right of the caret, or the middle of an email address.
static bool mentionRange(HWND h,wchar_t (&text)[4098],int& start,int& end,int& length){
 DWORD a=0,b=0;
 SendMessageW(h,EM_GETSEL,(WPARAM)&a,(LPARAM)&b);
 if(!a||a!=b)return false;
 length=GetWindowTextW(h,text,4098);
 if(a>(DWORD)length||(a<(DWORD)length&&text[a]>32))return false;
 start=end=(int)a;
 while(start>0&&text[start-1]>32)--start;
 return text[start]==L'@'&&end-start<=401&&!wcschr(L".,!?;:،؟。！？，",text[end-1]);
}
FN int vena_mention_query(char* dst,size_t cap){
 wchar_t text[4098];int start,end,length;
 if(focusMode!=137||!mentionRange(edit,text,start,end,length))return -1;
 int n=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,text+start,end-start,dst,(int)cap,nullptr,nullptr);
 return n>0?n:-1;
}
FN int vena_mention_insert(const char* s,size_t len){
 wchar_t text[4098],value[412];int start,end,length;
 if(focusMode!=137||!mentionRange(edit,text,start,end,length)||len>403)return 0;
 int n=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s,(int)len,value,408);
 if(n<2||value[0]!=L'@')return 0;
 if(end==length)value[n++]=L' ';
 if(length-end+start+n>VENA_LIMIT)return 0;
 value[n]=0;
 SendMessageW(edit,EM_SETSEL,start,end);
 SendMessageW(edit,EM_REPLACESEL,TRUE,(LPARAM)value);
 if(end<length)SendMessageW(edit,EM_SETSEL,start+n+1,start+n+1);
 return 1;
}
static LRESULT CALLBACK textProc(HWND h,UINT msg,WPARAM a,LPARAM b){
 if(focusMode==137){
   if(msg==WM_KEYDOWN&&a==VK_TAB){queued=1504;return 0;}
   if(msg==WM_CHAR&&a==9)return 0;
   if(msg==WM_LBUTTONUP||(msg==WM_KEYUP&&(a==VK_HOME||a==VK_END||a==VK_LEFT||a==VK_RIGHT)))dirty=1;
 }
 if(focusMode>=134&&focusMode<=136){
   if(msg==WM_KEYDOWN&&a==VK_TAB){queued=GetKeyState(VK_SHIFT)<0?1339:1338;return 0;}
   if(msg==WM_KEYDOWN&&a==VK_RETURN&&GetKeyState(VK_CONTROL)<0){queued=1340;return 0;}
   if(msg==WM_CHAR&&(a==9||a==10))return 0;
 }
 if(h==paragraph){
   bool ctrl=GetKeyState(VK_CONTROL)<0;
   if(msg==WM_KEYDOWN&&a=='A'&&ctrl){SendMessage(h,EM_SETSEL,0,-1);return 0;}
   if(msg==WM_KEYDOWN&&a==VK_RETURN&&ctrl){queued=3;return 0;}
   if(msg==WM_CHAR&&(a==10||(a==13&&ctrl)))return 0;
   if(msg==WM_MOUSEWHEEL||(msg==WM_KEYDOWN&&(a==VK_RETURN||a==VK_UP||a==VK_DOWN||a==VK_PRIOR||a==VK_NEXT||a==VK_HOME||a==VK_END))||(msg==WM_CHAR&&a==13))
     return CallWindowProc(editBase,h,msg,a,b);
 }
 if(msg==WM_PAINT && !GetWindowTextLengthW(h)){
    LRESULT result=CallWindowProc(editBase,h,msg,a,b);
    HDC dc=GetDC(h);RECT r;GetClientRect(h,&r);
    auto old=SelectObject(dc,font);SetBkMode(dc,TRANSPARENT);SetTextColor(dc,cueColor);
    DrawTextW(dc,cue,-1,&r,DT_SINGLELINE|DT_NOPREFIX|DT_END_ELLIPSIS);
    SelectObject(dc,old);ReleaseDC(h,dc);return result;
 }
 if(msg==WM_KEYDOWN||(msg==WM_SYSKEYDOWN&&a==VK_F10)){int act=key(a);if(act){queued=act;return 0;}}
 if(msg==WM_CHAR&&(a==13||a==27||a==6||a==11||a==21||a==12))return 0;
 if(msg==WM_MOUSEWHEEL)return SendMessage(win,msg,a,b);
 return CallWindowProc(editBase,h,msg,a,b);
}
FN int vena_paragraph(int enable){
 if(enable&&!paragraph){
   paragraph=CreateWindowW(L"EDIT",L"",WS_CHILD|WS_TABSTOP|ES_LEFT|ES_MULTILINE|ES_WANTRETURN|ES_AUTOVSCROLL|WS_VSCROLL,0,0,1,1,win,nullptr,GetModuleHandle(nullptr),nullptr);
   if(!paragraph)return 0;
   SendMessageW(paragraph,EM_LIMITTEXT,16002,0);
   SendMessageW(paragraph,WM_SETFONT,(WPARAM)font,0);
   SetWindowLongPtrW(paragraph,GWLP_WNDPROC,(LONG_PTR)textProc);
 }
 auto next=enable?paragraph:lineEdit;
 if(enable)SendMessageW(paragraph,EM_SETREADONLY,enable==2,0);
 if(next!=edit){
   ShowWindow(edit,SW_HIDE);SetWindowTextW(edit,L"");SendMessage(edit,EM_EMPTYUNDOBUFFER,0,0);
   edit=next;focusMode=-1;
 }
 return 1;
}
static int mouseX,mouseY;
FN int vena_x(){return mouseX;}
FN int vena_y(){return mouseY;}
static void setFont(){
 if(font)DeleteObject(font);
 font=CreateFontW(-px(16),0,0,0,FW_NORMAL,0,0,0,DEFAULT_CHARSET,OUT_TT_PRECIS,CLIP_DEFAULT_PRECIS,CLEARTYPE_QUALITY,DEFAULT_PITCH,L"Segoe UI");
 SendMessage(lineEdit,WM_SETFONT,(WPARAM)font,1);
 if(paragraph)SendMessage(paragraph,WM_SETFONT,(WPARAM)font,1);
}
static LRESULT CALLBACK proc(HWND h,UINT msg,WPARAM a,LPARAM b){
 switch(msg){
 case WM_APP+64:queued=60;return 0;
#ifdef VENA_CONNECTED
 case WM_ACTIVATEAPP:if(a && liveFrame)queued=9;break;
#endif
 case WM_CLOSE:ShowWindow(h,SW_HIDE);quit=true;return 0;
 case WM_ERASEBKGND:return 1;
 case WM_PAINT:{PAINTSTRUCT ps;HDC dc=BeginPaint(h,&ps);auto r=ps.rcPaint;
   if(drawn)BitBlt(dc,r.left,r.top,r.right-r.left,r.bottom-r.top,mem,r.left,r.top,SRCCOPY);
   EndPaint(h,&ps);return 0;}
 case WM_GETMINMAXINFO:((MINMAXINFO*)b)->ptMinTrackSize={px(365),px(530)};return 0;
 case WM_DPICHANGED:{
    scale=HIWORD(a)/96.f; setFont();RECT r=*(RECT*)b;
    SetWindowPos(h,nullptr,r.left,r.top,r.right-r.left,r.bottom-r.top,SWP_NOZORDER);return 0;}
 case WM_SIZE:
   if(mem&&a!=SIZE_MINIMIZED){
      bool wake=!dirty;
      resize(LOWORD(b),HIWORD(b));
      // A synchronous resize can run inside GetMessage without returning a
      // queued message. Wake Blood once to lay out the new client area.
      if(wake)PostMessageW(h,WM_NULL,0,0);
   }
   return 0;
 case WM_COMMAND:
   if(HIWORD(a)==EN_CHANGE){
     // The native editor repaints its own glyphs. Only invalidate the surrounding
     // window for search results or when the Send button has to change state.
     bool hasText=GetWindowTextLengthW((HWND)b)>0;
     if(focusMode==137){
        static bool suggesting=false;
        wchar_t text[4098]={};int start,end,length;
        bool now=mentionRange((HWND)b,text,start,end,length)||text[0]=='/';
        if(now||suggesting||hasText!=hadText)dirty=1;
        suggesting=now;
     }else if(focusMode==132){
        // Only slash queries change suggestions. Ordinary typing still
        // relies on the native control to paint its own text.
        static bool slash=false;
        wchar_t prefix[2]={};GetWindowTextW((HWND)b,prefix,2);
        bool now=prefix[0]=='/';
        if(now||slash||hasText!=hadText)dirty=1;
        slash=now;
     }else if(focusMode!=1||hasText!=hadText)dirty=1;
     hadText=hasText;
   }
   return 0;
 case WM_CTLCOLORSTATIC:
 case WM_CTLCOLOREDIT:SetBkColor((HDC)a,editPaper);SetTextColor((HDC)a,editInk);return (LRESULT)editBrush;
 case WM_SYSKEYDOWN:if(a==VK_F10&&key(a)==985){queued=985;return 0;}break;
 case WM_KEYDOWN:queued=key(a);return 0;
#if defined(VENA_CONNECTED) && !defined(VENA_SHARED)
 case WM_RBUTTONDOWN:{
   mouseX=(int)(GET_X_LPARAM(b)/scale);mouseY=(int)(GET_Y_LPARAM(b)/scale);
   int id=at(mouseX,mouseY);
   if((id>=1000000&&id<1010000)||(id>=10000&&id<80000)){
      queued=70000+id%10000;hover=0;
   }
   return 0;}
#endif
 case WM_MOUSEWHEEL:{
   POINT pt={GET_X_LPARAM(b),GET_Y_LPARAM(b)};ScreenToClient(h,&pt);
   mouseX=(int)(pt.x/scale);mouseY=(int)(pt.y/scale);
   wheel=GET_WHEEL_DELTA_WPARAM(a)*4/5;queued=4;return 0;}
 case WM_MOUSEMOVE:
 case WM_LBUTTONDOWN:{
   mouseX=(int)(GET_X_LPARAM(b)/scale);mouseY=(int)(GET_Y_LPARAM(b)/scale);
   int id=at(mouseX,mouseY);
   if(!hover){TRACKMOUSEEVENT ev{sizeof(ev),TME_LEAVE,h,0};TrackMouseEvent(&ev);}
   if(id!=hover){hover=id;dirty=1;}
   SetCursor(LoadCursor(nullptr,(id&&id<1000000)||id>=2000000?IDC_HAND:IDC_ARROW));
   if(msg==WM_LBUTTONDOWN){queued=id?id:2;if(id<100000||id>=400000)hover=0;}
   return 0;}
 case WM_MOUSELEAVE:if(hover){hover=0;dirty=1;}return 0;
 case WM_TIMER:
   if(a==21 && nextPost>0){
     // Correct for coarse WM_TIMER scheduling without replaying a backlog after sleep.
     double current=now();
     if(current>=nextPost){
       queued=21;nextPost+=50.;
       if(nextPost<=current)nextPost=current+50.;
     }
     SetTimer(win,21,(UINT)ceil(nextPost-current),nullptr);
   }
   return 0;
 }
 return DefWindowProcW(h,msg,a,b);
}
FN void vena_stream(int yes){
 if(yes){nextPost=now()+50.;SetTimer(win,21,50,nullptr);}
 else {nextPost=0;KillTimer(win,21);}
}
static FILE *results;
static unsigned phase;
static double baseTime;
static HANDLE pacing;
static void waitUntil(double due){
 double delay=due-now();
 if(delay<=0)return;
 LARGE_INTEGER relative;relative.QuadPart=-(LONGLONG)ceil(delay*10000.);
 if(pacing&&SetWaitableTimer(pacing,&relative,0,nullptr,nullptr,FALSE))
   WaitForSingleObject(pacing,1000);
 else Sleep((DWORD)delay);
}
static void bench_record(double ms){
 if(results)fprintf(results,"%d,%.3f,%.3f\n",phase,ms,now()-start);
}
static int sample(){
 if(benchStep>=1160)return 0;
 if(benchStep>=800){
    int i=benchStep++-800;
    double due=baseTime+10000.+i*1000./60.;
    waitUntil(due);
    phase=5;mark=now();wheel=i<180?31:-31;return 4;
 }
 // Arrival every 50 ms in wall time. Four measured operations per post.
 double due=baseTime+(benchStep/4)*50.;
 waitUntil(due);
 const int k=benchStep++;
 phase=1+k%4;
 mark=now();
 if(phase==1)return 21;
 if(phase==2)return 1000+(k/4)%100;
 if(phase==3){SendMessageW(edit,WM_CHAR,L'a'+(k/4)%26,1);return 1;}
 wheel=k%8?92:-65;mouseX=W/2;mouseY=H/2;
 return 4;
}
FN int vena_next(){
 if(quit)return 0;
 if(bench){
  if(!benchStep)baseTime=now();
  MSG msg;while(PeekMessageW(&msg,nullptr,0,0,PM_REMOVE)){TranslateMessage(&msg);DispatchMessageW(&msg);}
  return sample();
 }
 while(!queued&&!dirty&&!quit){
  MSG msg;if(GetMessageW(&msg,nullptr,0,0)<=0)return 0;
  TranslateMessage(&msg);DispatchMessageW(&msg);
 }
 if(quit)return 0;
 int result=queued?queued:1;queued=0;return result;
}
// Test the current hit map, through our own window procedure only. No global input.
FN int vena_click(int id,int moveOnly){
 for(int i=nh-1;i>=0;i--)if(hits[i].id==id){
   Hit a=hits[i];auto pos=MAKELPARAM(px(a.x+a.w/2),px(a.y+5));
   SendMessageW(win,WM_MOUSEMOVE,0,pos);
   if(moveOnly==1)return hover;
   SendMessageW(win,moveOnly==2?WM_RBUTTONDOWN:WM_LBUTTONDOWN,0,pos);
   int command=queued;queued=0;return command;
 }
 return -1;
}
FN int vena_keypress(int code){
 SendMessageW(edit,code==13?WM_KEYDOWN:WM_CHAR,code,1);
 if(edit==paragraph&&code==13&&!queued)SendMessageW(edit,WM_CHAR,13,1);
 int command=queued;queued=0;return command?command:1;
}
FN int vena_open(){
 start=mark=now();
#ifdef VENA_CONNECTED
 headless=false;
#else
 capture=arg(L"--snapshot");bench=arg(L"--bench");core=arg(L"--core");
 headless=capture||bench||arg(L"--idle")||arg(L"--verify");
 if(bench){
   results=_wfopen(L"timings.csv",L"w");if(!results)return 0;
   pacing=CreateWaitableTimerExW(nullptr,nullptr,CREATE_WAITABLE_TIMER_HIGH_RESOLUTION,TIMER_ALL_ACCESS);
 }
 if(core)startCore();
#endif
 SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
 require(CoInitializeEx(nullptr,COINIT_APARTMENTTHREADED));
 HINSTANCE inst=GetModuleHandle(nullptr);
 WNDCLASSW wc={};wc.hInstance=inst;wc.lpszClassName=VENA_CLASS;wc.lpfnWndProc=proc;
 wc.hCursor=LoadCursor(nullptr,IDC_ARROW);
 wc.hIcon=CreateIconFromResourceEx(iconData,sizeof iconData,TRUE,0x30000,32,32,LR_DEFAULTCOLOR);
 RegisterClassW(&wc);
 auto styles=WS_OVERLAPPEDWINDOW|WS_CLIPCHILDREN;
 int width=arg(L"--narrow")?420:arg(L"--compact")?950:1380,height=arg(L"--narrow")?820:894;
 if(!headless){
  scale=GetDpiForSystem()/96.f;
  RECT desk; SystemParametersInfoW(SPI_GETWORKAREA,0,&desk,0);
  width=(int)fmin(width,(desk.right-desk.left-40)/scale);height=(int)fmin(height,(desk.bottom-desk.top-70)/scale);
 }
 RECT area={0,0,px(width),px(height)};AdjustWindowRectExForDpi(&area,styles,FALSE,0,(UINT)(96*scale));
 win=CreateWindowW(wc.lpszClassName,VENA_TITLE,styles,CW_USEDEFAULT,CW_USEDEFAULT,
   area.right-area.left,area.bottom-area.top,nullptr,nullptr,inst,nullptr);
 if(!win)return 0;
#ifdef VENA_SHARED
 if(!headless){
    RECT work;SystemParametersInfoW(SPI_GETWORKAREA,0,&work,0);
    int w=(int)fmax(px(420),(work.right-work.left)/2);
    SetWindowPos(win,nullptr,work.right-w,work.top,w,work.bottom-work.top,SWP_NOACTIVATE|SWP_NOZORDER);
 }
#endif
 BOOL dark=!arg(L"--light");DwmSetWindowAttribute(win,20,&dark,sizeof dark);
 edit=CreateWindowW(L"EDIT",L"",WS_CHILD|ES_LEFT|ES_AUTOHSCROLL|WS_TABSTOP,0,0,1,1,win,nullptr,inst,nullptr);
 if(!edit)return 0;
 lineEdit=edit;
 SendMessageW(edit,EM_LIMITTEXT,VENA_LIMIT,0);setFont();
 editBase=(WNDPROC)SetWindowLongPtrW(edit,GWLP_WNDPROC,(LONG_PTR)textProc);
 mem=CreateCompatibleDC(nullptr);
 GetClientRect(win,&area);resize(headless?width:area.right,headless?height:area.bottom);
 require(D2D1CreateFactory(D2D1_FACTORY_TYPE_SINGLE_THREADED,&factory));
 require(DWriteCreateFactory(DWRITE_FACTORY_TYPE_SHARED,__uuidof(IDWriteFactory),(IUnknown**)&dw));
 require(CoCreateInstance(CLSID_WICImagingFactory,nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(&wic)));
 auto props=D2D1::RenderTargetProperties(D2D1_RENDER_TARGET_TYPE_SOFTWARE,
  D2D1::PixelFormat(DXGI_FORMAT_B8G8R8A8_UNORM,D2D1_ALPHA_MODE_IGNORE),96,96);
 require(factory->CreateDCRenderTarget(&props,&rt));
 require(rt->CreateSolidColorBrush(D2D1::ColorF(0u,1.f),&ink));loadSheet();
#ifndef VENA_CONNECTED
 if(arg(L"--idle"))SetTimer(win,77,300000,[](HWND,UINT,UINT_PTR,DWORD){quit=true;});
#endif
 return 1;
}
FN void vena_title(int light){BOOL dark=!light;DwmSetWindowAttribute(win,20,&dark,sizeof dark);}
FN int vena_close(){
 if(pacing)CloseHandle(pacing);
 if(results)fclose(results);
 DestroyWindow(win);DeleteObject(font);DeleteObject(editBrush);
 SelectObject(mem,oldBmp);DeleteObject(dib);DeleteDC(mem);
 for(auto &a:cache){drop(a.text);free(a.key);}
 for(auto &a:faces)for(auto &f:a)drop(f);
 drop(artBrush);drop(sheet);drop(ink);drop(rt);drop(factory);drop(dw);drop(wic);CoUninitialize();
 return core?finishCore():0;
}
#ifdef VENA_CONNECTED
#include "bridge.hpp"
#endif
