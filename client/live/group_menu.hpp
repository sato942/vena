// SPDX-License-Identifier: AGPL-3.0-only
// Standalone worker. A one-use ticket identifies either a parent for an
// insertion or one existing item. The view never supplies a JSON path.
namespace groupMenu {
struct Node {
 size_t parent,slot;
 int depth;
 bool folder;
 string ticket;
};
struct Snapshot {
 string account,ref,name,tree;
 Person owner;
 std::vector<Node> nodes;
};
static Snapshot last;
static void clear(){last={};}
static J commands(J info){
 auto prefs=get(get(info,"groupProfile"),"groupPreferences");
 auto stored=get(prefs,"commands"),effective=get(get(info,"fullGroupPreferences"),"commands");
 if(!yyjson_is_arr(effective)||(prefs&&!yyjson_is_obj(prefs)))return nullptr;
 if(stored?!yyjson_equals(stored,effective):yyjson_arr_size(effective)!=0)return nullptr;
 return effective;
}
static bool list(Event& e,Snapshot& snap,J items,size_t parent,int depth){
 if(!yyjson_is_arr(items))return false;
 size_t i,n;J item;
 yyjson_arr_foreach(items,i,n,item){
    if(depth>shortcuts::maxDepth||snap.nodes.size()>shortcuts::maxItems)return false;
    bool folder=type(item)=="menu";
    auto name=field(item,"label"),word=field(item,"keyword"),hint=field(item,"params");
    if(!shortcuts::displayable(name,400)||(!folder&&(type(item)!="command"||
       !shortcuts::validWord(word)||(!hint.empty()&&!shortcuts::displayable(hint,1000)))))return false;
    auto children=get(item,"commands");
    size_t index=snap.nodes.size();
    snap.nodes.push_back({parent,i,depth,folder,to_string(++serial)});
    Row r;
    r.text[0]=snap.nodes.back().ticket;r.text[1]=name;r.text[2]=word;r.text[3]=hint;
    r.num[0]=int(parent);r.num[1]=int(i);r.num[2]=folder;r.num[3]=int(yyjson_arr_size(children));r.num[4]=depth;
    e.rows.push_back(std::move(r));
    if(folder&&!list(e,snap,children,index,depth+1))return false;
 }
 return true;
}
static bool send(const Job& job,J info,const Person& me,size_t page,int focus){
 auto items=commands(info);
 Snapshot snap{user,job.ref,field(info,"localDisplayName"),encoded(items),me,{}};
 snap.nodes.push_back({0,0,-1,true,to_string(++serial)});
 Event e{31};
 e.head.text[0]=job.ref;e.head.text[1]=snap.name;e.head.text[2]=snap.nodes.front().ticket;
 e.head.num[0]=job.op;e.head.num[1]=int(page);e.head.num[2]=focus;e.head.num[3]=int(yyjson_arr_size(items));
 if(snap.tree.empty()||!list(e,snap,items,0,0)||page>=snap.nodes.size())return false;
 last=std::move(snap);publish(std::move(e));return true;
}
struct Change {
 string label,word,hint;
 size_t slot=0;
 bool read(const string& body){
    auto a=body.find('\n'),b=a==string::npos?a:body.find('\n',a+1),c=b==string::npos?b:body.find('\n',b+1);
    if(c==string::npos||a>3||!digits(body.substr(0,a)))return false;
    slot=strtoul(body.substr(0,a).c_str(),nullptr,10)-1;
    label=body.substr(a+1,b-a-1);word=body.substr(b+1,c-b-1);hint=body.substr(c+1);
    return shortcuts::displayable(label,400)&&(word.empty()?hint.empty():
        shortcuts::validWord(word)&&(hint.empty()||shortcuts::displayable(hint,1000)));
 }
};
using M=yyjson_mut_val*;
static M children(M root,const Snapshot& snap,size_t parent){
 if(!parent)return root;
 const auto& node=snap.nodes[parent];
 auto group=yyjson_mut_arr_get(children(root,snap,node.parent),node.slot);
 return yyjson_mut_obj_get(group,"commands");
}
static bool assign(yyjson_mut_doc* doc,M obj,const char* name,const string& text){
 return yyjson_mut_obj_put(obj,yyjson_mut_str(doc,name),yyjson_mut_strcpy(doc,text.c_str()));
}
static string merge(J info,const Snapshot& snap,const Node& node,size_t parent,int op,const Change& edit){
 std::unique_ptr<yyjson_mut_doc,decltype(&yyjson_mut_doc_free)> store(yyjson_mut_doc_new(nullptr),&yyjson_mut_doc_free);
 auto doc=store.get();
 auto profile=yyjson_val_mut_copy(doc,get(info,"groupProfile"));
 if(!profile)return {};
 yyjson_mut_doc_set_root(doc,profile);
 auto prefs=permissions::object(doc,profile,"groupPreferences");
 if(!prefs)return {};
 auto tree=yyjson_mut_obj_get(prefs,"commands");
 if(!tree)tree=yyjson_mut_obj_add_arr(doc,prefs,"commands");
 auto array=children(tree,snap,parent);
 if(!yyjson_mut_is_arr(array))return {};
 M item;
 if(op==128){
    if(!node.folder||node.depth>=shortcuts::maxDepth||snap.nodes.size()>shortcuts::maxItems)return {};
    item=yyjson_mut_obj(doc);
    if(!item||!yyjson_mut_obj_add_str(doc,item,"type",edit.word.empty()?"menu":"command"))return {};
    if(edit.word.empty()&&!yyjson_mut_obj_add_arr(doc,item,"commands"))return {};
 }else{
    item=yyjson_mut_arr_remove(array,node.slot);
    if(!item||(op==129&&node.folder!=edit.word.empty()))return {};
 }
 if(op!=130){
    if(!assign(doc,item,"label",edit.label))return {};
    if(!edit.word.empty()){
       if(!assign(doc,item,"keyword",edit.word))return {};
       if(edit.hint.empty())yyjson_mut_obj_remove_key(item,"params");
       else if(!assign(doc,item,"params",edit.hint))return {};
    }
    if(!yyjson_mut_arr_insert(array,item,edit.slot))return {};
 }
 auto raw=yyjson_mut_write(doc,0,nullptr);
 if(!raw)return {};
 string result(raw);free(raw);return result;
}
static bool request(const Job& job){
 auto old=std::move(last);clear();
 const auto& ref=job.ref;
 auto fail=[&](string why){notice(6,std::move(why),job.op,ref);return false;};
 if(ref!=selected||ref!=roster.ref||!target(ref)||ref[0]!='#')return fail("Reopen Members.");
 Answer check("/_members "+ref);
 auto info=get(get(check.result,"group"),"groupInfo");
 Person me;
 if(check.tag!="groupMembers"||!sameUser(check)||!permissions::ownerInfo(info,ref,me)||
    !roster.me.same(me)||field(info,"localDisplayName")!=roster.name)return fail("Only the current owner can edit commands.");
 if(job.op==127){
    if(!send(job,info,me,0,0))return fail("This menu needs to be edited in SimpleX.");
    return false;
 }
 auto found=std::find_if(old.nodes.begin(),old.nodes.end(),[&](const Node& n){return n.ticket==job.item;});
 if(old.account!=user||old.ref!=ref||old.name!=roster.name||found==old.nodes.end()||!me.same(old.owner)||
    old.tree.empty()||encoded(commands(info))!=old.tree)return fail("Menu changed. Reopen it before saving.");
 auto index=size_t(found-old.nodes.begin());
 bool add=job.op==128,remove=job.op==130;
 auto parent=add?index:found->parent;
 Change edit;
 if((!add&&!index)||(remove?!job.body.empty():!edit.read(job.body)))return fail("Check the command and try again.");
 auto profile=merge(info,old,*found,parent,job.op,edit);
 if(profile.empty())return fail("Could not prepare this change.");
 std::unique_ptr<yyjson_doc,decltype(&yyjson_doc_free)> expected(yyjson_read(profile.data(),profile.size(),0),&yyjson_doc_free);
 auto tree=get(get(yyjson_doc_get_root(expected.get()),"groupPreferences"),"commands");
 if(!yyjson_is_arr(tree))return fail("Could not verify this menu.");
 if(yyjson_equals(tree,commands(info)))return fail("No changes to save.");
 Answer result("/_group_profile "+ref+" "+profile);
 auto next=get(result.result,"toGroup");
 Person after;
 if(result.tag!="groupUpdated"||!sameUser(result)||!permissions::ownerInfo(next,ref,after)||!me.same(after)||
    !yyjson_equals(tree,commands(next))||!send(job,next,after,parent,int(remove?found->slot:edit.slot)))
    return fail("Change unconfirmed. Reopen the menu to check.");
 listPeople(ref);
 return true;
}
}
