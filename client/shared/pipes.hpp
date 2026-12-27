// SPDX-License-Identifier: AGPL-3.0-only
// Included in sx, only for the shared client. The launcher owns the engine.
// Request/response order is strict. One worker writes, one reader routes
// invalidations and replies. No UI polling and no local database fallback.
static HANDLE inputPipe, outputPipe;
static std::mutex replyLock;
static std::condition_variable replyReady;
static std::string reply;
static std::atomic<bool> disconnected{false};
static bool transfer(HANDLE pipe,void *data,DWORD bytes,bool send){
 auto ptr=static_cast<unsigned char*>(data);
 while(bytes){
    DWORD n=0;
    bool ok=send?WriteFile(pipe,ptr,bytes,&n,nullptr):ReadFile(pipe,ptr,bytes,&n,nullptr);
    if(!ok||n==0)return false;
    bytes-=n;ptr+=n;
 }
 return true;
}
static void detach(){
 disconnected=true;
 replyReady.notify_all();cv.notify_all();
 if(!stopping)PostMessageW(win,WM_CLOSE,0,0);
}
static void pump(){
 while(!stopping&&!disconnected){
    DWORD n=0;
    if(!transfer(inputPipe,&n,sizeof n,false))break;
    n=_byteswap_ulong(n);
    if(n>16*1024*1024)break;
    if(n==0){
       std::lock_guard<std::mutex> guard(lock);
       changed=true;cv.notify_one();continue;
    }
    string msg(n,'\0');
    if(!transfer(inputPipe,&msg[0],n,false))break;
    std::lock_guard<std::mutex> guard(replyLock);
    if(!reply.empty())break;
    reply=std::move(msg); replyReady.notify_one();
 }
 detach();
}
static string request(const string& msg){
 if(disconnected||stopping||msg.size()>96*1024)return {};
 DWORD n=_byteswap_ulong((DWORD)msg.size());
 if(!transfer(outputPipe,&n,sizeof n,true)||!transfer(outputPipe,(void*)msg.data(),(DWORD)msg.size(),true)){
    detach();return {};
 }
 std::unique_lock<std::mutex> guard(replyLock);
 if(!replyReady.wait_for(guard,std::chrono::seconds(10),[]{
    return !reply.empty()||disconnected||stopping;
 })){detach();return {};}
 string data;data.swap(reply);return data;
}
static bool attach(){
 inputPipe=GetStdHandle(STD_INPUT_HANDLE);outputPipe=GetStdHandle(STD_OUTPUT_HANDLE);
 return GetFileType(inputPipe)==FILE_TYPE_PIPE&&GetFileType(outputPipe)==FILE_TYPE_PIPE;
}
