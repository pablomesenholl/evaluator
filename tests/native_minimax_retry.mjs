import assert from 'node:assert/strict';
import {installRetry} from '../evaluator/minimax_retry.mjs';
const root = process.argv[2] + '/';
const events = [], bodies = [];
let requestCount = 0;
function sse(tool) {
 const chunks = [
 ['message_start',{type:'message_start', message:{id:'test-'+requestCount, type:'message', role:'assistant',model:'MiniMax-M3.1-Flash',content:[],stop_reason:null,stop_sequence:null,usage:{input_tokens:5,output_tokens:0}}}],
 ['content_block_start',{type:'content_block_start',index:0,content_block:tool?{type:'tool_use',id:'tool-1',name:'submit',input:{}}:{type:'text',text:''}}],
 [tool?'content_block_delta':'content_block_delta',tool?{type:'content_block_delta',index:0,delta:{type:'input_json_delta',partial_json:'{}'}}:{type:'content_block_delta',index:0,delta:{type:'text_delta',text:'OK'}}],
 ['content_block_stop',{type:'content_block_stop',index:0}],
 ['message_delta',{type:'message_delta',delta:{stop_reason:tool?'tool_use':'end_turn',stop_sequence:null},usage:{output_tokens:3}}],
 ['message_stop',{type:'message_stop'}]
 ];
 return new Response(chunks.map(([event,data])=>'event: '+event+'\ndata: '+JSON.stringify(data)+'\n\n').join(''),
 {status:200,headers:{'content-type':'text/event-stream'}});
}
globalThis.fetch = installRetry({model:'MiniMax-M3.1-Flash',max_retries:2},e=>events.push(e),
 async(url,opts)=>{
  bodies.push(opts.body);requestCount++;
  if(requestCount===2)return new Response('Bad gateway',{status:502});
  return sse(requestCount===1);
 },async()=>{});
const {streamSimpleAnthropic}=await import(root+'chunks/anthropic-RZKMWC2L.js');
const model={id:'MiniMax-M3.1-Flash',name:'test',api:'anthropic-messages',provider:'minimax',
 baseUrl:'https://agent.minimax.cn/mavis/api/v1/llm/v1',reasoning:false,input:['text'],
 cost:{input:0,output:0,cacheRead:0,cacheWrite:0},contextWindow:512000,maxTokens:100};
const context={messages:[{role:'user',content:'exact prompt',timestamp:Date.now()}],
 tools:[{name:'submit',description:'mock simulation',parameters:{type:'object',properties:{}}}]};
const first=await streamSimpleAnthropic(model,context,{apiKey:'fixture'}).result();
assert.equal(first.stopReason,'toolUse');
let submissions=0;
submissions++;
context.messages.push(first,{role:'toolResult',toolCallId:'tool-1',toolName:'submit',
 content:[{type:'text',text:'already submitted'}],isError:false,timestamp:Date.now()});
const second=await streamSimpleAnthropic(model,context,{apiKey:'fixture'}).result();
assert.equal(second.stopReason,'stop',JSON.stringify(second));
assert.equal(second.content[0].text,'OK');
assert.equal(submissions,1);
assert.equal(bodies[1],bodies[2]);
assert.equal(events.filter(e=>e.type==='request_retry').length,1);
console.log('Pinned MCode native Anthropic client recovered 502 after a completed mock tool call');
