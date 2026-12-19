#!/usr/bin/env node
'use strict'
const fs = require('node:fs')
const path = require('node:path')
const os = require('node:os')
const {createHash,randomUUID} = require('node:crypto')
const {spawnSync} = require('node:child_process')
const {parseArgs} = require('node:util')
const {unzipSync} = require('fflate')
const {version} = require('./package.json')
const checks = require('./checks.json')
const key = process.platform+'-'+process.arch
const platform = require('./platforms.json')[key]
const windows = process.platform==='win32'
const home = os.homedir()
const store = path.join(home,'.poe2-skills')
const root = path.join(store,'runtime',version)
const bridge = path.join(root,'bridge')
const python = path.join(bridge,'.venv',windows?'Scripts/python.exe':'bin/python')
const skills = [...new Set(Object.keys(checks).filter(x=>x.startsWith('skills/')).map(x=>x.split('/')[1]))]
const env = {...process.env,POE2_NODE:process.execPath,PYTHONUTF8:'1', PYTHONDONTWRITEBYTECODE:'1', UV_PYTHON_DOWNLOADS:'automatic'}
for (const k of ['PYTHONPATH','PYTHONHOME','VIRTUAL_ENV','UV_PROJECT_ENVIRONMENT','UV_PROJECT','UV_WORKING_DIRECTORY','UV_ENV_FILE','UV_PYTHON','UV_NO_SYNC','PYTHONOPTIMIZE']) delete env[k]
const here = name=>path.join(__dirname,name)
const sha = bytes=>createHash('sha256').update(bytes).digest('hex')
const stat = f=>fs.lstatSync(f,{throwIfNoEntry:false})
const mkdir = d=>fs.mkdirSync(d,{recursive:true,mode:0o700})
const fail = msg=>{throw new Error(msg)}
const json = process.argv.slice(2).includes('--json')
const log = s=>{if(!json) console.error(s)}
function safeDir(dir) {
  const item=stat(dir)
  if(item && !item.isDirectory()) fail('请检查目录或符号链接 '+dir)
  mkdir(dir)
}
function save(file,data,mode=0o644) {
  for(let parent=path.dirname(file);parent.startsWith(root+path.sep);parent=path.dirname(parent)) {
    if(stat(parent)?.isSymbolicLink()) fail('已保护链接 '+parent)
  }
  if(stat(file) && !stat(file).isFile()) fail('拒绝写入非普通文件 '+file)
  if(stat(file) && sha(fs.readFileSync(file))===sha(data)) {
    if(mode===0o755 && !windows) fs.chmodSync(file,mode)
    return
  }
  mkdir(path.dirname(file))
  const tmp=file+'.'+randomUUID()
  fs.writeFileSync(tmp,data,{mode,flag:'wx'})
  fs.renameSync(tmp,file)
}
function matches(file,hash) {
  return stat(file)?.isFile() && sha(fs.readFileSync(file))===hash
}
function verifyPackage() {
  if(skills.length!==12) fail('Lite 清单不完整')
  for(const [name,hash] of Object.entries(checks)){
    if(!matches(here(name),hash)) fail('安装包校验失败 '+name)
  }
}
function execute(exe,args,cwd=root,timeout=240000) {
  const r=spawnSync(exe,args,{env,cwd,timeout,encoding:'utf8',windowsHide:true})
  if(r.error || r.status!==0) fail(r.error?.message || (r.stderr||r.stdout||'执行失败').trim().slice(-1800))
  return r.stdout.trim()
}
async function getUv() {
  const bin=windows?'uv.exe':'uv'
  const local=path.join(root,bin)
  const wheel=path.join(store,'uv-0.12.18-'+key+'.whl')
  // Windows searches cwd for uv.exe. A second install runs sync from a different cwd.
  // Always restore and use the absolute path of our verified Windows binary.
  if(!windows) {
    const current=spawnSync('uv',['--version'],{env,encoding:'utf8',cwd:root,timeout:10000})
    if(/^uv 0\.12\.18\b/.test(current.stdout||'')) return 'uv'
  }
  let bytes
  if(matches(wheel,platform.sha256)) bytes=fs.readFileSync(wheel)
  else {
    log('首次安装，正在从 PyPI 下载 uv 0.12.18…')
    const response=await fetch(platform.url,{signal:AbortSignal.timeout(1200000)})
    if(!response.ok) fail('下载 uv 失败 HTTP '+response.status)
    bytes=Buffer.from(await response.arrayBuffer())
    if(sha(bytes)!==platform.sha256) fail('uv 下载校验失败，请重试')
    save(wheel,bytes)
  }
  const entries=Object.values(unzipSync(bytes,{filter:e=>e.name.endsWith('.data/scripts/'+bin)}))
  if(entries.length!==1) fail('未找到 uv 可执行文件')
  save(local,entries[0],0o755)
  return local
}
function installFiles() {
  const prefix='native/'+key+'/'
  for(const name of Object.keys(checks)) {
    if(windows && name.startsWith('ocr/')) save(path.join(root,name),fs.readFileSync(here(name)))
    if(name.startsWith('bridge/')) save(path.join(root,name),fs.readFileSync(here(name)))
    if(name.startsWith(prefix)) {
      const base=path.basename(name)
      save(path.join(root,base==='zlib1.dll'?'engine/runtime':'bin',base),fs.readFileSync(here(name)),base==='luajit'?0o755:0o644)
    }
  }
  const engine=unzipSync(fs.readFileSync(here('engine.zip')))
  for(const [name,data] of Object.entries(engine)) {
    if(!/^(src|runtime)\/[^:\\]+\.lua$/.test(name) || name.split('/').includes('..')) fail('PoB 文件路径无效')
    save(path.join(root,'engine',name),data)
  }
}
async function setup() {
  safeDir(store)
  safeDir(path.dirname(root))
  safeDir(root)
  for(const dir of ['bin','engine','bridge']) safeDir(path.join(root,dir))
  const venv=path.join(bridge,'.venv')
  if(stat(venv)?.isSymbolicLink()) fail('已保护链接 '+venv)
  installFiles()
  const uv=await getUv()
  log('正在配置 Python 3.12 和锁定版本的依赖，首次安装可能需要几分钟…')
  execute(uv,['sync','--no-config','--no-dev','--no-install-project','--frozen','--python','3.12','--no-progress'],bridge,1800000)
  const site=execute(python,['-I','-X','utf8','-c','import sysconfig;print(sysconfig.get_path("purelib"))'])
  if(!fs.realpathSync(site).startsWith(fs.realpathSync(venv)+path.sep)) fail('Python 目录超出本地虚拟环境')
  save(path.join(site,'poe2.pth'),'import sys; sys.path.insert(0,sys.prefix + "/../src"); import poe2env\n')
}
function testOCR() {
  const dir=path.join(root,'ocr')
  for(const [name,hash] of Object.entries(checks)){
    if(name.startsWith('ocr/') && !matches(path.join(root,name),hash))
      fail('OCR 文件缺失或损坏，请重新运行 npx poe2-skills')
  }
  const image=path.join(dir,'check.png')
  const script=here('skills/poe2-ocr/scripts/ocr.py')
  const result=JSON.parse(execute(python,[script,'--image',image,'--query','resistance']))
  const hits=result.hits.map(row=>row.text.replace(/\s/g,''))
  if(result.source!=='tesseract-wasm/chi_sim+eng' || !hits.includes('FireResistance+73%') || !hits.includes('混沌抗性+24%'))
    fail('OCR 中英文读图检查失败，请重新运行 npx poe2-skills')
  return 'OCR OK, chi_sim + eng'
}
function test() {
  if(!fs.existsSync(python)) fail('尚未配置 Python，请运行 npx poe2-skills')
  log('正在用 PoB 创建构筑，检查生命和两套武器…')
  const result=execute(python,['-I','-X','utf8',here('selftest.py')])
  if(!result.includes('PoB OK')) fail('PoB 自检失败')
  return result
}
function targets(opts) {
  const dirs={claude:'.claude',codex:'.agents',workbuddy:'.workbuddy',dsh:'.agents'}
  if(opts.agent && opts.dest) fail('--agent 和 --dest 只能选一个')
  if(opts.dest) return [path.resolve(opts.dest)]
  if(opts.agent && !Object.hasOwn(dirs,opts.agent)) fail('助手名称无效，请查看 --help')
  let names=opts.agent?[dirs[opts.agent]]:[...new Set(Object.values(dirs))].filter(d=>fs.existsSync(path.join(home,d)))
  if(!opts.agent && (fs.existsSync(path.join(home,'.codex'))||!names.length)) names.push('.agents')
  return [...new Set(names)].map(d=>path.join(home,d,'skills'))
}
function plan(dir) {
  if(stat(dir) && !stat(dir).isDirectory()) fail('目标目录不是普通目录 '+dir)
  for(const full of ['poe2-budget-upgrade','poe2-hideout-flip','poe2-market-stockpile']) {
    if(stat(path.join(dir,full))) fail('检测到 Full，已保护原安装。请用 --dest 选择独立目录 '+dir)
  }
  const changes=[]
  for(const name of skills) {
    const dest=path.join(dir,name)
    if(stat(dest) && !stat(dest).isDirectory()) fail('已保护原文件或链接 '+dest)
    const prefix='skills/'+name+'/'
    const files=Object.keys(checks).filter(f=>f.startsWith(prefix))
    if(!files.every(f=>matches(path.join(dir,f.slice(7)),checks[f]))) changes.push({dest,files})
  }
  return {dir,changes}
}
function activate(plans) {
  const swaps=[]
  try {
    for(const {dir,changes} of plans) {
      if(!changes.length) continue
      safeDir(dir)
      const stage=fs.mkdtempSync(path.join(dir,'.poe2-stage-'))
      const backup=path.join(path.dirname(dir),'.poe2-backup',Date.now()+'-'+randomUUID())
      for(const {dest,files} of changes) {
        const staged=path.join(stage,path.basename(dest))
        for(const name of files) save(path.join(stage,name.slice(7)),fs.readFileSync(here(name)))
        const prev=stat(dest)?path.join(backup,path.basename(dest)):null
        if(prev) {mkdir(backup); fs.renameSync(dest,prev)}
        swaps.push({dest,prev,staged})
        fs.renameSync(staged,dest)
      }
      fs.rmdirSync(stage)
      if(plan(dir).changes.length) fail('技能安装后校验未通过')
    }
  } catch(error) {
    for(const {dest,prev,staged} of swaps.reverse()) {
      if(stat(dest)) {mkdir(path.dirname(staged));fs.renameSync(dest,staged)}
      if(prev) fs.renameSync(prev,dest)
    }
    throw error
  }
  return [...new Set(swaps.filter(s=>s.prev).map(s=>path.dirname(s.prev)))]
}
async function main(args) {
  if(args[0]==='ocr') return main(['run','poe2-ocr','ocr.py',...args.slice(1)])
  if(args[0]==='run') {
    const [,name,script,...rest]=args
    const file='skills/'+name+'/scripts/'+script
    if(!skills.includes(name) || !/^[\w-]+\.py$/.test(script) || !checks[file]) fail('用法 npx poe2-skills run poe2-coach coach.py skills')
    if(!fs.existsSync(python)) fail('请先运行 npx poe2-skills')
    verifyPackage()
    const r=spawnSync(python,[here(file),...rest],{env,stdio:'inherit'})
    if(r.error) throw r.error
    process.exitCode=r.status??1
    return
  }
  const {values:v,positionals}=parseArgs({args,allowPositionals:true,options:{
    agent:{type:'string'},dest:{type:'string'},'dry-run':{type:'boolean'},json:{type:'boolean'},
    help:{type:'boolean',short:'h'},version:{type:'boolean',short:'v'}}})
  if(v.help) return console.log([
    'poe2-skills '+version+' · PoE2 Lite',
    'npx poe2-skills                  安装或修复技能和本地 PoB',
    'npx poe2-skills doctor           检查技能和真实 PoB 计算',
    'npx poe2-skills ocr --image "panel.png" --query "火抗"',
    'npx poe2-skills run poe2-coach coach.py skills',
    '--agent claude|codex|dsh|workbuddy   指定助手',
    '--dest <目录>    自定义 skills 目录',
    '--dry-run        预览，不写入安装目录',
    '--json           机器可读结果（安装、预览或检查）',
    '--version        查看版本'].join('\n'))
  if(v.version) return console.log(version)
  if(!platform || Number(process.versions.node.split('.')[0])<20) fail('需要 Node.js 20+ 和受支持的平台，当前为 '+key+' '+process.version)
  const cmd=positionals[0]||'install'
  if(positionals.length>1 || !['doctor','install'].includes(cmd)) fail('未知命令，请用 --help')
  verifyPackage()
  const plans=targets(v).map(plan)
  const paths=plans.map(p=>p.dir)
  const count=plans.reduce((a,p)=>a+p.changes.length,0)
  const result={version,platform:key,skills:skills.length,paths,root,changes:count}
  if(v['dry-run']) result.preview=true
  else {
    if(cmd==='install') await setup()
    result.pob=test()
    if(windows) result.ocr=testOCR()
    if(cmd==='doctor' && count) fail('缺少技能或文件有改动，请重新运行安装命令（自定义目录请带上 --dest 或 --agent）')
    if(cmd==='install') result.backups=activate(plans)
  }
  if(json) return console.log(JSON.stringify({ok:true,...result}))
  console.log('PoE2 Lite '+version+' · '+skills.length+' 个技能 · '+(v['dry-run']?'预览':cmd==='doctor'?'检查通过':'安装完成'))
  console.log(paths.join('\n')+'\nPoB '+root)
  if(result.pob) console.log(result.pob)
  if(result.ocr) console.log(result.ocr)
  for(const dir of result.backups||[]) console.log('旧版备份 '+dir)
  if(cmd==='install' && !result.preview) console.log('重启助手或新开会话，发送「用 poe2-coach 帮我做一次 BD 生存体检」。')
}
main(process.argv.slice(2)).catch(e=>{
  const error=e.message+(e.cause?.message?' '+e.cause.message:'')
  if(json) console.log(JSON.stringify({ok:false,error}))
  else console.error('poe2-skills '+error)
  process.exitCode=1
})
