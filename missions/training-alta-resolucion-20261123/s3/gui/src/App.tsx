import { useEffect, useMemo, useState } from "react";
import { invoke } from "@tauri-apps/api/core";

type K="centro"|"repositorios"|"pull-requests"|"evidencia"|"chat-llamada"|"configuracion";
type Settings={offline_mode:boolean;preferred_repo:string;github_owner_filter:string;remote_chat_bridge:string};
type Repo={full_name:string;private:boolean;default_branch:string;updated_at:string;open_issues_count:number};
type PR={number:number;title:string;state:string;draft:boolean;updated_at:string;html_url:string};
type Evidence={id:number;utc:string;operation:string;status:string;detail:string};
type Chat={id:number;utc:string;role:string;content:string;transport:string};
type Conn={connected:boolean;login:string;name:string};
type V12Condition={condition_id:string;ordinal:number;state:string;updated_at:string};
type V12Status={campaign_id:string;campaign_status:string;accepted_conditions:number;condition_count:number;next_condition:string|null;conditions:V12Condition[];attempts_total:number;open_failures:number;checkpoint_count:number;lease:{active:boolean;fencing_token:number|null;lease_until:string|null};worker:{service_state:string;heartbeat_status:string|null;heartbeat_error:string|null};resources:{mem_total_mib:number;mem_available_mib:number;memory_limit_mib:number|null};sessions:{status:string;count:number|null};voice:{status:string;reason:string}};
type Workflow={id:number;name:string;status:string;conclusion:string|null;branch:string;updated_at:string;html_url:string};

const sections:{key:K,label:string,image:string}[]=[
  {key:"centro",label:"Centro de mando",image:"01_louksna_zona_directiva_centro_de_mando_8k.png"},
  {key:"repositorios",label:"Repositorios",image:"02_louksna_zona_directiva_repositorios_8k.png"},
  {key:"pull-requests",label:"Pull Requests",image:"03_louksna_zona_directiva_pull_requests_8k.png"},
  {key:"evidencia",label:"Evidencia",image:"04_louksna_zona_directiva_evidencia_8k.png"},
  {key:"chat-llamada",label:"Chat / Llamada",image:"05_louksna_zona_directiva_chat_llamada_8k.png"},
  {key:"configuracion",label:"Configuración",image:"06_louksna_zona_directiva_configuracion_8k.png"}
];

const emptySettings:Settings={offline_mode:false,preferred_repo:"",github_owner_filter:"",remote_chat_bridge:""};

