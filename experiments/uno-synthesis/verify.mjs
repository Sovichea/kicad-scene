import fs from 'node:fs';
import {synthesize} from './synthesize.mjs';
const read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url),'utf8'));
const r=synthesize(read('source-fixture.json'),read('circuit-intent.json'));
for(const [n,d] of Object.entries(r.files))if(fs.readFileSync(new URL(n,import.meta.url),'utf8')!==d)throw Error('output changed '+n);
if(JSON.stringify(r.report)!==JSON.stringify(read('report.json')))throw Error('report changed');
console.log(JSON.stringify(r.report,null,2));
