import {observations} from './frames.mjs'
import assert from 'node:assert/strict'
const now=1798832730
const sample={host:'https://tilecache.rainviewer.com',radar:{past:[
 {time:now-400,path:'/v2/radar/83ec496b9628'},
 {time:now-12000,path:'/v2/radar/tooOld'},
 {time:now-200,path:'/v2/radar/../../other'},
 {time:now-100,path:'/v2/radar/1798832630'}
]}}
assert.equal(observations(sample,now).length,2)
assert.equal(observations({...sample,host:'https://invalid.example'},now).length,0)
assert.equal(observations({},now).length,0)
