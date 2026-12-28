#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use chrono::Utc;
use reqwest::{Client, StatusCode};
use rusqlite::{params, Connection, OpenFlags, OptionalExtension};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::{io::Write, path::PathBuf, process::{Command, Stdio}};

const APP_ID: &str = "louksna-zona-directiva";

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
struct Settings {
    offline_mode: bool,
    preferred_repo: String,
    github_owner_filter: String,
    remote_chat_bridge: String,
}

#[derive(Debug, Serialize)]
struct EvidenceRow { id:i64, utc:String, operation:String, status:String, detail:String }

#[derive(Debug, Serialize)]
struct GithubConnection { connected:bool, login:String, name:String }

#[derive(Debug, Serialize)]
struct Repo { full_name:String, private:bool, default_branch:String, updated_at:String, open_issues_count:i64 }

#[derive(Debug, Serialize)]
struct PullRequest { number:i64, title:String, state:String, draft:bool, updated_at:String, html_url:String }

#[derive(Debug, Serialize)]
struct ChatMessage { id:i64, utc:String, role:String, content:String, transport:String }

fn data_dir() -> Result<PathBuf,String> {
    let mut base=dirs::data_local_dir().ok_or("DATA_LOCAL_DIR_UNAVAILABLE")?;
    base.push(APP_ID);
    std::fs::create_dir_all(&base).map_err(|e|e.to_string())?;
    Ok(base)
}