export default function App(){
  const[active,setActive]=useState<K>("centro");
  const[settings,setSettings]=useState<Settings>(emptySettings);
  const[token,setToken]=useState("");
  const[conn,setConn]=useState<Conn|null>(null);
  const[v12,setV12]=useState<V12Status|null>(null);
  const[workflows,setWorkflows]=useState<Workflow[]>([]);
  const[voice,setVoice]=useState<{status:string;reason:string}|null>(null);
  const[repos,setRepos]=useState<Repo[]>([]);
  const[prs,setPrs]=useState<PR[]>([]);
  const[evidence,setEvidence]=useState<Evidence[]>([]);
  const[chats,setChats]=useState<Chat[]>([]);
  const[msg,setMsg]=useState("");
  const[busy,setBusy]=useState("");
  const[notice,setNotice]=useState("");
  const s=useMemo(()=>sections.find(x=>x.key===active)!,[active]);

  const call=async<T,>(name:string,args?:Record<string,unknown>):Promise<T>=>{
    try{return await invoke<T>(name,args||{})}
    catch(e){throw new Error(String(e))}
  };

  const refreshEvidence=async()=>setEvidence(await call<Evidence[]>("evidence_recent",{limit:100}));
  const refreshV12=async()=>{try{setV12(await call<V12Status>("v12_campaign_status"));}catch(e){setV12(null);setNotice("Estado V12 no disponible: "+(e as Error).message);}};
  const refreshWorkflows=async()=>{try{setWorkflows(await call<Workflow[]>("github_workflows"));}catch(e){setWorkflows([]);setNotice("Workflows no disponibles: "+(e as Error).message);}};
  const refreshVoice=async()=>{try{setVoice(await call<{status:string;reason:string}>("voice_status"));}catch(e){setVoice({status:"UNAVAILABLE",reason:String(e)});}};
  const refreshAll=async()=>{setBusy("Actualizando estado real...");await Promise.all([refreshV12(),refreshConnection(),refreshEvidence(),refreshVoice()]);setBusy("");};

  const refreshConnection=async()=>{
    setBusy("Conectando GitHub...");setNotice("");
    try{
      const c=await call<Conn>("github_connection");
      setConn(c);
      setNotice("GitHub API respondió correctamente.");
    }catch(e){
      setConn(null);
      setNotice("GitHub desconectado: "+(e as Error).message);
    }finally{
      setBusy("");
      await refreshEvidence();
    }
  };

  const refreshRepos=async()=>{
    setBusy("Leyendo repositorios...");setNotice("");
    try{
      const x=await call<Repo[]>("github_repositories");
      setRepos(x);
      setNotice(x.length+" repositorios obtenidos desde GitHub API.");
    }catch(e){
      setNotice("No se pudieron leer repositorios: "+(e as Error).message);
    }finally{
      setBusy("");
      await refreshEvidence();
    }
  };

  const refreshPrs=async()=>{
    const repo=settings.preferred_repo||repos[0]?.full_name||"";
    if(!repo){setNotice("Selecciona un repositorio primero.");return}
    setBusy("Leyendo Pull Requests...");setNotice("");
    try{
      const x=await call<PR[]>("github_pull_requests",{repo});
      setPrs(x);
      setNotice(x.length+" PR abiertos leidos de "+repo+".");
    }catch(e){
      setNotice("No se pudieron leer PR: "+(e as Error).message);
    }finally{
      setBusy("");
      await refreshEvidence();
    }
  };

  const loadChat=async()=>setChats(await call<Chat[]>("chat_history",{limit:100}));

  const sendChat=async()=>{
    if(!msg.trim())return;
    setBusy("Enviando mensaje...");setNotice("");
    try{
      await call<string>("chat_send",{message:msg});
      setMsg("");
      await loadChat();
    }catch(e){
      setNotice("Chat: "+(e as Error).message);
    }finally{
      setBusy("");
      await refreshEvidence();
    }
  };

  const saveSettingsNow=async()=>{
    setBusy("Guardando configuracion...");setNotice("");
    try{
      await call("save_settings",{settings});
      setNotice("Configuración persistida localmente.");
    }catch(e){
      setNotice("Configuración: "+(e as Error).message);
    }finally{
      setBusy("");
      await refreshEvidence();
    }
  };

  const saveToken=async()=>{
    if(!token.trim()){setNotice("Introduce un token fine-grained de GitHub.");return}
    setBusy("Guardando credencial...");setNotice("");
    try{
      await call("store_github_token",{token});
      setToken("");
      setNotice("Token guardado en Secret Service. No se almacena en SQLite.");
      await refreshConnection();
    }catch(e){
      setNotice("Credencial: "+(e as Error).message);
    }finally{
      setBusy("");
      await refreshEvidence();
    }
  };

  const disconnect=async()=>{
    setBusy("Desconectando...");
    try{
      await call("remove_github_token");
      setConn(null);
      setRepos([]);
      setPrs([]);
      setNotice("Credencial GitHub eliminada.");
    }catch(e){
      setNotice("Desconexion: "+(e as Error).message);
    }finally{
      setBusy("");
      await refreshEvidence();
    }
  };

  useEffect(()=>{
    (async()=>{
      try{
        setSettings(await call<Settings>("get_settings"));
        await refreshEvidence();
        await loadChat();
        await refreshV12();
        await refreshVoice();
      }catch(e){
        setNotice("Backend local: "+String(e));
      }
    })();
  },[]);

  const cards=[
    {title:"Condiciones aceptadas",value:v12?`${v12.accepted_conditions}/${v12.condition_count}`:"SIN DATOS",detail:v12?`Siguiente: ${v12.next_condition||"ninguna"}`:"La fuente V12 no respondió"},
    {title:"Worker",value:v12?.worker.heartbeat_status||v12?.worker.service_state||"SIN DATOS",detail:v12?.worker.heartbeat_error||"Estado leído del servicio y heartbeat"},
    {title:"Fallos abiertos",value:v12?String(v12.open_failures):"—",detail:"FailureRegistry durable"},
    {title:"RAM disponible",value:v12?`${v12.resources.mem_available_mib} MiB`:"—",detail:v12?`Total ${v12.resources.mem_total_mib} MiB`:"Lectura de /proc/meminfo"}
  ];

  return <main className="shell">
    <aside className="sidebar">
      <div className="brand"><div className="orb">L</div><div><b>LOUKSNA</b><span>ZONA DIRECTIVA</span></div></div>
      <nav>{sections.map(x=><button key={x.key} onClick={()=>setActive(x.key)} className={active===x.key?"active":""}>{x.label}</button>)}</nav>
      <div className="guard">V0.3 FUNCTIONAL · FAIL CLOSED</div>
    </aside>

    <section className="workspace">
      <header>
        <div><p className="eyebrow">Directiva V3 · 0.3.0</p><h1>{s.label}</h1></div>
        <div className={"status "+(v12?"":"degraded")}><i/> {v12?"Estado V12 leído":"Estado V12 no disponible"}</div>
      </header>

      {notice&&<div className="notice">{notice}</div>}
      {busy&&<div className="busy">{busy}</div>}

      {active==="centro"&&<>
        <section className="hero">
          <div className="hero-copy">
            <p className="eyebrow">LOUKSNA ONLY</p>
            <h2>Estado real, no decorativo.</h2>
            <p>La interfaz consulta el almacén durable V12, el runtime local y GitHub. No mantiene una copia autoritativa de tareas, sesiones ni checkpoints.</p>
          </div>
          <img src={"/reference/"+s.image} alt="Referencia visual"/>
        </section>
        <section className="cards">{cards.map(c=><article key={c.title}><span>{c.title}</span><strong>{c.value}</strong><small>{c.detail}</small></article>)}</section>
        <section className="grid">
          <article className="panel">
            <h3>Acciones</h3>
            <div className="actions">
              <button onClick={refreshConnection}>Probar GitHub</button>
              <button onClick={refreshRepos}>Actualizar repositorios</button>
              <button onClick={refreshEvidence}>Actualizar evidencia</button><button onClick={refreshV12}>Actualizar V12</button><button onClick={refreshWorkflows}>Workflows</button>
            </div>
          </article>
          <article className="panel">
            <h3>Campaña y tareas</h3>
            {v12?<><p>Campaña: {v12.campaign_id} · {v12.campaign_status}</p><p>Intentos: {v12.attempts_total} · Checkpoints: {v12.checkpoint_count} · Fallos abiertos: {v12.open_failures}</p><div className="condition-list">{v12.conditions.map(c=><div key={c.condition_id}><b>{c.condition_id}</b><span>{c.state}</span></div>)}</div></>:<p className="warn">Sin lectura del almacén V12. No se presentan estados supuestos.</p>}
          </article>
          <article className="panel">
            <h3>Workflows GitHub</h3>
            {workflows.length?workflows.slice(0,8).map(w=><p key={w.id}><b>{w.name}</b> · {w.status}/{w.conclusion||"en curso"} · {w.branch}</p>):<p className="muted">Sin respuesta API cargada; no se simulan ejecuciones.</p>}
          </article>
        </section>
      </>}

      {active==="repositorios"&&<section className="panel">
        <div className="panel-head">
          <div><h3>Repositorios reales</h3><p>Fuente: GitHub REST API; requiere conexión autenticada.</p></div>
          <button onClick={refreshRepos}>Actualizar</button>
        </div>
        <div className="table">
          {repos.length?repos.map(r=><button className="row" key={r.full_name} onClick={()=>setSettings({...settings,preferred_repo:r.full_name})}>
            <b>{r.full_name}</b><span>{r.private?"privado":"publico"}</span><span>{r.default_branch}</span><span>{r.updated_at}</span>
          </button>):<p className="muted">No hay datos cargados. No se simulan repositorios.</p>}
        </div>
      </section>}

      {active==="pull-requests"&&<section className="panel">
        <div className="panel-head">
          <div><h3>Pull Requests reales</h3><p>Repositorio: {settings.preferred_repo||"no seleccionado"}</p></div>
          <button onClick={refreshPrs}>Actualizar</button>
        </div>
        <div className="table">
          {prs.length?prs.map(p=><div className="row" key={p.number}><b>#{p.number} · {p.title}</b><span>{p.draft?"draft":p.state}</span><span>{p.updated_at}</span></div>):<p className="muted">No hay PR cargados.</p>}
        </div>
      </section>}

      {active==="evidencia"&&<section className="panel">
        <div className="panel-head">
          <div><h3>Ledger local</h3><p>Eventos escritos por el backend. No es telemetria simulada.</p></div>
          <button onClick={refreshEvidence}>Actualizar</button>
        </div>
        <div className="evidence">
          {evidence.map(e=><div className="e-row" key={e.id}><b>{e.operation}</b><span className={e.status==="PASS"?"ok":"warn"}>{e.status}</span><small>{e.utc}</small><p>{e.detail}</p></div>)}
        </div>
      </section>}

      {active==="chat-llamada"&&<section className="chat-grid">
        <article className="panel chat">
          <h3>Chat gobernado</h3>
          <div className="messages">
            {chats.map(c=><div key={c.id} className={"bubble "+c.role}><b>{c.role==="user"?"Tu":"LOUKSNA"}</b><p>{c.content}</p><small>{c.transport}</small></div>)}
          </div>
          <div className="composer">
            <textarea value={msg} onChange={e=>setMsg(e.target.value)} placeholder="Escribe a LOUKSNA..."/>
            <button onClick={sendChat}>Enviar</button>
          </div>
        </article>
        <article className="panel">
          <h3>Llamada / voz</h3>
          <p>Estado de voz: <b>{voice?.status||"NO CONSULTADO"}</b>. {voice?.reason||"Sin resultado del backend."}</p>
          <button disabled title="La activación E2E se implementa y valida en C20">Voz — gate C20</button>
          <h3>Sesiones</h3><p>{v12?.sessions.status||"Sin estado"}: {v12?.sessions.count===null?"sin almacén de sesiones":v12?.sessions.count??"—"}</p><h3>Bridge remoto</h3>
          <p>{settings.remote_chat_bridge?"Configurado: el round-trip se valida por mensaje.":"No configurado. El chat seguirá local y lo declarara explicitamente."}</p>
        </article>
      </section>}

      {active==="configuracion"&&<section className="grid">
        <article className="panel form">
          <h3>Configuracion persistente</h3>
          <label><input type="checkbox" checked={settings.offline_mode} onChange={e=>setSettings({...settings,offline_mode:e.target.checked})}/> Modo offline</label>
          <label>Repositorio preferido<input value={settings.preferred_repo} onChange={e=>setSettings({...settings,preferred_repo:e.target.value})} placeholder="owner/repo"/></label>
          <label>Filtro de propietario<input value={settings.github_owner_filter} onChange={e=>setSettings({...settings,github_owner_filter:e.target.value})} placeholder="Plomillo"/></label>
          <label>Bridge remoto de chat<input value={settings.remote_chat_bridge} onChange={e=>setSettings({...settings,remote_chat_bridge:e.target.value})} placeholder="https://..."/></label>
          <button onClick={saveSettingsNow}>Guardar configuracion</button>
        </article>
        <article className="panel form">
          <h3>GitHub</h3>
          <p>El token se guarda mediante Secret Service/libsecret y nunca se recupera hacia la interfaz. El estado V12 y sus checkpoints se leen desde el almacén durable.</p>
          <label>Fine-grained token<input type="password" value={token} onChange={e=>setToken(e.target.value)} autoComplete="off"/></label>
          <button onClick={saveToken}>Guardar token seguro</button>
          <button className="danger" onClick={disconnect}>Eliminar token / desconectar</button>
          <p className="muted">Permisos iniciales recomendados: metadata/read, contents/read, pull_requests/read, actions/read.</p>
        </article>
      </section>}
    </section>
  </main>
}
