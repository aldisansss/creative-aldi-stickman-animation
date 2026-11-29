// Salin three.js dari node_modules (diinstal dari registry npm resmi) ke engine/vendor/
// agar skill bisa dipakai offline (termasuk saat di-upload ke Claude.ai).
import { copyFileSync, existsSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const src = join(root, 'node_modules', 'three', 'build', 'three.module.js');
const core = join(root, 'node_modules', 'three', 'build', 'three.core.js'); // three r169+ memecah build
const lic = join(root, 'node_modules', 'three', 'LICENSE');
if (!existsSync(src)) { console.error('three belum terinstal. Jalankan: npm install (registry npm resmi)'); process.exit(1); }
const out = join(root, 'engine', 'vendor'); mkdirSync(out, { recursive: true });
copyFileSync(src, join(out, 'three.module.js'));
if (existsSync(core)) copyFileSync(core, join(out, 'three.core.js'));
if (existsSync(lic)) copyFileSync(lic, join(out, 'THREE_LICENSE.txt'));
console.log('OK three.js → engine/vendor/');