fn db() -> Result<Connection,String> {
    let mut p=data_dir()?; p.push("louksna.db");
    let c=Connection::open(p).map_err(|e|e.to_string())?;
    c.execute_batch(r#"
      PRAGMA journal_mode=WAL;
      CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS evidence(id INTEGER PRIMARY KEY AUTOINCREMENT,utc TEXT NOT NULL,operation TEXT NOT NULL,status TEXT NOT NULL,detail TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS chat_messages(id INTEGER PRIMARY KEY AUTOINCREMENT,utc TEXT NOT NULL,role TEXT NOT NULL,content TEXT NOT NULL,transport TEXT NOT NULL);
    "#).map_err(|e|e.to_string())?;
    Ok(c)
}

fn log_event(operation:&str,status:&str,detail:&str) {
    match db().and_then(|c| c.execute(
        "INSERT INTO evidence(utc,operation,status,detail) VALUES(?1,?2,?3,?4)",
        params![Utc::now().to_rfc3339(),operation,status,detail]
    ).map(|_|()).map_err(|e|e.to_string())) {
        Ok(()) => {},
        Err(e) => eprintln!("LOUKSNA_EVIDENCE_WRITE_FAILED operation={operation} error={e}"),
    }
}

fn load_settings_inner() -> Result<Settings,String> {
    let c=db()?; let mut s=Settings::default();
    let mut stmt=c.prepare("SELECT key,value FROM settings").map_err(|e|e.to_string())?;
    let rows=stmt.query_map([],|r|Ok((r.get::<_,String>(0)?,r.get::<_,String>(1)?))).map_err(|e|e.to_string())?;
    for row in rows {
        let (k,v)=row.map_err(|e|e.to_string())?;
        match k.as_str() {
            "offline_mode"=>s.offline_mode=v=="true",
            "preferred_repo"=>s.preferred_repo=v,
            "github_owner_filter"=>s.github_owner_filter=v,
            "remote_chat_bridge"=>s.remote_chat_bridge=v,
            _=>{}
        }
    }
    Ok(s)
}

#[tauri::command]
fn get_settings()->Result<Settings,String>{ load_settings_inner() }

#[tauri::command]
fn save_settings(settings:Settings)->Result<(),String>{
    let c=db()?;
    let pairs=[
      ("offline_mode",if settings.offline_mode{"true"}else{"false"}.to_string()),
      ("preferred_repo",settings.preferred_repo.clone()),
      ("github_owner_filter",settings.github_owner_filter.clone()),
      ("remote_chat_bridge",settings.remote_chat_bridge.clone())
    ];
    for (k,v) in pairs {
        c.execute("INSERT INTO settings(key,value) VALUES(?1,?2) ON CONFLICT(key) DO UPDATE SET value=excluded.value",params![k,v]).map_err(|e|e.to_string())?;
    }
    log_event("SETTINGS_SAVE","PASS","Configuracion no secreta persistida en SQLite.");
    Ok(())
}

fn secret_lookup()->Result<String,String>{
    let out=Command::new("secret-tool").args(["lookup","service",APP_ID,"account","github"]).output().map_err(|_|"SECRET_TOOL_UNAVAILABLE".to_string())?;
    if !out.status.success(){return Err("GITHUB_TOKEN_NOT_STORED".into());}
    let token=String::from_utf8_lossy(&out.stdout).trim().to_string();
    if token.is_empty(){return Err("GITHUB_TOKEN_NOT_STORED".into());}
    Ok(token)
}

#[tauri::command]
fn store_github_token(token:String)->Result<(),String>{
    if token.trim().len()<20{return Err("TOKEN_REJECTED_TOO_SHORT".into());}
    let mut child=Command::new("secret-tool").args(["store","--label=LOUKSNA GitHub token","service",APP_ID,"account","github"])
        .stdin(Stdio::piped()).stdout(Stdio::null()).stderr(Stdio::piped()).spawn().map_err(|_|"SECRET_TOOL_UNAVAILABLE".to_string())?;
    if let Some(mut stdin)=child.stdin.take(){stdin.write_all(token.trim().as_bytes()).map_err(|e|e.to_string())?;}
    let out=child.wait_with_output().map_err(|e|e.to_string())?;
    if !out.status.success(){return Err(format!("SECRET_STORE_FAILED:{}",String::from_utf8_lossy(&out.stderr)));}
    log_event("GITHUB_SECRET_STORE","PASS","Token guardado en Secret Service; valor no registrado.");
    Ok(())
}

#[tauri::command]
fn remove_github_token()->Result<(),String>{
    let out=Command::new("secret-tool").args(["clear","service",APP_ID,"account","github"]).output().map_err(|_|"SECRET_TOOL_UNAVAILABLE".to_string())?;
    if !out.status.success() && out.status.code()!=Some(1){return Err("SECRET_CLEAR_FAILED".into());}
    match secret_lookup() {
        Err(e) if e == "GITHUB_TOKEN_NOT_STORED" => {},
        Ok(_) => return Err("SECRET_CLEAR_NOT_VERIFIED".into()),
        Err(e) => return Err(format!("SECRET_CLEAR_VERIFICATION_FAILED:{e}")),
    }
    log_event("GITHUB_SECRET_REMOVE","PASS","Ausencia de credencial verificada en Secret Service.");
    Ok(())
}

fn gh_client()->Result<Client,String>{
    Client::builder().user_agent("LOUKSNA-ZONA-DIRECTIVA/0.3").build().map_err(|e|e.to_string())
}

async fn gh_get(path:&str)->Result<Value,String>{
    let settings=load_settings_inner()?;
    if settings.offline_mode{return Err("OFFLINE_MODE_ENABLED".into());}
    let token=secret_lookup()?;
    let resp=gh_client()?.get(format!("https://api.github.com{}",path)).bearer_auth(token)
        .header("Accept","application/vnd.github+json").send().await.map_err(|e|format!("GITHUB_NETWORK_ERROR:{e}"))?;
    let status=resp.status();
    if !status.is_success(){
        log_event("GITHUB_API","FAIL",&format!("HTTP {}",status.as_u16()));
        return Err(format!("GITHUB_HTTP_{}",status.as_u16()));
    }
    resp.json::<Value>().await.map_err(|e|format!("GITHUB_JSON_ERROR:{e}"))
}

#[tauri::command]
async fn github_connection()->Result<GithubConnection,String>{
    match gh_get("/user").await {
      Ok(v)=>{
        let login=v.get("login").and_then(|x|x.as_str()).unwrap_or("").to_string();
        let name=v.get("name").and_then(|x|x.as_str()).unwrap_or("").to_string();
        log_event("GITHUB_CONNECTION","PASS",&format!("API real autenticada como {}",login));
        Ok(GithubConnection{connected:true,login,name})
      },
      Err(e)=>{log_event("GITHUB_CONNECTION","FAIL",&e);Err(e)}
    }
}

#[tauri::command]
async fn github_repositories()->Result<Vec<Repo>,String>{
    let v=gh_get("/user/repos?per_page=100&sort=updated&affiliation=owner,collaborator,organization_member").await?;
    let arr=v.as_array().ok_or("GITHUB_REPOS_NOT_ARRAY")?;
    let filter=load_settings_inner()?.github_owner_filter.to_lowercase();
    let mut out=Vec::new();
    for x in arr {
        let full=x.get("full_name").and_then(|v|v.as_str()).unwrap_or("").to_string();
        if !filter.is_empty() && !full.to_lowercase().starts_with(&(filter.clone()+"/")){continue;}
        out.push(Repo{
            full_name:full,
            private:x.get("private").and_then(|v|v.as_bool()).unwrap_or(false),
            default_branch:x.get("default_branch").and_then(|v|v.as_str()).unwrap_or("").to_string(),
            updated_at:x.get("updated_at").and_then(|v|v.as_str()).unwrap_or("").to_string(),
            open_issues_count:x.get("open_issues_count").and_then(|v|v.as_i64()).unwrap_or(0)
        });
    }
    log_event("GITHUB_REPOSITORIES","PASS",&format!("{} repositorios leidos desde API real.",out.len()));
    Ok(out)
}

fn validate_repo(repo:&str)->Result<(),String>{
    let parts:Vec<&str>=repo.split('/').collect();
    if parts.len()!=2 || parts.iter().any(|p|p.is_empty() || !p.chars().all(|c|c.is_ascii_alphanumeric()||".-_".contains(c))){
        return Err("REPOSITORY_NAME_INVALID".into());
    }
    Ok(())
}

#[tauri::command]
async fn github_pull_requests(repo:String)->Result<Vec<PullRequest>,String>{
    validate_repo(&repo)?;
    let v=gh_get(&format!("/repos/{repo}/pulls?state=open&per_page=100")).await?;
    let arr=v.as_array().ok_or("GITHUB_PRS_NOT_ARRAY")?;
    let out=arr.iter().map(|x|PullRequest{
        number:x.get("number").and_then(|v|v.as_i64()).unwrap_or(0),
        title:x.get("title").and_then(|v|v.as_str()).unwrap_or("").to_string(),
        state:x.get("state").and_then(|v|v.as_str()).unwrap_or("").to_string(),
        draft:x.get("draft").and_then(|v|v.as_bool()).unwrap_or(false),
        updated_at:x.get("updated_at").and_then(|v|v.as_str()).unwrap_or("").to_string(),
        html_url:x.get("html_url").and_then(|v|v.as_str()).unwrap_or("").to_string()
    }).collect::<Vec<_>>();
    log_event("GITHUB_PULL_REQUESTS","PASS",&format!("{} PR abiertos leidos de {}.",out.len(),repo));
    Ok(out)
}

#[tauri::command]
fn evidence_recent(limit:Option<i64>)->Result<Vec<EvidenceRow>,String>{
    let c=db()?; let n=limit.unwrap_or(100).clamp(1,500);
    let mut stmt=c.prepare("SELECT id,utc,operation,status,detail FROM evidence ORDER BY id DESC LIMIT ?1").map_err(|e|e.to_string())?;
    let rows=stmt.query_map([n],|r|Ok(EvidenceRow{id:r.get(0)?,utc:r.get(1)?,operation:r.get(2)?,status:r.get(3)?,detail:r.get(4)?})).map_err(|e|e.to_string())?;
    rows.collect::<Result<Vec<_>,_>>().map_err(|e|e.to_string())
}

fn insert_chat(role:&str,content:&str,transport:&str)->Result<(),String>{
    let c=db()?;
    c.execute("INSERT INTO chat_messages(utc,role,content,transport) VALUES(?1,?2,?3,?4)",
        params![Utc::now().to_rfc3339(),role,content,transport]).map_err(|e|e.to_string())?;
    Ok(())
}

#[tauri::command]
fn chat_history(limit:Option<i64>)->Result<Vec<ChatMessage>,String>{
    let c=db()?; let n=limit.unwrap_or(100).clamp(1,500);
    let mut stmt=c.prepare("SELECT id,utc,role,content,transport FROM chat_messages ORDER BY id DESC LIMIT ?1").map_err(|e|e.to_string())?;
    let mut rows=stmt.query_map([n],|r|Ok(ChatMessage{id:r.get(0)?,utc:r.get(1)?,role:r.get(2)?,content:r.get(3)?,transport:r.get(4)?}))
        .map_err(|e|e.to_string())?.collect::<Result<Vec<_>,_>>().map_err(|e|e.to_string())?;
    rows.reverse(); Ok(rows)
}

#[tauri::command]
async fn chat_send(message:String)->Result<String,String>{
    let msg=message.trim().to_string();
    if msg.is_empty(){return Err("EMPTY_MESSAGE".into());}
    insert_chat("user",&msg,"local")?;
    let settings=load_settings_inner()?;
    if settings.remote_chat_bridge.trim().is_empty(){
        let reply="Mensaje registrado. El bridge remoto de arquitectura todavia no esta enlazado; no simulare una respuesta remota.".to_string();
        insert_chat("louksna",&reply,"local-status")?;
        log_event("CHAT","PARTIAL","Mensaje persistido; bridge remoto no configurado.");
        return Ok(reply);
    }
    if settings.offline_mode{return Err("OFFLINE_MODE_ENABLED".into());}
    let bridge=settings.remote_chat_bridge.trim();
    let parsed=reqwest::Url::parse(bridge).map_err(|_|"CHAT_BRIDGE_URL_INVALID".to_string())?;
    if parsed.scheme()!="https" || parsed.host_str().is_none() || !parsed.username().is_empty() || parsed.password().is_some() {
        return Err("CHAT_BRIDGE_URL_REQUIRES_HTTPS_VALID_HOST_NO_USERINFO".into());
    }
    let client=Client::builder().user_agent("LOUKSNA-ZONA-DIRECTIVA/0.3")
        .connect_timeout(std::time::Duration::from_secs(5))
        .timeout(std::time::Duration::from_secs(20))
        .https_only(true).build().map_err(|e|e.to_string())?;
    let resp=client.post(parsed)
        .json(&serde_json::json!({"message":msg,"source":"LOUKSNA_ZONA_DIRECTIVA","mode":"GOVERNED"}))
        .send().await.map_err(|e|format!("CHAT_BRIDGE_NETWORK_ERROR:{e}"))?;
    if resp.status()!=StatusCode::OK{
        log_event("CHAT_BRIDGE","FAIL",&format!("HTTP {}",resp.status().as_u16()));
        return Err(format!("CHAT_BRIDGE_HTTP_{}",resp.status().as_u16()));
    }
    let text=resp.text().await.map_err(|e|e.to_string())?;
    let reply=serde_json::from_str::<Value>(&text).ok().and_then(|v|v.get("response").and_then(|x|x.as_str()).map(str::to_string)).unwrap_or(text.clone());
    if reply.trim().is_empty() || reply.len()>200_000 {
        log_event("CHAT_BRIDGE","FAIL","Respuesta remota vacia o superior al limite de 200000 bytes.");
        return Err("CHAT_BRIDGE_RESPONSE_INVALID".into());
    }
    insert_chat("louksna",&reply,"remote-bridge")?;
    log_event("CHAT_BRIDGE","PASS","Round-trip remoto completado.");
    Ok(reply)
}

#[tauri::command]
fn v12_campaign_status()->Result<Value,String>{
    let db_path=std::env::var("CUSTOSZ_DB_PATH").unwrap_or_else(|_|"/var/lib/custosz/custoszv12.sqlite3".to_string());
    let conn=Connection::open_with_flags(&db_path,OpenFlags::SQLITE_OPEN_READ_ONLY).map_err(|e|format!("V12_DB_READ_ONLY_OPEN:{e}"))?;
    let campaign="LOUKSNA_METAGENTE_FIRST_20261123";
    let conditions={
        let mut q=conn.prepare("SELECT condition_id,ordinal,state,updated_at FROM v12_conditions WHERE campaign_id=?1 ORDER BY ordinal").map_err(|e|e.to_string())?;
        let mapped=q.query_map(params![campaign],|r|Ok(json!({"condition_id":r.get::<_,String>(0)?,"ordinal":r.get::<_,i64>(1)?,"state":r.get::<_,String>(2)?,"updated_at":r.get::<_,String>(3)?}))).map_err(|e|e.to_string())?;
        let collected=mapped.collect::<Result<Vec<Value>,_>>().map_err(|e|e.to_string())?;
        collected
    };
    let accepted=conditions.iter().filter(|x|x["state"]=="PASS").count();
    let next=conditions.iter().find(|x|x["state"]!="PASS").and_then(|x|x["condition_id"].as_str()).map(str::to_string);
    let attempts:i64=conn.query_row("SELECT COUNT(*) FROM v12_attempts WHERE campaign_id=?1",params![campaign],|r|r.get(0)).map_err(|e|e.to_string())?;
    let open_failures:i64=conn.query_row("SELECT COUNT(*) FROM v12_failures WHERE campaign_id=?1 AND state!='CLOSED'",params![campaign],|r|r.get(0)).map_err(|e|e.to_string())?;
    let checkpoints:i64=conn.query_row("SELECT COUNT(*) FROM v12_checkpoints WHERE campaign_id=?1",params![campaign],|r|r.get(0)).map_err(|e|e.to_string())?;
    let lease=conn.query_row("SELECT fencing_token,lease_until FROM v11_leases WHERE mission_id=?1",params![campaign],|r|Ok(json!({"fencing_token":r.get::<_,i64>(0)?,"lease_until":r.get::<_,String>(1)?}))).optional().map_err(|e|e.to_string())?;
    let session_tables:i64=conn.query_row("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name LIKE '%session%'",[],|r|r.get(0)).map_err(|e|e.to_string())?;
    let sessions=if session_tables>0 {json!({"status":"TABLE_PRESENT_C14_VALIDATION_REQUIRED","count":null})} else {json!({"status":"C14_NOT_IMPLEMENTED","count":null})};
    let mem=std::fs::read_to_string("/proc/meminfo").unwrap_or_default();
    let mem_value=|key:&str|->i64{mem.lines().find(|l|l.starts_with(key)).and_then(|l|l.split_whitespace().nth(1)).and_then(|x|x.parse::<i64>().ok()).unwrap_or(0)/1024};
    let mem_total=mem_value("MemTotal:"); let mem_available=mem_value("MemAvailable:");
    let worker=Command::new("systemctl").args(["is-active","custoszv12-c05-worker.service"]).output().ok();
    let service_state=worker.map(|o|String::from_utf8_lossy(&o.stdout).trim().to_string()).unwrap_or_else(||"UNKNOWN".into());
    let heartbeat_path=std::path::Path::new("/var/lib/custosz/reports/CUSTOSZV12_C05_WORKER_HEARTBEAT.json");
    let heartbeat=std::fs::read_to_string(heartbeat_path).ok().and_then(|x|serde_json::from_str::<Value>(&x).ok());
    let heartbeat_status=heartbeat.as_ref().and_then(|x|x.get("status")).and_then(Value::as_str).map(str::to_string);
    let heartbeat_error=heartbeat.as_ref().and_then(|x|x.get("error")).and_then(Value::as_str).map(str::to_string);
    let campaign_status=if accepted==conditions.len() {"COMPLETE"} else if heartbeat_status.as_deref()==Some("HOLD") {"HOLD"} else {"ACTIVE"};
    Ok(json!({"campaign_id":campaign,"campaign_status":campaign_status,"accepted_conditions":accepted,"condition_count":conditions.len(),"next_condition":next,"conditions":conditions,"attempts_total":attempts,"open_failures":open_failures,"checkpoint_count":checkpoints,"lease":{"active":lease.is_some(),"fencing_token":lease.as_ref().and_then(|x|x["fencing_token"].as_i64()),"lease_until":lease.as_ref().and_then(|x|x["lease_until"].as_str())},"worker":{"service_state":service_state,"heartbeat_status":heartbeat_status,"heartbeat_error":heartbeat_error},"resources":{"mem_total_mib":mem_total,"mem_available_mib":mem_available,"memory_limit_mib":None::<i64>},"sessions":sessions}))
}

#[tauri::command]
fn voice_status()->Result<Value,String>{
    let endpoint=std::env::var("QWEN3_OMNI_ENDPOINT").ok();
    let model=std::env::var("QWEN3_OMNI_MODEL").ok();
    let piper=std::env::var("PIPER_BINARY").ok();
    let model_exists=model.as_ref().map(|p|std::path::Path::new(p).is_file()).unwrap_or(false);
    let piper_exists=piper.as_ref().map(|p|std::path::Path::new(p).exists()).unwrap_or(false);
    let ready=endpoint.is_some()&&model_exists&&piper_exists;
    Ok(json!({"status":if ready {"CONFIGURED_NOT_E2E_CERTIFIED"} else {"NOT_CONFIGURED"},"reason":if ready {"Model, endpoint and TTS binary declared; C20 end-to-end validation remains required."} else {"Qwen3-Omni endpoint/model or Piper binary is not configured. No voice operation is simulated."},"model_present":model_exists,"piper_present":piper_exists}))
}

#[tauri::command]
async fn github_workflows()->Result<Vec<Value>,String>{
    let value=gh_get("repos/Plomillo/luna-linux-bridge/actions/runs?per_page=10").await?;
    let rows=value.get("workflow_runs").and_then(Value::as_array).ok_or("GITHUB_WORKFLOW_RESPONSE_INVALID")?;
    Ok(rows.iter().map(|r|json!({"id":r.get("id"),"name":r.get("name"),"status":r.get("status"),"conclusion":r.get("conclusion"),"branch":r.get("head_branch"),"updated_at":r.get("updated_at"),"html_url":r.get("html_url")})).collect())
}

#[tauri::command]
fn runtime_probe()->Result<Value,String>{
    let data=data_dir()?; let db_path=data.join("louksna.db");
    let database=match db() {
        Ok(c) => c.query_row("SELECT 1",[],|r|r.get::<_,i64>(0)).map(|v|v==1).unwrap_or(false),
        Err(_) => false,
    };
    let secret_tool=Command::new("secret-tool").arg("--help").stdout(Stdio::null()).stderr(Stdio::null())
        .status().map(|s|s.success()).unwrap_or(false);
    let ready=database && secret_tool;
    Ok(serde_json::json!({"status":if ready {"PASS"} else {"DEGRADED"},"data_dir":data,"db_exists":db_path.exists(),"database_query":database,"secret_service_tool":secret_tool,"identity":"LOUKSNA","version":"0.3.0"}))
}

fn main(){
    if let Err(e)=db(){eprintln!("LOUKSNA_DB_INIT_FAIL:{e}");}
    log_event("APP_START","PASS","LOUKSNA V0.3 inicio backend local.");
    tauri::Builder::default()
      .invoke_handler(tauri::generate_handler![
        get_settings,save_settings,store_github_token,remove_github_token,
        github_connection,github_repositories,github_pull_requests,
        evidence_recent,chat_history,chat_send,runtime_probe,v12_campaign_status,voice_status,github_workflows
      ])
      .run(tauri::generate_context!())
      .expect("error while running LOUKSNA ZONA DIRECTIVA");
}
