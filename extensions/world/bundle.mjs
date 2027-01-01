import {readFileSync,writeFileSync} from 'node:fs'
import {createHash} from 'node:crypto'
let code=readFileSync('build/world.js','utf8').replaceAll(/<\/script/gi,'<\\/script')
let hash=createHash('sha256').update(code).digest('base64')
let html=readFileSync('index.html','utf8').replaceAll('\r\n','\n').replace('script-src file:',"script-src 'sha256-"+hash+"'")
 .replace('<link rel="stylesheet" href="build/world.css">',()=>'<style>'+readFileSync('build/world.css','utf8')+'</style>')
 .replace('<script src="build/world.js"></script>',()=>'<script>'+code+'</script>')
writeFileSync('build/earth.html',html)
