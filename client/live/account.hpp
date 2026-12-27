// SPDX-License-Identifier: AGPL-3.0-only
// Standalone Personal only. Profile changes invalidate the account snapshot.
// Read settings on demand. Changing a setting always needs a fresh matching view.
static string encoded(J obj){
 if(!obj)return "";
 char* raw=yyjson_val_write(obj,0,nullptr);
 if(!raw)return "";
 string value(raw);free(raw);return value;
}
struct Account {
 string ticket,name,full,bio,description,profile,address,addressId,settings,domain,image;
 bool show=false,members=false,groups=false,badge=false;
 int policy=-1;
 bool read(bool withAddress){
    // /user can return the old acceptance flags after cmdOk on 7.1.7.0.
    // /users reads the saved record. Only inspect the current visible profile.
    Answer a("/users");
    if(a.tag!="usersList")return false;
    J me=nullptr,itemUser;size_t i,n;
    yyjson_arr_foreach(get(a.result,"users"),i,n,itemUser){
       auto record=get(itemUser,"user");
       if(number(record,"userId")==user&&flag(record,"activeUser")&&!get(record,"viewPwdHash")){
          me=record;break;
       }
    }
    if(!me)return false;
    auto p=get(me,"profile");
    profile=encoded(p);name=field(p,"displayName");full=field(p,"fullName");bio=field(p,"shortDescr");
    description=field(p,"description");
    image=field(p,"image");badge=get(p,"localBadge")!=nullptr;
    members=flag(me,"autoAcceptMemberContacts");groups=flag(me,"autoAcceptGroupInvitations");
    show=!field(p,"contactLink").empty();domain=field(get(p,"contactDomain"),"domain");
    if(name.empty()||profile.empty())return false;
    if(!withAddress)return true;
    Answer link("/_show_address "+user);
    if(link.storeError=="userContactLinkNotFound")return true;
    if(link.tag!="userContactLink"||number(get(link.result,"user"),"userId")!=user)return false;
    auto item=get(link.result,"contactLink"),inv=get(item,"connLinkContact"),options=get(item,"addressSettings");
    addressId=number(item,"userContactLinkId");address=field(inv,"connShortLink");
    if(address.empty())address=field(inv,"connFullLink");
    settings=encoded(options);
    if(!digits(addressId)||address.empty()||settings.empty())return false;
    policy=flag(options,"businessAddress")||get(options,"autoReply")||get(options,"chatLayout")?3:
        !get(options,"autoAccept")?0:flag(get(options,"autoAccept"),"acceptIncognito")?2:1;
    return true;
 }
 bool matches(const Account& old)const{
    return profile==old.profile&&groups==old.groups&&members==old.members&&addressId==old.addressId&&
           address==old.address&&settings==old.settings;
 }
 void send(int op){
    ticket=to_string(++serial);
    Event e{12};auto& row=e.head;
    row.num[0]=op;row.num[1]=members;row.num[2]=groups;row.num[3]=show;row.num[4]=policy;
    row.text[0]=name;row.text[1]=full;row.text[2]=bio;row.text[3]=address;
    row.text[4]=ticket;row.text[5]=domain;
    row.num[5]=!image.empty();row.num[6]=badge;row.num[8]=pictures::remember(image);
    row.num[7]=!fitsDescription(description);
    if(!row.num[7])row.text[6]=description;
    publish(std::move(e));
 }
};
static Account account;
static string editProfile(const Account& before,const char* key,const string& value){
 auto src=yyjson_read(before.profile.data(),before.profile.size(),0);
 if(!src)return "";
 auto d=yyjson_mut_doc_new(nullptr);
 auto p=yyjson_val_mut_copy(d,yyjson_doc_get_root(src));
 yyjson_mut_doc_set_root(d,p);
 for(auto field:{"profileId","localAlias","contactDomainVerified","localBadge"})
    yyjson_mut_obj_remove_key(p,field);
 yyjson_mut_obj_remove_key(p,key);
 bool drop=value.empty()&&(!strcmp(key,"shortDescr")||!strcmp(key,"image")||!strcmp(key,"description"));
 bool ok=drop||yyjson_mut_obj_add_str(d,p,key,value.c_str());
 char* raw=ok?yyjson_mut_write(d,0,nullptr):nullptr;
 string out=raw?raw:"";free(raw);yyjson_mut_doc_free(d);yyjson_doc_free(src);
 return out;
}
static bool accountAction(const Job& job){
 int op=job.op;
 auto fail=[&](string msg){notice(6,std::move(msg),op);return false;};
 const string& value=job.body;
 bool address=(op>=41&&op<=45)||op==51;
 Account before;
 if(!before.read(address))return fail("Could not check your profile. Reopen settings.");
 if(op==40||op==41){account=std::move(before);account.send(op);return false;}
 if(job.item.empty()||job.item!=account.ticket||!before.matches(account))
    return fail("Settings changed. Reopen settings.");
 bool on=value=="on";
 string cmd,tag;
 if(op==42&&before.address.empty()){
    cmd="/_address "+user;tag="userContactLinkCreated";
 }else if(op==43&&!before.address.empty()){
    cmd="/_delete_address "+user;tag="userContactLinkDeleted";
 }else if(op==44&&!before.address.empty()&&on!=before.show){
    cmd="/_profile_address "+user+" "+(on?"on":"off");tag="userProfileUpdated";
 }else if(op==45&&before.policy>=0&&before.policy<3){
    // Preserve custom and business addresses unchanged. Only replace the personal default.
    if(on==(before.policy!=0))return fail("Check the current address setting.");
    cmd="/_address_settings "+user+" "+(on?
        "{\"businessAddress\":false,\"autoAccept\":{\"acceptIncognito\":false}}":
        "{\"businessAddress\":false}");
    tag="userContactLinkUpdated";
 }else if((op==46||op==47)&&on!=(op==46?before.members:before.groups)){
    cmd=string("/_set accept ")+(op==46?"member contacts ":"group invitations ")+user+" "+(on?"on":"off");
    tag="cmdOk";
 }else if((op>=48&&op<=50)||op==126){
    if(before.badge)return fail("Edit badged profiles in SimpleX.");
    if(op==126){
       if(!fitsDescription(before.description)||!fitsDescription(value))return fail("Check the description length.");
    }else if(value.size()>(op==50?360:120)||(op==48&&value.empty()))return fail("Choose a shorter value.");
    auto p=editProfile(before,op==48?"displayName":op==49?"fullName":op==50?"shortDescr":"description",value);
    if(p.empty())return fail("Could not edit the profile.");
    cmd="/_profile "+user+" "+p;tag="userProfileUpdated";
 }else if(op==51&&before.show&&!before.address.empty()){
    if(value.size()>253||value.find_first_not_of("0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ.-")!=string::npos)
        return fail("Use a registered domain name.");
    cmd="/_set domain "+user+(value.empty()?"":" "+value);tag="userProfileUpdated";
 }else return fail("Check this setting and try again.");
 Answer changed(cmd);
 if(changed.tag!=tag&&!(tag=="userProfileUpdated"&&changed.tag=="userProfileNoChange"))
    return fail(op==51?"Check the name registered to this address.":"Change unconfirmed. Reopen settings to check.");
 Account after;
 if(!after.read(address)||(op==42&&after.address.empty())||(op==43&&!after.address.empty())||
    (op==44&&after.show!=on)||(op==45&&after.policy!=(on?1:0))||
    (op==46&&after.members!=on)||(op==47&&after.groups!=on)||
    (op==48&&after.name!=value)||(op==49&&after.full!=value)||
    (op==50&&after.bio!=value)||(op==51&&after.domain!=value)||(op==126&&after.description!=value))
     return fail("Check the saved value. Reopen settings.");
 account=std::move(after);account.send(op);
 return op>=48||op==44||op==43;
}
