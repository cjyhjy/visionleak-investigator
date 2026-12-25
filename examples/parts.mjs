import {fileURLToPath} from 'node:url';
// Mechanical test patterns, no photographs or third-party assets.
import {createRequire} from 'node:module';
import fs from 'node:fs';
const sharp=createRequire(new URL('../.deps/visionleak-core/package.json',import.meta.url))('sharp');
let csv='file_id,relative_path,image_split,entity_id,provenance_ref\n';
for(const [i,[split,id,angle,n]] of [['train','A17',0,6],['test','A17',24,6],['train','B42',0,4],['validation','B42',0,4],['train','C03',5,8],['test','D51',12,5]].entries()){
const path=split+'/'+id+'-'+(i+1)+'.png';
let holes='';
for(let j=0;j<n;j++) holes+='<circle cx="128" cy="55" r="12" transform="rotate('+360*j/n+' 128 128)" fill="#162633" stroke="#edf5fa" stroke-width="3"/>';
let svg='<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"><defs><linearGradient id="a" x2="0.8" y2="1"><stop stop-color="#ffffff"/><stop offset=".6" stop-color="#7d98ad"/><stop offset="1" stop-color="#dce3ec"/></linearGradient></defs><rect width="256" height="256" fill="#162633"/><g transform="rotate('+angle+' 128 128)"><circle cx="128" cy="128" r="104" fill="url(#a)" stroke="#516b78" stroke-width="5"/><circle cx="128" cy="128" r="46" fill="#162633" stroke="#f2f7f8" stroke-width="4"/>'+holes+'<path d="M103 28l8 20 3 -14 6 12" fill="none" stroke="#7a3e29" stroke-width="3"/></g></svg>';
await sharp(Buffer.from(svg)).png().toFile(fileURLToPath(new URL('parts/'+path,import.meta.url)));
csv+=(i+1)+','+path+','+split+','+id+',controlled-cad\n';
}
fs.writeFileSync(new URL('parts.csv',import.meta.url),csv);
