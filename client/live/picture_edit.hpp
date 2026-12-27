// SPDX-License-Identifier: AGPL-3.0-only
// Prepare an exact preview on the worker. Saving never reopens the selected file.
struct PictureReview {
 string ticket,user,ref,name,original,image;
 Person owner;
};
static PictureReview pictureReview;
static bool pictureAction(const Job& job){
 auto fail=[&](string msg){notice(6,std::move(msg),job.op,job.ref);return false;};
 if(job.op==125){
    if(job.item==pictureReview.ticket)pictureReview={};
    return false;
 }
 const bool group=!job.ref.empty();
 if(job.op==123){
    pictureReview={};
    PictureReview r;r.user=user;r.ref=job.ref;
    if(job.item.empty())return fail("Reopen the profile.");
    if(group){
       if(job.ref!=selected||roster.ref!=job.ref||roster.me.role!="owner"||roster.me.blocked||
          job.item!=roster.photoTicket)return fail("Reopen the group profile.");
       r.name=roster.name;r.owner=roster.me;r.original=roster.image;
    }else{
       if(account.ticket!=job.item||account.badge)return fail("Reopen My profile.");
       r.original=account.profile;r.name=account.name;
    }
    Event e{29};
    if(job.body=="remove"&&job.path.empty()){
       if((group?roster.image:account.image).empty())return fail("No picture to remove.");
    }else{
       OpenFileRef file;
       if(!job.body.empty()||!diskFile(job.path)||!file.open(job.path)||file.info.nNumberOfLinks!=1||
          !file.size()||file.size()>pictures::maxSource)return fail("Choose a local picture up to 16 MB.");
       pictures::Bytes raw((size_t)file.size());DWORD n=0;
       if(!ReadFile(file.h,raw.data(),(DWORD)raw.size(),&n,nullptr)||n!=raw.size())return fail("Cannot read this picture.");
       pictures::Codec codec;
       r.image=codec.prepare(raw);
       if(r.image.empty()||r.image.size()>pictures::maxEncoded||!pictures::unpack(r.image,e.image))
          return fail("Choose a smaller PNG or JPEG picture.");
       if(r.image==(group?roster.image:account.image))return fail("This is already your picture.");
       e.head.num[8]=pictures::remember(r.image);
       if(!e.head.num[8])return fail("Could not preview this picture.");
    }
    r.ticket=to_string(++serial);
    e.head.num[0]=123;e.head.text[0]=job.ref;e.head.text[1]=r.ticket;e.head.text[2]=job.item;
    pictureReview=std::move(r);
    publish(std::move(e));return false;
 }
 auto r=std::move(pictureReview);pictureReview={};
 if(job.op!=124||r.ticket.empty()||r.ticket!=job.item||r.user!=user||r.ref!=job.ref||!job.body.empty())
    return fail("Preview the picture again.");
 if(!group){
    Account before;
    if(!before.read(false)||before.profile!=r.original||before.badge)return fail("Profile changed. Reopen My profile.");
    auto next=editProfile(before,"image",r.image);
    if(next.empty())return fail("Cannot edit this profile.");
    Answer changed("/_profile "+user+" "+next);
    Account after;
    if(changed.tag!="userProfileUpdated"||!after.read(false)||after.image!=r.image)
       return fail("Reopen My profile to check the picture.");
    account=std::move(after);account.send(124);
    return true;
 }
 if(selected!=r.ref||!target(r.ref)||r.ref[0]!='#')return fail("Reopen the group profile.");
 Answer current("/_members "+r.ref);
 auto info=get(get(current.result,"group"),"groupInfo"),profile=get(info,"groupProfile");
 auto me=person(get(info,"membership"));
 if(current.tag!="groupMembers"||!sameUser(current)||"#"+number(info,"groupId")!=r.ref||
    field(info,"localDisplayName")!=r.name||!me.same(r.owner)||me.role!="owner"||!active(me.status)||
    me.blocked||!yyjson_is_obj(profile)||field(profile,"image")!=r.original)
    return fail("Group changed. Reopen the group profile.");
 auto doc=yyjson_mut_doc_new(nullptr);
 auto copy=yyjson_val_mut_copy(doc,profile);yyjson_mut_doc_set_root(doc,copy);
 bool ok=copy&&(r.image.empty()?yyjson_mut_obj_remove_key(copy,"image")!=nullptr:
      yyjson_mut_obj_put(copy,yyjson_mut_str(doc,"image"),yyjson_mut_str(doc,r.image.c_str())));
 char* raw=ok?yyjson_mut_write(doc,0,nullptr):nullptr;
 yyjson_mut_doc_free(doc);
 if(!raw)return fail("Could not prepare the group picture.");
 auto command="/_group_profile "+r.ref+" "+raw;free(raw);
 Answer saved(command);
 auto updated=get(saved.result,"toGroup");
 if(saved.tag!="groupUpdated"||!sameUser(saved)||"#"+number(updated,"groupId")!=r.ref||
    field(get(updated,"groupProfile"),"image")!=r.image||!listPeople(r.ref)||roster.image!=r.image)
    return fail("Reopen the group profile to check the picture.");
 notice(5,r.image.empty()?"Picture removed.":"Picture saved.",124,r.ref);
 return true;
}
