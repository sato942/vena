// SPDX-License-Identifier: AGPL-3.0-only
// Small Windows launcher. Environment changes apply to this new process tree only.
#define NOMINMAX
#include <windows.h>
#include <shlobj.h>
#include <filesystem>
#include <string>
#include <stdexcept>

namespace fs=std::filesystem;
using std::wstring;
static int fail(const wchar_t* reason){
    MessageBoxW(nullptr,reason,L"Vena shared test",MB_OK|MB_ICONWARNING);
    return 1;
}
static fs::path runtime(const fs::path& programs){
    // Only load a 64-bit JDK from the system program directory.
    const auto root=programs/L"Eclipse Adoptium";
    if(fs::is_directory(root)){
        for(const auto& entry:fs::directory_iterator(root)){
            const auto dir=entry.path();
            const auto exe=dir/L"bin/javaw.exe";
            if(dir.filename().wstring().rfind(L"jdk-25.",0)==0&&fs::is_regular_file(exe))return exe;
        }
    }
    return {};
}
static void put(const wchar_t* name,const fs::path& dir){
    if(!SetEnvironmentVariableW(name,dir.c_str()))throw std::runtime_error("environment");
}
static wstring quote(const fs::path& value){return L"\""+value.wstring()+L"\"";}

static bool cleanup(const fs::path& temp,const fs::path& path,const wstring& id){
    // Only this launch's freshly created, canonical direct child is eligible.
    if(path.parent_path()!=temp || path.filename()!=L"VenaLab-"+id || fs::canonical(path)!=path)return false;
    for(auto& entry:fs::recursive_directory_iterator(path)){
        if(GetFileAttributesW(entry.path().c_str())&FILE_ATTRIBUTE_REPARSE_POINT)return false;
    }
    std::error_code ec;
    fs::remove_all(path,ec);
    return !ec;
}

int WINAPI wWinMain(HINSTANCE,HINSTANCE,PWSTR,int){
    try {
        PWSTR raw=nullptr;
        if(FAILED(SHGetKnownFolderPath(FOLDERID_ProgramFiles,0,nullptr,&raw)))return 1;
        const fs::path programs(raw);
        CoTaskMemFree(raw);
        auto java=runtime(programs);
        if(java.empty())return fail(L"This test needs Eclipse Temurin JDK 25 x64 in Program Files.");
        auto app=programs/L"SimpleX/app";
        if(!fs::exists(app/L"common-desktop-7.1.10-cb5c5849c5f57217bad2fd2895c466ae.jar") ||
           !fs::exists(app/L"desktop-jvm-7.1.10-d5a88d4cb6a4ff57892d789d795446.jar"))
            return fail(L"This build needs SimpleX Desktop 7.1.10 in Program Files.");
        wchar_t file[2048]={},temp[2048]={},guid[40]={};
        auto nf=GetModuleFileNameW(nullptr,file,2048),nt=GetTempPathW(2048,temp);
        if(!nf||nf>=2048||!nt||nt>=2048)return 1;
        auto bin=fs::path(file).parent_path()/L"runtime";
        if(!fs::exists(bin/L"shared.jar")||!fs::exists(bin/L"VenaShared.exe"))
            return fail(L"Extract the whole ZIP first. Keep the runtime folder beside the launcher.");
        GUID unique{};
        if(FAILED(CoCreateGuid(&unique))||StringFromGUID2(unique,guid,40)!=39)return 1;
        const wstring id(guid+1,36);
        const auto base=fs::canonical(temp);
        const auto room=base/(L"VenaLab-"+id);
        if(!fs::create_directory(room))return fail(L"Could not create a new temporary test folder.");
        put(L"USERPROFILE",room);put(L"APPDATA",room/L"roaming");put(L"LOCALAPPDATA",room/L"local");
        put(L"TEMP",room);put(L"TMP",room);
        wstring cmd=quote(java)+L" -Xms24m -Xmx320m -XX:+UseSerialGC -XX:TieredStopAtLevel=1"
            L" -XX:ActiveProcessorCount=4 --enable-native-access=ALL-UNNAMED -Dfile.encoding=UTF-8"
            L" -Djpackage.app-version=7.1.10 -Dcompose.application.configure.swing.globals=true"
            L" -Duser.home="+quote(room)+L" -Djava.io.tmpdir="+quote(room)+
            L" -Dskiko.library.path="+quote(app)+L" -Dcompose.application.resources.dir="+quote(app/L"resources")+
            L" -cp \""+(bin/L"shared.jar").wstring()+L";"+(app/L"*").wstring()+L"\" vena.Shared";
        STARTUPINFOW si{};si.cb=sizeof si;
        PROCESS_INFORMATION pi{};
        if(!CreateProcessW(java.c_str(),cmd.data(),nullptr,nullptr,FALSE,0,nullptr,room.c_str(),&si,&pi)){
            fs::remove(room);
            return fail(L"Could not start the temporary SimpleX Desktop window.");
        }
        CloseHandle(pi.hThread);
        DWORD code=1;
        if(WaitForSingleObject(pi.hProcess,INFINITE)==WAIT_OBJECT_0){
            GetExitCodeProcess(pi.hProcess,&code);
            if(!cleanup(base,room,id))fail(L"Some test files were left in the temporary folder.");
        }
        CloseHandle(pi.hProcess);
        return (int)code;
    } catch(...) {return fail(L"Could not finish the shared test. Check your temporary folder and program files.");}
}
