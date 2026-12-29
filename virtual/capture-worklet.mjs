// Local Web Audio processor: no audible output and no external requests.
class AyatCapture extends AudioWorkletProcessor {
 constructor(){super();this.block=new Float32Array(1024);this.at=0}
 process(inputs,outputs){
  const input=inputs[0]?.[0];if(input)for(const v of input){this.block[this.at++]=v;if(this.at===this.block.length){const b=this.block;this.port.postMessage(b,[b.buffer]);this.block=new Float32Array(1024);this.at=0}}
  for(const channels of outputs)for(const channel of channels)channel.fill(0);
  return true
 }
}
registerProcessor('ayat-capture',AyatCapture);
