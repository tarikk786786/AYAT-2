// Wire contract shared by the controller and local Node reference adapter.
export const DEVICE_PROTOCOL='ayat.device.v1';
export const DEVICE_SCOPE='controller.status';
export function statusMessage(id,challenge,counter){return Buffer.from(JSON.stringify([DEVICE_PROTOCOL,id,challenge,counter,DEVICE_SCOPE]),'utf8')}
