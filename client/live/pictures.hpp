// SPDX-License-Identifier: AGPL-3.0-only
// The command worker owns the image data and WIC codecs. The UI requests
// visible thumbnails by number and only uploads finished pixels to Direct2D.
namespace pictures {
using Bytes=std::vector<BYTE>;
constexpr UINT side=128;
constexpr size_t maxSource=16*1024*1024, maxEncoded=12400;
template<class T> struct Com {
 T* p=nullptr;
 Com()=default;
 Com(const Com&)=delete;
 ~Com(){drop(p);}
 T* operator->()const{return p;}
};
struct Codec {
 HRESULT init=CoInitializeEx(nullptr,COINIT_MULTITHREADED);
 Com<IWICImagingFactory> f;
 Codec(){
    if(SUCCEEDED(init)||init==RPC_E_CHANGED_MODE)
       CoCreateInstance(CLSID_WICImagingFactory,nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(&f.p));
 }
 ~Codec(){drop(f.p);if(SUCCEEDED(init))CoUninitialize();}
 // Only native PNG and JPEG. Reject oversized inputs before any pixel conversion.
 bool square(Bytes& data,Bytes& result,bool local){
    if(!f.p||data.size()<24||data.size()>maxSource)return false;
    bool png=!memcmp(data.data(),"\x89PNG\r\n\x1a\n",8);
    if(!png&&memcmp(data.data(),"\xff\xd8\xff",3))return false;
    Com<IWICStream> source;Com<IWICBitmapDecoder> decoder;Com<IWICBitmapFrameDecode> frame;
    UINT w=0,h=0;
    if(FAILED(f->CreateStream(&source.p))||FAILED(source->InitializeFromMemory(data.data(),(DWORD)data.size()))||
       FAILED(f->CreateDecoder(png?GUID_ContainerFormatPng:GUID_ContainerFormatJpeg,&GUID_VendorMicrosoft,&decoder.p))||
       FAILED(decoder->Initialize(source.p,WICDecodeMetadataCacheOnDemand))||
       FAILED(decoder->GetFrame(0,&frame.p))||FAILED(frame->GetSize(&w,&h))||!w||!h||
       w>12000||h>12000||uint64_t(w)*h>(local?50000000:4194304))return false;
    UINT span=std::min(w,h);
    WICRect box{int((w-span)/2),int((h-span)/2),int(span),int(span)};
    Com<IWICBitmapClipper> crop;Com<IWICBitmapScaler> scaler;Com<IWICFormatConverter> convert;
    if(FAILED(f->CreateBitmapClipper(&crop.p))||FAILED(crop->Initialize(frame.p,&box))||
       FAILED(f->CreateBitmapScaler(&scaler.p))||FAILED(scaler->Initialize(crop.p,side,side,WICBitmapInterpolationModeFant))||
       FAILED(f->CreateFormatConverter(&convert.p))||
       FAILED(convert->Initialize(scaler.p,GUID_WICPixelFormat32bppPBGRA,WICBitmapDitherTypeNone,nullptr,0,WICBitmapPaletteTypeCustom)))return false;
    Com<IWICBitmapFlipRotator> rotate;
    IWICBitmapSource* final=convert.p;
    if(local&&!png){
       Com<IWICMetadataQueryReader> metadata;PROPVARIANT v{};
       if(SUCCEEDED(frame->GetMetadataQueryReader(&metadata.p))&&
          SUCCEEDED(metadata->GetMetadataByName(L"/app1/ifd/{ushort=274}",&v))&&v.vt==VT_UI2&&v.uiVal>1&&v.uiVal<=8){
          int turns[]={0,0,8,2,16,9,1,17,3};
          int transform=turns[v.uiVal];
          if(FAILED(f->CreateBitmapFlipRotator(&rotate.p))||
             FAILED(rotate->Initialize(convert.p,WICBitmapTransformOptions(transform)))){PropVariantClear(&v);return false;}
          final=rotate.p;
       }
       PropVariantClear(&v);
    }
    result.resize(side*side*4);
    return SUCCEEDED(final->CopyPixels(nullptr,side*4,(UINT)result.size(),result.data()));
 }
 // Encode pixels into a fresh stream. Source paths, EXIF and thumbnails never
 // become part of the profile. Keep transparency when a PNG fits.
 string encode(Bytes& rgba,UINT size,bool png){
    Com<IStream> stream;Com<IWICBitmapEncoder> enc;Com<IWICBitmapFrameEncode> frame;
    Com<IWICBitmap> image;Com<IWICBitmapScaler> scale;Com<IWICFormatConverter> convert;
    WICPixelFormatGUID fmt=png?GUID_WICPixelFormat32bppBGRA:GUID_WICPixelFormat24bppBGR;
    if(FAILED(CreateStreamOnHGlobal(nullptr,TRUE,&stream.p))||
       FAILED(f->CreateEncoder(png?GUID_ContainerFormatPng:GUID_ContainerFormatJpeg,&GUID_VendorMicrosoft,&enc.p))||
       FAILED(enc->Initialize(stream.p,WICBitmapEncoderNoCache))||FAILED(enc->CreateNewFrame(&frame.p,nullptr))||
       FAILED(frame->Initialize(nullptr))||FAILED(frame->SetSize(size,size))||FAILED(frame->SetPixelFormat(&fmt))||
       FAILED(f->CreateBitmapFromMemory(side,side,GUID_WICPixelFormat32bppPBGRA,side*4,(UINT)rgba.size(),rgba.data(),&image.p))||
       FAILED(f->CreateBitmapScaler(&scale.p))||FAILED(scale->Initialize(image.p,size,size,WICBitmapInterpolationModeFant))||
       FAILED(f->CreateFormatConverter(&convert.p))||
       FAILED(convert->Initialize(scale.p,fmt,WICBitmapDitherTypeNone,nullptr,0,WICBitmapPaletteTypeCustom))||
       FAILED(frame->WriteSource(convert.p,nullptr))||FAILED(frame->Commit())||FAILED(enc->Commit()))return "";
    STATSTG stat{};ULONG bytes=0;
    if(FAILED(stream->Stat(&stat,STATFLAG_NONAME))||stat.cbSize.QuadPart>9250||!stat.cbSize.QuadPart||
       FAILED(stream->Seek({},STREAM_SEEK_SET,nullptr)))return "";
    Bytes raw(stat.cbSize.LowPart);
    if(FAILED(stream->Read(raw.data(),(ULONG)raw.size(),&bytes))||bytes!=raw.size())return "";
    char b64[maxEncoded];DWORD len=sizeof b64;
    if(!CryptBinaryToStringA(raw.data(),bytes,CRYPT_STRING_BASE64|CRYPT_STRING_NOCRLF,b64,&len))return "";
    // The 7.1 core accepts "jpeg" but silently stores an empty image.
    return string(png?"data:image/png;base64,":"data:image/jpg;base64,")+b64;
 }
 string prepare(Bytes& data){
    Bytes rgba;
    if(!square(data,rgba,true))return "";
    auto pic=encode(rgba,side,true);
    if(!pic.empty())return pic;
    for(size_t i=0;i<rgba.size();i+=4){
       for(int k=0;k<3;k++)rgba[i+k]+=((255-rgba[i+3])*245)/255;
       rgba[i+3]=255;
    }
    for(UINT size:{side,96u,72u,48u}){
       pic=encode(rgba,size,false);
       if(!pic.empty())return pic;
    }
    return "";
 }
};
static bool unpack(const string& data,Bytes& out){
 auto comma=data.find(',');
 if(comma==string::npos||comma>24||data.size()>25000)return false;
 auto head=data.substr(0,comma);
 if(head!="data:image/png;base64"&&head!="data:image/jpeg;base64"&&head!="data:image/jpg;base64")return false;
 Bytes raw(data.size());DWORD size=(DWORD)raw.size();
 if(comma+1>=data.size()||!CryptStringToBinaryA(data.data()+comma+1,(DWORD)(data.size()-comma-1),
    CRYPT_STRING_BASE64|CRYPT_STRING_STRICT,raw.data(),&size,nullptr,nullptr))return false;
 raw.resize(size);
 static thread_local Codec codec;
 return codec.square(raw,out,false);
}

// Encoded images are deduplicated on the worker. A profile switch discards all
// identifiers. Tokens never refer to another picture, even after eviction.
static std::map<string,int> sources;
struct Source {const string* data;uint64_t seen;};
static std::map<int,Source> index;
static size_t bytes=0;
static int token=0;
static uint64_t scan=0;
static auto discard(std::map<int,Source>::iterator it){
 bytes-=it->second.data->size();
 sources.erase(*it->second.data);
 return index.erase(it);
}
static void beginList(){
 ++scan;
 if(bytes<11*1024*1024&&index.size()<3500)return;
 for(auto it=index.begin();it!=index.end();){
    if(it->second.seen+1<scan)it=discard(it);
    else ++it;
 }
}
static int remember(string data,bool bulk=false){
 if(data.empty()||data.size()>25000||data.compare(0,11,"data:image/"))return 0;
 auto hit=sources.find(data);
 if(hit!=sources.end()){index.at(hit->second).seen=scan;return hit->second;}
 // Reserve space for opened chats and previews. Don't evict the top of a
 // large list while still building the bottom of that same snapshot.
 if(bulk&&(bytes+data.size()>12*1024*1024||index.size()>=3800))return 0;
 while(bytes+data.size()>maxSource||index.size()>=4096)discard(index.begin());
 bytes+=data.size();
 auto saved=sources.emplace(std::move(data),++token).first;
 index[token]={&saved->first,scan};
 return token;
}
static int of(J profile,bool bulk=false){
 auto v=get(profile,"image");
 return v&&yyjson_get_len(v)<=25000?remember(str(v),bulk):0;
}
static void clear(){sources.clear();index.clear();bytes=0;}
static void load(int id){
 Event e{30};e.head.num[8]=id;
 auto it=index.find(id);
 if(it!=index.end()&&!unpack(*it->second.data,e.image))e.image.clear();
 publish(std::move(e));
}

// On the window thread only. Bound both decoded texture memory and requests.
struct Tile {
 ID2D1BitmapBrush* brush=nullptr;
 uint64_t last=0;
 ~Tile(){drop(brush);}
};
static std::map<int,Tile> tiles;
static bool reserveSlot(bool preview){
 if(tiles.size()<96)return true;
 auto oldest=std::min_element(tiles.begin(),tiles.end(),[](auto& a,auto& b){return a.second.last<b.second.last;});
 // A very tall window can expose more portraits than fit in memory. Never
 // repeatedly evict and re-request images painted earlier in this frame.
 if(!preview&&oldest->second.last==frameSerial)return false;
 tiles.erase(oldest);
 return true;
}
static void install(const Event& e){
 int id=e.head.num[8];
 if(!id)return;
 if(!tiles.count(id)&&(e.kind!=29||!reserveSlot(true)))return;
 auto& tile=tiles[id];
 if(tile.brush||e.image.size()!=side*side*4)return;
 auto props=D2D1::BitmapProperties(D2D1::PixelFormat(DXGI_FORMAT_B8G8R8A8_UNORM,D2D1_ALPHA_MODE_PREMULTIPLIED),96,96);
 Com<ID2D1Bitmap> bitmap;
 if(SUCCEEDED(rt->CreateBitmap(D2D1::SizeU(side,side),e.image.data(),side*4,props,&bitmap.p)))
    rt->CreateBitmapBrush(bitmap.p,&tile.brush);
}
static bool draw(int id,int x,int y,int size,int radius){
 if(id<=0||size<=0)return false;
 auto it=tiles.find(id);
 if(it==tiles.end()){
    std::lock_guard<std::mutex> l(lock);
    if(stopping||profileChange||pictureQueue.size()>=32)return false;
    if(!reserveSlot(false))return false;
    tiles[id].last=frameSerial;pictureQueue.push_back(id);cv.notify_one();
    return false;
 }
 it->second.last=frameSerial;
 auto brush=it->second.brush;
 if(!brush)return false;
 brush->SetTransform(D2D1::Matrix3x2F::Scale(size/float(side),size/float(side))*D2D1::Matrix3x2F::Translation(x,y));
 auto box=D2D1::RectF(x,y,x+size,y+size);
 rt->FillRoundedRectangle(D2D1::RoundedRect(box,radius,radius),brush);
 return true;
}
} // namespace pictures
