// Reference Node adapter SDK v1. Keys stay in the process; only local status is supported.
import {generateKeyPairSync,sign} from 'node:crypto';
import {DEVICE_PROTOCOL,DEVICE_SCOPE,statusMessage} from './device-protocol.mjs';
export function createDeviceClient(){
 const {publicKey,privateKey}=generateKeyPairSync('ed25519');
 return Object.freeze({
  publicKey:publicKey.export({type:'spki',format:'der'}).toString('base64url'),
  status(grant,counter){
   if(grant?.protocol!==DEVICE_PROTOCOL||grant.scope!==DEVICE_SCOPE||grant.transport!=='LOOPBACK_ONLY'||typeof grant.id!=='string'||typeof grant.challenge!=='string'||!Number.isSafeInteger(counter)||counter<1)throw Error('invalid local device grant');
   return {id:grant.id,counter,signature:sign(null,statusMessage(grant.id,grant.challenge,counter),privateKey).toString('base64url')}
  }
 })
}
