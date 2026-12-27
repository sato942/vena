// SPDX-License-Identifier: AGPL-3.0-only
// Start the installed Desktop UI with its normal profile and one optional view.
#define NOMINMAX
#include <windows.h>
#include <shlobj.h>
#include <filesystem>
#include <string>
#include <stdexcept>

namespace fs=std::filesystem;
using std::wstring;
static int fail(const wchar_t* reason){
    MessageBoxW(nullptr,reason,L"SimpleX and Vena",MB_OK|MB_ICONWARNING);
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

static wstring quote(const fs::path& value){return L"\""+value.wstring()+L"\"";}
int WINAPI wWinMain(HINSTANCE,HINSTANCE,PWSTR,int){
    try{
        PWSTR raw=nullptr;
        if(FAILED(SHGetKnownFolderPath(FOLDERID_ProgramFiles,0,nullptr,&raw)))return 1;
        const fs::path programs(raw);
        CoTaskMemFree(raw);
        auto java=runtime(programs);
        if(java.empty())return fail(L"Vena needs Eclipse Temurin JDK 25 x64 in Program Files.");
        auto app=programs/L"SimpleX"/L"app";
        if(!fs::exists(app/L"common-desktop-7.1.10-cb5c5849c5f57217bad2fd2895c466ae.jar") ||
           !fs::exists(app/L"desktop-jvm-7.1.10-d5a88d4cb6a4ff57892d789d795446.jar"))
            return fail(L"This connector needs SimpleX Desktop 7.1.10. You can still open SimpleX normally.");
        wchar_t file[2048]={};
        auto nf=GetModuleFileNameW(nullptr,file,2048);
        if(!nf||nf>=2048)return 1;
        auto bin=fs::path(file).parent_path()/L"runtime"/std::to_wstring(VENA_DESKTOP_REVISION);
        if(!fs::is_regular_file(bin/L"desktop.jar")||!fs::is_regular_file(bin/L"VenaView.exe"))
            return fail(L"Keep the runtime folder beside the launcher.");
        wstring cmd=quote(java)+L" -Xms24m -XX:+UseSerialGC -XX:TieredStopAtLevel=1"
            L" -XX:ActiveProcessorCount=4 --enable-native-access=ALL-UNNAMED -Dfile.encoding=UTF-8"
            L" -Djpackage.app-version=7.1.10 -Dcompose.application.configure.swing.globals=true"
            L" -Dskiko.library.path="+quote(app)+L" -Dcompose.application.resources.dir="+quote(app/L"resources")+
            L" -cp \""+(bin/L"desktop.jar").wstring()+L";"+(app/L"*").wstring()+L"\" vena.desktop.Host";
        STARTUPINFOW si{};si.cb=sizeof si;
        PROCESS_INFORMATION pi{};
        if(!CreateProcessW(java.c_str(),cmd.data(),nullptr,nullptr,FALSE,0,nullptr,bin.c_str(),&si,&pi))
            return fail(L"Windows could not open SimpleX and Vena.");
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
        return 0;
    }catch(...){return fail(L"Could not verify the installation. Open SimpleX normally.");}
}
