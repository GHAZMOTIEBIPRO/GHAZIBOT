import https from "node:https";
import {Readable} from "node:stream";
// Anonymous, read-only project metadata. No remote code, store data or tokens.
const DAY=86400000;
const topics=["barcode","price tracker","receipt OCR","shopping list","product matching"];
const hosts={gitlab:"gitlab.com",gitcode:"atomgit.com",codeberg:"codeberg.org",gitee:"gitee.com"};
const pinned={codeberg:"nanawel/our-shopping-list",gitee:"openharmony-tpc/zxing"};
export function requests(topic){
  const q=encodeURIComponent(topic);
  return {
    gitlab:"https://gitlab.com/api/v4/projects?search="+q+"&visibility=public&per_page=5",
    gitcode:"https://api.atomgit.com/api/v5/search?type=repo&q="+q+"&repo_type=0&p=1&pp=5",
    gitee:"https://gitee.com/api/v5/repos/"+pinned.gitee,
    codeberg:"https://codeberg.org/api/v1/repos/"+pinned.codeberg
  };
}
export function normalize(id,json){
  const list=pinned[id]?[json]:id==="gitlab"?json:json?.content;
  if(!Array.isArray(list))throw Error("shape");
  const projects=[];
  for(const r of list.slice(0,5)){
    const path=pinned[id]?r?.full_name:r?.path_with_namespace;
    if(!path||typeof path!=="string"||path.length>180||!path.includes("/")||
      !path.split("/").every(part=>/^[A-Za-z0-9_][A-Za-z0-9._-]*$/.test(part))||
      r.private===true||r.visibility&&r.visibility!=="public"||
      pinned[id]&&(path!==pinned[id]||r.private!==false))continue;
    const updated=Date.parse(r.last_repository_updated_at||r.last_activity_at||r.updated_at);
    projects.push({path,url:"https://"+hosts[id]+"/"+path,updatedAt:Number.isFinite(updated)?new Date(updated).toISOString():null});
  }
  if(list.length&&!projects.length)throw Error("shape");
  return projects;
}
async function readJSON(res){
  const body=res.body.getReader(),decoder=new TextDecoder();
  let length=0,out="";
  try{
    for(;;){
      const {done,value}=await body.read();
      if(done)break;
      if((length+=value.length)>256000)throw Error("size");
      out+=decoder.decode(value,{stream:true});
    }
    return JSON.parse(out+decoder.decode());
  }finally{await body.cancel().catch(()=>{});}
}

// Minimal public metadata obtained independently at setup. Never count a cached row as online.
const seed={"projects":[{"path":"openharmony-tpc/zxing","url":"https://gitee.com/openharmony-tpc/zxing","updatedAt":"2026-12-01T15:07:25.000Z"}],"lastSuccess":"2027-01-02T08:22:10.103Z"};
function readGiteeV4(url){
  return new Promise((resolve,reject)=>{
    const req=https.get(url,{family:4,signal:AbortSignal.timeout(18000),
      headers:{Accept:"application/json","User-Agent":"GhaziDealsRadar/1.0"}},r=>{
      resolve({status:r.statusCode,ok:r.statusCode===200,body:Readable.toWeb(r)});
    });
    req.on("error",reject);
  });
}
export async function checkProjects(previous,now=Date.now(),request=fetch){
  const age=now-Date.parse(previous?.checkedAt);
  if(previous?.version===2&&age>=0&&age<DAY)return previous;
  const migrate=previous?.version===1&&age>=0&&age<DAY;
  const index=migrate?previous.index:Number.isInteger(previous?.index)?(previous.index+1)%topics.length:0;
  const topic=topics[index], checkedAt=new Date(now).toISOString();
  const sources=await Promise.all(Object.entries(requests(topic)).map(async ([id,url])=>{
    const old=previous?.sources?.find(s=>s.id===id);
    if(migrate&&old?.connected)return {...old,checkedAt:previous.checkedAt};
    const base={id,checkedAt,kind:pinned[id]?"repository":"search",query:pinned[id]||topic};
    let status=0;
    try{
      let reply;
      try{
        reply=await request(url,{redirect:"manual",signal:AbortSignal.timeout(id==="gitee"?15000:7500),
          headers:{Accept:"application/json","User-Agent":"GhaziDealsRadar/1.0 (public repository metadata)"}});
      }catch(e){
        if(id!=="gitee")throw e;
        reply=await (request===fetch?readGiteeV4(url):request(url,{redirect:"manual",headers:{Accept:"application/json"}}));
      }
      status=reply.status;
      if(!reply.ok){await reply.body?.cancel();throw Error("http")}
      const projects=normalize(id,await readJSON(reply));
      return {...base,status,connected:true,projects,lastSuccess:checkedAt};
    }catch{
      const saved=old?.lastSuccess?old:id==="gitee"?seed:null;
      const prior=saved?.projects?.length?saved.projects:saved?.cached;
      const cached=now>=Date.parse(saved?.lastSuccess)&&now-Date.parse(saved?.lastSuccess)<7*DAY?prior||[]:[];
      return {...base,status,connected:false,projects:[],cached,lastSuccess:saved?.lastSuccess||null};
    }
  }));
  return {version:2,checkedAt,index,sources};
}
