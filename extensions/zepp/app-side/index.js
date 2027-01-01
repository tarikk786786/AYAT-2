import {BaseSideService} from '@zeppos/zml/base-side'
AppSideService(BaseSideService({
  async onRequest(req,res){
    if(req.method!=='ayat.status')return res('Unknown request')
    try{
      const read=k=>String(settings.settingsStorage.getItem(k)||'').replace(/^"|"$/g,'').trim()
      const origin=read('origin'), ticket=read('ticket')
      if(!/^https:\/\/[a-z0-9.-]+(:[0-9]{1,5})?$/i.test(origin)||!/^[\w-]{32}$/.test(ticket))return res('Check settings')
      const reply=await fetch({url:origin+'/api/zepp/status',method:'GET',timeout:8000,headers:{Authorization:'Bearer '+ticket}})
      const data=typeof reply.body==='string'?JSON.parse(reply.body):reply.body
      res(null,{online:reply.status===200&&data.service==='AYAT'&&data.scope==='status'&&data.online===true})
    }catch{res('Check connection')}
  }
}))
