// SPDX-License-Identifier: AGPL-3.0-only
// Advertised commands are suggestions for a plain text draft. They never go to
// the core as commands. Keep the chat and its choices in the same snapshot.
namespace shortcuts {
static bool displayable(const string& text,size_t limit){
 if(text.empty()||text.size()>limit)return false;
 for(unsigned char ch:text)if(ch<32||ch==127)return false;
 for(auto mark:{"\u2028","\u2029","\u202a","\u202b","\u202c","\u202d","\u202e",
                "\u2066","\u2067","\u2068","\u2069"})
    if(text.find(mark)!=string::npos)return false;
 return true;
}
constexpr int maxDepth=6,maxItems=256;
static bool validWord(const string& word){
 return displayable(word,400)&&word.find(' ')==string::npos&&word.front()!='/';
}
static void collect(Event& out,J items,const string& parent,int depth,int& remaining){
 if(depth>maxDepth||!yyjson_is_arr(items))return;
 J item;size_t i,n;
 yyjson_arr_foreach(items,i,n,item){
    if(remaining<=0)return;
    --remaining;
    auto name=field(item,"label");
    if(!displayable(name,400))continue;
    auto kind=type(item);
    if(kind=="menu"){
       collect(out,get(item,"commands"),parent+name+"  ›  ",depth+1,remaining);
    }else if(kind=="command"){
       auto word=field(item,"keyword"),params=field(item,"params");
       if(!validWord(word)||
          (!params.empty()&&!displayable(params,1000)))continue;
       Row r;
       r.text[0]=parent+name;
       r.text[1]="/"+word;
       r.text[2]=params;
       out.rows.push_back(std::move(r));
    }
 }
}
static void append(Event& out,J ci){
 if(out.head.num[0]!=0)return;
 J items=nullptr;
 if(type(ci)=="group")items=get(get(get(ci,"groupInfo"),"fullGroupPreferences"),"commands");
 else if(type(ci)=="direct"){
    auto peer=get(ci,"contact");
    items=get(get(peer,"mergedPreferences"),"commands");
    if(!yyjson_is_arr(items))items=get(get(get(peer,"profile"),"preferences"),"commands");
 }
 if(!yyjson_arr_size(items))return;
 auto first=out.rows.size();
 int remaining=maxItems;
 collect(out,items,"",0,remaining);
 out.head.num[1]=int(out.rows.size()-first);
}
}
