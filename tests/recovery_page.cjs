// Exercise the offline page with synthetic files only. Never read official binaries in CI.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const {webcrypto,createHash}=require('node:crypto');
const page=fs.readFileSync(__dirname+'/../docs/recovery.html','utf8');
const source=page.split('<script>')[1].split('</script>')[0];
const node=()=>({
  children:[],dataset:{},textContent:'',
  append(child){this.children.push(child)},
  prepend(child){this.children=[child,...this.children.filter(item=>item!==child)]},
  replaceChildren(){this.children=[]}
});
const elements=Object.fromEntries(['refs','files','pick','status','results','checklist','coverage'].map(k=>[k,node()]));
const context=vm.createContext({crypto:webcrypto,File:class {arrayBuffer(){}},
  document:{getElementById:key=>elements[key],createElement:node}});
context.window=context;
vm.runInContext(source,context);
const fixtures=['firmware.zip','rescue.zip','factory.trx','Rescue.exe'].map((name,i)=>{
  const bytes=Uint8Array.of(1,i);
  return {name,size:bytes.length,arrayBuffer:async()=>bytes.buffer,
    hash:createHash('sha256').update(bytes).digest('hex')};
});
const originals=vm.runInContext('originals',context);
assert.equal(originals.length,fixtures.length);
fixtures.forEach((file,i)=>originals[i]=[file.name,file.size,file.hash]);
const {files,coverage,status,results,checklist,pick}=elements;
async function choose(items){
  files.files=items;
  await files.onchange();
  assert.equal(pick.disabled,false);
  return checklist.children.map(item=>item.children[0].dataset.ok);
}
(async()=>{
  const [zip,rescue,trx,exe]=fixtures;
  assert.deepEqual(await choose([trx,zip,rescue]),['true','true','true']);
  assert.equal(status.dataset.ok,'true');
  assert.deepEqual(await choose([zip,zip,{...zip,name:'renamed'},exe]),['true','false','false']);
  assert.match(status.textContent,/还有 2 项/);
  assert.equal(status.dataset.ok,undefined);
  assert.deepEqual(await choose([trx,zip,rescue,{...zip,arrayBuffer:async()=>new ArrayBuffer(2)}]),['true','true','true']);
  assert.equal(status.dataset.ok,'false');
  assert.equal(results.children[0].children[0].dataset.ok,'false');
  assert.deepEqual(await choose(Array(9).fill(zip)),[]);
  assert.equal(coverage.hidden,true);
  assert.equal(results.children.length,0);
  console.log('PASS offline checklist, duplicates, optional installer, rejected content, reset and limit');
})().catch(error=>{console.error(error);process.exitCode=1});
