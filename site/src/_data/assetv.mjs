import fs from 'fs';import c from 'crypto';
export default c.createHash('md5').update(fs.readFileSync(new URL('../assets/style.css',import.meta.url))).digest('hex').slice(0,10);
