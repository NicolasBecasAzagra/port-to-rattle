import {readFileSync} from 'node:fs';
import leven from './index.js';

const bad = () => {
	console.error('bad input');
	process.exit(2);
};

let text;
try {
	text = new TextDecoder('utf-8', {fatal: true, ignoreBOM: true}).decode(readFileSync(0));
} catch {
	bad();
}

const parts = text.split('\0');
if (parts.length !== 3) bad();
const [cap, first, second] = parts;
if (cap !== '-' && !(/^\+?\d+$/.test(cap) && BigInt(cap) < 2n ** 64n)) bad();
console.log(String(leven(first, second, cap === '-' ? undefined : {maxDistance: Number(cap)})));
