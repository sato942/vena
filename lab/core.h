// SPDX-License-Identifier: AGPL-3.0-only
// Offline test build only. The portable application does not include this file.
#pragma once
#include <process.h>
static HANDLE haltCore,coreThread;
static void (*releaseResult)(void*);
static bool has(char *p,const char* a,const char *b=nullptr){
    if(!p)return false;
    bool valid=strstr(p,a)&&(!b||strstr(p,b));
    releaseResult(p);return valid;
}
static unsigned __stdcall exercise(void*){
    wchar_t lib[1024],base[1024],dir[1024],file[1100];
    if(!GetModuleFileNameW(nullptr,lib,900))return 1;
    auto slash=wcsrchr(lib,L'\\'); if(!slash)return 2;
    slash[1]=0;wcscat_s(lib,L"core\\libsimplex.dll");
    auto dll=LoadLibraryExW(lib,nullptr,LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR|LOAD_LIBRARY_SEARCH_SYSTEM32);
    if(!dll)return 3;
    auto init=(void(*)(int*,char***))GetProcAddress(dll,"hs_init_with_rtsopts");
    auto open=(char*(*)(const char*,const char*,const char*,void**))GetProcAddress(dll,"chat_migrate_init");
    auto cmd=(char*(*)(void*,const char*))GetProcAddress(dll,"chat_send_cmd");
    auto recv=(char*(*)(void*,int))GetProcAddress(dll,"chat_recv_msg_wait");
    auto closeStore=(char*(*)(void*))GetProcAddress(dll,"chat_close_store");
    releaseResult=(void(*)(void*))GetProcAddress(GetModuleHandleW(L"ucrtbase.dll"),"free");
    if(!init||!open||!cmd||!recv||!closeStore||!releaseResult)return 4;
    char a[]="simplex",b[]="+RTS",c[]="-A64m",d[]="-H64m",e[]="--install-signal-handlers=no";
    int n=0;auto words=CommandLineToArgvW(GetCommandLineW(),&n);
    for(int i=1;words&&i<n;i++)if(!wcscmp(words[i],L"--lean")){
        strcpy_s(c,"-A4m");strcpy_s(d,"-H16m");
    }
    LocalFree(words);
    char *args[]={a,b,c,d,e,nullptr},**argv=args;int argc=5;
    init(&argc,&argv);
    DWORD length=GetTempPathW(900,base);
    if(!length||length>=900)return 5;
    swprintf_s(dir,L"%lsVenaLab-%lu-%llu",base,GetCurrentProcessId(),GetTickCount64());
    swprintf_s(file,L"%ls\\fixture",dir);
    char prefix[4096];if(!WideCharToMultiByte(CP_UTF8,0,file,-1,prefix,sizeof prefix,nullptr,nullptr))return 6;
    if(!CreateDirectoryW(dir,nullptr))return 7;
    void* ctrl=nullptr;
    unsigned result=8;
    if(has(open(prefix,"","yesUp",&ctrl),"\"type\":\"ok\"")&&ctrl){
        // No networking command. Deliberately use /user before the local profile exists.
        bool noUser=has(cmd(ctrl,"/user"),"noActiveUser");
        bool created=has(cmd(ctrl,R"(/_create user {"profile":{"displayName":"VenaLab","fullName":""},"pastTimestamp":false,"userChatRelay":false,"clientService":false})"),"activeUser","VenaLab");
        bool active=has(cmd(ctrl,"/user"),"activeUser","VenaLab");
        auto pending=recv(ctrl,10000);
        bool timeout=pending && !pending[0];
        if(pending)releaseResult(pending);
        result=!noUser?9:!created?10:!active?11:!timeout?12:0;
        if(!result)WaitForSingleObject(haltCore,330000);
        char *error=closeStore(ctrl);
        if(!error||error[0])result=13;
        if(error)releaseResult(error);
    }
    // Remove only our own known store files. Fail if anything unexpected remains.
    const wchar_t *names[]={L"chat",L"agent"};
    const wchar_t *suffixes[]={L"",L"-shm",L"-wal",L"-journal"};
    for(auto name:names)for(auto suffix:suffixes){
        swprintf_s(file,L"%ls\\fixture_%ls.db%ls",dir,name,suffix);
        DeleteFileW(file);
    }
    if(!RemoveDirectoryW(dir)&&!result)result=14;
    return result;
}
static void startCore(){
    haltCore=CreateEventW(nullptr,TRUE,FALSE,nullptr);
    coreThread=(HANDLE)_beginthreadex(nullptr,0,exercise,nullptr,0,nullptr);
}
static int finishCore(){
    SetEvent(haltCore);
    if(WaitForSingleObject(coreThread,10000)!=WAIT_OBJECT_0)return 15;
    DWORD status=16; GetExitCodeThread(coreThread,&status);
    CloseHandle(coreThread);CloseHandle(haltCore);return (int)status;
}
