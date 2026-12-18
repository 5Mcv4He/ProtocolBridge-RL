// This plugin only transports normalized actions. The owner retains the workspace and score.
import net from 'node:net';
import {createInterface} from 'node:readline';
export const name = 'engineering-actions';
export const inject = ['tools'];

export async function apply(ctx, config) {
  let invoke;
  for (const [name,field] of [['read','file'],['edit','content'],['test'],['submit']]) {
    ctx.tools.register({
      name, description: 'Execute a validated engineering action',
      parameters: {type:'object',properties:field ? {[field]:{type:'string'}} : {},
                   required:field ? [field] : [],additionalProperties:false},
      output: {schema:{type:'string'},render:(_args,text)=>[{type:'text',text}]},
      isConcurrencySafe:()=>false,
      async execute(args,execution) {
        return invoke({id:execution.callId, name, args});
      }
    });
  }
  const deadline=Date.now()+20000;
  for (;;) {
    try { ctx.tools.selectExecutor(); break; }
    catch (e) {
      if (Date.now()>deadline) throw e;
      await new Promise(done=>setTimeout(done,50));
    }
  }
  const channel = net.createConnection(config.socket);
  const stream = createInterface({input:channel,crlfDelay:Infinity})[Symbol.asyncIterator]();
  const write = r=>channel.write(JSON.stringify(r)+'\n');
  async function read() {
    const {value,done}=await stream.next();
    if (done) return null;
    if (value.length>262144) throw Error('excess request');
    return JSON.parse(value);
  }
  async function serve() {
    write({tools:ctx.tools.definitions().map(x=>x.name).sort()});
    for (;;) {
      const task=await read();
      if (!task) break;
      const {id,name,args}=task;
      const calls=[{id,name,type:'tool-call',arguments:JSON.stringify(args)}];
      invoke=async packet=>{
        if (packet.id!==id || packet.name!==name) throw Error('foreign action');
        write(packet);
        const response=await read();
        if (!response || response.id!==id) throw Error('unmatched observation');
        return JSON.stringify(response.observation);
      };
      const answer=await ctx.tools.execute({calls,signal:new AbortController().signal});
      invoke=undefined;
      const [{callId,result}]=answer.results;
      if(answer.results.length!==1 || callId!==id || result.isError ||
         result.content.length!==1 || result.content[0].type!=='text') throw Error('invalid result');
      write({id,returned:JSON.parse(result.content[0].text)});
    }
    channel.end();
  }
  void serve().catch(()=>channel.destroy());
}
