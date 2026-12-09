import { build } from 'esbuild';
import { mkdir, copyFile } from 'node:fs/promises';
await mkdir('dist/assets', {recursive:true});
await build({entryPoints:['src/main.jsx'], bundle:true, minify:true, jsx:'automatic', outfile:'dist/assets/app.js', loader:{'.css':'css'}});
await copyFile('index.html','dist/index.html');
