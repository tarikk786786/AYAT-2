import {BasePage} from '@zeppos/zml/base-page'
import {createWidget,widget,prop,align} from '@zos/ui'
Page(BasePage({
  build(){
    const title=(y,text,size,color)=>createWidget(widget.TEXT,{
      x:0,y,w:390,h:80,text,text_size:size,color,align_h:align.CENTER_H,align_v:align.CENTER_V
    })
    title(46,'AYAT',42,0x83dcc9)
    const state=title(157,'Tap to check',28,0xffffff)
    let busy=false
    createWidget(widget.BUTTON,{x:48,y:290,w:294,h:76,radius:30,text:'Check connection',
      text_size:24,normal_color:0x183f43,press_color:0x306064,
      click_func:async()=>{
        if(busy)return
        busy=true
        state.setProperty(prop.TEXT,'Checking…')
        try{
          const r=await this.request({method:'ayat.status',params:{}})
          state.setProperty(prop.TEXT,r.online===true?'Online at last check':'Unavailable')
        }catch{state.setProperty(prop.TEXT,'Check phone or ticket')}
        finally{busy=false}
      }})
  }
}))
